# -*- coding: utf-8 -*-
"""企业微信、钉钉、飞书连接器服务。

独立监听 8107（由 Caddy 将 /api/connectors/* 反代到本服务），不改动其它业务服务：
- 后台管理接口：Bearer 令牌 + 权限目录校验，配置与消息记录落 data/connectors.json。
- 平台回调接口：签名校验 + 防重放，入站消息交给 /api/chat 生成回复并回发平台。
- 主动推送与事件通知：支持自建应用接口与群机器人 Webhook 两条通道。
- 企业微信与飞书加密回调采用内置纯 Python AES-256-CBC 解密，无第三方依赖。
"""
import base64
import hashlib
import hmac
import json
import os
import re
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from common import DATA, tls_context
import auth

PORT = int(os.environ.get("CONNECTOR_PORT", "8107"))
BIND = os.environ.get("SERVICE_BIND", "0.0.0.0")
STATE_FILE = DATA / "connectors.json"
MAX_MESSAGES = 300
TOKEN_TTL = 7000
SIGN_WINDOW = 300

SECRET_FIELDS = {
    "wecom": ("secret", "token", "encoding_aes_key", "bot_webhook"),
    "dingtalk": ("app_secret", "token", "sign_secret", "bot_webhook"),
    "feishu": ("app_secret", "verification_token", "encrypt_key", "bot_webhook"),
}
TEXT_FIELDS = {
    "wecom": ("corp_id", "agent_id", "secret", "token", "encoding_aes_key", "bot_webhook"),
    "dingtalk": ("app_key", "agent_id", "app_secret", "token", "sign_secret", "bot_webhook"),
    "feishu": ("app_id", "app_secret", "verification_token", "encrypt_key", "bot_webhook"),
}
EVENTS = ("governance", "kb", "security", "baseline")
EVENT_LABELS = {
    "governance": "商品治理完成",
    "kb": "知识库更新",
    "security": "安全告警",
    "baseline": "基线升级",
}
PLATFORM_NAMES = {"wecom": "企业微信", "dingtalk": "钉钉", "feishu": "飞书"}
BOT_HOSTS = {
    "wecom": ("qyapi.weixin.qq.com",),
    "dingtalk": ("oapi.dingtalk.com",),
    "feishu": ("open.feishu.cn",),
}
# 群机器人 Webhook 仅限各平台官方 HTTPS 路径，防止把凭证转发到同域任意路径或非 HTTPS 通道
BOT_PATH_PREFIX = {
    "wecom": ("/cgi-bin/webhook/send",),
    "dingtalk": ("/robot/send",),
    "feishu": ("/open-apis/bot/v2/hook/",),
}


def is_allowed_bot_webhook(platform, url):
    """校验群机器人地址：HTTPS、官方域名、默认端口、无账号信息、官方路径前缀。"""
    text = str(url or "").strip()
    if not text:
        return True
    try:
        p = urllib.parse.urlparse(text)
    except Exception:
        return False
    if p.scheme != "https" or p.username or p.password:
        return False
    if (p.hostname or "").lower() not in BOT_HOSTS.get(platform, ()):
        return False
    if p.port not in (None, 443):
        return False
    return any(p.path.startswith(prefix) for prefix in BOT_PATH_PREFIX.get(platform, ()))

CFG = {
    "wecom": {
        "enabled": False, "corp_id": "", "agent_id": "", "secret": "", "token": "",
        "encoding_aes_key": "", "bot_webhook": "", "agent": "customer_service",
        "welcome": "你好，有什么可以帮你？", "fallback": "暂时无法回答，请稍后再试。",
        "events": {k: (k in ("governance", "security")) for k in EVENTS},
        "last_test": None,
    },
    "dingtalk": {
        "enabled": False, "app_key": "", "agent_id": "", "app_secret": "", "token": "",
        "sign_secret": "", "bot_webhook": "", "agent": "customer_service",
        "welcome": "你好，有什么可以帮你？", "fallback": "暂时无法回答，请稍后再试。",
        "events": {k: (k in ("governance", "security")) for k in EVENTS},
        "last_test": None,
    },
    "feishu": {
        "enabled": False, "app_id": "", "app_secret": "", "verification_token": "",
        "encrypt_key": "", "bot_webhook": "", "agent": "customer_service",
        "welcome": "你好，有什么可以帮你？", "fallback": "暂时无法回答，请稍后再试。",
        "events": {k: (k in ("governance", "security")) for k in EVENTS},
        "last_test": None,
    },
}

_LOCK = threading.RLock()
_STATE = {"platforms": json.loads(json.dumps(CFG)), "messages": []}
_TOKENS = {}
_SEEN = {}


