# -*- coding: utf-8 -*-
"""论文规范档案：内置通用规范、学校 Word 模板解析与成稿格式检查。

只依赖 python-docx / lxml（服务容器的 chat 服务已安装）。
解析结果用于人工确认后再绑定到项目，不把未识别字段伪装成学校要求。
"""
import io
import re
from collections import Counter
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

_CN_FONT_SIZES = {
    "初号": 42.0, "小初": 36.0, "一号": 26.0, "小一": 24.0,
    "二号": 22.0, "小二": 18.0, "三号": 16.0, "小三": 15.0,
    "四号": 14.0, "小四": 12.0, "五号": 10.5, "小五": 9.0,
    "六号": 7.5, "小六": 6.5, "七号": 5.5, "八号": 5.0,
}
_PART_DEFS = [
    ("abstract_cn", "中文摘要", ["摘要"], ["摘 要", "摘  要"]),
    ("keywords_cn", "中文关键词", ["关键词"], ["关键词"]),
    ("abstract_en", "英文摘要", ["Abstract"], ["abstract"]),
    ("keywords_en", "英文关键词", ["Keywords"], ["keywords"]),
    ("toc", "目录", ["目录"], ["目 录", "目  录"]),
    ("references", "参考文献", ["参考文献"], ["参考文献"]),
    ("acknowledgements", "致谢", ["致谢"], ["致 谢", "致  谢"]),
    ("appendix", "附录", ["附录"], ["附录"]),
    ("originality", "原创性声明", ["原创性声明"], ["原创性声明"]),
]


def _builtin_required():
    return [
        {"key": "abstract_cn", "label": "中文摘要", "keywords": ["摘要"]},
        {"key": "keywords_cn", "label": "中文关键词", "keywords": ["关键词"]},
        {"key": "abstract_en", "label": "英文摘要", "keywords": ["Abstract"]},
        {"key": "keywords_en", "label": "英文关键词", "keywords": ["Keywords"]},
        {"key": "references", "label": "参考文献", "keywords": ["参考文献"]},
        {"key": "acknowledgements", "label": "致谢", "keywords": ["致谢"]},
    ]


def builtin_template():
    """国内本科论文通用规范（非任何学校官方模板）。"""
    return {
        "id": 0,
        "builtin": True,
        "name": "国内本科毕业论文通用规范",
        "source_type": "general",
        "school": "",
        "college": "",
        "template_year": "",
        "doc_type": "通用",
        "description": "常见本科论文结构、写作与引用规范，不写死具体学校的封面、字体字号和页边距。",
        "page": {
            "size": "A4", "width_cm": 21.0, "height_cm": 29.7,
            "margins_cm": {"top": 2.5, "bottom": 2.5, "left": 2.5, "right": 2.5},
            "note": "通用建议值，实际以学校模板为准",
            "page_number": {"front": "", "body": ""},
        },
        "body": {
            "font_cn": "宋体", "font_en": "Times New Roman", "size_pt": 12.0,
            "line_spacing_pt": 20.0, "line_spacing_multiple": None,
            "first_line_indent_chars": 2.0, "alignment": "both",
        },
        "headings": {
            "max_level": 4,
            "levels": [
                {"level": 1, "font_cn": "黑体", "size_pt": 15.0, "bold": True, "alignment": "center"},
                {"level": 2, "font_cn": "黑体", "size_pt": 14.0, "bold": True, "alignment": "left"},
                {"level": 3, "font_cn": "黑体", "size_pt": 12.0, "bold": True, "alignment": "left"},
                {"level": 4, "font_cn": "黑体", "size_pt": 10.5, "bold": True, "alignment": "left"},
            ],
        },
        "required_parts": _builtin_required(),
        "keywords": {"min": 3, "max": 5},
        "references": {
            "min_count": 10, "foreign_min": 0,
            "style": "GB/T 7714 顺序编码制（建议）", "citation_superscript": True,
            "font_cn": "五号", "size_pt": 10.5,
        },
        "captions": {
            "figure": {"prefix": "图", "pattern": "图{chapter}.{index}", "position": "below",
                       "font_cn": "楷体", "size_pt": 12.0},
            "table": {"prefix": "表", "pattern": "表{chapter}.{index}", "position": "above",
                      "font_cn": "楷体", "size_pt": 12.0},
        },
        "stage_requirements": {
            "task_book": {"sections": []},
            "opening": {"sections": [], "refs_min": 10, "refs_foreign_min": 0},
            "thesis": {"min_words": 0},
        },
        "extra_requirements": [],
        "notes": [
            "内置通用规范是常见写作与结构建议，不是任何学校的官方模板。",
            "学校具体封面、字体字号、页边距、页码和阶段表格以你上传并确认的模板为准。",
        ],
        "parse_status": {},
        "unparsed_fields": [],
    }


