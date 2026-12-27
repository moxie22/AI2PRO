# -*- coding: utf-8 -*-
"""视频提取引擎：抖音分享链接解析、无水印直链获取与同源流代理。

纯标准库实现，供工具中心 extract_video 工具与视频提取智能体共用：
1. 从分享文案或链接中识别抖音地址，严格校验域名白名单，阻断内网探测；
2. 读取抖音移动分享页的 window._ROUTER_DATA，提取作品信息与播放地址；
3. 构造/还原无水印 MP4 直链，缓存短期访问令牌，供窗口预览与保存到本地；
4. 代理流转发支持 Range，浏览器无需跨域即可播放、拖动进度条与下载。
"""
import json
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

try:
    import certifi
    _CA_FILE = certifi.where()
except Exception:
    _CA_FILE = None

MOBILE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1"
)
INPUT_HOSTS = frozenset((
    "v.douyin.com", "douyin.com", "www.douyin.com", "m.douyin.com",
    "www.iesdouyin.com", "iesdouyin.com", "aweme.snssdk.com",
))
CDN_SUFFIXES = (
    ".douyinvod.com", ".snssdk.com", ".douyin.com",
    ".iesdouyin.com", ".byteoversea.com",
)
URL_RE = re.compile(r"https?://[^\s'\"<>，。；、\)\]】]+", re.I)
AWEME_RE = re.compile(r"/(?:video|note|share/video|share/note)/(\d{15,22})(?:[/?#]|$)")
ROUTER_RE = re.compile(r"window\._ROUTER_DATA\s*=\s*")
CACHE_TTL = 1800
CACHE_MAX = 80
MAX_STREAM_BYTES = 250 * 1024 * 1024
MAX_REDIRECTS = 4

_CACHE = {}
_LOCK = threading.Lock()


def _tls():
    if _CA_FILE:
        return ssl.create_default_context(cafile=_CA_FILE)
    return ssl.create_default_context()


def _ok(data):
    return {"ok": True, "data": data}


def _err(message):
    return {"ok": False, "error": str(message)[:300]}


def _allowed_host(host, suffixes=()):
    host = (host or "").lower().strip(".")
    if not host:
        return False
    if host in INPUT_HOSTS:
        return True
    return any(host.endswith(s) for s in suffixes)


def _extract_links(text):
    raw = str(text or "").strip()
    return [m.group(0).rstrip(".,;:!?)】]") for m in URL_RE.finditer(raw)]


def _aweme_id_from(path):
    m = AWEME_RE.search(path or "")
    return m.group(1) if m else ""


def _http_get(url, headers=None, timeout=20):
    h = {"User-Agent": MOBILE_UA, "Accept-Language": "zh-CN,zh;q=0.9"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout, context=_tls()) as resp:
        return resp.geturl(), resp.headers, resp.read()


def _resolve_safe(url, max_hops=MAX_REDIRECTS):
    """跟随重定向，逐跳校验域名，返回 (最终地址, 响应头, 内容体)。"""
    cur = url
    for _ in range(max_hops + 1):
        parsed = urllib.parse.urlparse(cur)
        if parsed.scheme not in ("http", "https") or not _allowed_host(
                parsed.hostname, CDN_SUFFIXES):
            raise ValueError("目标域名不在允许范围内")
        if parsed.port and parsed.port not in (80, 443):
            raise ValueError("目标端口不在允许范围内")
        try:
            req = urllib.request.Request(cur, headers={
                "User-Agent": MOBILE_UA,
                "Referer": "https://www.douyin.com/",
                "Accept-Language": "zh-CN,zh;q=0.9",
            })
            with urllib.request.urlopen(req, timeout=25, context=_tls()) as resp:
                return resp.geturl(), resp.headers, resp
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308):
                loc = e.headers.get("Location", "")
                if not loc:
                    raise
                cur = urllib.parse.urljoin(cur, loc)
                continue
            raise
    raise ValueError("重定向次数过多")


