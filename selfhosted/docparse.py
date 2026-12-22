# -*- coding: utf-8 -*-
"""文档解析与文本切片（规格 024）。

PDF 用 pypdf，Word（.docx）用 python-docx，均为纯 Python 库，无系统级依赖。
只对外暴露三个函数：
- supported(name)：扩展名是否可解析。
- extract(path)：抽取纯文本，失败抛异常由调用方处理。
- split(text, size, overlap)：定长切片并保留重叠。

解析依赖缺失或文件损坏时 extract 抛异常，后台任务记录解析状态并跳过，
不阻断其余文件。
"""
from pathlib import Path

# 切片默认参数：500 字、重叠 50 字。
CHUNK_SIZE = 500
CHUNK_OVERLAP = 50

_ALLOWED = {".pdf", ".docx"}


def supported(name):
    """按扩展名判断文件是否可解析（仅 pdf / docx）。"""
    return Path(str(name)).suffix.lower() in _ALLOWED


def extract(path):
    """抽取文档纯文本，返回字符串。依赖缺失或解析失败时抛异常。"""
    p = Path(path)
    ext = p.suffix.lower()
    if ext == ".pdf":
        return _extract_pdf(p)
    if ext == ".docx":
        return _extract_docx(p)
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


def split(text, size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    """定长切片并保留重叠，返回非空切片列表。

    size 为每片最大字符数，overlap 为相邻片重叠字符数。
    overlap 需小于 size，否则退化为 size//2。
    """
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
    print("supported txt:", supported("a.txt"))
    print("chunks:", len(chunks), "first len:", len(chunks[0]) if chunks else 0)
    assert chunks and all(len(c) <= CHUNK_SIZE for c in chunks)
    assert "".join(chunks[:1]) in sample
