# -*- coding: utf-8 -*-
"""商品审核智能体服务：Excel 清单上传、八步审核、报告与明细下载。

对外统一走网关 /api/product-audit/*。批次结果落 /app/data/product_audit/，
不写入商品库、知识库或治理数据，纯只读审核。
"""
import datetime
import io
import json
import os
import re
import threading
import time
import urllib.parse
from http.server import ThreadingHTTPServer
from pathlib import Path

from common import DATA, SERVICE_BIND, SERVICE_PORTS, ServiceHandler, load_config
import product_audit_data as data
import product_audit_engine as engine
import product_audit_prompt as prompt

AUDIT_DIR = DATA / "product_audit"
MAX_ROWS = 2000
MAX_UPLOAD = 30 * 1024 * 1024
_LOCK = threading.Lock()
_BATCHES = {}

COLUMN_ALIASES = {
    "SPU编码": ("spu", "spu编码", "spu", "spu_id"),
    "SKU编码": ("sku", "sku编码", "sku", "sku_id"),
    "类目名称": ("类目名称", "categoryname", "category_name", "四级类目"),
    "类目完整路径": ("类目完整路径", "categorypath", "category_path", "category", "类目路径"),
    "类目编码": ("类目编码", "categorycode", "category_code", "ontologyid", "类目id"),
    "商品标题": ("商品标题", "标题", "title", "name", "商品名称"),
    "品牌": ("品牌", "brand", "品牌名称"),
    "销售单位": ("销售单位", "单位", "unit", "sales_unit"),
    "属性值": ("属性值", "属性名与属性值", "attrs", "属性", "attributes"),
    "商品详情": ("商品详情", "详情", "detail", "description"),
    "价格": ("价格", "price", "售价"),
    "图片": ("图片", "image", "img", "图片链接"),
    "供应商": ("供应商", "supplier", "供应商名称"),
    "创建时间": ("创建时间", "created_at", "createdat", "时间"),
}


def _norm_key(s):
    return re.sub(r"\s+", "", str(s or "").strip().lower())


def _alias_map(headers):
    out = {}
    for h in headers:
        k = _norm_key(h)
        for target, aliases in COLUMN_ALIASES.items():
            if k in [_norm_key(a) for a in aliases]:
                out[target] = h
                break
    return out


def _parse_multipart(content_type, body):
    m = re.search(r'boundary=(?:"([^"]+)"|([^;\s]+))', content_type or "", re.I)
    if not m:
        return None, None
    delim = b"--" + (m.group(1) or m.group(2)).encode("ascii", "ignore")
    for part in body.split(delim):
        part = part.lstrip(b"\r\n")
        head, sep, content = part.partition(b"\r\n\r\n")
        if not sep or b'filename="' not in head:
            continue
        fn = re.search(rb'filename="([^"]*)"', head)
        if not fn:
            continue
        raw = fn.group(1).replace(b"\\", b"/").split(b"/")[-1]
        try:
            name = raw.decode("utf-8")
        except UnicodeDecodeError:
            name = raw.decode("latin-1", "ignore")
        if content.endswith(b"\r\n"):
            content = content[:-2]
        return name, content
    return None, None


