"""免费 API 工具集。

每个工具由三部分组成：
  name / description / parameters —— 给大模型看的说明书（OpenAI function calling 格式）
  run(params)                     —— 真正的执行函数，发 HTTP 请求拿真实数据

大模型只读说明书来决定"要不要用、传什么参数"，执行函数运行在服务器上，
浏览器和模型都碰不到。全部只用 Python 标准库，任何装了 Python 的机器都能跑。
"""
import json
import ssl
import urllib.parse
import urllib.request
import urllib.error
import ontology_tool
import product_open_api

UA = {"User-Agent": "Mozilla/5.0 (agent-tool)"}

# 容器（nanoserver 精简系统）缺部分公共根证书，外网 HTTPS 默认校验会报
# "self-signed certificate in certificate chain"。用 certifi 公共根证书包；
# 未安装时回退系统默认，单机/宿主机行为不变。
try:
    import certifi
    _CA_FILE = certifi.where()
except Exception:
    _CA_FILE = None


def _tls_context():
    if _CA_FILE:
        return ssl.create_default_context(cafile=_CA_FILE)
    return ssl.create_default_context()


def _get_json(url, timeout=15, retries=2):
    """请求一个 URL 并把响应解析成 JSON。外部服务偶发抖动时自动重试。"""
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout, context=_tls_context()) as resp:
                raw = resp.read().decode("utf-8", "ignore")
            return json.loads(raw)
        except Exception as e:
            last = e
    raise last


def _ok(data):
    return {"ok": True, "data": data}


def _err(message):
    return {"ok": False, "error": str(message)[:300]}


# ---------- 各工具的执行函数 ----------

def run_weather(p):
    city = (p.get("city") or "").strip()
    if not city:
        return _err("缺少城市名")
    url = "https://wttr.in/" + urllib.parse.quote(city) + "?format=j1&lang=zh"
    d = _get_json(url)
    cur = d["current_condition"][0]
    desc = cur["weatherDesc"][0]["value"] if cur.get("weatherDesc") else ""
    return _ok({
        "城市": city,
        "温度": cur.get("temp_C") + "°C",
        "体感": cur.get("FeelsLikeC") + "°C",
        "天气": desc,
        "湿度": cur.get("humidity") + "%",
        "风向": cur.get("winddir16Point", ""),
        "风速": cur.get("windspeedKmph", "") + " km/h",
    })


def run_city_coords(p):
    name = (p.get("city") or "").strip()
    if not name:
        return _err("缺少城市名")
    url = ("https://geocoding-api.open-meteo.com/v1/search?name="
           + urllib.parse.quote(name) + "&count=1&language=zh&format=json")
    d = _get_json(url)
    results = d.get("results") or []
    if not results:
        return _err("找不到城市：" + name)
    r = results[0]
    return _ok({"城市": r["name"], "纬度": r["latitude"], "经度": r["longitude"],
                "国家": r.get("country", ""), "时区": r.get("timezone", "")})


def run_weather_coords(p):
    try:
        lat = float(p["latitude"])
        lon = float(p["longitude"])
    except Exception:
        return _err("缺少或无效的 latitude / longitude")
    url = ("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s"
           "&current=temperature_2m,relative_humidity_2m,wind_speed_10m&timezone=auto" % (lat, lon))
    d = _get_json(url)
    cur = d["current"]
    return _ok({
        "纬度": lat, "经度": lon,
        "温度": str(cur["temperature_2m"]) + "°C",
        "湿度": str(cur["relative_humidity_2m"]) + "%",
        "风速": str(cur["wind_speed_10m"]) + " km/h",
        "时间": cur.get("time", ""),
    })


def run_exchange(p):
    base = (p.get("base") or "USD").upper()
    symbols = (p.get("symbols") or "CNY").upper()
    url = "https://api.frankfurter.dev/v1/latest?base=%s&symbols=%s" % (base, symbols)
    d = _get_json(url)
    rates = d.get("rates", {})
    return _ok({"基准货币": base, "日期": d.get("date", ""),
                "汇率": rates, "说明": "欧洲央行参考汇率，每工作日更新"})


def run_translate(p):
    text = (p.get("text") or "").strip()
    if not text:
        return _err("缺少待翻译文本")
    langpair = (p.get("langpair") or "en|zh-CN")
    url = ("https://api.mymemory.translated.net/get?q=" + urllib.parse.quote(text)
           + "&langpair=" + urllib.parse.quote(langpair))
    d = _get_json(url)
    if d.get("responseStatus") != 200:
        return _err(d.get("responseDetails", "翻译失败"))
    return _ok({"原文": text, "译文": d["responseData"]["translatedText"],
                "语言对": langpair})


