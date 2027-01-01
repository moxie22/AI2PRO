# -*- coding: utf-8 -*-
"""A 股行情与 K 线引擎：供工具中心与股票智能体共用。

数据源（均为公开行情接口，标注来源与数据时点，不编造行情）：
- 实时行情：东方财富 push2.eastmoney.com，异常时回退腾讯 qt.gtimg.cn；
- 日/时/分 K 线：新浪财经 money.finance.sina.com.cn（不复权）；
- 年/月 K 线：由日线本地聚合，保证与实时价同口径。

用户股票代码按用户独立保存在 data/stock_codes.json，每人最多 5 个。
"""
import datetime
import json
import os
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

try:
    import certifi
    _CA_FILE = certifi.where()
except Exception:
    _CA_FILE = None

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CODES_FILE = DATA_DIR / "stock_codes.json"
MAX_CODES = 5
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
SINA_REFERER = "https://finance.sina.com.cn"

PERIODS = ("year", "month", "day", "hour", "minute")
PERIOD_LABELS = {"year": "年K", "month": "月K", "day": "日K", "hour": "60分钟K", "minute": "5分钟K"}
SINA_SCALE = {"day": 240, "hour": 60, "minute": 5}
_CACHE = {}
_CACHE_TTL = 45
_LOCK = threading.Lock()


def _ok(data):
    return {"ok": True, "data": data}


def _err(message):
    return {"ok": False, "error": str(message)[:300]}


def _ssl_ctx():
    try:
        return ssl.create_default_context(cafile=_CA_FILE) if _CA_FILE else ssl.create_default_context()
    except Exception:
        return ssl.create_default_context()


def _fetch(url, headers=None, timeout=10, encoding="utf-8"):
    hdr = {"User-Agent": UA}
    if headers:
        hdr.update(headers)
    req = urllib.request.Request(url, headers=hdr)
    with urllib.request.urlopen(req, timeout=timeout, context=_ssl_ctx()) as resp:
        raw = resp.read()
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            return raw.decode("gbk", "ignore")


def _cached(key, fn):
    now = time.time()
    with _LOCK:
        hit = _CACHE.get(key)
        if hit and hit[0] > now:
            return hit[1]
    value = fn()
    # 外部行情源瞬时空响应或异常不进缓存，避免一次抖动被固化为 45 秒连续失败
    if isinstance(value, dict) and value.get("ok"):
        with _LOCK:
            _CACHE[key] = (now + _CACHE_TTL, value)
    return value


def normalize_code(raw):
    """把用户输入规范成 A 股代码 (symbol, code, market)；非法输入返回 (None, None, 原因)。"""
    text = re.sub(r"[\s\-_/\\]+", "", str(raw or "")).upper()
    if not text:
        return None, None, "请输入股票代码"
    # 去掉常见后缀 .SH / .SS / .SZ
    text = re.sub(r"\.(SH|SS|SZ)$", "", text)
    prefixes = {"SH": "sh", "SS": "sh", "SZ": "sz"}
    prefix = ""
    for p in ("SH", "SS", "SZ"):
        if text.startswith(p) and len(text) >= 8:
            prefix = prefixes[p]
            text = text[len(p):].lstrip(".")
            break
    if not re.fullmatch(r"\d{6}", text):
        return None, None, "仅支持 A 股 6 位股票代码，例如 600519、000001"
    code = text
    if prefix:
        market = "sh" if prefix == "sh" else "sz"
        if prefix == "sh" and not (code.startswith("6") or code.startswith("9") or code.startswith("5")):
            return None, None, "代码 %s 与沪市前缀不匹配" % code
        if prefix == "sz" and not (code.startswith(("0", "2", "3"))):
            return None, None, "代码 %s 与深市前缀不匹配" % code
    else:
        if code.startswith(("6", "9")):
            market = "sh"
        elif code.startswith(("0", "2", "3")):
            market = "sz"
        elif code.startswith("8") or code.startswith("4"):
            market = "bj"
        else:
            return None, None, "无法识别的 A 股代码：%s" % code
    if market not in ("sh", "sz"):
        return None, None, "本期仅支持沪深 A 股，暂不支持 %s 开头代码" % code[:1]
    return market + code, code, market


def _num(value, default=0.0):
    try:
        if value is None or value == "-" or value == "":
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _em_secid(code, market):
    return ("1." if market == "sh" else "0.") + code