# ---------------- 纯 Python AES-256-CBC 解密（企业微信 / 飞书回调） ----------------
_SBOX = [
    0x63, 0x7c, 0x77, 0x7b, 0xf2, 0x6b, 0x6f, 0xc5, 0x30, 0x01, 0x67, 0x2b, 0xfe, 0xd7, 0xab, 0x76,
    0xca, 0x82, 0xc9, 0x7d, 0xfa, 0x59, 0x47, 0xf0, 0xad, 0xd4, 0xa2, 0xaf, 0x9c, 0xa4, 0x72, 0xc0,
    0xb7, 0xfd, 0x93, 0x26, 0x36, 0x3f, 0xf7, 0xcc, 0x34, 0xa5, 0xe5, 0xf1, 0x71, 0xd8, 0x31, 0x15,
    0x04, 0xc7, 0x23, 0xc3, 0x18, 0x96, 0x05, 0x9a, 0x07, 0x12, 0x80, 0xe2, 0xeb, 0x27, 0xb2, 0x75,
    0x09, 0x83, 0x2c, 0x1a, 0x1b, 0x6e, 0x5a, 0xa0, 0x52, 0x3b, 0xd6, 0xb3, 0x29, 0xe3, 0x2f, 0x84,
    0x53, 0xd1, 0x00, 0xed, 0x20, 0xfc, 0xb1, 0x5b, 0x6a, 0xcb, 0xbe, 0x39, 0x4a, 0x4c, 0x58, 0xcf,
    0xd0, 0xef, 0xaa, 0xfb, 0x43, 0x4d, 0x33, 0x85, 0x45, 0xf9, 0x02, 0x7f, 0x50, 0x3c, 0x9f, 0xa8,
    0x51, 0xa3, 0x40, 0x8f, 0x92, 0x9d, 0x38, 0xf5, 0xbc, 0xb6, 0xda, 0x21, 0x10, 0xff, 0xf3, 0xd2,
    0xcd, 0x0c, 0x13, 0xec, 0x5f, 0x97, 0x44, 0x17, 0xc4, 0xa7, 0x7e, 0x3d, 0x64, 0x5d, 0x19, 0x73,
    0x60, 0x81, 0x4f, 0xdc, 0x22, 0x2a, 0x90, 0x88, 0x46, 0xee, 0xb8, 0x14, 0xde, 0x5e, 0x0b, 0xdb,
    0xe0, 0x32, 0x3a, 0x0a, 0x49, 0x06, 0x24, 0x5c, 0xc2, 0xd3, 0xac, 0x62, 0x91, 0x95, 0xe4, 0x79,
    0xe7, 0xc8, 0x37, 0x6d, 0x8d, 0xd5, 0x4e, 0xa9, 0x6c, 0x56, 0xf4, 0xea, 0x65, 0x7a, 0xae, 0x08,
    0xba, 0x78, 0x25, 0x2e, 0x1c, 0xa6, 0xb4, 0xc6, 0xe8, 0xdd, 0x74, 0x1f, 0x4b, 0xbd, 0x8b, 0x8a,
    0x70, 0x3e, 0xb5, 0x66, 0x48, 0x03, 0xf6, 0x0e, 0x61, 0x35, 0x57, 0xb9, 0x86, 0xc1, 0x1d, 0x9e,
    0xe1, 0xf8, 0x98, 0x11, 0x69, 0xd9, 0x8e, 0x94, 0x9b, 0x1e, 0x87, 0xe9, 0xce, 0x55, 0x28, 0xdf,
    0x8c, 0xa1, 0x89, 0x0d, 0xbf, 0xe6, 0x42, 0x68, 0x41, 0x99, 0x2d, 0x0f, 0xb0, 0x54, 0xbb, 0x16,
]
_INV_SBOX = [0] * 256
for _i, _v in enumerate(_SBOX):
    _INV_SBOX[_v] = _i
_RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1b, 0x36, 0x6c, 0xd8, 0xab, 0x4d)


def _xtime(a):
    return ((a << 1) ^ 0x1b) & 0xff if a & 0x80 else (a << 1) & 0xff


def _gmul(a, b):
    out = 0
    for _ in range(8):
        if b & 1:
            out ^= a
        a = _xtime(a)
        b >>= 1
    return out