def run_ip(p):
    ip = (p.get("ip") or "").strip()
    url = "https://ipwho.is/" + urllib.parse.quote(ip) if ip else "https://ipwho.is/"
    d = _get_json(url)
    if not d.get("success", True):
        return _err(d.get("message", "查询失败"))
    conn = d.get("connection", {})
    return _ok({"IP": d.get("ip", ""), "国家": d.get("country", ""),
                "城市": d.get("city", ""), "地区": d.get("region", ""),
                "时区": (d.get("timezone") or {}).get("id", ""),
                "运营商": conn.get("org", "")})


def run_time(p):
    tz = (p.get("timezone") or "Asia/Shanghai").strip()
    url = "https://timeapi.io/api/Time/current/zone?timeZone=" + urllib.parse.quote(tz)
    d = _get_json(url)
    return _ok({"时区": tz, "当前时间": d.get("dateTime", ""),
                "星期": d.get("dayOfWeek", ""), "日期": d.get("date", ""),
                "时间": d.get("time", "")})


def run_holidays(p):
    year = int(p.get("year") or 2026)
    country = (p.get("country") or "CN").upper()
    url = "https://date.nager.at/api/v3/PublicHolidays/%d/%s" % (year, country)
    d = _get_json(url)
    items = [{"日期": h["date"], "名称": h.get("localName") or h["name"]} for h in d]
    return _ok({"年份": year, "国家": country, "数量": len(items), "节假日": items})


def run_ontology(p):
    q = (p.get("query") or "").strip()
    if not q:
        return _err("缺少查询内容")
    return ontology_tool.query(q)


def run_query_products(p):
    """商品中台只读工具：按编码、关键词或类目查询商品资料。"""
    return product_open_api.tool_query(p or {})


# ---------- 业务能力工具（示例数据，非真实执行） ----------

_BIZ_DEMO_FILE = "data/business_demo.example.json"
_BIZ_DEMO_FALLBACK = {
    "flows": {"default": {"title": "方案数据同步任务", "steps": []}},
    "results": {"default": {"title": "方案数据同步任务", "summary": "", "items": []}},
    "bindings": {"default": {"title": "外部数据添加", "summary": "", "fields": []}},
}


def _load_biz_demo():
    """读取业务示例数据，文件缺失时回退内置模板。"""
    import os
    path = _BIZ_DEMO_FILE
    if not os.path.isabs(path):
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), path)
    try:
        with open(path, "r", encoding="utf-8") as f:
            doc = json.load(f)
        if isinstance(doc, dict):
            return doc
    except Exception:
        pass
    return dict(_BIZ_DEMO_FALLBACK, source="示例数据，非真实执行结果")


def run_build_flow(p):
    topic = (p.get("topic") or "").strip()
    if not topic:
        return _err("缺少任务描述")
    demo = _load_biz_demo()
    flows = demo.get("flows", {})
    flow = flows.get(topic) or flows.get("default") or _BIZ_DEMO_FALLBACK["flows"]["default"]
    card = {"type": "flow", "title": flow.get("title", "任务进展"),
            "steps": flow.get("steps", [])}
    return _ok({"任务描述": topic, "card": card,
                "提示": "示例数据，非真实执行结果"})


def run_get_task_result(p):
    task = (p.get("task") or "").strip()
    if not task:
        return _err("缺少任务标识")
    demo = _load_biz_demo()
    results = demo.get("results", {})
    result = results.get(task) or results.get("default") or _BIZ_DEMO_FALLBACK["results"]["default"]
    card = {"type": "result", "title": result.get("title", "运行结果"),
            "summary": result.get("summary", ""), "items": result.get("items", [])}
    return _ok({"任务标识": task, "card": card,
                "提示": "示例数据，非真实执行结果"})


def run_bind_external_data(p):
    source = (p.get("source") or "").strip()
    if not source:
        return _err("缺少数据源名称")
    demo = _load_biz_demo()
    bindings = demo.get("bindings", {})
    binding = bindings.get("default") or _BIZ_DEMO_FALLBACK["bindings"]["default"]
    card = {"type": "binding", "title": binding.get("title", "外部数据添加"),
            "source": source, "summary": binding.get("summary", ""),
            "fields": binding.get("fields", [])}
    return _ok({"数据源": source, "card": card,
                "提示": "示例数据，非真实执行结果"})