def _quote_em(symbol, code, market):
    fields = ("f43,f44,f45,f46,f47,f48,f57,f58,f60,f86,f116,f117,f162,f167,f168,f169,f170,f171")
    url = ("https://push2.eastmoney.com/api/qt/stock/get?secid=%s&fields=%s"
           % (_em_secid(code, market), fields))
    body = json.loads(_fetch(url, {"Referer": "https://quote.eastmoney.com/"}))
    d = body.get("data")
    if not isinstance(d, dict) or not d.get("f43"):
        raise ValueError("东方财富未返回行情")
    ts = _num(d.get("f86"))
    updated = datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S") if ts > 0 else ""
    return {
        "ok": True,
        "symbol": symbol,
        "code": code,
        "name": str(d.get("f58") or code),
        "market": "沪市" if market == "sh" else "深市",
        "price": _num(d.get("f43")) / 100,
        "open": _num(d.get("f46")) / 100,
        "high": _num(d.get("f44")) / 100,
        "low": _num(d.get("f45")) / 100,
        "prev_close": _num(d.get("f60")) / 100,
        "change": _num(d.get("f169")) / 100,
        "change_pct": _num(d.get("f170")) / 100,
        "amplitude": _num(d.get("f171")) / 100,
        "volume": int(_num(d.get("f47"))),
        "amount": _num(d.get("f48")),
        "turnover": _num(d.get("f168")) / 100,
        "pe": _num(d.get("f162")) / 100,
        "pb": _num(d.get("f167")) / 100,
        "market_cap": _num(d.get("f116")),
        "float_cap": _num(d.get("f117")),
        "currency": "CNY",
        "updated_at": updated,
        "source": "东方财富",
    }


def _quote_qq(symbol, code, market):
    text = _fetch("https://qt.gtimg.cn/q=" + symbol, encoding="gbk")
    m = re.search(r'v_%s="([^"]*)"' % re.escape(symbol), text)
    if not m:
        raise ValueError("腾讯未返回行情")
    a = m.group(1).split("~")
    if len(a) < 40:
        raise ValueError("腾讯行情字段不完整")
    price = _num(a[3])
    prev = _num(a[4])
    return {
        "ok": True,
        "symbol": symbol,
        "code": code,
        "name": a[1] or code,
        "market": "沪市" if market == "sh" else "深市",
        "price": price,
        "open": _num(a[5]),
        "high": _num(a[33]),
        "low": _num(a[34]),
        "prev_close": prev,
        "change": _num(a[31]),
        "change_pct": _num(a[32]),
        "amplitude": 0.0,
        "volume": int(_num(a[36])),
        "amount": _num(a[37]) * 10000,
        "turnover": _num(a[38]),
        "pe": _num(a[39]),
        "pb": _num(a[46]) if len(a) > 46 else 0.0,
        "market_cap": 0.0,
        "float_cap": 0.0,
        "currency": "CNY",
        "updated_at": a[30].strip(),
        "source": "腾讯财经",
    }


def quote(raw):
    symbol, code, market = normalize_code(raw)
    if not symbol:
        return _err(market)
    def load():
        errors = []
        for fn in (_quote_em, _quote_qq):
            try:
                return fn(symbol, code, market)
            except Exception as e:
                errors.append("%s: %s" % (fn.__name__, str(e)[:80]))
        return _err("行情源暂不可用（%s）" % "; ".join(errors))
    return _cached(("quote", symbol), load)


def _sina_bars(symbol, scale, datalen):
    url = ("https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
           "CN_MarketData.getKLineData?symbol=%s&scale=%d&ma=no&datalen=%d"
           % (symbol, scale, datalen))
    rows = json.loads(_fetch(url, {"Referer": SINA_REFERER}))
    if not isinstance(rows, list) or not rows:
        raise ValueError("新浪未返回 K 线数据")
    bars = []
    for r in rows:
        try:
            bars.append({
                "t": str(r["day"]),
                "o": _num(r["open"]),
                "h": _num(r["high"]),
                "l": _num(r["low"]),
                "c": _num(r["close"]),
                "v": int(_num(r["volume"])),
            })
        except (KeyError, TypeError):
            continue
    return bars


def _aggregate(bars, unit_len):
    out = []
    for b in bars:
        key = b["t"][:unit_len]
        if out and out[-1]["key"] == key:
            cur = out[-1]
            cur["h"] = max(cur["h"], b["h"])
            cur["l"] = min(cur["l"], b["l"])
            cur["c"] = b["c"]
            cur["v"] += b["v"]
            cur["t"] = b["t"]
        else:
            out.append({"key": key, "t": b["t"], "o": b["o"], "h": b["h"],
                        "l": b["l"], "c": b["c"], "v": b["v"]})
    for item in out:
        item.pop("key", None)
    return out


