# -*- coding: utf-8 -*-
"""文档解析、文本切片与只读预览（规格 024、编排中心迭代）。

PDF 用 pypdf，Word（.docx）用 python-docx，Excel（.xlsx）用 openpyxl，
PPT（.pptx）按 OOXML 标准库解析，纯文本/Markdown/CSV 直接读取，均无系统级依赖。
只对外暴露四个函数：
- supported(name)：扩展名是否可解析并参与检索。
- extract(path)：抽取纯文本，失败抛异常由调用方处理。
- split(text, size, overlap)：定长切片并保留重叠。
- preview(path)：生成只读预览结构，不改动入库文件。
"""
from html import escape
from pathlib import Path
import re
import zipfile
import xml.etree.ElementTree as ET

# 切片默认参数：500 字、重叠 50 字。
CHUNK_SIZE = 500
CHUNK_OVERLAP = 50

_ALLOWED = {".pdf", ".docx", ".xlsx", ".pptx", ".txt", ".md", ".csv"}
_IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}
_PREVIEW_HTML_EXT = {".docx", ".xlsx", ".pptx", ".txt", ".md", ".csv"}
_A_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def supported(name):
    """按扩展名判断文件是否可解析（参与检索）。"""
    return Path(str(name)).suffix.lower() in _ALLOWED


def extract(path):
    """抽取文档纯文本，返回字符串。依赖缺失或解析失败时抛异常。"""
    p = Path(path)
    ext = p.suffix.lower()
    if ext == ".pdf":
        return _extract_pdf(p)
    if ext == ".docx":
        return _extract_docx(p)
    if ext == ".xlsx":
        return _extract_xlsx(p)
    if ext == ".pptx":
        return _extract_pptx(p)
    if ext in (".txt", ".md", ".csv"):
        return _extract_text(p)
    raise ValueError("unsupported document type: " + ext)


def _extract_pdf(path):
    """用 pypdf 逐页抽取文本，页间以换行拼接。"""
    from pypdf import PdfReader
    reader = PdfReader(str(path))
    parts = []
    for page in reader.pages:
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        if text.strip():
            parts.append(text.strip())
    return "\n".join(parts).strip()


def _extract_docx(path):
    """用 python-docx 抽取段落与表格文本，保留阅读顺序。"""
    from docx import Document
    doc = Document(str(path))
    parts = []
    for para in doc.paragraphs:
        t = para.text.strip()
        if t:
            parts.append(t)
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts).strip()


def _extract_xlsx(path, max_rows_per_sheet=None, max_chars=None):
    try:
        import site_config
        if max_rows_per_sheet is None:
            max_rows_per_sheet = int(site_config.runtime("doc_preview_rows", 120))
        if max_chars is None:
            max_chars = max(120000, int(max_rows_per_sheet) * 3333)
    except Exception:
        max_rows_per_sheet = max_rows_per_sheet or 120
        max_chars = max_chars or 400000
    """用 openpyxl 逐表逐行抽取单元格文本，超宽表按上限截断避免切片与向量队列阻塞。

    单表最多取前 max_rows_per_sheet 行非空行，全文件最多 max_chars 字，
    并在截断处写明各表总行数与省略行数，保证知识库可检索且不失真。
    """
    from openpyxl import load_workbook
    wb = load_workbook(str(path), data_only=True, read_only=True)
    parts = []
    total = 0
    truncated = False
    try:
        for ws in wb.worksheets:
            if total >= max_chars:
                truncated = True
                continue
            max_row = ws.max_row
            parts.append("【工作表】%s%s" % (ws.title, ("（共 %d 行）" % max_row) if max_row else ""))
            taken = 0
            more = False
            for row in ws.iter_rows(values_only=True):
                cells = [str(c).strip() for c in row if c is not None and str(c).strip()]
                if not cells:
                    continue
                if taken >= max_rows_per_sheet:
                    more = True
                    break
                line = " | ".join(cells)
                if total + len(line) + 1 > max_chars:
                    truncated = True
                    more = True
                    break
                parts.append(line)
                total += len(line) + 1
                taken += 1
            if more:
                parts.append("（本表收录前 %d 行非空行用于检索，其余见原文件）" % taken)
    finally:
        wb.close()
    if truncated:
        parts.append("（文档内容超出知识库检索上限，已截断；完整数据请以原文件为准）")
    return "\n".join(parts).strip()


def _pptx_slides(path):
    """按页号读取 pptx 内各页文本节点，返回 [(页号, 文本行)]。"""
    slides = []
    with zipfile.ZipFile(str(path)) as z:
        names = [n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
        names.sort(key=lambda n: int(re.search(r"slide(\d+)\.xml", n).group(1)))
        for name in names:
            root = ET.fromstring(z.read(name))
            lines = []
            for para in root.iter():
                if para.tag.endswith("}p"):
                    txt = "".join((t.text or "") for t in para.iter(_A_NS + "t")).strip()
                    if txt:
                        lines.append(txt)
            if lines:
                slides.append((len(slides) + 1, lines))
    return slides


def _extract_pptx(path):
    """抽取 PPTX 每页文本，按页分段。"""
    parts = []
    for no, lines in _pptx_slides(path):
        parts.append("第%d页\n%s" % (no, "\n".join(lines)))
    return "\n".join(parts).strip()


def _extract_text(path):
    """读取纯文本，UTF-8 失败时回退 GBK。"""
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gbk"):
        try:
            return raw.decode(enc).strip()
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "ignore").strip()


