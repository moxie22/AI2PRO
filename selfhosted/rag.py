"""极简知识库检索（RAG）。

不依赖向量库、不调用 embedding 接口，只用 Python 标准库：
把文本切成"字/词片段"，按重合度打分，取最相关的几条喂给大模型。

知识库文件是一个 JSON 数组，每条形如：
    {"id": 1, "title": "营业时间", "content": "营业时间 9:00-21:00。"}

对 1~2 人访问的客服 demo，这种检索足够用；条目上千条时再考虑向量检索。
"""
import json
import re
from pathlib import Path
import db

# 英文/数字整词，或单个汉字
_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]", re.I)
_ZH_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")


def _tokens(text):
    """把文本切成检索片段：汉字单字 + 相邻两字，英文数字整词。"""
    s = (text or "").lower()
    toks = set(_TOKEN_RE.findall(s))
    # 中文连读的两个字也算一个片段，能区分"营业时间"和"时间营业"
    for run in _ZH_RUN_RE.findall(s):
        for i in range(len(run) - 1):
            toks.add(run[i:i + 2])
    return toks


def _item_text(item):
    return str(item.get("title", "")) + " " + str(item.get("content", ""))


def score(query, item):
    """一条知识与问题的相关度，0 表示无关。"""
    q = _tokens(query)
    if not q:
        return 0.0
    body = _tokens(_item_text(item))
    hit = q & body
    if not hit:
        return 0.0
    # 命中片段占问题片段的比例为主，标题命中额外加权
    base = len(hit) / len(q)
    title_hit = len(q & _tokens(str(item.get("title", "")))) / len(q)
    return round(base + 0.5 * title_hit, 4)


def search(query, items, top_k=3, min_score=0.15):
    """返回与问题最相关的若干条知识，每条带 score。

    min_score 是相关度门槛：太弱的命中（比如问天气却碰到"时间"二字）
    直接丢掉，避免把无关资料塞给模型。
    """
    ranked = []
    for it in items:
        s = score(query, it)
        if s >= min_score:
            ranked.append((s, it))
    ranked.sort(key=lambda x: -x[0])
    out = []
    for s, it in ranked[:top_k]:
        row = dict(it)
        row["score"] = s
        out.append(row)
    return out


def fmt_context(hits):
    """把命中条目拼成给模型看的上下文。"""
    blocks = []
    for i, h in enumerate(hits, 1):
        title = str(h.get("title", "")).strip() or ("知识 " + str(h.get("id", i)))
        content = str(h.get("content", "")).strip()
        blocks.append("[%d] %s\n%s" % (i, title, content))
    return "\n\n".join(blocks)


def _normalize(data):
    """把原始条目规整成统一结构，文件源与数据库源共用。"""
    if not isinstance(data, list):
        return []
    out = []
    for i, raw in enumerate(data):
        if not isinstance(raw, dict):
            continue
        title = str(raw.get("title", "")).strip()
        content = str(raw.get("content", "")).strip()
        if not content:
            continue
        out.append({
            "id": raw.get("id", i + 1),
            "title": title,
            "content": content,
        })
    return out


def load(path):
    """读取知识库；MySQL 优先，缺连接参数时回退文件，损坏返回空列表。"""
    if db.mysql_enabled():
        return _normalize(db.load_kb())
    p = Path(path)
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return []
    return _normalize(data)


def save(path, items):
    if db.mysql_enabled():
        db.save_kb(items)
        return
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def clean_items(raw):
    """后台提交的数据做一次规整，只留需要的字段并重新编号。"""
    out = []
    if not isinstance(raw, list):
        return out
    for i, r in enumerate(raw):
        if not isinstance(r, dict):
            continue
        content = str(r.get("content", "")).strip()
        if not content:
            continue
        out.append({
            "id": i + 1,
            "title": str(r.get("title", "")).strip(),
            "content": content,
        })
    return out
