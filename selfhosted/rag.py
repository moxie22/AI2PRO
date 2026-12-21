"""极简知识库检索（RAG）。

不依赖向量库、不调用 embedding 接口，只用 Python 标准库：
把文本切成"字/词片段"，按重合度打分，取最相关的几条喂给大模型。

知识库文件是一个 JSON 数组，每条形如：
    {"id": 1, "title": "营业时间", "content": "营业时间 9:00-21:00。"}

对 1~2 人访问的客服 demo，这种检索足够用；条目上千条时再考虑向量检索。
"""
import json
import re
import struct
from pathlib import Path
import db
import embedding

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


def semantic_search(query, items, top_k=3, ref_type="kb"):
    """语义检索：问题编码后与向量表做余弦相似度，映射回条目。

    向量表缺失、模型不可用、版本不匹配时返回空列表，不抛异常。
    """
    if not embedding.available() or not query.strip():
        return []
    vecs = embedding.encode([query])
    if not vecs or len(vecs[0]) != 512:
        return []
    rows = db.load_embeddings(ref_type, embedding.model_version())
    if not rows:
        return []
    import numpy as np
    q = np.array(vecs[0], dtype=np.float32)
    by_id = {}
    for it in items:
        rid = str(it.get("id", ""))
        if rid not in by_id:
            by_id[rid] = it
    scored = []
    for rid, (blob, _hash) in rows.items():
        if rid not in by_id:
            continue
        vec = np.array(struct.unpack("<512f", blob[:2048]), dtype=np.float32)
        sim = float(np.dot(q, vec))
        row = dict(by_id[rid])
        row["score"] = round(sim, 4)
        row["source"] = "semantic"
        scored.append((sim, row))
    scored.sort(key=lambda x: -x[0])
    return [row for _, row in scored[:top_k]]


def hybrid_search(query, items, top_k=3, ref_type="kb"):
    """字面检索与语义检索各取 top_k，用 RRF 融合去重排序。

    语义路不可用时返回字面结果并标注 source，行为与 search 一致。
    RRF 分数 = 各路 1/(60+排名) 求和，排名从 1 起。
    """
    literal = search(query, items, top_k=top_k)
    for h in literal:
        h["source"] = "literal"
    semantic = semantic_search(query, items, top_k=top_k, ref_type=ref_type)
    if not semantic:
        return literal
    literal_ids = {str(h.get("id", i)) for i, h in enumerate(literal, 1)}
    semantic_ids = {str(h.get("id", i)) for i, h in enumerate(semantic, 1)}
    rrf = {}
    detail = {}
    for rank, h in enumerate(literal, 1):
        key = str(h.get("id", rank))
        rrf[key] = rrf.get(key, 0.0) + 1.0 / (60 + rank)
        detail.setdefault(key, dict(h))
    for rank, h in enumerate(semantic, 1):
        key = str(h.get("id", rank))
        rrf[key] = rrf.get(key, 0.0) + 1.0 / (60 + rank)
        row = detail.setdefault(key, dict(h))
        row["semantic_score"] = h.get("score")
    ranked = sorted(rrf.keys(), key=lambda k: -rrf[k])[:top_k]
    out = []
    for key in ranked:
        row = dict(detail[key])
        if key in literal_ids and key in semantic_ids:
            row["source"] = "both"
        elif key in semantic_ids:
            row["source"] = "semantic"
        else:
            row["source"] = "literal"
        row["rrf_score"] = round(rrf[key], 6)
        out.append(row)
    return out


def doc_items():
    """读取已解析文档切片作为检索条目，复用 db.load_doc_items。"""
    return db.load_doc_items()


def doc_hybrid_search(query, top_k=3):
    """文档路检索：字面 + 语义混合召回，复用与知识库相同的 RRF 融合。

    文档未解析、模型不可用、版本不匹配时自动降级为字面检索或返回空。
    """
    items = doc_items()
    if not items:
        return []
    return hybrid_search(query, items, top_k=top_k, ref_type="doc")


def all_search(query, kb_items, top_k=3, doc_enabled=False):
    """知识库与文档两路检索合并，按 RRF 分数统一排序取 top_k。

    doc_enabled 为 False 或文档无命中时，结果与 023 的知识库检索一致。
    两路同分时用来源标注区分，命中文档带文件名与切片序号供前端标注出处。
    """
    kb_hits = hybrid_search(query, kb_items, top_k=top_k, ref_type="kb")
    if not doc_enabled:
        return kb_hits
    doc_hits = doc_hybrid_search(query, top_k=top_k)
    if not doc_hits:
        return kb_hits
    # 统一 id 命名空间，避免知识库与文档 id 撞车。
    for h in kb_hits:
        h["_key"] = "kb:" + str(h.get("id", ""))
    for h in doc_hits:
        h["_key"] = "doc:" + str(h.get("id", ""))
    merged = {}
    for h in kb_hits + doc_hits:
        key = h["_key"]
        rrf = h.get("rrf_score")
        if rrf is None:
            rrf = 1.0 / (60 + 1)
        merged.setdefault(key, []).append((rrf, h))
    out = []
    for key, group in merged.items():
        best_rrf, row = max(group, key=lambda x: x[0])
        row = dict(row)
        row["rrf_score"] = round(best_rrf, 6)
        row.pop("_key", None)
        if row.get("source") == "doc":
            row["source"] = "doc"
        out.append(row)
    out.sort(key=lambda x: -x.get("rrf_score", 0))
    return out[:top_k]


def fmt_context(hits):
    """把命中条目拼成给模型看的上下文。文档命中带文件名与切片序号。"""
    blocks = []
    for i, h in enumerate(hits, 1):
        title = str(h.get("title", "")).strip() or ("知识 " + str(h.get("id", i)))
        content = str(h.get("content", "")).strip()
        if h.get("source") == "doc":
            title = "文档《%s》第%s段" % (h.get("file_name", title),
                                     h.get("chunk_index", i))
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