def read_rows(filename, content):
    """从 xlsx / csv 读取待审商品行，统一字段名；返回 (rows, error)。"""
    ext = Path(filename or "").suffix.lower()
    try:
        if ext == ".csv":
            import csv
            for enc in ("utf-8-sig", "gbk", "utf-8"):
                try:
                    text = content.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
            else:
                text = content.decode("utf-8", "ignore")
            reader = csv.reader(io.StringIO(text))
            raw = list(reader)
            if not raw:
                return [], "CSV 为空"
            headers, data_rows = raw[0], raw[1:]
        elif ext == ".xlsx":
            from openpyxl import load_workbook
            wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            try:
                ws = wb.active
                raw = list(ws.values)
            finally:
                wb.close()
            if not raw:
                return [], "Excel 为空"
            headers = [str(x or "") for x in raw[0]]
            data_rows = raw[1:]
        else:
            return [], "仅支持 .xlsx 或 .csv 文件"
        if len(data_rows) > MAX_ROWS:
            return [], "单次最多审核 %d 条，当前 %d 条" % (MAX_ROWS, len(data_rows))
        amap = _alias_map(headers)
        if "商品标题" not in amap:
            return [], "缺少商品标题列（支持：商品标题/标题/title/name）"
        rows = []
        for idx, vals in enumerate(data_rows, 2):
            if not vals or all(v is None or str(v).strip() == "" for v in vals):
                continue
            row = {}
            for target, h in amap.items():
                ci = headers.index(h)
                v = vals[ci] if ci < len(vals) else None
                row[target] = "" if v is None else str(v).strip()
            row["_row_no"] = idx
            rows.append(row)
        return rows, ""
    except Exception as e:
        return [], "解析文件失败：" + str(e)[:160]


def _dedup(rows):
    """同一 SKU 按创建时间只审核最新一条；无创建时间时按清单顺序取最后一条。"""
    best = {}
    for idx, r in enumerate(rows):
        sku = (r.get("SKU编码") or "").strip()
        if not sku:
            continue
        stamp = r.get("创建时间") or ""
        key = sku
        old = best.get(key)
        if old is None or (stamp, idx) >= (old[0], old[1]):
            best[key] = (stamp, idx, r)
    keep_idx = {v[1] for v in best.values()}
    audited = [r for i, r in enumerate(rows) if not r.get("SKU编码") or i in keep_idx]
    skipped = len(rows) - len(audited)
    return audited, skipped


def _maturity(summary, results, book):
    """从本批实测结果推导 SOP 成熟度证据，供报告使用。"""
    n = max(1, summary["audited"])
    by_step_reject = {}
    by_step_review = {}
    for r in results:
        for k, v in r["steps"].items():
            if v == "不通过":
                by_step_reject[k] = by_step_reject.get(k, 0) + 1
            elif v == "待复核":
                by_step_review[k] = by_step_review.get(k, 0) + 1
    gov = sum(1 for r in results if r["governance"] != "无")
    missing = sum(1 for r in results if r["field_missing"])
    findings = [
        {"key": "类目前置绑定", "value": by_step_reject.get("2", 0),
         "pct": round(by_step_reject.get("2", 0) * 100.0 / n, 1),
         "note": "步骤2类目核验不通过占比；当前系统商品库仅 1/1500 绑定类目编码，SOP以类目前置治理完整为假设"},
        {"key": "字段缺失", "value": missing, "pct": round(missing * 100.0 / n, 1),
         "note": "步骤1标字段缺失；SOP要求继续审核且不影响结论，实际会伴随步骤2失败叠加"},
        {"key": "待治理", "value": gov, "pct": round(gov * 100.0 / n, 1),
         "note": "步骤4/5/6待治理，不改变最终结论；当前系统商品属性多为「规格名称」，与类目属性模板不匹配"},
        {"key": "违禁词拦截", "value": by_step_reject.get("7", 0),
         "pct": round(by_step_reject.get("7", 0) * 100.0 / n, 1),
         "note": "步骤7精确命中且无放行白名单保护词；白名单仅88条，同族情形需业务补录"},
        {"key": "不可售品类语义待复核", "value": by_step_review.get("3", 0),
         "pct": round(by_step_review.get("3", 0) * 100.0 / n, 1),
         "note": "步骤3-2按三条判据召回后由模型裁决；不可售品类137条全部「无该类目」，语义判据承担主要拦截"},
        {"key": "不可售品牌拦截", "value": by_step_reject.get("5", 0),
         "pct": round(by_step_reject.get("5", 0) * 100.0 / n, 1),
         "note": "步骤5命中不可售品牌清单并引用判断依据原文"},
    ]
    return {"findings": findings, "step_reject": by_step_reject, "step_review": by_step_review,
            "dataset": book.meta}


