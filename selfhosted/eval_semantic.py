# -*- coding: utf-8 -*-
"""语义检索评测：用评测集计算命中率与检索延迟。

只读运行，不改数据。从 API 或本地 kb.json 读知识库，用 embedding 编码建内存向量表，
再对评测集的每个 query 跑 hybrid_search，统计 top_k 命中率与 P95 延迟。

用法：
    python eval_semantic.py --kb-url http://127.0.0.1:8000/api/kb \
        --cases specs/023-向量语义检索/评测集.json
"""
import argparse
import json
import struct
import time
from pathlib import Path

import db
import rag
import embedding
import migrate

BASE = Path(__file__).resolve().parent


def load_kb(kb_url):
    if kb_url:
        import urllib.request
        data = json.loads(urllib.request.urlopen(kb_url, timeout=20).read().decode())
        return data.get("items", [])
    p = BASE / "data" / "kb.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return []


def build_vector_table(items):
    """把知识库编码成内存向量表，模拟已建库状态。"""
    table = {}
    for it in items:
        text = migrate._kb_text(it)
        vecs = embedding.encode([text])
        if vecs and len(vecs[0]) == 512:
            table[str(it.get("id"))] = (migrate._pack(vecs[0]), migrate._content_hash(text))
    return table


def percentile(values, p):
    if not values:
        return 0
    s = sorted(values)
    idx = min(len(s) - 1, int(len(s) * p / 100))
    return s[idx]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kb-url", default="")
    ap.add_argument("--cases", default=str(BASE.parent / "specs" / "023-向量语义检索" / "评测集.json"))
    ap.add_argument("--top-k", type=int, default=3)
    args = ap.parse_args()

    if not embedding.available():
        print("错误：embedding 模型不可用，无法评测。")
        return

    cases = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    items = load_kb(args.kb_url)
    if not items:
        print("错误：知识库为空。")
        return

    table = build_vector_table(items)
    orig = db.load_embeddings
    db.load_embeddings = lambda ref_type, ver: table if ref_type == "kb" else {}

    hit = 0
    latencies = []
    details = []
    for c in cases["cases"]:
        q = c["query"]
        rid = str(c["relevant_id"])
        t0 = time.time()
        hits = rag.hybrid_search(q, items, top_k=args.top_k, ref_type="kb")
        latencies.append(round((time.time() - t0) * 1000, 2))
        got = [str(h.get("id")) for h in hits]
        ok = rid in got
        hit += 1 if ok else 0
        details.append({"query": q, "expect": rid, "got": got, "ok": ok,
                        "sources": [h.get("source") for h in hits]})

    db.load_embeddings = orig
    total = len(cases["cases"])
    rate = round(hit / total * 100, 2) if total else 0
    p95 = percentile(latencies, 95)
    print("命中率: %d/%d = %.2f%%" % (hit, total, rate))
    print("检索延迟 P95: %.2f ms" % p95)
    print("未命中:")
    miss = [d for d in details if not d["ok"]]
    if not miss:
        print("  无")
    for d in miss:
        print("  %s -> 期望 %s, 得到 %s" % (d["query"], d["expect"], d["got"]))


if __name__ == "__main__":
    main()
