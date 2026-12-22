# -*- coding: utf-8 -*-
"""商品导入解析与校验（规格 027 / 029）。

职责：
- 严格读取第一张工作表（6 个基础固定列 + 7 个来源保留列，支持图片与字段别名）
- 行级字段、属性、图片校验
- Excel 嵌入图片锚点识别与匹配结果
- 构建预检响应 / 确认导入的落库 payload

本模块不直接写数据库/磁盘；确认导入的图片上传与事务由 services/product_service.py
与 db.py 完成。
"""
import base64
import binascii
import hashlib
import posixpath
import re
import zipfile
from io import BytesIO
from xml.etree import ElementTree as ET

from openpyxl import load_workbook

TEMPLATE_VERSION = "PRODUCT_IMPORT_V1"
MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_IMAGE_SIZE = 5 * 1024 * 1024
MAX_ROWS = 5000

BASE_HEADERS = ["商品编码", "商品名称", "品牌", "类目", "标题", "商品图片"]
SOURCE_HEADERS = ["系统SPU", "商品ID", "商品来源", "供应商", "供应商SKU", "上游SPU", "上游SKU"]
# 导入列名 → (DB 字段, 最大长度)
SOURCE_FIELD_SPECS = {
    "系统SPU": ("system_spu", 64),
    "商品ID": ("source_product_id", 64),
    "商品来源": ("source", 64),
    "供应商": ("supplier", 255),
    "供应商SKU": ("supplier_sku", 128),
    "上游SPU": ("upstream_spu", 128),
    "上游SKU": ("upstream_sku", 128),
}
LEGACY_ATTR_HEADER = "属性"
CANONICAL_HEADERS = BASE_HEADERS + SOURCE_HEADERS + [LEGACY_ATTR_HEADER]
HEADER_ALIASES = {
    "商品编码": "商品编码",
    "系统SKU": "商品编码",
    "商品名称": "商品名称",
    "品牌": "品牌",
    "类目": "类目",
    "标题": "标题",
    "商品图片": "商品图片",
    "图片链接": "商品图片",
    "主图": "商品图片",
    "图片": "商品图片",
    "属性": LEGACY_ATTR_HEADER,
    "系统SPU": "系统SPU",
    "商品ID": "商品ID",
    "商品来源": "商品来源",
    "供应商": "供应商",
    "供应商SKU": "供应商SKU",
    "供应商SKU编码": "供应商SKU",
    "上游SPU": "上游SPU",
    "上游SKU": "上游SKU",
}
IMAGE_EXT_BY_MIME = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
}
IMAGE_EXT_BY_FORMAT = {
    "jpeg": ".jpg", "jpg": ".jpg", "png": ".png", "webp": ".webp", "gif": ".gif",
}


