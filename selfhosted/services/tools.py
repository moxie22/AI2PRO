# -*- coding: utf-8 -*-
"""服务层工具注册表：以镜像内 tools.py 为基础，热追加视频提取与 A 股行情工具。

挂载卷只覆盖 services/，根 tools.py 随镜像固定；本模块保留镜像内全部基础工具，
仅追加 extract_video、get_stock_quote、get_stock_kline，避免整份复制造成双份维护。
"""
import importlib.util
import sys
from pathlib import Path

_APP = Path(__file__).resolve().parent.parent
if str(_APP) not in sys.path:
    sys.path.append(str(_APP))
_spec = importlib.util.spec_from_file_location("_base_tools", str(_APP / "tools.py"))
_base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_base)

import video_extract
import stock_service
import product_audit_engine as audit_engine

STOCK_QUOTE_TOOL = {
    "name": "get_stock_quote",
    "description": (
        "查询沪深 A 股实时行情：输入 6 位股票代码或 sh/sz 前缀代码，返回股票名称、现价、"
        "涨跌额、涨跌幅、开盘、最高、最低、昨收、成交量、成交额、换手率、市盈率、市净率、"
        "总市值与行情时间。当用户询问股价、行情、涨跌时使用。"
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "code": {
                "type": "string",
                "description": "A 股 6 位股票代码，例如 600519、000001，或 sh600519、sz000001",
            },
        },
        "required": ["code"],
    },
    "run": lambda params: stock_service.get_stock_quote(params),
    "category": "行情工具",
    "source": "东方财富 / 腾讯财经",
}

STOCK_KLINE_TOOL = {
    "name": "get_stock_kline",
    "description": (
        "查询沪深 A 股 K 线数据：输入 6 位股票代码与周期（year 年、month 月、day 日、"
        "hour 60 分钟、minute 5 分钟），返回按时间升序的开高低收与成交量序列。"
        "当用户需要查看走势、K 线图或历史行情时使用。"
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "code": {
                "type": "string",
                "description": "A 股 6 位股票代码，例如 600519、000001",
            },
            "period": {
                "type": "string",
                "enum": ["year", "month", "day", "hour", "minute"],
                "description": "K 线周期，默认 day",
            },
        },
        "required": ["code"],
    },
    "run": lambda params: stock_service.get_stock_kline(params),
    "category": "行情工具",
    "source": "新浪财经（不复权）",
}

EXTRACT_VIDEO_TOOL = {
    "name": "extract_video",
    "description": (
        "提取抖音公开视频：输入抖音分享链接或分享文案，解析无水印 MP4 地址、标题、作者、时长，"
        "并返回可在线预览和保存到本地的视频。当用户要求提取、下载、解析抖音视频时使用。"
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "抖音视频链接或完整分享文案，例如 https://v.douyin.com/xxxxx/ 或 https://www.douyin.com/video/1234567890",
            },
        },
        "required": ["url"],
    },
    "run": lambda params: video_extract.extract_video(params),
    "category": "视频工具",
    "source": "抖音分享页",
}

AUDIT_TOOLS = [{
    "name": t["name"],
    "description": "商品审核SOP步骤%s（%s）：%s" % (t["step"], "AI语义" if t["kind"] == "ai_semantic" else "规则", t["description"]),
    "parameters": {
        "type": "object",
        "properties": {"商品标题": {"type": "string", "description": "待审商品标题"},
                       "类目编码": {"type": "string", "description": "系统类目编码"},
                       "类目完整路径": {"type": "string", "description": "一级>二级>三级>四级类目完整路径"},
                       "类目名称": {"type": "string", "description": "四级类目名称"},
                       "品牌": {"type": "string", "description": "品牌原值"},
                       "销售单位": {"type": "string", "description": "销售单位原值"},
                       "属性值": {"type": "string", "description": "属性名=属性值，多属性用分号分隔"},
                       "商品详情": {"type": "string", "description": "商品详情"},
                       "价格": {"type": "string", "description": "价格"},
                       "图片": {"type": "string", "description": "图片链接"}},
        "required": ["商品标题"],
    },
    "run": (lambda fn: lambda params: _ok(fn(params)))({
        "tool_field_check": audit_engine.tool_field_check,
        "tool_category_check": audit_engine.tool_category_check,
        "tool_unsellable_category_rule": audit_engine.tool_unsellable_category_rule,
        "tool_unsellable_category_semantic": lambda p: audit_engine.tool_unsellable_category_semantic(p),
        "tool_attribute_check": audit_engine.tool_attribute_check,
        "tool_brand_check": audit_engine.tool_brand_check,
        "tool_unit_check": audit_engine.tool_unit_check,
        "tool_banned_word_check": audit_engine.tool_banned_word_check,
        "tool_summary": lambda p: audit_engine.audit_product(p),
    }[t["name"]]),
    "category": "商品审核工具",
    "source": "商品审核SOP + 商品治理结果 + 违禁词与不可售品牌品类清单",
} for t in audit_engine.TOOL_CATALOG]

TOOLS = (list(_base.TOOLS) + [EXTRACT_VIDEO_TOOL, STOCK_QUOTE_TOOL, STOCK_KLINE_TOOL]
         + AUDIT_TOOLS)
BY_NAME = {t["name"]: t for t in TOOLS}
_ok = _base._ok
_err = _base._err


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
