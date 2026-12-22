# -*- coding: utf-8 -*-
"""文档检索评测：用评测集计算文档路检索的命中率与延迟（规格 024）。

只读运行，不改数据。从规格目录读切片样本与评测集，用 embedding 编码建内存向量表，
模拟文档已解析入库状态，再对每个 query 跑 doc 路混合检索，统计 top_k 命中率与 P95。
命中率口径：命中组数 ÷ 测试组数 × 100%，命中判据为 top_k 含 relevant_id。

用法：
    python eval_doc.py
"""
import json
import time
from pathlib import Path

import db
import rag
import embedding
import migrate

BASE = Path(__file__).resolve().parent
SPEC = BASE.parent / "specs" / "024-文件服务"


def percentile(values, p):
    if not values:
        return 0
    s = sorted(values)
    idx = min(len(s) - 1, int(len(s) * p / 100))
    return s[idx]


def main():
    if not embedding.available():
        print("错误：embedding 模型不可用，无法评测。")
        return
    cases = json.loads((SPEC / "评测集.json").read_text(encoding="utf-8"))
    sample = json.loads((SPEC / "文档切片样本.json").read_text(encoding="utf-8"))
    items = sample["items"]
    top_k = cases.get("top_k", 3)

    # 用内存向量表模拟文档已编码入库，避免依赖 MySQL 与后台解析。
    table = {}
    for it in items:
        text = it["content"]
        vecs = embedding.encode([text])
        if vecs and len(vecs[0]) == 512:
            table[it["id"]] = (migrate._pack(vecs[0]), migrate._content_hash(text))
    orig_load = db.load_embeddings
    orig_items = db.load_doc_items
    db.load_embeddings = lambda ref_type, ver: table if ref_type == "doc" else {}
    db.load_doc_items = lambda: items

    hit = 0
    latencies = []
    misses = []
    for c in cases["cases"]:
        q = c["query"]
        rid = str(c["relevant_id"])
        t0 = time.time()
        hits = rag.doc_hybrid_search(q, top_k=top_k)
        latencies.append(round((time.time() - t0) * 1000, 2))
        got = [str(h.get("id")) for h in hits]
        ok = rid in got
        hit += 1 if ok else 0
        if not ok:
            misses.append((q, rid, got))

    db.load_embeddings = orig_load
    db.load_doc_items = orig_items
    total = len(cases["cases"])
    rate = round(hit / total * 100, 2) if total else 0
    p95 = percentile(latencies, 95)
    print("命中率: %d/%d = %.2f%%（目标 %.0f%%）" %
          (hit, total, rate, cases.get("target", 0.8) * 100))
    print("检索延迟 P95: %.2f ms" % p95)
    print("未命中: %s" % ("无" if not misses else ""))
    for q, rid, got in misses:
        print("  %s -> 期望 %s, 得到 %s" % (q, rid, got))


if __name__ == "__main__":
    main()