def _kline_name(symbol):
    q = quote(symbol)
    return q.get("name") or symbol.upper()


def kline(raw, period="day"):
    symbol, code, market = normalize_code(raw)
    if not symbol:
        return _err(market)
    period = str(period or "day").lower()
    if period not in PERIODS:
        return _err("不支持的周期：" + str(period))

    def load():
        try:
            if period in ("year", "month"):
                try:
                    daily = _sina_bars(symbol, 240, 2400)
                except Exception:
                    daily = _sina_bars(symbol, 240, 800)
                bars = _aggregate(daily, 4 if period == "year" else 7)
                source = "新浪财经日线聚合（不复权）"
            else:
                scale = SINA_SCALE[period]
                try:
                    bars = _sina_bars(symbol, scale, 240)
                except Exception:
                    bars = _sina_bars(symbol, scale, 240)
                source = "新浪财经（不复权，%s）" % PERIOD_LABELS[period]
            if not bars:
                return _err("未获取到 K 线数据")
            return {
                "ok": True,
                "symbol": symbol,
                "code": code,
                "name": _kline_name(symbol),
                "period": period,
                "period_label": PERIOD_LABELS[period],
                "source": source,
                "updated_at": bars[-1]["t"],
                "bars": bars,
            }
        except Exception as e:
            return _err("K 线数据源暂不可用：" + str(e)[:140])

    return _cached(("kline", symbol, period), load)


def get_stock_quote(params):
    """工具中心执行入口：get_stock_quote。"""
    p = params or {}
    return quote(p.get("code") or p.get("symbol"))


def get_stock_kline(params):
    """工具中心执行入口：get_stock_kline。"""
    p = params or {}
    return kline(p.get("code") or p.get("symbol"), p.get("period") or "day")


# ---------- 用户独立保存的股票代码（最多 5 个） ----------

def _read_codes():
    try:
        data = json.loads(CODES_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_codes(data):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CODES_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(str(tmp), str(CODES_FILE))


def user_key(auth_username="", visitor_id=""):
    name = str(auth_username or "").strip()
    if name:
        return "u:" + name[:64]
    vid = str(visitor_id or "").strip()
    if not vid:
        return ""
    return "v:" + vid[:64]


def get_codes(auth_username="", visitor_id=""):
    key = user_key(auth_username, visitor_id)
    if not key:
        return _ok({"codes": [], "limit": MAX_CODES})
    with _LOCK:
        codes = _read_codes().get(key) or []
    return _ok({"codes": codes, "limit": MAX_CODES})


def save_codes(raw_codes, auth_username="", visitor_id=""):
    key = user_key(auth_username, visitor_id)
    if not key:
        return _err("缺少用户标识")
    if not isinstance(raw_codes, list):
        return _err("codes 必须是数组")
    out = []
    for item in raw_codes:
        symbol, code, _ = normalize_code(item)
        if not symbol:
            return _err(code)
        if symbol not in out:
            out.append(symbol)
        if len(out) > MAX_CODES:
            return _err("最多保存 %d 个股票代码" % MAX_CODES)
    with _LOCK:
        data = _read_codes()
        data[key] = out
        _write_codes(data)
    return _ok({"codes": out, "limit": MAX_CODES})


def add_code(raw, auth_username="", visitor_id=""):
    symbol, code, market = normalize_code(raw)
    if not symbol:
        return _err(code)
    key = user_key(auth_username, visitor_id)
    if not key:
        return _err("缺少用户标识")
    with _LOCK:
        data = _read_codes()
        codes = list(data.get(key) or [])
        if symbol in codes:
            return _ok({"codes": codes, "limit": MAX_CODES, "symbol": symbol, "code": code, "market": market})
        if len(codes) >= MAX_CODES:
            return _err("最多保存 %d 个股票代码，请先移除一个" % MAX_CODES)
        codes.append(symbol)
        data[key] = codes
        _write_codes(data)
    return _ok({"codes": codes, "limit": MAX_CODES, "symbol": symbol, "code": code, "market": market})


def remove_code(raw, auth_username="", visitor_id=""):
    symbol, code, _ = normalize_code(raw)
    if not symbol:
        return _err(code)
    key = user_key(auth_username, visitor_id)
    if not key:
        return _err("缺少用户标识")
    with _LOCK:
        data = _read_codes()
        codes = [x for x in (data.get(key) or []) if x != symbol]
        data[key] = codes
        _write_codes(data)
    return _ok({"codes": codes, "limit": MAX_CODES})