def _step_trace(results, summary, adjudicated_by):
    """按技能节点聚合每步执行结果，供技能中心与窗口定位需要优化的步骤。"""
    labels = {
        "1": ("字段核验", "tool_field_check", "rule"),
        "2": ("类目核验", "tool_category_check", "rule"),
        "3": ("不可售品类核验", "tool_unsellable_category_rule", "rule"),
        "4": ("商品属性核验", "tool_attribute_check", "rule"),
        "5": ("品牌核验", "tool_brand_check", "rule"),
        "6": ("单位核验", "tool_unit_check", "rule"),
        "7": ("违禁词核验", "tool_banned_word_check", "rule"),
        "8": ("结论汇总", "tool_summary", "rule"),
    }
    trace = []
    for key, (label, tool, kind) in labels.items():
        counts = {"通过": 0, "待复核": 0, "不通过": 0}
        samples = []
        for r in results:
            st = (r.get("steps") or {}).get(key) or "通过"
            counts[st] = counts.get(st, 0) + 1
            note = (r.get("step_notes") or {}).get(key) or ""
            if note and len(samples) < 3 and note not in samples:
                samples.append(str(note)[:160])
        if key == "3":
            kind = "ai_semantic" if adjudicated_by == "model" else "rule"
        trace.append({
            "step": key, "name": label, "tool": tool, "kind": kind,
            "counts": counts,
            "hits": counts["不通过"] + counts["待复核"],
            "samples": samples,
        })
    return {"steps": trace, "adjudicated_by": adjudicated_by,
            "elapsed_ms": summary.get("elapsed_ms", 0)}