def _expand_key(key):
    w = [list(key[i:i + 4]) for i in range(0, 32, 4)]
    for i in range(8, 60):
        t = w[i - 1][:]
        if i % 8 == 0:
            t = [_SBOX[t[1]], _SBOX[t[2]], _SBOX[t[3]], _SBOX[t[0]]]
            t[0] ^= _RCON[i // 8 - 1]
        elif i % 8 == 4:
            t = [_SBOX[b] for b in t]
        w.append([w[i - 8][j] ^ t[j] for j in range(4)])
    return w


def _add_round_key(s, w, rnd):
    for c in range(4):
        k = w[rnd * 4 + c]
        for r in range(4):
            s[r][c] ^= k[r]


def _inv_mix_columns(s):
    for c in range(4):
        a0, a1, a2, a3 = (s[r][c] for r in range(4))
        s[0][c] = _gmul(a0, 14) ^ _gmul(a1, 11) ^ _gmul(a2, 13) ^ _gmul(a3, 9)
        s[1][c] = _gmul(a0, 9) ^ _gmul(a1, 14) ^ _gmul(a2, 11) ^ _gmul(a3, 13)
        s[2][c] = _gmul(a0, 13) ^ _gmul(a1, 9) ^ _gmul(a2, 14) ^ _gmul(a3, 11)
        s[3][c] = _gmul(a0, 11) ^ _gmul(a1, 13) ^ _gmul(a2, 9) ^ _gmul(a3, 14)


def _decrypt_block(block, w):
    s = [[block[r + 4 * c] for c in range(4)] for r in range(4)]
    _add_round_key(s, w, 14)
    for rnd in range(13, 0, -1):
        for r in range(4):
            row = [s[r][(c - r) % 4] for c in range(4)]
            for c in range(4):
                s[r][c] = _INV_SBOX[row[c]]
        _add_round_key(s, w, rnd)
        _inv_mix_columns(s)
    for r in range(4):
        row = [s[r][(c - r) % 4] for c in range(4)]
        for c in range(4):
            s[r][c] = _INV_SBOX[row[c]]
    _add_round_key(s, w, 0)
    return bytes(s[r][c] for c in range(4) for r in range(4))


def aes256_cbc_decrypt(key, iv, data):
    if len(key) != 32 or len(iv) != 16 or len(data) % 16:
        raise ValueError("invalid aes256-cbc input")
    w = _expand_key(key)
    prev = iv
    out = bytearray()
    for i in range(0, len(data), 16):
        blk = data[i:i + 16]
        dec = _decrypt_block(blk, w)
        out.extend(a ^ b for a, b in zip(dec, prev))
        prev = blk
    pad = out[-1]
    if pad < 1 or pad > 16 or out[-pad:] != bytes([pad]) * pad:
        raise ValueError("invalid pkcs7 padding")
    return bytes(out[:-pad])


def _aes_selftest():
    key = bytes(range(32))
    pt = bytes.fromhex("00112233445566778899aabbccddeeff")
    ct = bytes.fromhex("8ea2b7ca516745bfeafc49904b496089")
    assert _decrypt_block(ct, _expand_key(key)) == pt


_aes_selftest()


# ---------------- 状态持久化 ----------------
def _mask(value):
    v = str(value or "")
    return ("****" + v[-4:]) if v else ""


def _load():
    global _STATE
    with _LOCK:
        try:
            raw = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else {}
        except Exception:
            raw = {}
        platforms = json.loads(json.dumps(CFG))
        for key, default in platforms.items():
            saved = (raw.get("platforms") or {}).get(key) or {}
            for field, val in default.items():
                if field in saved:
                    default[field] = saved[field]
            default["events"] = dict(default["events"], **(saved.get("events") or {}))
        _STATE = {"platforms": platforms, "messages": list(raw.get("messages") or [])[:MAX_MESSAGES]}
    return _STATE


def _save():
    with _LOCK:
        DATA.mkdir(parents=True, exist_ok=True)
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(_STATE, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, STATE_FILE)


def _public_state():
    with _LOCK:
        out = json.loads(json.dumps(_STATE))
    for platform, cfg in out["platforms"].items():
        for field in SECRET_FIELDS[platform]:
            cfg[field] = _mask(cfg.get(field))
    return out


def _record(platform, direction, actor, content, status, detail="", elapsed_ms=0):
    with _LOCK:
        _STATE["messages"].insert(0, {
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "platform": platform,
            "direction": direction,
            "actor": str(actor or "")[:80],
            "content": str(content or "")[:300],
            "status": status,
            "detail": str(detail or "")[:300],
            "elapsed_ms": int(elapsed_ms),
        })
        _STATE["messages"] = _STATE["messages"][:MAX_MESSAGES]
        _save()


def _stats():
    with _LOCK:
        msgs = list(_STATE["messages"])
        platforms = _STATE["platforms"]
    today = time.strftime("%Y-%m-%d")
    inbound = sum(1 for m in msgs if m["direction"] == "in" and m["time"].startswith(today))
    outbound = sum(1 for m in msgs if m["direction"] == "out" and m["time"].startswith(today))
    failed = sum(1 for m in msgs if m["status"] == "fail")
    return {
        "today_in": inbound,
        "today_out": outbound,
        "failed": failed,
        "enabled": sum(1 for p in platforms.values() if p.get("enabled")),
        "total": len(msgs),
    }


def _platform_status(cfg):
    required = {
        "wecom": ("corp_id", "secret"),
        "dingtalk": ("app_key", "app_secret"),
        "feishu": ("app_id", "app_secret"),
    }
    if not all(str(cfg.get(k) or "").strip() for k in required):
        return "未配置"
    if not cfg.get("enabled"):
        return "已停用"
    last = cfg.get("last_test") or {}
    if not last:
        return "待测试"
    return "连通正常" if last.get("ok") else "凭证异常"


# ---------------- 平台 HTTP 调用 ----------------
def _http_json(url, payload=None, method=None, timeout=15):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url, data=data,
        headers={"Content-Type": "application/json"} if data else {},
        method=method or ("POST" if data is not None else "GET"),
    )
    with urllib.request.urlopen(req, timeout=timeout, context=tls_context()) as resp:
        return json.loads(resp.read().decode("utf-8", "ignore") or "{}")