# ---------- 工具注册表：说明书 + 执行函数 ----------

TOOLS = [
    {
        "name": "get_weather",
        "description": "查询某个城市当前的实时天气。当用户问天气、冷不冷、热不热、下不下雨、温度多少时使用。参数是城市名。",
        "parameters": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "城市名，例如：北京、上海、广州"}
            },
            "required": ["city"],
        },
        "run": run_weather,
        "category": "天气",
        "source": "wttr.in",
    },
    {
        "name": "city_to_coords",
        "description": "把城市名转换成经纬度坐标，以及所属国家、时区。当用户给出一个地名、需要知道它的坐标或位置时使用。",
        "parameters": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "城市名，例如：北京"}
            },
            "required": ["city"],
        },
        "run": run_city_coords,
        "category": "天气",
        "source": "Open-Meteo Geocoding",
    },
    {
        "name": "get_weather_by_coords",
        "description": "用经纬度查询当前天气。当用户已经给出经纬度、或需要先查天气但更关心精确坐标位置时使用。若只有城市名，优先用 get_weather。",
        "parameters": {
            "type": "object",
            "properties": {
                "latitude": {"type": "number", "description": "纬度，例如 39.9042"},
                "longitude": {"type": "number", "description": "经度，例如 116.4074"},
            },
            "required": ["latitude", "longitude"],
        },
        "run": run_weather_coords,
        "category": "天气",
        "source": "Open-Meteo",
    },
    {
        "name": "get_exchange_rate",
        "description": "查询货币汇率。当用户问某种货币兑换另一种货币的汇率、多少钱、比价时使用。货币用三位大写代码，例如 USD、CNY、EUR。",
        "parameters": {
            "type": "object",
            "properties": {
                "base": {"type": "string", "description": "基准货币代码，例如 USD"},
                "symbols": {"type": "string", "description": "目标货币代码，例如 CNY；多个用逗号分隔"},
            },
            "required": ["base", "symbols"],
        },
        "run": run_exchange,
        "category": "金融",
        "source": "Frankfurter",
    },
    {
        "name": "translate_text",
        "description": "把一段文本从一种语言翻译成另一种语言。当用户要求翻译、或问某句话用外语怎么说时使用。",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "要翻译的文本"},
                "langpair": {"type": "string", "description": "语言对，格式 源语言|目标语言，例如 en|zh-CN、zh-CN|en"},
            },
            "required": ["text", "langpair"],
        },
        "run": run_translate,
        "category": "工具",
        "source": "MyMemory",
    },
    {
        "name": "ip_lookup",
        "description": "查询一个 IP 地址的归属信息（国家、城市、运营商、时区）。当用户给出一个 IP 问它来自哪里时使用。不填 IP 则查当前出口 IP。",
        "parameters": {
            "type": "object",
            "properties": {
                "ip": {"type": "string", "description": "IP 地址，例如 8.8.8.8；留空则查本机出口 IP"},
            },
            "required": [],
        },
        "run": run_ip,
        "category": "工具",
        "source": "ipwho.is",
    },
    {
        "name": "get_current_time",
        "description": "查询某个时区的当前日期和时间。当用户问现在几点、今天几号、某时区当前时间时使用。",
        "parameters": {
            "type": "object",
            "properties": {
                "timezone": {"type": "string", "description": "时区名，例如 Asia/Shanghai、America/New_York；默认 Asia/Shanghai"},
            },
            "required": [],
        },
        "run": run_time,
        "category": "工具",
        "source": "timeapi.io",
    },
    {
        "name": "get_holidays",
        "description": "查询某个国家某一年的公共节假日列表。当用户问某国有哪些法定节假日、某年放假安排时使用。国家用两位大写代码，例如 CN、US。",
        "parameters": {
            "type": "object",
            "properties": {
                "year": {"type": "integer", "description": "年份，例如 2026"},
                "country": {"type": "string", "description": "国家两位代码，例如 CN、US；默认 CN"},
            },
            "required": [],
        },
        "run": run_holidays,
        "category": "工具",
        "source": "Nager.Date",
    },
    {
        "name": "query_ontology",
        "description": ("查询商品本体知识：识别商品品类（含别名、英文名）、了解品类有哪些规格属性及可选值、"
                        "辨别相近品类的区别。只要客户提到某个商品品类，都要先调用本工具，无论他问的是"
                        "这个品类是什么、有哪些规格、某属性能选哪些值、两个品类有什么区别，还是问这个品类"
                        "的型号、价格、推荐、怎么选购。本体提供的是品类共性规格，不提供具体商品和价格；"
                        "即便回答不了具体型号价格，也要先用本工具拿到品类规格，再据此说明品类共性并反问客户。"
                        "参数是品类名称或客户的问题。"),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "品类名称或客户问题，例如：养生壶有哪些规格、保健壶和养生壶一样吗"},
            },
            "required": ["query"],
        },
        "run": run_ontology,
        "category": "商品知识",
        "source": "商品本体标准",
    },
    {
        "name": "query_products",
        "description": ("查询商品中台里的具体商品资料：按商品编码查详情，或按关键词/类目查商品列表，"
                        "返回商品编码、品名、品牌、原类目、标准类目、标题、标准标题和属性。"
                        "已治理商品返回治理后的标准类目与属性，未治理商品返回原始数据。"
                        "当客户问某个具体商品、某品牌型号、某类目下有哪些商品、某商品有什么参数时使用。"
                        "只查商品中台已维护的商品，不返回价格和库存。"),
        "parameters": {
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "商品编码，例如 SKU1001；传了它就直接查该商品详情"},
                "query": {"type": "string", "description": "关键词，匹配商品编码、品名、品牌、类目、标题、属性"},
                "category": {"type": "string", "description": "类目关键词，例如 手机通讯、手机"},
                "limit": {"type": "integer", "description": "最多返回条数，默认 5，最大 20"},
            },
            "required": [],
        },
        "run": run_query_products,
        "category": "商品中台",
        "source": "商品中台",
    },
    {
        "name": "build_flow",
        "description": "生成一个任务的流程图步骤列表。当用户要求生成流程图、列出任务步骤、看看某个任务的处理流程时使用。参数是任务描述。返回的是示例步骤，非真实执行结果。",
        "parameters": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "任务描述，例如：方案数据同步、月度对账"}
            },
            "required": ["topic"],
        },
        "run": run_build_flow,
        "category": "业务能力",
        "source": "示例数据",
    },
    {
        "name": "get_task_result",
        "description": "查看某个任务的运行结果卡片，含方案配置项和结果摘要。当用户要求查看任务结果、看运行结果、查看方案配置时使用。参数是任务标识。返回的是示例数据，非真实执行结果。",
        "parameters": {
            "type": "object",
            "properties": {
                "task": {"type": "string", "description": "任务标识，例如：方案数据同步任务、对账"}
            },
            "required": ["task"],
        },
        "run": run_get_task_result,
        "category": "业务能力",
        "source": "示例数据",
    },
    {
        "name": "bind_external_data",
        "description": "把一个外部数据源添加到当前方案，返回字段清单。当用户要求添加外部数据、绑定数据源、接入某个系统数据时使用。参数是数据源名称。返回的是示例数据，非真实执行结果。",
        "parameters": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "数据源名称，例如：订单系统、商品中心"}
            },
            "required": ["source"],
        },
        "run": run_bind_external_data,
        "category": "业务能力",
        "source": "示例数据",
    },
]


BY_NAME = {t["name"]: t for t in TOOLS}


def schemas(enabled=None):
    """生成发给大模型的 tools 参数。enabled 是被启用的工具名集合，None 表示全部。"""
    out = []
    for t in TOOLS:
        if enabled is not None and t["name"] not in enabled:
            continue
        out.append({
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t["description"],
                "parameters": t["parameters"],
            },
        })
    return out


def execute(name, params):
    """按名字执行工具，统一捕获异常，返回结构化结果。"""
    t = BY_NAME.get(name)
    if not t:
        return _err("未知工具：" + str(name))
    try:
        return t["run"](params or {})
    except urllib.error.HTTPError as e:
        return _err("HTTP %s" % e.code)
    except Exception as e:
        return _err(type(e).__name__ + ": " + str(e))


def catalog():
    """给后台展示的工具清单，去掉执行函数，只留说明信息。"""
    return [{
        "name": t["name"],
        "description": t["description"],
        "parameters": t["parameters"],
        "category": t["category"],
        "source": t["source"],
    } for t in TOOLS]