def _parse_router(html):
    m = ROUTER_RE.search(html)
    if not m:
        return None
    start = m.end()
    depth = 0
    in_str = False
    esc = False
    end = -1
    for i in range(start, len(html)):
        c = html[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        else:
            if c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
    if end < 0:
        return None
    try:
        return json.loads(html[start:end])
    except Exception:
        return None


def _find_item(router):
    loader = (router or {}).get("loaderData") or {}
    for value in loader.values():
        if not isinstance(value, dict):
            continue
        info = value.get("videoInfoRes") or {}
        items = info.get("item_list") or []
        for item in items:
            if isinstance(item, dict) and item.get("aweme_id"):
                return item
    return None


def _probe_size(url):
    """用 1 字节 Range 请求拿最终 CDN 地址与总大小，不下载整段视频。"""
    req = urllib.request.Request(url, headers={
        "User-Agent": MOBILE_UA,
        "Referer": "https://www.douyin.com/",
        "Range": "bytes=0-0",
    })
    with urllib.request.urlopen(req, timeout=25, context=_tls()) as resp:
        final = resp.geturl()
        clen = resp.headers.get("Content-Range") or resp.headers.get("Content-Length") or ""
        resp.read(1)
    size = 0
    if "/" in clen:
        try:
            size = int(clen.rsplit("/", 1)[1])
        except (TypeError, ValueError):
            size = 0
    elif clen.isdigit():
        size = int(clen)
    return final, size


def _candidates(item):
    video = item.get("video") or {}
    play = video.get("play_addr") or {}
    urls = [u for u in (play.get("url_list") or []) if isinstance(u, str) and u.startswith("http")]
    out = []
    uri = str(play.get("uri") or "").strip()
    if uri:
        out.append("https://aweme.snssdk.com/aweme/v1/play/?video_id=%s&ratio=1080p&line=0"
                   % urllib.parse.quote(uri))
    for u in urls:
        out.append(u.replace("playwm", "play"))
        if u not in out:
            out.append(u)
    return out


def _cache_put(entry):
    now = time.time()
    with _LOCK:
        for k in [k for k, v in _CACHE.items() if now - v["created_at"] > CACHE_TTL]:
            _CACHE.pop(k, None)
        while len(_CACHE) >= CACHE_MAX:
            oldest = min(_CACHE, key=lambda k: _CACHE[k]["created_at"])
            _CACHE.pop(oldest, None)
        token = uuid.uuid4().hex[:20]
        entry["created_at"] = now
        _CACHE[token] = entry
        return token


def get_cached(token):
    token = str(token or "").strip()
    with _LOCK:
        entry = _CACHE.get(token)
        if not entry:
            return None
        if time.time() - entry["created_at"] > CACHE_TTL:
            _CACHE.pop(token, None)
            return None
        return dict(entry)


def normalize_url(raw):
    """从链接或分享文案中解析抖音作品 ID，返回 (aweme_id, source_url)。"""
    links = _extract_links(raw)
    if not links:
        raise ValueError("未检测到视频链接，请粘贴抖音分享链接或分享文案")
    url = links[0]
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not _allowed_host(parsed.hostname):
        raise ValueError("当前仅支持抖音视频链接（douyin.com / iesdouyin.com）")
    if parsed.username or parsed.password or (parsed.port and parsed.port not in (80, 443)):
        raise ValueError("链接格式不受支持")
    aweme_id = _aweme_id_from(parsed.path)
    if aweme_id:
        return aweme_id, url
    # 短链或未含作品 ID 的链接：逐跳校验后从最终地址提取
    final, _, _ = _resolve_safe(url)
    fparsed = urllib.parse.urlparse(final)
    if not _allowed_host(fparsed.hostname):
        raise ValueError("短链跳转目标不在允许范围内")
    aweme_id = _aweme_id_from(fparsed.path)
    if not aweme_id:
        raise ValueError("无法从链接中识别抖音作品编号")
    return aweme_id, final


def extract_video(params):
    """工具中心入口：解析视频链接并返回可预览/可下载的元数据。"""
    params = params if isinstance(params, dict) else {}
    raw = str(params.get("url") or params.get("link") or "").strip()
    if not raw:
        return _err("缺少视频链接")
    try:
        aweme_id, source_url = normalize_url(raw)
        share_url = "https://www.iesdouyin.com/share/video/%s/" % aweme_id
        _, _, body = _http_get(share_url, headers={"Referer": "https://www.douyin.com/"})
        router = _parse_router(body.decode("utf-8", "ignore"))
        item = _find_item(router)
        if not item:
            return _err("未获取到作品信息，请确认链接为公开抖音视频后重试")
        title = str(item.get("desc") or "").strip() or ("抖音视频_" + aweme_id)
        author = ((item.get("author") or {}).get("nickname") or "").strip()
        duration = int((item.get("video") or {}).get("duration") or 0)
        # 抖音分享页的 duration 单位为毫秒，统一换算成秒供窗口展示
        if duration > 100000:
            duration = duration // 1000
        cover = (((item.get("video") or {}).get("cover") or {}).get("url_list") or [None])[0]
        direct_url, size, last_err = "", 0, None
        for candidate in _candidates(item):
            try:
                direct_url, size = _probe_size(candidate)
                if direct_url and _allowed_host(urllib.parse.urlparse(direct_url).hostname, CDN_SUFFIXES):
                    break
                direct_url = ""
            except Exception as e:
                last_err = e
                continue
        if not direct_url:
            return _err("视频直链获取失败：" + (str(last_err) or "请稍后重试"))
        token = _cache_put({
            "direct_url": direct_url,
            "title": title,
            "author": author,
            "aweme_id": aweme_id,
            "duration": duration,
            "cover": cover or "",
            "size": size,
            "source_url": source_url,
        })
        return _ok({
            "platform": "抖音",
            "aweme_id": aweme_id,
            "title": title,
            "author": author,
            "duration": duration,
            "cover": cover or "",
            "size": size,
            "preview_url": "/api/video/stream?id=" + token,
            "download_url": "/api/video/stream?id=" + token + "&download=1",
            "source_url": source_url,
            "expires_in": CACHE_TTL,
        })
    except urllib.error.HTTPError as e:
        return _err("视频站点返回 HTTP %s" % e.code)
    except Exception as e:
        return _err(str(e)[:300])


def proxy_stream(token, range_header="", download=False):
    """把缓存中的视频直链以同源流返回，支持 Range 与附件下载。"""
    entry = get_cached(token)
    if not entry:
        return 404, [("Content-Type", "application/json; charset=utf-8")], \
            json.dumps({"error": "视频链接已过期，请重新提取"}, ensure_ascii=False).encode("utf-8")
    url = entry["direct_url"]
    host = urllib.parse.urlparse(url).hostname
    if not _allowed_host(host, CDN_SUFFIXES):
        return 403, [("Content-Type", "application/json; charset=utf-8")], \
            json.dumps({"error": "视频地址校验未通过"}, ensure_ascii=False).encode("utf-8")
    headers = {"User-Agent": MOBILE_UA, "Referer": "https://www.douyin.com/"}
    rng = str(range_header or "").strip()
    if rng.startswith("bytes="):
        headers["Range"] = rng
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=60, context=_tls()) as resp:
            status = resp.status
            body = resp.read(MAX_STREAM_BYTES + 1)
            out_headers = [("Content-Type", "video/mp4"),
                           ("Accept-Ranges", "bytes"),
                           ("Cache-Control", "no-store")]
            for key in ("Content-Range", "Content-Length"):
                v = resp.headers.get(key)
                if v:
                    out_headers.append((key, v))
            if download:
                safe = re.sub(r"[\\/:*?\"<>|\r\n]", "_", entry["title"])[:80] or "video"
                fname = urllib.parse.quote(safe + ".mp4")
                out_headers.append(("Content-Disposition",
                                    "attachment; filename=\"video.mp4\"; filename*=UTF-8''" + fname))
            return status, out_headers, body[:MAX_STREAM_BYTES]
    except urllib.error.HTTPError as e:
        return e.code, [("Content-Type", "application/json; charset=utf-8")], \
            json.dumps({"error": "视频流读取失败（HTTP %s）" % e.code}, ensure_ascii=False).encode("utf-8")
    except Exception as e:
        return 502, [("Content-Type", "application/json; charset=utf-8")], \
            json.dumps({"error": "视频流读取失败：" + str(e)[:120]}, ensure_ascii=False).encode("utf-8")