def _token(platform, force=False):
    with _LOCK:
        cfg = _STATE["platforms"][platform]
    cached = _TOKENS.get(platform)
    if cached and cached[0] > time.time() and not force:
        return cached[1]
    if platform == "wecom":
        if not cfg.get("corp_id") or not cfg.get("secret"):
            raise ValueError("缺少企业微信 CorpID 或 Secret")
        url = ("https://qyapi.weixin.qq.com/cgi-bin/gettoken?corpid=%s&corpsecret=%s"
               % (urllib.parse.quote(cfg["corp_id"]), urllib.parse.quote(cfg["secret"])))
        res = _http_json(url)
        tok = res.get("access_token", "")
        err = res.get("errmsg", "")
    elif platform == "dingtalk":
        if not cfg.get("app_key") or not cfg.get("app_secret"):
            raise ValueError("缺少钉钉 AppKey 或 AppSecret")
        url = ("https://oapi.dingtalk.com/gettoken?appkey=%s&appsecret=%s"
               % (urllib.parse.quote(cfg["app_key"]), urllib.parse.quote(cfg["app_secret"])))
        res = _http_json(url)
        tok = res.get("access_token", "")
        err = res.get("errmsg", "")
    else:
        if not cfg.get("app_id") or not cfg.get("app_secret"):
            raise ValueError("缺少飞书 App ID 或 App Secret")
        res = _http_json("https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
                         {"app_id": cfg["app_id"], "app_secret": cfg["app_secret"]})
        tok = res.get("tenant_access_token", "")
        err = res.get("msg", "")
    if not tok or str(res.get("errcode", 0)) != "0":
        raise ValueError(str(err or "凭证校验失败")[:160])
    _TOKENS[platform] = (time.time() + TOKEN_TTL, tok)
    return tok


def test_platform(platform):
    t0 = time.perf_counter()
    try:
        _token(platform, force=True)
        ok, err = True, ""
    except Exception as e:
        ok, err = False, str(e)[:200]
    elapsed = int((time.perf_counter() - t0) * 1000)
    with _LOCK:
        _STATE["platforms"][platform]["last_test"] = {
            "ok": ok, "at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "elapsed_ms": elapsed, "error": err,
        }
        _save()
    return {"ok": ok, "platform": platform, "elapsed_ms": elapsed, "error": err,
            "status": _platform_status(_STATE["platforms"][platform])}


def _send_text(platform, target, content, use_bot=False):
    """通过自建应用或群机器人发送文本，返回 (ok, detail)。"""
    with _LOCK:
        cfg = dict(_STATE["platforms"][platform])
    bot = str(cfg.get("bot_webhook") or "").strip()
    if use_bot and bot:
        if not is_allowed_bot_webhook(platform, bot):
            return False, "群机器人地址不在官方 HTTPS 允许范围"
        if platform == "feishu":
            payload = {"msg_type": "text", "content": {"text": content}}
        else:
            payload = {"msgtype": "text", "text": {"content": content}}
            if platform == "dingtalk" and cfg.get("sign_secret"):
                ts = str(int(time.time() * 1000))
                sign = base64.b64encode(hmac.new(
                    cfg["sign_secret"].encode(), (ts + "\n" + cfg["sign_secret"]).encode(),
                    hashlib.sha256).digest()).decode()
                payload["timestamp"] = ts
                payload["sign"] = sign
        _http_json(bot, payload)
        return True, "群机器人已发送"
    tok = _token(platform)
    if platform == "wecom":
        res = _http_json("https://qyapi.weixin.qq.com/cgi-bin/message/send?access_token=" + urllib.parse.quote(tok),
                         {"touser": target, "msgtype": "text", "agentid": int(cfg.get("agent_id") or 0),
                          "text": {"content": content}})
        ok = str(res.get("errcode", 0)) == "0"
        return ok, str(res.get("errmsg") or ("已发送" if ok else "发送失败"))
    if platform == "dingtalk":
        res = _http_json("https://oapi.dingtalk.com/topapi/message/corpconversation/asyncsend_v2?access_token="
                         + urllib.parse.quote(tok),
                         {"agent_id": int(cfg.get("agent_id") or 0), "userid_list": target,
                          "msg": {"msgtype": "text", "text": {"content": content}}})
        ok = str(res.get("errcode", 0)) == "0"
        return ok, str(res.get("errmsg") or ("已发送" if ok else "发送失败"))
    res = _http_json("https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type=open_id",
                     {"receive_id": target, "msg_type": "text",
                      "content": json.dumps({"text": content}, ensure_ascii=False)})
    ok = str(res.get("code", 0)) == "0"
    return ok, str(res.get("msg") or ("已发送" if ok else "发送失败"))