def preview(path):
    """生成只读预览结构，绝不回写源文件。

    kind: image / pdf / html / unsupported。
    html 由服务端转义生成，不含脚本或外部资源。
    """
    p = Path(path)
    ext = p.suffix.lower()
    if ext in _IMAGE_EXT:
        return {"kind": "image", "mime": _image_mime(ext), "name": p.name}
    if ext == ".pdf":
        return {"kind": "pdf", "mime": "application/pdf", "name": p.name}
    if ext in _PREVIEW_HTML_EXT:
        return {"kind": "html", "mime": "text/html; charset=utf-8",
                "name": p.name, "html": _preview_html(p, ext)}
    return {"kind": "unsupported", "name": p.name,
            "message": "该格式暂不支持在线预览，请下载查看"}


def _image_mime(ext):
    return {
        ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".gif": "image/gif", ".webp": "image/webp", ".svg": "image/svg+xml",
    }.get(ext, "application/octet-stream")


def _preview_html(p, ext):
    if ext == ".docx":
        return _docx_html(p)
    if ext == ".xlsx":
        return _xlsx_html(p)
    if ext == ".pptx":
        return _pptx_html(p)
    if ext == ".csv":
        return _csv_html(p)
    return '<pre class="doc-text">%s</pre>' % escape(_extract_text(p))


def _docx_html(path):
    from docx import Document
    doc = Document(str(path))
    out = []
    for para in doc.paragraphs:
        t = para.text.strip()
        if not t:
            continue
        style = (para.style.name or "").lower() if para.style else ""
        if "heading 1" in style or "title" in style:
            out.append('<h2>%s</h2>' % escape(t))
        elif "heading" in style:
            out.append('<h3>%s</h3>' % escape(t))
        else:
            out.append('<p>%s</p>' % escape(t))
    for table in doc.tables:
        out.append('<table>')
        for i, row in enumerate(table.rows):
            tag = "th" if i == 0 else "td"
            out.append('<tr>%s</tr>' % "".join(
                '<%s>%s</%s>' % (tag, escape(c.text.strip()), tag) for c in row.cells))
        out.append('</table>')
    return '\n'.join(out) or '<p class="doc-muted">文档内容为空</p>'


def _xlsx_html(path):
    from openpyxl import load_workbook
    wb = load_workbook(str(path), data_only=True, read_only=True)
    out = []
    try:
        for ws in wb.worksheets[:12]:
            out.append('<h3>%s</h3>' % escape(str(ws.title)))
            out.append('<table>')
            for i, row in enumerate(ws.iter_rows(max_row=200, max_col=30, values_only=True)):
                tag = "th" if i == 0 else "td"
                out.append('<tr>%s</tr>' % "".join(
                    '<%s>%s</%s>' % (tag, escape("" if c is None else str(c)), tag) for c in row))
            out.append('</table>')
    finally:
        wb.close()
    return '\n'.join(out) or '<p class="doc-muted">表格内容为空</p>'


def _pptx_html(path):
    out = []
    for no, lines in _pptx_slides(path):
        out.append('<section class="doc-slide"><h3>第 %d 页</h3>' % no)
        out.extend('<p>%s</p>' % escape(line) for line in lines)
        out.append('</section>')
    return '\n'.join(out) or '<p class="doc-muted">幻灯片内容为空</p>'


def _csv_html(path):
    import csv
    import io
    text = _extract_text(path)
    reader = csv.reader(io.StringIO(text))
    out = ['<table>']
    for i, row in enumerate(reader):
        if not row:
            continue
        tag = "th" if i == 0 else "td"
        out.append('<tr>%s</tr>' % "".join(
            '<%s>%s</%s>' % (tag, escape(c), tag) for c in row[:30]))
        if i >= 200:
            break
    out.append('</table>')
    return '\n'.join(out)


def split(text, size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    """定长切片并保留非空切片。"""
    s = str(text or "").strip()
    if not s:
        return []
    if size < 1:
        size = CHUNK_SIZE
    if overlap < 0 or overlap >= size:
        overlap = size // 2
    step = size - overlap
    out = []
    start = 0
    n = len(s)
    while start < n:
        chunk = s[start:start + size].strip()
        if chunk:
            out.append(chunk)
        if start + size >= n:
            break
        start += step
    return out


if __name__ == "__main__":
    sample = "客服系统营业时间为每天9点到21点。" * 60
    chunks = split(sample)
    print("supported pdf:", supported("a.pdf"))
    print("supported pptx:", supported("a.pptx"))
    print("chunks:", len(chunks), "first len:", len(chunks[0]) if chunks else 0)
    assert chunks and all(len(c) <= CHUNK_SIZE for c in chunks)
    assert "".join(chunks[:1]) in sample