def _clean(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def _align_value(para):
    a = para.alignment
    if a is None and para.style is not None:
        a = para.style.paragraph_format.alignment if para.style.paragraph_format else None
    if a == WD_ALIGN_PARAGRAPH.CENTER:
        return "center"
    if a == WD_ALIGN_PARAGRAPH.RIGHT:
        return "right"
    if a in (WD_ALIGN_PARAGRAPH.JUSTIFY, WD_ALIGN_PARAGRAPH.DISTRIBUTE):
        return "both"
    if a == WD_ALIGN_PARAGRAPH.LEFT:
        return "left"
    return ""


def _style_east_asia(style):
    try:
        rPr = style.element.rPr
        if rPr is not None and rPr.rFonts is not None:
            return rPr.rFonts.get(qn("w:eastAsia")) or ""
    except Exception:
        pass
    return ""


def _run_font(run, para, doc):
    rPr = run._element.rPr
    cn = ""
    if rPr is not None and rPr.rFonts is not None:
        cn = rPr.rFonts.get(qn("w:eastAsia")) or ""
    if not cn:
        cn = _style_east_asia(para.style) if para.style is not None else ""
    if not cn:
        cn = run.font.name or ""
    if not cn:
        try:
            cn = _style_east_asia(doc.styles["Normal"])
        except Exception:
            cn = ""
    en = run.font.name or ""
    size = run.font.size.pt if run.font.size else None
    if size is None and para.style is not None and para.style.font.size:
        size = para.style.font.size.pt
    if size is None:
        try:
            size = doc.styles["Normal"].font.size.pt if doc.styles["Normal"].font.size else None
        except Exception:
            size = None
    bold = run.font.bold
    if bold is None and para.style is not None:
        bold = para.style.font.bold
    color = ""
    try:
        if run.font.color is not None and run.font.color.rgb is not None:
            color = str(run.font.color.rgb).upper()
    except Exception:
        color = ""
    return {"cn": cn, "en": en, "size": size, "bold": bool(bold), "color": color}


def _para_meta(para, doc):
    text = _clean(para.text)
    runs = []
    for r in para.runs:
        t = r.text or ""
        if not t.strip():
            continue
        info = _run_font(r, para, doc)
        info["text"] = t
        try:
            info["superscript"] = bool(r.font.superscript)
        except Exception:
            info["superscript"] = False
        runs.append(info)
    first = runs[0] if runs else {"cn": "", "en": "", "size": None, "bold": False, "color": "", "superscript": False}
    ind_chars = None
    try:
        pPr = para._p.pPr
        if pPr is not None and pPr.ind is not None:
            v = pPr.ind.get(qn("w:firstLineChars"))
            if v is not None:
                ind_chars = float(v) / 100.0
    except Exception:
        pass
    if ind_chars is None:
        try:
            fi = para.paragraph_format.first_line_indent
            if fi is not None and first.get("size"):
                ind_chars = round(fi.pt / first["size"], 1)
        except Exception:
            pass
    line_pt, line_mult = None, None
    try:
        ls = para.paragraph_format.line_spacing
        if ls is not None:
            if hasattr(ls, "pt"):
                line_pt = round(float(ls.pt), 2)
            else:
                line_mult = round(float(ls), 2)
    except Exception:
        pass
    has_drawing = False
    try:
        has_drawing = bool(para._p.findall(".//" + qn("w:drawing")) or para._p.findall(".//" + qn("w:pict")))
    except Exception:
        pass
    return {
        "text": text, "style": para.style.name if para.style is not None else "",
        "runs": runs, "cn": first.get("cn", ""), "en": first.get("en", ""),
        "size": first.get("size"), "bold": bool(first.get("bold")),
        "color": first.get("color", ""), "alignment": _align_value(para),
        "indent_chars": ind_chars, "line_pt": line_pt, "line_mult": line_mult,
        "has_drawing": has_drawing,
    }


def _iter_body(doc):
    """按正文顺序产出 paragraph / table / paragraph 记录。"""
    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            yield "p", _para_meta(Paragraph(child, doc), doc)
        elif child.tag == qn("w:tbl"):
            tbl = Table(child, doc)
            cells = []
            for row in tbl.rows:
                row_cells = []
                seen = set()
                for c in row.cells:
                    if id(c._tc) in seen:
                        continue
                    seen.add(id(c._tc))
                    p_metas = []
                    for p in c.paragraphs:
                        t = _clean(p.text)
                        if t:
                            p_metas.append(_para_meta(p, doc))
                    row_cells.append({"text": " / ".join(x["text"] for x in p_metas), "paragraphs": p_metas})
                cells.append(row_cells)
            yield "tbl", {"rows": cells}


def _mode(vals):
    vals = [v for v in vals if v not in (None, "")]
    if not vals:
        return None
    return Counter(vals).most_common(1)[0][0]


def _page_num_format(section):
    fmt, start = "", None
    try:
        sectPr = section._sectPr
        pg = sectPr.find(qn("w:pgNumType"))
        if pg is not None:
            fmt = pg.get(qn("w:fmt")) or ""
            start = pg.get(qn("w:start"))
    except Exception:
        pass
    return fmt, start


def _extract_pages(doc):
    sections = []
    for i, s in enumerate(doc.sections):
        fmt, start = _page_num_format(s)
        footer_text = ""
        try:
            footer_text = " ".join(p.text.strip() for p in s.footer.paragraphs if p.text.strip())
        except Exception:
            pass
        if not fmt and re.search(r"[ⅠⅡⅢⅣⅤⅥ]+", footer_text):
            fmt = "upperRoman"
        sections.append({
            "index": i, "width_cm": round(s.page_width.cm, 2), "height_cm": round(s.page_height.cm, 2),
            "margins_cm": {
                "top": round(s.top_margin.cm, 2), "bottom": round(s.bottom_margin.cm, 2),
                "left": round(s.left_margin.cm, 2), "right": round(s.right_margin.cm, 2),
            },
            "header_cm": round(s.header_distance.cm, 2), "footer_cm": round(s.footer_distance.cm, 2),
            "page_format": fmt, "page_start": start, "footer_text": footer_text[:60],
        })
    if not sections:
        return {"size": "", "width_cm": 21.0, "height_cm": 29.7,
                "margins_cm": {"top": 2.5, "bottom": 2.5, "left": 2.5, "right": 2.5},
                "sections": [], "page_number": {"front": "", "body": ""}}
    main = sections[0]
    for sec in sections:
        if sec["index"] not in (1, 2):
            main = sec
            break
    front = next((s["page_format"] for s in sections if "roman" in (s["page_format"] or "").lower()), "")
    body = next((s["page_format"] for s in sections if s["page_format"] and "roman" not in s["page_format"].lower()), "decimal")
    return {
        "size": "A4" if abs(main["width_cm"] - 21.0) < 0.8 and abs(main["height_cm"] - 29.7) < 0.8 else "自定义",
        "width_cm": main["width_cm"], "height_cm": main["height_cm"],
        "margins_cm": main["margins_cm"],
        "header_cm": main["header_cm"], "footer_cm": main["footer_cm"],
        "sections": sections,
        "page_number": {"front": front, "body": body},
    }


def _heading_level(text, style_name):
    s = _clean(text)
    style = str(style_name or "")
    m = re.search(r"(?:Heading|标题)\s*([1-4])", style, flags=re.I)
    if m:
        return int(m.group(1)), "style"
    if len(s) > 90 or s.startswith(("（", "(", "图", "表", "[", "［")):
        return 0, ""
    m = re.match(r"^第\s*[一二三四五六七八九十百\d]+\s*章", s)
    if m:
        return 1, "numbering"
    m = re.match(r"^(\d+(?:\.\d+){0,3})(?:[、\.]?\s*)(\S.*)$", s)
    if m:
        nums = m.group(1).split(".")
        rest = m.group(2)
        if rest.startswith(("年", "月", "日", "%", "元", "个", "篇", "字", "页")):
            return 0, ""
        return len(nums), "numbering"
    return 0, ""


def _heading_props(records):
    by_level = {}
    for r in records:
        lv, source = _heading_level(r["text"], r.get("style"))
        if not lv or lv > 4:
            continue
        # 过滤正文中以数字开头的长句/列表
        if len(r["text"]) > 85:
            continue
        if source == "numbering":
            font_cn = r.get("cn") or ""
            size = r.get("size") or 0
            if not r.get("bold") and "黑体" not in font_cn and size < 12:
                continue
        by_level.setdefault(lv, []).append(r)
    levels = []
    for lv in sorted(by_level):
        rows = by_level[lv]
        size = _mode([r.get("size") for r in rows])
        font = _mode([r.get("cn") for r in rows])
        align = _mode([r.get("alignment") for r in rows])
        bold = _mode([r.get("bold") for r in rows])
        levels.append({"level": lv, "font_cn": font or "", "size_pt": size, "bold": bool(bold),
                       "alignment": align or "", "samples": len(rows)})
    return levels


def _size_from_text(text):
    m = re.search(r"(一级|二级|三级|四级)标题[^。；\n]{0,24}?(小?[一二三四五六]号)", text or "")
    return m.groups() if m else None


_LEVEL_MAP = {"一": 1, "二": 2, "三": 3, "四": 4}


def _enrich_from_guidance(levels, full_text):
    for m in re.finditer(r"(一级|二级|三级|四级)标题[^。；\n]{0,30}?(小?[一二三四五六]号)", full_text or ""):
        lv = _LEVEL_MAP.get(m.group(1)[0])
        size = _CN_FONT_SIZES.get(m.group(2))
        if not lv or not size:
            continue
        found = next((x for x in levels if x["level"] == lv), None)
        if not found:
            found = {"level": lv, "font_cn": "", "size_pt": None, "bold": True, "alignment": "", "samples": 0}
            levels.append(found)
        if found.get("size_pt") in (None, 0):
            found["size_pt"] = size
        if not found.get("font_cn") and "黑体" in full_text[:m.end() + 30]:
            found["font_cn"] = "黑体"
        if "居中" in full_text[m.end():m.end() + 30]:
            found["alignment"] = "center"
    levels.sort(key=lambda x: x["level"])
    return levels


def _extract_parts(all_text, paragraphs, raw_xml=""):
    found = []
    for key, label, kws, _ in _PART_DEFS:
        hit_pos = None
        for i, r in enumerate(paragraphs):
            t = _clean(r["text"])
            if not t:
                continue
            compact = t.replace(" ", "")
            matched = False
            for kw in kws:
                if len(kw) <= 4:
                    if compact == kw or compact.startswith(kw + "：") or compact.startswith(kw + ":"):
                        matched = True
                        break
                elif kw.lower() in t.lower() and len(t) <= 60:
                    matched = True
                    break
            if matched:
                hit_pos = i
                break
        if key == "toc" and hit_pos is None:
            if re.search(r"<\w*instrText[^>]*>\s*TOC\b", raw_xml or "", flags=re.I) or "目录" in all_text[:2000]:
                hit_pos = 0
        if key == "appendix" and hit_pos is None:
            continue
        if hit_pos is not None:
            found.append((hit_pos, {"key": key, "label": label, "keywords": kws[:2] or [label]}))
    found.sort(key=lambda x: x[0])
    return [x[1] for x in found]


def _extract_captions(records, full_text):
    out = {}
    for typ, prefix in (("figure", "图"), ("table", "表")):
        cands = []
        for i, (kind, rec) in enumerate(records):
            if kind != "p":
                continue
            t = _clean(rec["text"])
            m = re.match(r"^" + prefix + r"\s*(\d+(?:[\-\.]\d+)*)\s*(.*)$", t)
            if not m:
                continue
            if len(t) > 120:
                continue
            num = m.group(1)
            parts = re.split(r"[\-\.]", num)
            pat = prefix + ("{chapter}.{index}" if len(parts) >= 2 else "{index}")
            if len(parts) >= 3:
                pat = prefix + "{chapter}.{section}.{index}"
            # 位置：图题下 / 表题上；从相邻元素推断
            pos = ""
            if typ == "figure":
                if i > 0 and records[i - 1][0] == "p" and records[i - 1][1].get("has_drawing"):
                    pos = "below"
                elif i + 1 < len(records) and records[i + 1][0] == "p" and records[i + 1][1].get("has_drawing"):
                    pos = "above"
            else:
                if i + 1 < len(records) and records[i + 1][0] == "tbl":
                    pos = "above"
                elif i > 0 and records[i - 1][0] == "tbl":
                    pos = "below"
            cands.append((rec, pat, pos, len(parts)))
        if not cands:
            # 从说明文字推断格式
            m = re.search(prefix + r"\s*(\d+)[\.\-](\d+)", full_text or "")
            if m:
                pat = prefix + ("{chapter}.{index}" if "." in m.group(0) else "{chapter}-{index}")
                align = "center"
                txt = ""
                if "置于图下方" in full_text:
                    pass
                out[typ] = {"prefix": prefix, "pattern": pat, "position": "", "font_cn": "楷体" if "楷体" in full_text else "",
                            "size_pt": None, "alignment": align, "detected": False}
                continue
            continue
        rec, pat, pos, _ = cands[0]
        if not pos:
            if typ == "figure" and ("置于图下方" in full_text or "图下" in full_text):
                pos = "below"
            elif typ == "table" and ("置于表上方" in full_text or "表上" in full_text):
                pos = "above"
        out[typ] = {
            "prefix": prefix, "pattern": pat, "position": pos or ("below" if typ == "figure" else "above"),
            "font_cn": rec.get("cn") or "", "size_pt": rec.get("size"),
            "alignment": rec.get("alignment") or "center", "detected": True,
        }
    return out


def _extract_style_metrics(records, full_text):
    all_p = [r for r in records if r.get("text")]
    body_rows = []
    for r in all_p:
        t = r["text"]
        if len(t) < 24:
            continue
        if _heading_level(t, r.get("style"))[0]:
            continue
        if re.match(r"^(图|表)\s*\d+", t) or re.match(r"^\[\d+\]", t):
            continue
        if r.get("color") in ("FF0000", "C00000") or t.startswith(("（", "(")) and len(t) < 160:
            continue
        if "一、" in t[:3] or "二、" in t[:3]:
            # 任务书/开题表格栏目说明仍可作为正文样式参考，不过滤
            pass
        body_rows.append(r)
    if not body_rows:
        body_rows = [r for r in all_p if len(r["text"]) >= 12]
    font_cn = _mode([r.get("cn") for r in body_rows]) or ""
    font_en = _mode([r.get("en") for r in body_rows]) or ""
    if re.search(r"Times\s*New\s*Roman|新罗马", full_text or "", flags=re.I):
        font_en = "Times New Roman"
    elif font_en == font_cn:
        font_en = ""
    size = _mode([r.get("size") for r in body_rows])
    line_pt = _mode([r.get("line_pt") for r in body_rows])
    line_mult = _mode([r.get("line_mult") for r in body_rows])
    indent = _mode([r.get("indent_chars") for r in body_rows])
    align = _mode([r.get("alignment") for r in body_rows]) or ""
    # 说明文字补充（部分模板正文样式只在说明中写明）
    m = re.search(r"正文使用(.{1,12}?)(小?[一二三四五六]号)字", full_text or "")
    if m:
        font_cn = font_cn or ("宋体" if "宋体" in m.group(1) else m.group(1))
        size = size or _CN_FONT_SIZES.get(m.group(2))
    m = re.search(r"行距\s*(\d+(?:\.\d+)?)\s*磅", full_text or "")
    if m and not line_pt:
        line_pt = float(m.group(1))
    m = re.search(r"(\d+(?:\.\d+)?)\s*倍行距", full_text or "")
    if m and not line_pt and not line_mult:
        line_mult = float(m.group(1))
    if indent is None:
        if "空2字符" in (full_text or "") or "空两字符" in (full_text or "") or "缩进2字符" in (full_text or ""):
            indent = 2.0
    return {
        "font_cn": font_cn, "font_en": font_en, "size_pt": size,
        "line_spacing_pt": line_pt, "line_spacing_multiple": line_mult,
        "first_line_indent_chars": indent, "alignment": align,
    }


def _extract_instruction_notes(records, full_text):
    notes = []
    for r in records:
        if not r.get("text"):
            continue
        t = r["text"]
        red = r.get("color") in ("FF0000", "C00000")
        warn = any(x in t for x in ("填写", "打印时删除", "不要", "不得", "必须", "注意", "要求"))
        parenthetical = t.startswith(("（", "(")) and any(x in t for x in ("标题", "字体", "字号", "行距", "页码", "图", "表", "摘要", "关键词", "参考文献", "打印", "页"))
        if red or (parenthetical and warn):
            s = _clean(t)
            if s and s not in notes and len(s) <= 320:
                notes.append(s)
    # 开题报告等模板把说明写进表格长段落，抽取明确的短句提示
    for pat in (
        r"需调整为[^。\n]{0,140}", r"注意参考文献[^。\n]{0,100}", r"打印时删除[^。\n]{0,80}",
        r"图片不要[^。\n]{0,80}", r"不要留[^。\n]{0,80}", r"本部分内容不少于[^。\n]{0,40}",
        r"不少于[^。\n]{0,20}字[^。\n]{0,30}", r"必须附[^。\n]{0,40}", r"底部不要[^。\n]{0,60}",
    ):
        for m in re.finditer(pat, full_text or ""):
            s = _clean(m.group(0))
            if s and s not in notes and len(s) <= 200:
                notes.append(s)
    return notes[:30]


def _extract_targets(full_text):
    """从模板说明文字中提取可量化的要求。"""
    out = {}
    m = re.search(r"关键词(?:为|：|:)?\s*(\d+)\s*[～~\-—至到]+\s*(\d+)\s*个", full_text or "")
    if m:
        out["keywords"] = {"min": int(m.group(1)), "max": int(m.group(2))}
    refs = {}
    m = re.search(r"参考文献[^。；\n]{0,40}?不少于\s*(\d+)\s*篇", full_text or "")
    if m:
        refs["min_count"] = int(m.group(1))
    m = re.search(r"(?:至少|不少于)\s*(\d+)\s*篇外文", full_text or "") or re.search(r"外文[^。；\n]{0,12}?(\d+)\s*篇", full_text or "")
    if m:
        refs["foreign_min"] = int(m.group(1))
    if refs:
        out["references"] = refs
    m = re.search(r"(\d+)\s*字起", full_text or "") or re.search(r"不少于\s*(\d+)\s*字", full_text or "")
    if m and ("论文" in full_text or "字数" in full_text or "字起" in full_text):
        out["min_words"] = int(m.group(1))
    m = re.search(r"页码\s*(\d+)\s*\+", full_text or "")
    if m:
        out["min_pages"] = int(m.group(1))
    return out


def _stage_sections_from_text(text, doc_type):
    """从开题报告/任务书中提取各节标题与最小字数。"""
    sections = []
    if doc_type == "opening":
        defs = [
            ("research_status", "本课题国内外研究动态及意义", ["国内外研究动态", "研究动态及意义", "选题背景", "研究意义"]),
            ("research_content", "研究内容、拟解决的主要问题", ["研究内容", "拟解决的主要问题"]),
            ("methods", "研究方法、步骤及措施", ["研究方法", "步骤及措施", "技术路线"]),
            ("references", "主要参考文献", ["主要参考文献", "参考文献"]),
        ]
    elif doc_type == "task_book":
        defs = [
            ("main_content", "主要内容", ["主要内容"]),
            ("basic_requirements", "基本要求", ["基本要求"]),
            ("schedule", "进度与应完成的工作", ["进度", "应完成的工作"]),
            ("references", "主要参考文献", ["主要参考文献", "参考文献"]),
        ]
    else:
        return sections
    flat = _clean(text)
    for key, title, kws in defs:
        idx = -1
        for kw in kws:
            idx = flat.find(kw)
            if idx >= 0:
                break
        if idx < 0:
            continue
        near = flat[idx:idx + 180]
        sec = {"key": key, "title": title, "keywords": kws, "min_words": 0, "require_figure": False}
        m = re.search(r"不少于\s*(\d+)\s*字", near) or re.search(r"(\d+)\s*字", near)
        if m:
            sec["min_words"] = int(m.group(1))
        if "结构图" in near or "系统总体结构图" in near:
            sec["require_figure"] = True
        sections.append(sec)
    return sections


def _extract_meta_fields(records):
    labels = []
    want = ("学号", "学生姓名", "学院", "专业班级", "专业", "指导教师", "职称", "设计（论文）题目", "论文题目", "课题名称")
    for kind, rec in records:
        if kind != "tbl":
            continue
        for row in rec["rows"]:
            for cell in row:
                t = _clean(cell.get("text"))
                for w in want:
                    if t.startswith(w) and w not in labels:
                        labels.append(w)
    return labels


def parse_docx_template(raw, filename="模板.docx"):
    """解析 .docx 模板，返回可编辑的规范草稿（不保存）。"""
    doc = Document(io.BytesIO(raw))
    records = list(_iter_body(doc))
    paras = [rec for k, rec in records if k == "p"]
    all_text = "\n".join(r["text"] for r in paras if r["text"])
    # 表格文本也进入全文
    for k, rec in records:
        if k == "tbl":
            for row in rec["rows"]:
                all_text += "\n" + " | ".join(c["text"] for c in row if c["text"])
    raw_xml = ""
    try:
        import zipfile
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if "word/document.xml" in z.namelist():
                raw_xml = z.read("word/document.xml").decode("utf-8", "ignore")
    except Exception:
        pass
    name = Path(filename).stem
    stage_text = all_text[:1200]
    if "开题报告" in name or "开题报告" in stage_text:
        doc_type = "opening"
    elif "任务书" in name or "任务书" in stage_text:
        doc_type = "task_book"
    else:
        doc_type = "thesis"
    school = ""
    m = re.search(r"([\u4e00-\u9fff]{2,14}(?:大学|学院))", all_text[:600])
    if m:
        school = m.group(1)
    year = ""
    m = re.search(r"(20\d{2})\s*届", all_text[:600] + " " + name)
    if m:
        year = m.group(1) + "届"
    page = _extract_pages(doc)
    levels = _heading_props(paras + [p for k, rec in records if k == "tbl" for row in rec["rows"] for c in row for p in c["paragraphs"]])
    levels = _enrich_from_guidance(levels, all_text)
    body = _extract_style_metrics(paras + [p for k, rec in records if k == "tbl" for row in rec["rows"] for c in row for p in c["paragraphs"]], all_text)
    captions = _extract_captions(records, all_text)
    if doc_type == "thesis":
        parts = _extract_parts(all_text, paras, raw_xml) or _builtin_required()
    else:
        parts = []
    targets = _extract_targets(all_text)
    keywords = targets.get("keywords") or {"min": 3, "max": 5}
    refs = targets.get("references") or {}
    # 参考文献字体
    ref_rows = [r for r in paras if re.match(r"^\[\d+\]", r.get("text", ""))]
    ref_font = _mode([r.get("cn") for r in ref_rows]) or ""
    ref_size = _mode([r.get("size") for r in ref_rows])
    sup = False
    cite_runs = 0
    for r in paras:
        for run in r.get("runs", []):
            if re.search(r"\[\d+(?:\s*[-,–]\s*\d+)*\]", run.get("text", "")):
                cite_runs += 1
                if run.get("superscript"):
                    sup = True
    if "上标" in all_text and cite_runs:
        sup = True
    stage_req = {"task_book": {"sections": []}, "opening": {"sections": [], "refs_min": 0, "refs_foreign_min": 0}, "thesis": {}}
    sections = _stage_sections_from_text(all_text, doc_type)
    if doc_type == "opening":
        stage_req["opening"]["sections"] = sections
        stage_req["opening"]["refs_min"] = refs.get("min_count") or (15 if "参考文献" in all_text else 0)
        stage_req["opening"]["refs_foreign_min"] = refs.get("foreign_min") or 0
    elif doc_type == "task_book":
        stage_req["task_book"]["sections"] = sections
    if doc_type == "thesis" and targets.get("min_words"):
        stage_req["thesis"]["min_words"] = targets["min_words"]
    if doc_type == "thesis" and targets.get("min_pages"):
        stage_req["thesis"]["min_pages"] = targets["min_pages"]
    extra = []
    for pat, label in (
        (r"参考文献[^。；\n]{0,12}?(\d+)\s*\+", "参考文献不少于 {n} 篇"),
    ):
        m = re.search(pat, all_text)
        if m:
            extra.append(label.format(n=m.group(1)))
    if "避免" in all_text and ("随机森林" in all_text or "逻辑回归" in all_text or "决策树" in all_text):
        extra.append("选题/方法避免要求：" + all_text[all_text.find("避免"):all_text.find("避免") + 100])
    notes = _extract_instruction_notes(paras, all_text)
    profile = {
        "name": name[:80],
        "source_type": "school",
        "school": school,
        "college": "",
        "template_year": year,
        "doc_type": {"thesis": "论文正文", "opening": "开题报告", "task_book": "任务书"}.get(doc_type, "论文正文"),
        "description": "从上传模板解析，请核对标为「待确认/未识别」的字段后再保存。",
        "page": page,
        "body": body,
        "headings": {"max_level": max([x["level"] for x in levels] or [4]), "levels": levels},
        "required_parts": parts,
        "keywords": keywords,
        "references": {
            "min_count": refs.get("min_count") or 0,
            "foreign_min": refs.get("foreign_min") or 0,
            "style": "GB/T 7714 顺序编码制" if "顺序编码" in all_text or "[J]" in all_text else "文末尾注/顺序编码",
            "citation_superscript": bool(sup if cite_runs else ("上标" in all_text)),
            "font_cn": ref_font, "size_pt": ref_size,
        },
        "captions": captions or {},
        "stage_requirements": stage_req,
        "extra_requirements": extra,
        "notes": notes,
        "meta_fields": _extract_meta_fields(records),
        "source_file": filename,
        "parse_status": {
            "page": bool(page.get("sections")),
            "body": bool(body.get("font_cn") or body.get("size_pt")),
            "headings": bool(levels),
            "required_parts": bool(parts),
            "captions": bool(captions),
            "stage_sections": bool(sections),
        },
    }
    unparsed = []
    if not profile["page"].get("sections"):
        unparsed.append("页面与分节")
    if not body.get("size_pt"):
        unparsed.append("正文字号")
    if not levels:
        unparsed.append("标题层级样式")
    if not captions:
        unparsed.append("图表题注格式")
    if not refs:
        unparsed.append("参考文献数量/外文比例")
    if doc_type in ("opening", "task_book") and not sections:
        unparsed.append("阶段栏目结构")
    profile["unparsed_fields"] = unparsed
    return profile


def _doc_text(doc):
    parts = []
    for p in doc.paragraphs:
        if p.text.strip():
            parts.append(_clean(p.text))
    for tbl in doc.tables:
        for row in tbl.rows:
            seen = set()
            cells = []
            for c in row.cells:
                if id(c._tc) in seen:
                    continue
                seen.add(id(c._tc))
                t = _clean(c.text)
                if t:
                    cells.append(t)
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def inspect_docx_format(raw, filename="成稿.docx"):
    """检查上传/导出的 Word 成稿，返回可测量的格式指标。"""
    doc = Document(io.BytesIO(raw))
    records = list(_iter_body(doc))
    paras = [rec for k, rec in records if k == "p"]
    cell_paras = [p for k, rec in records if k == "tbl" for row in rec["rows"] for c in row for p in c["paragraphs"]]
    all_p = paras + cell_paras
    text = _doc_text(doc)
    page = _extract_pages(doc)
    body_metrics = _extract_style_metrics(cell_paras + paras, text)
    levels = _enrich_from_guidance(_heading_props(all_p), text)
    captions = _extract_captions(records, text)
    # 引用上标比例
    cite_total, cite_sup = 0, 0
    for r in all_p:
        for run in r.get("runs", []):
            if re.search(r"\[\d+(?:\s*[-,–]\s*\d+)*\]", run.get("text", "")):
                cite_total += 1
                if run.get("superscript"):
                    cite_sup += 1
    refs = [r["text"] for r in all_p if re.match(r"^\[\d+\]", r.get("text", ""))]
    # 关键词
    kw = ""
    m = re.search(r"关键词\s*[：:]\s*([^\n]{1,120})", text)
    if m:
        kw = m.group(1)
    kw_count = len([x for x in re.split(r"[;；,，\s]+", kw) if x.strip()]) if kw else 0
    headings_used = {}
    for r in all_p:
        lv, _ = _heading_level(r["text"], r.get("style"))
        if lv:
            headings_used[str(lv)] = {"font_cn": r.get("cn", ""), "size_pt": r.get("size"), "bold": r.get("bold")}
    return {
        "filename": filename,
        "page": page,
        "body": body_metrics,
        "headings": levels,
        "headings_used": headings_used,
        "captions": captions,
        "text": text,
        "word_count": len(re.findall(r"[\u4e00-\u9fff]", text)) + len(re.findall(r"[A-Za-z0-9]+", text)),
        "refs_count": len(refs),
        "keywords_count": kw_count,
        "citation_total": cite_total,
        "citation_superscript": cite_sup,
        "has_toc": "目录" in text[:3000],
    }