def send_message(platform, target, content, use_bot=False, actor="管理后台", direction="out"):
    t0 = time.perf_counter()
    content = str(content or "").strip()
    if not content:
        return {"ok": False, "error": "消息内容不能为空"}
    try:
        ok, detail = _send_text(platform, target, content, use_bot=use_bot)
    except Exception as e:
        ok, detail = False, str(e)[:200]
    elapsed = int((time.perf_counter() - t0) * 1000)
    _record(platform, direction, actor, content, "ok" if ok else "fail", detail, elapsed)
    return {"ok": ok, "platform": platform, "detail": detail, "elapsed_ms": elapsed}


def push_event(event_type, title, detail=""):
    """业务事件推送：向已订阅该事件的启用平台群机器人发送通知。"""
    if event_type not in EVENT_LABELS:
        return {"ok": False, "error": "未知事件类型"}
    content = "【%s】%s%s" % (EVENT_LABELS[event_type], title, ("\n" + detail) if detail else "")
    results = []
    with _LOCK:
        platforms = json.loads(json.dumps(_STATE["platforms"]))
    for key, cfg in platforms.items():
        if not cfg.get("enabled") or not (cfg.get("events") or {}).get(event_type):
            continue
        if not cfg.get("bot_webhook"):
            continue
        results.append(send_message(key, "", content, use_bot=True, actor="事件订阅"))
    return {"ok": bool(results), "sent": len(results), "results": results}


# ---------------- 回调验签与消息解析 ----------------
def _parse_ts(value):
    """安全解析回调时间戳，非法值返回 0（拒绝请求而非抛 500）。"""
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _check_replay(key):
    now = time.time()
    with _LOCK:
        for k in [k for k, v in _SEEN.items() if now - v > SIGN_WINDOW]:
            _SEEN.pop(k, None)
        if len(_SEEN) > 20000:
            for k in sorted(_SEEN, key=_SEEN.get)[:len(_SEEN) - 20000]:
                _SEEN.pop(k, None)
        if key in _SEEN:
            return False
        _SEEN[key] = now
    return True


# 入站回调按来源 IP 限流，阻断伪造签名洪泛与验签 CPU 消耗
CALLBACK_MAX_PER_MIN = 60
_CALLBACK_HITS = {}
_CALLBACK_LOCK = threading.Lock()


def _callback_ip(headers):
    real = str(headers.get("X-Real-Client-IP", "") or "").strip()
    if real:
        return real
    xff = [x.strip() for x in str(headers.get("X-Forwarded-For", "") or "").split(",") if x.strip()]
    return xff[-1] if xff else ""


def _callback_allowed(ip):
    now = time.monotonic()
    key = ip or "_unknown"
    with _CALLBACK_LOCK:
        if len(_CALLBACK_HITS) > 5000:
            for k in [k for k, v in _CALLBACK_HITS.items() if not v or now - v[-1] > 600]:
                _CALLBACK_HITS.pop(k, None)
            excess = len(_CALLBACK_HITS) - 5000
            if excess > 0:
                for k in sorted(_CALLBACK_HITS, key=lambda x: _CALLBACK_HITS[x][-1])[:excess]:
                    _CALLBACK_HITS.pop(k, None)
        hits = [t for t in _CALLBACK_HITS.get(key, []) if now - t < 60]
        if len(hits) >= CALLBACK_MAX_PER_MIN:
            _CALLBACK_HITS[key] = hits
            return False
        hits.append(now)
        _CALLBACK_HITS[key] = hits
    return True


def _wecom_verify(token, timestamp, nonce, signature):
    if not token or not timestamp or not nonce or not signature:
        return False
    ts = _parse_ts(timestamp)
    if not ts or abs(time.time() - ts) > SIGN_WINDOW:
        return False
    calc = hashlib.sha1("".join(sorted([token, timestamp, nonce])).encode()).hexdigest()
    return hmac.compare_digest(calc, signature)