def _cell_text(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return str(value).strip()
    return str(value).strip()


def _basename(name):
    s = str(name or "").replace("\\", "/")
    return s.rsplit("/", 1)[-1] or "image"


def _sniff_image_ext(data):
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return ""


def _validate_image_bytes(data, ext_hint="", label="图片"):
    """校验图片格式与大小，返回 (ext, error)。"""
    if not data:
        return "", "%s内容为空" % label
    if len(data) > MAX_IMAGE_SIZE:
        return "", "%s超过 5MB" % label
    ext = (ext_hint or "").lower().strip()
    if ext == ".jpeg":
        ext = ".jpg"
    if ext and ext not in (".jpg", ".png", ".webp", ".gif"):
        ext = ""
    sniff = _sniff_image_ext(data)
    if not ext:
        if not sniff:
            return "", "%s格式不支持（仅支持 jpg/jpeg/png/webp/gif）" % label
        ext = sniff
    elif sniff and sniff != ext:
        return "", "%s实际格式与文件名不一致" % label
    if ext not in (".jpg", ".png", ".webp", ".gif"):
        return "", "%s格式不支持（仅支持 jpg/jpeg/png/webp/gif）" % label
    return ext, ""


def _parse_data_url(text):
    m = re.match(r"^data:([^;,]+);base64,(.*)$", text, flags=re.S | re.I)
    if not m:
        return None, "data URL 格式不正确"
    mime = m.group(1).strip().lower()
    ext = IMAGE_EXT_BY_MIME.get(mime)
    if not ext:
        return None, "data URL 不支持的图片类型：%s" % mime
    raw_b64 = re.sub(r"\s+", "", m.group(2))
    try:
        data = base64.b64decode(raw_b64, validate=True)
    except (binascii.Error, ValueError):
        return None, "data URL base64 内容无效"
    ext2, err = _validate_image_bytes(data, ext, "data URL 图片")
    if err:
        return None, err
    return {"data": data, "ext": ext2, "mime": "image/jpeg" if ext2 == ".jpg" else
            {"image/png": "image/png", "image/webp": "image/webp", "image/gif": "image/gif"}.get(
                mime, "image/jpeg")}, ""


def _split_attr_segments(text):
    """把属性列拆成属性片段：支持分号、换行、逗号、顿号、竖线及空格分隔。"""
    tokens = re.split(r"([;；\r\n,，、|]+)", str(text or ""))
    pieces = []
    buf = ""
    pending = ""
    for i, tok in enumerate(tokens):
        if i % 2 == 1:
            pending = tok
            continue
        piece = tok.strip()
        if not piece:
            pending = ""
            continue
        if not buf:
            buf = piece
        elif re.search(r"[:：=]", piece):
            pieces.append(buf)
            buf = piece
        else:
            sep = pending.replace("\r", "").replace("\n", " ") if pending else " "
            buf += sep + piece
        pending = ""
    if buf:
        pieces.append(buf)
    segments = []
    for seg in pieces:
        # 同一段里用空格隔开多个“字段名:值”时，在下一个字段名前断开
        parts = re.split(r"(?<=\S)\s+(?=[^\s:：=]{1,40}\s*[:：=])", seg)
        segments.extend(p.strip() for p in parts if p.strip())
    return segments


def _parse_attrs(text):
    """解析属性列，返回 ([(name, value)...], errors)。"""
    attrs = []
    errors = []
    for seg in _split_attr_segments(text):
        if not seg:
            continue
        m = re.search(r"[:：=]", seg)
        if not m:
            errors.append("属性格式无法解析（缺少 : / ： / =）：%s" % seg[:40])
            continue
        name = seg[:m.start()].strip()
        value = seg[m.end():].strip()
        if not name:
            errors.append("属性名不能为空：%s" % seg[:40])
            continue
        if len(name) > 255:
            errors.append("属性名长度超过 255：%s" % name[:30])
            continue
        if len(value.encode("utf-8")) > 65535:
            errors.append("属性值超过 65535 字节：%s" % name[:30])
            continue
        attrs.append((name, value))
    return attrs, errors


def _merge_brand_attrs(attr_pairs, brand):
    """属性列为准；属性列没有品牌且品牌列有值时补充品牌。"""
    merged = {}
    order = []
    for name, value in attr_pairs:
        if name not in merged:
            order.append(name)
        merged[name] = value
    if "品牌" not in merged and brand:
        order.append("品牌")
        merged["品牌"] = brand
    return [{"name": n, "value": merged[n]} for n in order]


def _anchor_info(img, idx):
    anchor = getattr(img, "anchor", None)
    from_row = from_col = to_row = to_col = None
    edit_as = ""
    anchor_type = type(anchor).__name__ if anchor is not None else ""
    frm = getattr(anchor, "_from", None) if anchor is not None else None
    to = getattr(anchor, "_to", None) if anchor is not None else None
    edit_as = str(getattr(anchor, "editAs", "") or getattr(anchor, "edit_as", "") or "")
    if frm is not None:
        try:
            from_row = int(frm.row) + 1
            from_col = int(frm.col) + 1
        except Exception:
            from_row = from_col = None
    elif isinstance(anchor, str):
        m = re.match(r"^\$?([A-Za-z]+)\$?(\d+)$", anchor.strip())
        if m:
            col_letters = m.group(1).upper()
            col = 0
            for ch in col_letters:
                col = col * 26 + (ord(ch) - ord("A") + 1)
            from_col = col
            from_row = int(m.group(2))
    if to is not None:
        try:
            to_row = int(to.row) + 1
            to_col = int(to.col) + 1
        except Exception:
            to_row = to_col = None
    data = b""
    try:
        data = img._data()
    except Exception:
        data = b""
    fmt = str(getattr(img, "format", "") or "").lower()
    ext_hint = IMAGE_EXT_BY_FORMAT.get(fmt, "")
    if not ext_hint:
        path = str(getattr(img, "path", "") or "")
        ext_hint = "." + path.rsplit(".", 1)[-1].lower() if "." in path else ""
    ext, err = _validate_image_bytes(data, ext_hint, "嵌入图片")
    filename = _basename(getattr(img, "title", "") or getattr(img, "filename", "") or
                         ("image_%d%s" % (idx + 1, ext or ".png")))
    if "." not in filename:
        filename = filename + (ext or ".png")
    return {
        "index": idx,
        "filename": filename,
        "data": data,
        "ext": ext,
        "mime": {"jpg": "image/jpeg"}.get(ext.lstrip("."), "image/" + ext.lstrip(".") if ext else ""),
        "size": len(data),
        "from_row": from_row,
        "from_col": from_col,
        "to_row": to_row,
        "to_col": to_col,
        "edit_as": edit_as,
        "anchor_type": anchor_type,
        "valid_image": not bool(err),
        "image_error": err,
        "status": "",
        "message": "",
        "product_id": "",
        "row": None,
        "ignored": False,
    }


def _local(tag):
    return str(tag).split("}", 1)[-1] if "}" in str(tag) else str(tag)


def _child_by_local(elem, name):
    if elem is None:
        return None
    for ch in list(elem):
        if _local(ch.tag) == name:
            return ch
    return None


def _attr_by_local(elem, name):
    if elem is None:
        return ""
    for k, v in elem.attrib.items():
        if _local(k) == name:
            return v
    return ""


def _parse_rel_targets(zf, rels_path):
    out = {}
    if rels_path not in zf.namelist():
        return out
    try:
        root = ET.fromstring(zf.read(rels_path))
    except Exception:
        return out
    for rel in root:
        if _local(rel.tag) == "Relationship":
            rid = rel.attrib.get("Id", "")
            target = rel.attrib.get("Target", "")
            if rid and target:
                out[rid] = target
    return out


def _resolve_target(base_part, target):
    if target.startswith("/"):
        return posixpath.normpath(target.lstrip("/"))
    base_dir = posixpath.dirname(base_part)
    return posixpath.normpath(posixpath.join(base_dir, target))


def _extract_embedded_images_zip(content):
    """直接从 xlsx 压缩包解析第一张工作表的 drawing 锚点与图片文件。

    不依赖 Pillow（openpyxl 在未安装 Pillow 时会丢弃图片对象）。解析失败返回 None，
    由调用方回退到 openpyxl ws._images。
    """
    try:
        zf = zipfile.ZipFile(BytesIO(content))
    except Exception:
        return None
    try:
        names = set(zf.namelist())
        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        sheets_el = None
        for ch in list(wb_root):
            if _local(ch.tag) == "sheets":
                sheets_el = ch
                break
        first_sheet = None
        if sheets_el is not None:
            for sh in list(sheets_el):
                if _local(sh.tag) == "sheet":
                    first_sheet = sh
                    break
        if first_sheet is None:
            return []
        rid = _attr_by_local(first_sheet, "id")
        wb_rels = _parse_rel_targets(zf, "xl/_rels/workbook.xml.rels")
        sheet_target = wb_rels.get(rid, "worksheets/sheet1.xml")
        sheet_path = _resolve_target("xl/workbook.xml", sheet_target)
        if sheet_path not in names:
            return []
        sheet_root = ET.fromstring(zf.read(sheet_path))
        drawing_rids = []
        for el in sheet_root.iter():
            if _local(el.tag) == "drawing":
                drid = _attr_by_local(el, "id")
                if drid:
                    drawing_rids.append(drid)
        if not drawing_rids:
            return []
        sheet_rels = _parse_rel_targets(
            zf, "%s/_rels/%s.rels" % (posixpath.dirname(sheet_path), posixpath.basename(sheet_path)))
        images = []
        for drid in drawing_rids:
            dtarget = sheet_rels.get(drid)
            if not dtarget:
                continue
            drawing_path = _resolve_target(sheet_path, dtarget)
            if drawing_path not in names:
                continue
            drawing_root = ET.fromstring(zf.read(drawing_path))
            drawing_rels = _parse_rel_targets(
                zf, "%s/_rels/%s.rels" % (posixpath.dirname(drawing_path),
                                          posixpath.basename(drawing_path)))
            for anchor in list(drawing_root):
                akind = _local(anchor.tag)
                if akind not in ("twoCellAnchor", "oneCellAnchor", "absoluteAnchor"):
                    continue
                edit_as = anchor.attrib.get("editAs", "")
                frm = _child_by_local(anchor, "from")
                to = _child_by_local(anchor, "to")
                from_row = from_col = to_row = to_col = None
                if frm is not None:
                    try:
                        ce = _child_by_local(frm, "col")
                        re_ = _child_by_local(frm, "row")
                        from_col = int(ce.text) + 1 if ce is not None and ce.text is not None else None
                        from_row = int(re_.text) + 1 if re_ is not None and re_.text is not None else None
                    except Exception:
                        from_row = from_col = None
                if to is not None:
                    try:
                        ce = _child_by_local(to, "col")
                        re_ = _child_by_local(to, "row")
                        to_col = int(ce.text) + 1 if ce is not None and ce.text is not None else None
                        to_row = int(re_.text) + 1 if re_ is not None and re_.text is not None else None
                    except Exception:
                        to_row = to_col = None
                # 这个锚点内的图片（通常一张；只取首张）
                blip = None
                for el in anchor.iter():
                    if _local(el.tag) == "blip":
                        blip = el
                        break
                if blip is None:
                    continue
                embed = _attr_by_local(blip, "embed")
                rel_target = drawing_rels.get(embed)
                if not rel_target:
                    continue
                media_path = _resolve_target(drawing_path, rel_target)
                if media_path not in names:
                    continue
                data = zf.read(media_path)
                target_base = posixpath.basename(media_path)
                ext_hint = posixpath.splitext(target_base)[1].lower()
                ext, err = _validate_image_bytes(data, ext_hint, "嵌入图片")
                cnv = None
                for el in anchor.iter():
                    if _local(el.tag) == "cNvPr":
                        cnv = el
                        break
                filename = (cnv.attrib.get("name", "") if cnv is not None else "") or target_base
                filename = _basename(filename)
                if "." not in filename:
                    filename += ext or ext_hint or ".png"
                images.append({
                    "index": len(images),
                    "filename": filename,
                    "data": data,
                    "ext": ext,
                    "mime": {"jpg": "image/jpeg"}.get(ext.lstrip("."),
                                                     "image/" + ext.lstrip(".") if ext else ""),
                    "size": len(data),
                    "from_row": from_row,
                    "from_col": from_col,
                    "to_row": to_row,
                    "to_col": to_col,
                    "edit_as": edit_as,
                    "anchor_type": akind,
                    "valid_image": not bool(err),
                    "image_error": err,
                    "status": "",
                    "message": "",
                    "product_id": "",
                    "row": None,
                    "ignored": False,
                })
        return images
    except Exception:
        return None
    finally:
        try:
            zf.close()
        except Exception:
            pass


def _file_error(error, details=None, headers=None):
    body = {"ok": False, "error": error}
    if details:
        body["details"] = details
    if headers:
        body["headers"] = headers
    return False, body


def parse_workbook(content, filename, existing_map, old_image_keys, file_checker=None):
    """解析并校验 Excel。返回 (ok, dict)。

    ok=True 时 dict 包含 all_rows / valid_rows / embedded_images / header_report /
    errors / total_rows。
    """
    if not content:
        return _file_error("上传文件为空")
    if len(content) > MAX_FILE_SIZE:
        return _file_error("文件超过 10MB 上限")
    lower = str(filename or "").lower()
    if lower and not lower.endswith(".xlsx"):
        return _file_error("仅支持 .xlsx 文件")
    try:
        wb = load_workbook(BytesIO(content), data_only=True)
    except Exception as e:
        return _file_error("Excel 文件损坏或已加密，无法解析：" + str(e)[:120])
    try:
        if not wb.worksheets:
            return _file_error("Excel 不包含工作表")
        ws = wb.worksheets[0]
        raw_max_col = ws.max_column or 0
        raw_max_row = ws.max_row or 0

        # 1) 表头识别：第 1 行；忽略右侧全空列
        header_cells = []
        for col in range(1, raw_max_col + 1):
            val = _cell_text(ws.cell(row=1, column=col).value)
            if val:
                header_cells.append((col, val))
        matched = {}
        matched_names = []
        duplicated_names = []
        field_col = {}
        attr_columns = []
        seen_names = set()
        for col, raw_name in header_cells:
            canon = HEADER_ALIASES.get(raw_name)
            if canon:
                if canon in field_col:
                    duplicated_names.append(raw_name)
                    continue
                field_col[canon] = col
                matched[canon] = col
                matched_names.append(canon)
                seen_names.add(raw_name)
            else:
                if raw_name in seen_names:
                    duplicated_names.append(raw_name)
                    continue
                if len(raw_name) > 255:
                    return _file_error(
                        "属性列名过长（超过 255 个字符）：%s" % raw_name[:40],
                        ["属性列名最长 255 个字符"],
                        {"matched": matched_names, "unknown": [], "missing": [],
                         "duplicated": duplicated_names, "attributeColumns": []},
                    )
                attr_columns.append((col, raw_name))
                seen_names.add(raw_name)
                matched_names.append(raw_name)
        missing_names = [h for h in BASE_HEADERS if h not in field_col]
        header_report = {
            "matched": matched_names,
            "unknown": [],
            "missing": missing_names,
            "duplicated": duplicated_names,
            "attributeColumns": [name for _c, name in attr_columns],
        }
        if duplicated_names:
            return _file_error("存在重复表头列：" + "、".join(duplicated_names),
                               ["重复列：" + "、".join(duplicated_names)], header_report)
        if missing_names:
            return _file_error("缺少固定表头列：" + "、".join(missing_names),
                               ["缺少固定列：" + "、".join(missing_names)], header_report)
        if not attr_columns and LEGACY_ATTR_HEADER not in field_col:
            # 允许没有属性列，只要固定列齐全
            pass

        image_col = field_col["商品图片"]
        actual_headers = [name for _c, name in header_cells]

        # 2) 读取嵌入图片与锚点（优先直接解 xlsx drawing XML，不依赖 Pillow）
        embedded_images = _extract_embedded_images_zip(content)
        ws_images = list(getattr(ws, "_images", []) or [])
        if embedded_images is None or (not embedded_images and ws_images):
            embedded_images = [_anchor_info(img, idx) for idx, img in enumerate(ws_images)]
        else:
            for idx, im in enumerate(embedded_images):
                im["index"] = idx
        anchor_map = {}
        for im in embedded_images:
            if im["from_row"] and im["from_col"]:
                anchor_map.setdefault((im["from_row"], im["from_col"]), []).append(im)

        # 3) 收集非空数据行（固定列 + 动态属性列 + 旧版“属性”列）
        valid_header_cols = set(col for col, _name in header_cells)
        try:
            for (rr, cc), cell in list(getattr(ws, "_cells", {}).items()):
                if rr >= 2 and cc not in valid_header_cols and _cell_text(cell.value):
                    return _file_error(
                        "第 %d 行第 %d 列有数据，但第 1 行没有列名" % (rr, cc),
                        ["请给有数据的列补上表头列名"], header_report)
        except Exception:
            pass
        nonempty_rows = []
        legacy_attr_col = field_col.get(LEGACY_ATTR_HEADER)
        for r in range(2, raw_max_row + 1):
            vals = {}
            row_has_value = False
            for canon in BASE_HEADERS + SOURCE_HEADERS:
                c = field_col.get(canon)
                if not c:
                    vals[canon] = ""
                    continue
                txt = _cell_text(ws.cell(row=r, column=c).value)
                vals[canon] = txt
                if txt:
                    row_has_value = True
            attr_cells = []
            for c, attr_name in sorted(attr_columns, key=lambda x: x[0]):
                txt = _cell_text(ws.cell(row=r, column=c).value)
                if txt:
                    row_has_value = True
                    attr_cells.append((attr_name, txt))
            attrs_text = ""
            if legacy_attr_col:
                attrs_text = _cell_text(ws.cell(row=r, column=legacy_attr_col).value)
                if attrs_text:
                    row_has_value = True
            if row_has_value:
                nonempty_rows.append((r, vals, attr_cells, attrs_text))
                if len(nonempty_rows) > MAX_ROWS:
                    return _file_error("数据行超过 5000 行，请拆分文件后再导入",
                                       ["最多支持 5000 行数据（不含表头）"], header_report)
        if not nonempty_rows:
            return _file_error("模板中没有可导入的数据行",
                               ["第 1 行为表头，请从第 2 行开始填写商品数据"], header_report)

        # 4) 行级校验（文件内重复编码：首条有效，后续异常）
        all_rows = []
        valid_rows = []
        seen_codes = set()
        orphan_errors = []
        for row_no, vals, attr_cells, attrs_text in nonempty_rows:
            errors = []
            code = vals["商品编码"]
            name = vals["商品名称"]
            brand = vals["品牌"]
            category = vals["类目"]
            title = vals["标题"]
            image_text = vals["商品图片"]

            def add_err(field, msg):
                errors.append({"row": row_no, "field": field, "msg": msg})

            # 商品编码
            if not code:
                add_err("商品编码", "商品编码不能为空")
            else:
                if len(code) > 64:
                    add_err("商品编码", "商品编码长度不能超过 64")
                if re.search(r"\s", code):
                    add_err("商品编码", "商品编码不能包含空白字符或换行")
                if any(ord(ch) < 32 or ord(ch) == 127 for ch in code):
                    add_err("商品编码", "商品编码不能包含控制字符")
            if code and code in seen_codes:
                add_err("商品编码", "商品编码在文件中重复：%s（仅首条有效）" % code)

            # 基础字段
            if len(name) > 255:
                add_err("商品名称", "商品名称长度不能超过 255")
            if len(brand) > 255:
                add_err("品牌", "品牌长度不能超过 255")
            if len(category) > 255:
                add_err("类目", "类目长度不能超过 255")
            if len(title) > 1000:
                add_err("标题", "标题长度不能超过 1000")

            # 来源保留列（选填，不进入动态属性）
            source_fields = {}
            for source_header, (db_key, max_len) in SOURCE_FIELD_SPECS.items():
                value = vals.get(source_header, "")
                if len(value) > max_len:
                    add_err(source_header, "%s长度不能超过 %d" % (source_header, max_len))
                source_fields[db_key] = value

            existing = existing_map.get(code) if code else None
            if code and not existing and not name:
                add_err("商品名称", "新增商品时商品名称不能为空")

            # 属性：动态属性列（列名=属性名，单元格=属性值）优先，兼容旧版“属性”列
            dynamic_pairs = []
            for attr_name, attr_value in attr_cells or []:
                if len(attr_name) > 255:
                    add_err("属性", "属性名长度超过 255：%s" % attr_name[:30])
                    continue
                if len(attr_value.encode("utf-8")) > 65535:
                    add_err(attr_name[:64], "属性值超过 65535 字节：%s" % attr_name[:30])
                    continue
                dynamic_pairs.append((attr_name, attr_value))
            attr_pairs, attr_errors = _parse_attrs(attrs_text) if attrs_text else ([], [])
            for msg in attr_errors:
                add_err("属性", msg)
            attrs_mode = "none"
            final_attrs = []
            if dynamic_pairs or attr_pairs or attr_errors:
                attrs_mode = "replace"
                final_attrs = _merge_brand_attrs(attr_pairs + dynamic_pairs, brand)
            elif brand:
                attrs_mode = "brand_only"
                final_attrs = [{"name": "品牌", "value": brand}]
            if attrs_mode == "replace":
                brand_attr = next((a["value"] for a in final_attrs if a["name"] == "品牌"), "")
                if brand_attr:
                    brand = brand_attr
            attrs_text_display = "; ".join("%s:%s" % (n, v) for n, v in (attr_pairs + dynamic_pairs))
            if attrs_text.strip():
                attrs_text_display = (attrs_text_display + "; " if attrs_text_display else "") + attrs_text.strip()

            # 图片：本行商品图片列锚定的嵌入图片优先于单元格文字
            anchored = anchor_map.get((row_no, image_col), [])
            image_kind = None
            image_provided = False
            image_file_id = None
            image_url = ""
            image_bytes = None
            image_ext = ""
            image_mime = ""
            image_filename = ""
            embedded_index = None
            if anchored:
                first_img = anchored[0]
                embedded_index = first_img["index"]
                image_kind = "embedded"
                image_provided = True
                image_bytes = first_img["data"]
                image_ext = first_img["ext"]
                image_mime = first_img["mime"]
                image_filename = first_img["filename"]
                if not first_img["valid_image"]:
                    add_err("商品图片", first_img["image_error"] or "嵌入图片格式不支持")
            elif image_text:
                if len(image_text) > 1000 and not image_text.lower().startswith("data:"):
                    add_err("商品图片", "商品图片长度不能超过 1000")
                elif image_text.lower().startswith("data:"):
                    parsed_data, err = _parse_data_url(image_text)
                    if err:
                        add_err("商品图片", err)
                    else:
                        image_kind = "data"
                        image_provided = True
                        image_bytes = parsed_data["data"]
                        image_ext = parsed_data["ext"]
                        image_mime = parsed_data["mime"]
                        image_filename = "inline_image_" + hashlib.md5(image_bytes).hexdigest()[:10] + image_ext
                elif image_text.startswith("http://") or image_text.startswith("https://"):
                    image_kind = "url"
                    image_provided = True
                    image_url = image_text
                else:
                    m = re.match(r"^/api/file/download\?id=(\d+)$", image_text)
                    if m:
                        fid = int(m.group(1))
                        ok_exists = True
                        if file_checker is not None:
                            try:
                                ok_exists = bool(file_checker(fid))
                            except Exception:
                                ok_exists = False
                        if fid <= 0 or not ok_exists:
                            add_err("商品图片", "文件服务图片不存在：id=%d" % fid)
                        else:
                            image_kind = "file"
                            image_provided = True
                            image_file_id = fid
                    elif image_text in old_image_keys:
                        image_kind = "key"
                        image_provided = True
                        image_url = image_text
                    else:
                        add_err("商品图片", "图片格式不支持，或旧图片库 key 不存在：%s" % image_text[:60])
            elif image_text == "" and not anchored:
                image_provided = False

            # 更新商品：至少要有一个非空可更新字段
            if code and existing and not errors:
                has_update = bool(name or brand or category or title or final_attrs or image_provided
                                  or any(source_fields.values()))
                if not has_update:
                    add_err("商品编码", "无有效更新内容（至少填写一个可更新字段）")

            row_obj = {
                "row_no": row_no,
                "code": code,
                "name": name,
                "brand": brand,
                "category": category,
                "title": title,
                "source_fields": source_fields,
                "attrs_mode": attrs_mode,
                "attrs": final_attrs,
                "attrs_text": attrs_text_display,
                "image_kind": image_kind,
                "image_provided": image_provided,
                "image_file_id": image_file_id,
                "image_url": image_url,
                "image_bytes": image_bytes,
                "image_ext": image_ext,
                "image_mime": image_mime,
                "image_filename": image_filename,
                "embedded_index": embedded_index,
                "errors": errors,
                "valid": False,
            }
            if not errors and code:
                if code not in seen_codes:
                    seen_codes.add(code)
                row_obj["valid"] = True
                row_obj["action"] = "update" if existing else "create"
                valid_rows.append(row_obj)
            else:
                # 若该行是无编码/异常行，记录其嵌入图片归属
                row_obj["valid"] = False
            all_rows.append(row_obj)

        row_by_no = {r["row_no"]: r for r in all_rows}
        first_data_row = nonempty_rows[0][0] if nonempty_rows else 2

        # 5) 嵌入图片匹配
        # 单图 + 单有效行：直接绑定该有效商品
        if len(embedded_images) == 1 and len(valid_rows) == 1:
            im = embedded_images[0]
            target = valid_rows[0]
            if im["valid_image"]:
                target["image_kind"] = "embedded"
                target["image_provided"] = True
                target["image_bytes"] = im["data"]
                target["image_ext"] = im["ext"]
                target["image_mime"] = im["mime"]
                target["image_filename"] = im["filename"]
                target["embedded_index"] = im["index"]
                im["status"] = "matched"
                im["product_id"] = target["code"]
                im["row"] = target["row_no"]
                im["message"] = "整份文件仅一张嵌入图片且仅一条有效商品行，已自动匹配"
            else:
                im["status"] = "unmatched"
                im["message"] = im["image_error"] or "嵌入图片格式不支持"

        for im in embedded_images:
            if im["status"]:
                continue
            fr, fc = im["from_row"], im["from_col"]
            tr = im["to_row"] or fr
            floating = (
                im["anchor_type"] == "AbsoluteAnchor" or
                im["edit_as"].lower() == "absolute" or
                fr is None or fc is None or
                (fc != image_col and fr < first_data_row and tr > fr)
            )
            anchored_row = row_by_no.get(fr) if fr else None
            if im["valid_image"] and anchored_row and anchored_row["valid"] and fc == image_col:
                im["status"] = "matched"
                im["product_id"] = anchored_row["code"]
                im["row"] = anchored_row["row_no"]
                im["message"] = ""
                # 同行同单元格多图：仅首张作为主图，其余忽略并提示
                for other in anchor_map.get((fr, fc), []):
                    if other["index"] == im["index"]:
                        continue
                    if other["status"]:
                        continue
                    other["status"] = "matched"
                    other["ignored"] = True
                    other["product_id"] = anchored_row["code"]
                    other["row"] = anchored_row["row_no"]
                    other["message"] = "仅保留首张主图，其余图片已忽略"
                continue
            if floating:
                if len(valid_rows) > 1:
                    im["status"] = "ambiguous"
                    im["message"] = "悬浮图片无法定位到具体商品行，请手动选择归属商品"
                    if not im["valid_image"]:
                        im["message"] += "；" + (im["image_error"] or "图片格式不支持")
                    continue
                if len(valid_rows) == 1 and im["valid_image"]:
                    target = valid_rows[0]
                    im["status"] = "matched"
                    im["product_id"] = target["code"]
                    im["row"] = target["row_no"]
                    im["message"] = "仅一条有效商品行，悬浮图片已自动匹配"
                    if target.get("image_kind") != "embedded" and not target.get("image_provided"):
                        target["image_kind"] = "embedded"
                        target["image_provided"] = True
                        target["image_bytes"] = im["data"]
                        target["image_ext"] = im["ext"]
                        target["image_mime"] = im["mime"]
                        target["image_filename"] = im["filename"]
                        target["embedded_index"] = im["index"]
                    continue
            if anchored_row is not None and not anchored_row["valid"]:
                im["status"] = "unmatched"
                im["message"] = "锚点所在商品行异常或无商品编码，未自动绑定"
            elif fc is not None and fc != image_col:
                im["status"] = "unmatched"
                im["message"] = "图片不在商品图片列，未自动绑定"
            else:
                im["status"] = "unmatched"
                im["message"] = im["image_error"] if not im["valid_image"] else "图片锚点不在有效商品行，未自动绑定"

        # 移除 ignored 的嵌入图片作为行主图之外，其他图未匹配不影响行有效性
        # 重建 errors（行级）
        errors = []
        for row in all_rows:
            errors.extend(row["errors"])

        # 校验最终有效行的 embedded_index 与图片匹配一致（未匹配的锚点不会移除行）
        parse_ok = True
        return parse_ok, {
            "ok": True,
            "templateVersion": TEMPLATE_VERSION,
            "headers_report": header_report,
            "actual_headers": actual_headers,
            "all_rows": all_rows,
            "valid_rows": valid_rows,
            "embedded_images": embedded_images,
            "errors": errors,
            "total_rows": len(all_rows),
            "first_data_row": first_data_row,
        }
    finally:
        try:
            wb.close()
        except Exception:
            pass


def _preview_image_text(row):
    kind = row.get("image_kind")
    if kind == "embedded":
        return "Excel 嵌入图片（%s）" % (row.get("image_filename") or "image")
    if kind == "data":
        return "data URL（%s）" % (row.get("image_filename") or "image")
    if kind == "url":
        return row.get("image_url") or ""
    if kind == "file":
        return "/api/file/download?id=%d" % int(row.get("image_file_id") or 0)
    if kind == "key":
        return row.get("image_url") or ""
    return ""


def build_preview_result(parsed, file_id, filename, size):
    all_rows = parsed["all_rows"]
    valid_rows = parsed["valid_rows"]
    errors = parsed["errors"]
    creatable = sum(1 for r in valid_rows if r.get("action") == "create")
    updatable = sum(1 for r in valid_rows if r.get("action") == "update")
    invalid_rows = len(all_rows) - len(valid_rows)
    sample = []
    for r in valid_rows[:10]:
        sample.append({
            "row": r["row_no"],
            "id": r["code"],
            "productId": r["code"],
            "name": r["name"],
            "brand": r["brand"],
            "category": r["category"],
            "title": r["title"],
            "attrsCount": len(r["attrs"]),
            "image": _preview_image_text(r),
            "action": r.get("action", "create"),
        })
    images_out = []
    for im in parsed["embedded_images"]:
        images_out.append({
            "index": im["index"],
            "imageIndex": im["index"],
            "filename": im["filename"],
            "anchorRow": im["from_row"] or 0,
            "anchorCol": im["from_col"] or 0,
            "row": im["row"],
            "productId": im["product_id"] or "",
            "status": im["status"],
            "message": im["message"],
            "error": im["message"] if im["status"] == "unmatched" else "",
            "ignored": bool(im.get("ignored")),
            "size": im.get("size", 0),
        })
    images_out.sort(key=lambda x: x["index"])
    binding_required = any(im["status"] == "ambiguous" for im in parsed["embedded_images"])
    return {
        "ok": True,
        "fileId": int(file_id),
        "filename": filename,
        "size": int(size),
        "templateVersion": parsed.get("templateVersion") or TEMPLATE_VERSION,
        "totalRows": len(all_rows),
        "creatable": creatable,
        "updatable": updatable,
        "invalidRows": invalid_rows,
        "errorTotal": len(errors),
        "headers": parsed["headers_report"],
        "errors": errors[:50],
        "sample": sample,
        "productOptions": [{"productId": r["code"], "name": r["name"]} for r in valid_rows],
        "images": images_out,
        "imageBindingRequired": binding_required,
    }


def apply_bindings_and_upload(parsed, existing_map, bindings, upload_image=None):
    """确认导入阶段：应用图片归属、上传嵌入/data 图片、构建落库 payload。

    返回 (ok, err_or_payload)。bindings 非法时返回 (False, {"error":...})，属于文件级错误。
    """
    all_rows = parsed["all_rows"]
    valid_by_code = {r["code"]: r for r in parsed["valid_rows"]}
    image_by_index = {im["index"]: im for im in parsed["embedded_images"]}

    bound_by_pid = {}
    bound_indices = set()
    if bindings is not None and not isinstance(bindings, list):
        return False, {"error": "imageBindings 必须是数组"}
    for b in bindings or []:
        if not isinstance(b, dict):
            return False, {"error": "imageBindings 项格式不正确"}
        try:
            idx = int(b.get("imageIndex"))
        except Exception:
            return False, {"error": "imageBindings.imageIndex 无效"}
        pid = str(b.get("productId", "")).strip()
        im = image_by_index.get(idx)
        if im is None:
            return False, {"error": "引用了不存在的图片索引：%s" % idx}
        if im["status"] != "ambiguous":
            return False, {"error": "仅 ambiguous 图片允许手动绑定（imageIndex=%d）" % idx}
        if idx in bound_indices:
            return False, {"error": "图片索引重复绑定：%d" % idx}
        if not pid or pid not in valid_by_code:
            return False, {"error": "绑定的商品编码不在本次有效可导入行中：%s" % pid}
        if pid in bound_by_pid:
            return False, {"error": "同一商品不能绑定多张歧义图片：%s" % pid}
        bound_indices.add(idx)
        bound_by_pid[pid] = im

    for pid, im in bound_by_pid.items():
        row = valid_by_code.get(pid)
        if not row:
            continue
        if not im["valid_image"]:
            row["errors"].append({"row": row["row_no"], "field": "商品图片",
                                  "msg": im["image_error"] or "嵌入图片格式不支持"})
            row["valid"] = False
            continue
        row["image_kind"] = "embedded"
        row["image_provided"] = True
        row["image_bytes"] = im["data"]
        row["image_ext"] = im["ext"]
        row["image_mime"] = im["mime"]
        row["image_filename"] = im["filename"]
        row["embedded_index"] = im["index"]
        im["status"] = "matched"
        im["product_id"] = pid
        im["row"] = row["row_no"]
        im["message"] = "已按人工绑定归属到该商品"

    # 上传需要转存的图片（data URL / 嵌入图），逐行失败
    if upload_image is not None:
        for row in all_rows:
            if not row.get("valid"):
                continue
            if row.get("image_kind") in ("embedded", "data") and row.get("image_provided"):
                try:
                    fid = upload_image(row.get("image_bytes"), row.get("image_filename"),
                                       row.get("image_mime"))
                    fid = int(fid)
                    if fid <= 0:
                        raise ValueError("未返回文件 id")
                    row["image_kind"] = "file"
                    row["image_file_id"] = fid
                    row["image_url"] = ""
                except Exception as e:
                    row["errors"].append({
                        "row": row["row_no"], "field": "商品图片",
                        "msg": "图片上传失败：" + str(e)[:160],
                    })
                    row["valid"] = False

    items = []
    final_errors = []
    for row in all_rows:
        final_errors.extend(row.get("errors") or [])
        if row.get("valid"):
            action = "update" if row["code"] in existing_map else "create"
            img_kind = row.get("image_kind")
            image_provided = bool(row.get("image_provided"))
            image_file_id = row.get("image_file_id") if img_kind == "file" else None
            image_url = row.get("image_url") if img_kind in ("url", "key") else ""
            src = row.get("source_fields") or {}
            items.append({
                "row_no": row["row_no"],
                "product_id": row["code"],
                "action": action,
                "name": row["name"],
                "category": row["category"],
                "title": row["title"],
                "system_spu": src.get("system_spu", ""),
                "source_product_id": src.get("source_product_id", ""),
                "source": src.get("source", ""),
                "supplier": src.get("supplier", ""),
                "supplier_sku": src.get("supplier_sku", ""),
                "upstream_spu": src.get("upstream_spu", ""),
                "upstream_sku": src.get("upstream_sku", ""),
                "image_provided": image_provided,
                "image_file_id": int(image_file_id) if image_file_id else None,
                "image_url": image_url or "",
                "attrs_mode": row["attrs_mode"],
                "attrs": row["attrs"],
            })
        else:
            items.append({"row_no": row["row_no"], "product_id": "", "action": "failed"})

    return True, {
        "items": items,
        "errors": final_errors,
        "total": len(items),
        "created": sum(1 for i in items if i["action"] == "create"),
        "updated": sum(1 for i in items if i["action"] == "update"),
        "failed": sum(1 for i in items if i["action"] == "failed"),
        "errorTotal": len(final_errors),
    }