def run_batch(rows, name="手动上传", owner=""):
    """执行一批商品审核，返回完整批次对象并落盘；owner 为认证用户，用于历史隔离。"""
    book = data.get_book()
    audited, skipped = _dedup(rows)
    started = time.time()
    sem_items = []
    for idx, p in enumerate(audited):
        cands = book.semantic_candidates(p)
        if cands and not engine.tool_unsellable_category_rule(p, book)["hits"]:
            sem_items.append({"id": idx, "product": p, "candidates": cands})
    decisions = prompt.semantic_adjudicate_batch(sem_items)
    adjudicated_by = "model" if decisions else "rule_criteria"
    results = []
    for idx, p in enumerate(audited):
        def adjudicate(c, product, _idx=idx):
            if _idx in decisions:
                return decisions[_idx]
            return bool(c.get("reasons"))
        r = engine.audit_product(p, book, adjudication=adjudicate)
        r["source_row"] = p.get("_row_no")
        r["supplier"] = p.get("供应商") or ""
        results.append(r)
    summary = engine.summarize(results, skipped)
    summary["adjudicated_by"] = adjudicated_by
    summary["elapsed_ms"] = int((time.time() - started) * 1000)
    batch_id = datetime.datetime.now().strftime("%Y%m%d%H%M%S") + "-" + str(int(time.time() * 1000) % 100000)
    batch = {
        "id": batch_id, "name": name,
        "owner": str(owner or "")[:64],
        "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "summary": summary, "results": results,
        "maturity": _maturity(summary, results, book),
        "skill_trace": _step_trace(results, summary, adjudicated_by),
    }
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    try:
        (AUDIT_DIR / (batch_id + ".json")).write_text(
            json.dumps(batch, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    with _LOCK:
        _BATCHES[batch_id] = batch
        if len(_BATCHES) > 20:
            for old in sorted(_BATCHES)[:-20]:
                _BATCHES.pop(old, None)
    return batch


def _owned(batch, owner):
    """批次归属校验：无主历史批次不向任何用户展示，防止跨用户串看。"""
    if not owner or not isinstance(batch, dict):
        return None
    return batch if batch.get("owner") == owner else None


def get_batch(batch_id, owner=""):
    with _LOCK:
        b = _BATCHES.get(batch_id)
    if b:
        return _owned(b, owner)
    p = AUDIT_DIR / (str(batch_id) + ".json")
    if p.exists():
        try:
            b = json.loads(p.read_text(encoding="utf-8"))
            with _LOCK:
                _BATCHES[batch_id] = b
            return _owned(b, owner)
        except Exception:
            pass
    return None


def excel_details(batch):
    """生成审核明细 Excel 字节。"""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    wb = Workbook()
    ws = wb.active
    ws.title = "审核明细"
    headers = ["行号", "SPU编码", "SKU编码", "商品标题", "类目编码", "类目完整路径", "类目匹配",
               "品牌", "销售单位", "结论", "步骤1", "步骤2", "步骤3", "步骤4", "步骤5", "步骤6", "步骤7", "步骤8",
               "字段缺失", "命中", "放行", "说明", "待治理", "修改要求", "供应商"]
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F5F8B")
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for r in batch["results"]:
        s = r["steps"]
        ws.append([
            r.get("source_row", ""), r["spu"], r["sku"], r["title"], r["category_code"],
            r["category_path"], r["category_match"], r["brand_display"], r["unit_display"],
            r["conclusion"], s["1"], s["2"], s["3"], s["4"], s["5"], s["6"], s["7"], s["8"],
            "、".join(r["field_missing"]) if r["field_missing"] else "",
            r["hits"], r["releases"], r["explain"], r["governance"], r["modification"],
            r.get("supplier", ""),
        ])
    ws.freeze_panes = "E2"
    widths = [7, 14, 16, 40, 18, 40, 10, 28, 28, 10] + [8] * 8 + [14, 44, 34, 56, 50, 42, 16]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(vertical="top", wrap_text=True)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def markdown_report(batch):
    """生成审核结果报告 Markdown（含 SOP 成熟度评估与逐条 SOP 输出模板段）。"""
    s = batch["summary"]
    m = batch["maturity"]
    lines = [
        "# 商品审核结果报告",
        "",
        "- 批次：%s（%s）" % (batch["id"], batch["created_at"]),
        "- 数据来源：%s" % batch.get("name", ""),
        "- 规则基线：类目 %d、属性挂载 %d、品牌 %d、单位 %d、违禁词 %d、不可售品牌 %d、不可售品类 %d、放行白名单 %d" % (
            m["dataset"]["catalog_count"], m["dataset"]["category_attr_bindings"],
            m["dataset"]["brand_count"], m["dataset"]["unit_count"],
            m["dataset"]["banned_words"], m["dataset"]["unsellable_brands"],
            m["dataset"]["unsellable_categories"], m["dataset"]["whitelist"]),
        "- 语义裁决方式：%s" % ("模型裁决" if s.get("adjudicated_by") == "model" else "SOP判据确定性兜底"),
        "",
        "## 汇总",
        "",
        "汇总：共 %d 条，通过 %d，待复核 %d，不通过 %d%s" % (
            s["total"], s["pass"], s["review"], s["reject"],
            "（同 SKU 去重跳过 %d 条）" % s["duplicates"] if s["duplicates"] else ""),
        "",
        "## SOP 成熟度实测",
        "",
        "| 观察项 | 条数 | 占比 | 说明 |",
        "| --- | ---: | ---: | --- |",
    ]
    for f in m["findings"]:
        lines.append("| %s | %d | %.1f%% | %s |" % (f["key"], f["value"], f["pct"], f["note"]))
    lines += [
        "",
        "### 结论与改进口径",
        "",
        "1. SOP 八步结构与「结论模板+依据原文+待治理不改结论」的设计自洽，规则类步骤可直接固化为确定性工具，"
        "语义类步骤（3-2）用规则召回候选+模型裁决，具备可执行性。",
        "2. SOP 成熟度的最大前置依赖是**商品类目编码与完整路径已在库中绑定**。实测系统商品库 1500 条中仅 1 条完成类目绑定，"
        "直接跑 SOP 时步骤2不通过占比极高；建议先完成存量商品类目治理，再启用本审核智能体做准入把关。",
        "3. 白名单只有 88 条且严格按写明保护词放行，同族新词必须业务补录；「中华 2B 铅笔」这类与保护词「中华铅笔」不完全连续的写法"
        "会被步骤7拦下，需要在放行白名单补录具体保护词或调整词级规则口径。",
        "4. 步骤4/5/6 的「待治理」与最终结论解耦，能把属性、品牌、单位的主数据缺口沉淀出来而不阻断入库，口径合理；"
        "但当前系统商品属性多为「规格名称」，需先补类目属性模板映射才能发挥步骤4作用。",
        "",
        "## 逐条审核结果",
        "",
    ]
    for idx, r in enumerate(batch["results"], 1):
        lines.append("### %d. %s" % (idx, r["title"] or "（无标题）"))
        lines.append("")
        lines.append("```")
        lines.append(engine.format_product_block(r))
        lines.append("```")
        lines.append("")
    return "\n".join(lines)


def sample_excel():
    """生成 100 条可直接试跑的样例清单（类目、品牌、单位取自系统规则池）。"""
    from openpyxl import Workbook
    book = data.get_book()
    catalog_items = sorted(book.catalog.items())
    brands = [b[1] for b in book.brands[:60]]
    units = [u[1] for u in book.units if u[2] == "销售单位"]
    wb = Workbook()
    ws = wb.active
    ws.title = "待审商品"
    ws.append(["SPU编码", "SKU编码", "类目名称", "类目完整路径", "类目编码", "商品标题",
               "品牌", "销售单位", "属性值", "商品详情", "价格", "图片", "供应商"])
    samples = [
        ("得力 工业级热风枪 2000W 数显调温 220V", "热风枪", "得力", "台", "温度范围=200 ℃;额定输入功率=2000 W;型号=DL-2000", "268"),
        ("最生活 纯棉毛巾 220g", "毛巾", "最生活", "条", "", "29.9"),
        ("香奈儿 邂逅柔情淡香水 50ml", "香水", "香奈儿 Chanel", "瓶", "", "880"),
        ("酒店 纯棉枕头 一对装", "枕头", "无品牌", "对", "", "69"),
        ("机关专供 办公笔记本", "笔记本", "得力", "本", "", "25"),
        ("75%酒精 消毒液 500ml", "耳塞", "无品牌", "瓶", "", "12"),
        ("汾酒 青花20 清香型白酒53度 500ml", "香水", "汾酒", "瓶", "", "380"),
        ("儿童玩具枪 软弹套装", "耳塞", "无品牌", "套", "", "79"),
    ]
    leaf = {}
    for code, lv in catalog_items:
        leaf.setdefault(lv[3], (code, ">".join(lv[:4])))
    for i in range(100):
        if i < len(samples):
            title, lname, brand, unit, attrs, price = samples[i]
            fallback = catalog_items[i % len(catalog_items)]
            code, path = leaf.get(lname, (fallback[0], ">".join(fallback[1][:4])))
            cname = lname if lname in leaf else catalog_items[i % len(catalog_items)][1][3]
        else:
            code, lv = catalog_items[(i * 37) % len(catalog_items)]
            cname, path = lv[3], ">".join(lv[:4])
            brand = brands[(i * 7) % len(brands)]
            unit = units[(i * 3) % len(units)] if units else "个"
            attrs = ""
            price = "%.2f" % (10 + (i * 13) % 900)
            title = "%s %s 标准款 规格%d" % (brand, cname, i + 1)
        ws.append(["SPU-S%03d" % i, "SKU-S%03d" % i, cname, path, code, title,
                   brand, unit, attrs, "", price, "y" if i % 9 else "", "样例清单"])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _batch_list(owner="", limit=1):
    """仅返回指定用户最近 limit 个批次（默认最近一次），含重启后从磁盘恢复的记录。"""
    if not owner:
        return []
    items = []
    seen = set()
    with _LOCK:
        for b in _BATCHES.values():
            if b.get("owner") != owner:
                continue
            seen.add(b["id"])
            items.append({"id": b["id"], "name": b["name"],
                          "created_at": b["created_at"], "summary": b["summary"]})
    if AUDIT_DIR.exists():
        for p in sorted(AUDIT_DIR.glob("*.json"), key=lambda x: x.name, reverse=True)[:60]:
            if p.stem in seen:
                continue
            try:
                b = json.loads(p.read_text(encoding="utf-8"))
                if b.get("owner") != owner:
                    continue
                seen.add(b["id"])
                items.append({"id": b["id"], "name": b["name"],
                              "created_at": b["created_at"], "summary": b["summary"]})
            except Exception:
                continue
    items.sort(key=lambda x: x["id"], reverse=True)
    return items[:limit]


def latest_batch(owner=""):
    items = _batch_list(owner, limit=1)
    return get_batch(items[0]["id"], owner) if items else None


def _download_bytes(content, filename, ctype="application/octet-stream"):
    return (200, content, ctype,
            [("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(filename))])


def handle(method, path, query=None, body=b"", content_type="", owner=""):
    """统一请求入口，返回 (status, payload, content_type, extra_headers)。

    chat_service 直接调用本函数承载 /api/product-audit/*，无需额外容器与端口。
    """
    qs = query or {}
    try:
        if method == "GET":
            if path == "/api/product-audit/info":
                return (200, {
                    "ok": True,
                    "agent": prompt.default_product_audit_agent(
                        (load_config().get("agents") or {}).get("product_audit")),
                    "dataset": data.meta(), "tools": engine.TOOL_CATALOG,
                    "skill": {"id": "product_audit", "name": "商品审核技能",
                              "steps": engine.TOOL_CATALOG},
                }, "application/json; charset=utf-8", [])
            if path == "/api/product-audit/sample":
                return _download_bytes(sample_excel(), "商品审核样例清单.xlsx")
            if path == "/api/product-audit/sample/maturity":
                bundle = Path(__file__).resolve().parent / "audit_data" / "maturity_test_100.xlsx"
                if bundle.exists():
                    return _download_bytes(bundle.read_bytes(), "商品审核SOP成熟度100条测试清单.xlsx")
                return _download_bytes(sample_excel(), "商品审核样例清单.xlsx")
            if path == "/api/product-audit/batches":
                return (200, {"items": _batch_list(owner, limit=1)},
                        "application/json; charset=utf-8", [])
            if path == "/api/product-audit/latest":
                b = latest_batch(owner)
                return (200, {"ok": True, "batch": b},
                        "application/json; charset=utf-8", [])
            bid = (qs.get("id") or [""])[0]
            batch = get_batch(bid, owner) if bid else None
            if not batch:
                return (404, {"error": "审核记录不存在或无权访问"}, "application/json; charset=utf-8", [])
            if path == "/api/product-audit/result":
                return (200, {"ok": True, "batch": batch},
                        "application/json; charset=utf-8", [])
            if path == "/api/product-audit/details":
                return _download_bytes(excel_details(batch), "商品审核明细_%s.xlsx" % bid)
            if path == "/api/product-audit/report":
                fmt = (qs.get("format") or ["md"])[0]
                if fmt == "html":
                    html = ("<!doctype html><html lang=zh><meta charset=utf-8><title>商品审核结果报告</title>"
                            "<style>body{font:14px/1.7 -apple-system,'Microsoft YaHei',sans-serif;max-width:960px;margin:32px auto;padding:0 20px;color:#1f2329}"
                            "table{border-collapse:collapse;width:100%}td,th{border:1px solid #e5e6eb;padding:6px 8px;text-align:left}"
                            "pre{background:#f7f8fa;padding:10px;border-radius:6px;white-space:pre-wrap}</style><body>"
                            + _md_to_html(markdown_report(batch)) + "</body></html>")
                    return _download_bytes(html.encode("utf-8"), "商品审核报告_%s.html" % bid,
                                           "text/html; charset=utf-8")
                return _download_bytes(markdown_report(batch).encode("utf-8"),
                                       "商品审核报告_%s.md" % bid, "text/markdown; charset=utf-8")
            return (404, {"error": "not found", "service": "product_audit"},
                    "application/json; charset=utf-8", [])

        if method == "POST":
            if len(body or b"") > MAX_UPLOAD:
                return (413, {"error": "文件过大，单次最多 %dMB" % (MAX_UPLOAD // 1048576)},
                        "application/json; charset=utf-8", [])
            if path == "/api/product-audit/run":
                if "multipart/form-data" in (content_type or ""):
                    filename, content = _parse_multipart(content_type, body)
                    if not filename or not content:
                        return (400, {"error": "未检测到上传文件"},
                                "application/json; charset=utf-8", [])
                    rows, err = read_rows(filename, content)
                    name = filename
                else:
                    try:
                        payload = json.loads(body or b"{}")
                    except Exception:
                        return (400, {"error": "invalid json"}, "application/json; charset=utf-8", [])
                    rows = payload.get("rows") or []
                    err = "" if isinstance(rows, list) else "rows 须为数组"
                    name = str(payload.get("name") or "JSON清单")
                if err:
                    return (400, {"error": err}, "application/json; charset=utf-8", [])
                if not rows:
                    return (400, {"error": "清单中没有可审核的商品行"},
                            "application/json; charset=utf-8", [])
                batch = run_batch(rows, name, owner=owner)
                return (200, {"ok": True, "id": batch["id"], "summary": batch["summary"],
                              "maturity": batch["maturity"],
                              "skill_trace": batch.get("skill_trace"),
                              "results": batch["results"][:20],
                              "total_results": len(batch["results"])},
                        "application/json; charset=utf-8", [])
            return (404, {"error": "not found", "service": "product_audit"},
                    "application/json; charset=utf-8", [])
        return (405, {"error": "method not allowed"}, "application/json; charset=utf-8", [])
    except Exception as e:
        return (500, {"error": str(e)[:200]}, "application/json; charset=utf-8", [])


class Handler(ServiceHandler):
    def _reply(self, result):
        code, payload, ctype, extra = result
        if isinstance(payload, (dict, list)):
            payload = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        elif isinstance(payload, str):
            payload = payload.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        self._reply(handle("GET", parsed.path, urllib.parse.parse_qs(parsed.query),
                           owner=self.headers.get("X-Auth-User", "")))

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        self._reply(handle("POST", parsed.path, {}, body,
                           self.headers.get("Content-Type") or "",
                           owner=self.headers.get("X-Auth-User", "")))


def _md_to_html(md):
    """轻量 Markdown 转 HTML（仅报告所需：标题、表格、列表、代码块）。"""
    import html as H
    out, in_code, in_table = [], False, False
    for line in md.splitlines():
        if line.startswith("```"):
            out.append("</pre>" if in_code else "<pre>")
            in_code = not in_code
            continue
        if in_code:
            out.append(H.escape(line))
            continue
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if all(set(c) <= set("-: ") for c in cells):
                continue
            if not in_table:
                out.append("<table>")
                in_table = True
                tag = "th"
            else:
                tag = "td"
            out.append("<tr>" + "".join("<%s>%s</%s>" % (tag, H.escape(c), tag) for c in cells) + "</tr>")
            continue
        if in_table:
            out.append("</table>")
            in_table = False
        if line.startswith("### "):
            out.append("<h3>%s</h3>" % H.escape(line[4:]))
        elif line.startswith("## "):
            out.append("<h2>%s</h2>" % H.escape(line[3:]))
        elif line.startswith("# "):
            out.append("<h1>%s</h1>" % H.escape(line[2:]))
        elif line.startswith("- "):
            out.append("<p>· %s</p>" % H.escape(line[2:]))
        elif re.match(r"^\d+\. ", line):
            out.append("<p>%s</p>" % H.escape(line))
        elif line.strip():
            out.append("<p>%s</p>" % H.escape(line))
    if in_table:
        out.append("</table>")
    if in_code:
        out.append("</pre>")
    return "\n".join(out)


if __name__ == "__main__":
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    data.get_book()
    port = SERVICE_PORTS["chat"] + 30
    print("product audit service on %s:%d" % (SERVICE_BIND, port))
    ThreadingHTTPServer((SERVICE_BIND, port), Handler).serve_forever()