def _wecom_decrypt(cfg, encrypted):
    aes_key = base64.b64decode(cfg["encoding_aes_key"] + "=")
    raw = base64.b64decode(encrypted)
    plain = aes256_cbc_decrypt(aes_key, raw[:16], raw[16:])
    size = struct.unpack(">I", plain[16:20])[0]
    msg = plain[20:20 + size].decode("utf-8", "ignore")
    receiveid = plain[20 + size:].decode("utf-8", "ignore")
    if cfg.get("corp_id") and receiveid and receiveid != cfg["corp_id"]:
        raise ValueError("receiveid mismatch")
    return msg


def _feishu_decrypt(cfg, encrypted):
    aes_key = hashlib.sha256(cfg["encrypt_key"].encode()).digest()
    raw = base64.b64decode(encrypted)
    return aes256_cbc_decrypt(aes_key, raw[:16], raw[16:]).decode("utf-8", "ignore")


def _ask_chat(text, platform, actor):
    """调用现有客服对话链路生成回复，不改变原有对话逻辑。"""
    payload = {
        "messages": [{"role": "user", "content": text}],
        "input_source": "connector",
        "visitor_id": "connector:%s:%s" % (platform, actor[:40]),
    }
    req = urllib.request.Request(
        "http://127.0.0.1:8100/api/chat",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8", "ignore") or "{}")


def _handle_inbound(platform, actor, text, target=None):
    with _LOCK:
        cfg = dict(_STATE["platforms"][platform])
    if not cfg.get("enabled"):
        return {"ok": False, "error": "连接器未启用"}
    text = str(text or "").strip()[:2000]
    if not text:
        return {"ok": True, "ignored": True}
    t0 = time.perf_counter()
    _record(platform, "in", actor, text, "ok")
    try:
        if text.lower() in ("帮助", "help", "?"):
            reply = cfg.get("welcome") or "你好，有什么可以帮你？"
        else:
            res = _ask_chat(text, platform, actor)
            reply = str(res.get("reply") or "").strip() or cfg.get("fallback") or "暂时无法回答，请稍后再试。"
        ok, detail = _send_text(platform, target or actor, reply)
    except Exception as e:
        ok, detail = False, str(e)[:200]
    elapsed = int((time.perf_counter() - t0) * 1000)
    _record(platform, "out", actor, reply[:300] if "reply" in locals() else "",
            "ok" if ok else "fail", detail, elapsed)
    return {"ok": ok, "detail": detail}


def _xml_text(xml, tag):
    m = re.search(r"<%s>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</%s>" % (tag, tag), xml or "", re.S)
    return m.group(1).strip() if m else ""


def _handle_wecom(query, body, headers):
    cfg = _STATE["platforms"]["wecom"]
    ts = query.get("timestamp", [""])[0]
    nonce = query.get("nonce", [""])[0]
    sig = query.get("signature", [""])[0]
    if not _wecom_verify(cfg.get("token"), ts, nonce, sig):
        return 403, {"error": "signature invalid"}
    echostr = query.get("echostr", [""])[0]
    if echostr:
        return 200, {"echostr": echostr}
    if not _check_replay("wecom:" + ts + ":" + nonce):
        return 200, {"ok": True, "ignored": "replay"}
    try:
        xml = body.decode("utf-8", "ignore")
        if cfg.get("encoding_aes_key") and "<Encrypt>" in xml:
            xml = _wecom_decrypt(cfg, _xml_text(xml, "Encrypt"))
        if "<Encrypt>" in xml:
            xml = _wecom_decrypt(cfg, _xml_text(xml, "Encrypt"))
        msg_type = _xml_text(xml, "MsgType")
        if msg_type == "text":
            _handle_inbound("wecom", _xml_text(xml, "FromUserName"), _xml_text(xml, "Content"))
        return 200, {"ok": True}
    except Exception as e:
        _record("wecom", "in", "", "", "fail", "callback: " + str(e)[:200])
        return 400, {"error": str(e)[:160]}


def _handle_dingtalk(query, body, headers):
    cfg = _STATE["platforms"]["dingtalk"]
    secret = cfg.get("sign_secret") or cfg.get("token") or ""
    if not secret:
        return 403, {"error": "sign secret not configured"}
    ts = headers.get("X-DingTalk-Timestamp") or query.get("timestamp", [""])[0]
    sign = headers.get("X-DingTalk-Signature") or query.get("sign", [""])[0]
    if not ts or not sign:
        return 403, {"error": "signature required"}
    nts = _parse_ts(ts)
    if not nts or abs(time.time() - nts / (1000 if len(str(ts)) > 10 else 1)) > SIGN_WINDOW:
        return 403, {"error": "timestamp expired"}
    calc = base64.b64encode(hmac.new(
        secret.encode(), (str(ts) + "\n" + secret).encode(), hashlib.sha256).digest()).decode()
    if not (hmac.compare_digest(calc, sign) or hmac.compare_digest(calc, urllib.parse.unquote(sign))):
        return 403, {"error": "signature invalid"}
    if not _check_replay("dingtalk:" + str(ts) + ":" + sign):
        return 200, {"ok": True, "ignored": "replay"}
    try:
        data = json.loads(body or b"{}")
        event = data.get("eventType") or data.get("EventType") or ""
        if event in ("im.message.receive_v1", "chat.botMessage", "message"):
            sender = (data.get("sender") or {}).get("staffId") or data.get("senderStaffId") or data.get("userid") or ""
            content = data.get("text") or {}
            text = content.get("content") if isinstance(content, dict) else str(content)
            if not text and isinstance(data.get("content"), str):
                try:
                    text = json.loads(data["content"]).get("content", "")
                except Exception:
                    text = data["content"]
            _handle_inbound("dingtalk", sender, text, sender)
        return 200, {"ok": True}
    except Exception as e:
        _record("dingtalk", "in", "", "", "fail", "callback: " + str(e)[:200])
        return 400, {"error": str(e)[:160]}


def _handle_feishu(query, body, headers):
    cfg = _STATE["platforms"]["feishu"]
    raw = (body or b"").decode("utf-8", "ignore")
    ts = headers.get("X-Lark-Request-Timestamp", "")
    nonce = headers.get("X-Lark-Request-Nonce", "")
    sign = headers.get("X-Lark-Signature", "")
    key = cfg.get("encrypt_key") or cfg.get("verification_token") or ""
    if not key:
        return 403, {"error": "verification token not configured"}
    if not ts or not nonce or not sign:
        return 403, {"error": "signature required"}
    nts = _parse_ts(ts)
    if not nts or abs(time.time() - nts) > SIGN_WINDOW:
        return 403, {"error": "timestamp expired"}
    calc = hmac.new(key.encode(), (ts + nonce + raw).encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc, sign):
        return 403, {"error": "signature invalid"}
    if not _check_replay("feishu:" + ts + ":" + nonce):
        return 200, {"ok": True, "ignored": "replay"}
    try:
        data = json.loads(raw or "{}")
        if data.get("challenge") and data.get("token") == cfg.get("verification_token"):
            return 200, {"challenge": data["challenge"]}
        if data.get("encrypt") and cfg.get("encrypt_key"):
            data = json.loads(_feishu_decrypt(cfg, data["encrypt"]))
        event = (data.get("event") or {})
        if event.get("event_type") == "im.message.receive_v1" or data.get("type") == "message":
            msg = event.get("message") or data.get("message") or {}
            sender = ((event.get("sender") or {}).get("sender_id") or {}).get("open_id") or ""
            text = ""
            if msg.get("message_type") == "text":
                try:
                    text = json.loads(msg.get("content") or "{}").get("text", "")
                except Exception:
                    text = ""
            _handle_inbound("feishu", sender, text, sender)
        return 200, {"ok": True}
    except Exception as e:
        _record("feishu", "in", "", "", "fail", "callback: " + str(e)[:200])
        return 400, {"error": str(e)[:160]}


# ---------------- HTTP 处理器 ----------------
class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("[connector] %s" % (fmt % args))

    def _send(self, code, body, extra_headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra_headers or ()):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length > 2 * 1024 * 1024:
            raise ValueError("body too large")
        return self.rfile.read(length) if length else b""

    def _auth(self, path):
        token = self.headers.get("Authorization", "")
        token = token[7:].strip() if token.lower().startswith("bearer ") else ""
        user = auth.get_session(token)
        if not user:
            self._send(401, {"error": "未登录或登录已过期"})
            return None
        needed = auth.required_permissions(path, self.command)
        if needed and not (needed & set(user["permissions"])):
            auth.log_security_event(user["username"], self.headers.get("X-Real-Client-IP", ""),
                                    "forbidden", "%s %s need=%s" % (self.command, path, ",".join(sorted(needed))))
            self._send(403, {"error": "当前账号无权执行该操作"})
            return None
        return user

    def _origin(self):
        # 不采信客户端可伪造的 Host / X-Forwarded-*，回调地址固定为已备案域名
        return "https://wuhuanjun.com"

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        if path.startswith("/api/connectors/callback/"):
            platform = path.rsplit("/", 1)[-1]
            if not _callback_allowed(_callback_ip(self.headers)):
                self._send(429, {"error": "callback too frequent"})
                return
            if platform == "wecom":
                try:
                    code, body = _handle_wecom(query, b"", self.headers)
                    self._send(code, body)
                except Exception as e:
                    self._send(400, {"error": str(e)[:160]})
            else:
                self._send(404, {"error": "not found"})
            return
        if not self._auth(path):
            return
        if path == "/api/connectors":
            state = _public_state()
            for key, cfg in state["platforms"].items():
                cfg["status"] = _platform_status(_STATE["platforms"][key])
            self._send(200, {
                "platforms": state["platforms"],
                "stats": _stats(),
                "messages": state["messages"][:50],
                "callback_urls": {k: self._origin() + "/api/connectors/callback/" + k for k in PLATFORM_NAMES},
                "events": [{"key": k, "label": v} for k, v in EVENT_LABELS.items()],
                "agent_options": ["customer_service", "product_guide", "go", "video_extract", "stock"],
            })
        elif path == "/api/connectors/messages":
            platform = query.get("platform", [""])[0]
            direction = query.get("direction", [""])[0]
            limit = min(200, max(1, int(query.get("limit", ["50"])[0] or 50)))
            with _LOCK:
                msgs = list(_STATE["messages"])
            if platform:
                msgs = [m for m in msgs if m["platform"] == platform]
            if direction:
                msgs = [m for m in msgs if m["direction"] == direction]
            self._send(200, {"items": msgs[:limit], "total": len(msgs)})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if path.startswith("/api/connectors/callback/"):
            platform = path.rsplit("/", 1)[-1]
            if not _callback_allowed(_callback_ip(self.headers)):
                self._send(429, {"error": "callback too frequent"})
                return
            try:
                body = self._body()
            except Exception:
                self._send(413, {"error": "body too large"})
                return
            handlers = {"wecom": _handle_wecom, "dingtalk": _handle_dingtalk, "feishu": _handle_feishu}
            fn = handlers.get(platform)
            if not fn:
                self._send(404, {"error": "not found"})
                return
            try:
                code, res = fn(query, body, self.headers)
                self._send(code, res)
            except Exception as e:
                self._send(400, {"error": str(e)[:160]})
            return
        if not self._auth(path):
            return
        try:
            data = json.loads(self._body() or b"{}")
        except Exception:
            self._send(400, {"error": "invalid json"})
            return
        if path == "/api/connectors/test":
            platform = str(data.get("platform") or "")
            if platform not in PLATFORM_NAMES:
                self._send(400, {"error": "unknown platform"})
                return
            self._send(200, test_platform(platform))
        elif path == "/api/connectors/send":
            platform = str(data.get("platform") or "")
            if platform not in PLATFORM_NAMES:
                self._send(400, {"error": "unknown platform"})
                return
            self._send(200, send_message(platform, data.get("target") or "", data.get("content") or "",
                                         use_bot=bool(data.get("use_bot"))))
        elif path == "/api/connectors/event":
            self._send(200, push_event(str(data.get("event") or ""),
                                       str(data.get("title") or ""), str(data.get("detail") or "")))
        else:
            self._send(404, {"error": "not found"})

    def do_PUT(self):
        path = urllib.parse.urlparse(self.path).path
        if not self._auth(path):
            return
        if path != "/api/connectors":
            self._send(404, {"error": "not found"})
            return
        try:
            data = json.loads(self._body() or b"{}")
        except Exception:
            self._send(400, {"error": "invalid json"})
            return
        incoming = data.get("platforms") or {}
        if not isinstance(incoming, dict):
            self._send(400, {"error": "invalid platforms"})
            return
        for key, upd in incoming.items():
            if key not in _STATE["platforms"] or not isinstance(upd, dict):
                continue
            bot = str(upd.get("bot_webhook") or "").strip()
            if bot and not is_allowed_bot_webhook(key, bot):
                self._send(400, {"error": "群机器人地址必须是对应平台官方 HTTPS 地址"})
                return
        with _LOCK:
            for key, cfg in _STATE["platforms"].items():
                upd = incoming.get(key) or {}
                if not isinstance(upd, dict):
                    continue
                cfg["enabled"] = bool(upd.get("enabled", cfg["enabled"]))
                for field in TEXT_FIELDS[key]:
                    if field not in upd:
                        continue
                    val = str(upd.get(field) or "").strip()
                    if field in SECRET_FIELDS[key] and val.startswith("****"):
                        continue
                    cfg[field] = val
                cfg["agent"] = str(upd.get("agent") or cfg["agent"])
                cfg["welcome"] = str(upd.get("welcome") or "")[:500]
                cfg["fallback"] = str(upd.get("fallback") or "")[:500]
                ev = upd.get("events") or {}
                if isinstance(ev, dict):
                    cfg["events"] = {k: bool(ev.get(k, (cfg.get("events") or {}).get(k))) for k in EVENTS}
                _TOKENS.pop(key, None)
            _save()
        self._send(200, {"ok": True, "platforms": _public_state()["platforms"]})


def main():
    _load()
    print("connector service on %s:%d (state=%s)" % (BIND, PORT, STATE_FILE), flush=True)
    ThreadingHTTPServer((BIND, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
