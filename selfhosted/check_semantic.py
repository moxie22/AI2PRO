# -*- coding: utf-8 -*-
"""规格 023 静态自检：向量语义检索的结构与降级断言。不产截图。

检查范围：embedding 模块、向量表 DDL、混合检索、开关、观测字段、版本、评测集。
"""
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
ok = 0
fail = 0


def check(name, cond, detail=""):
    global ok, fail
    if cond:
        ok += 1
        print("  ok  %s" % name)
    else:
        fail += 1
        print("FAIL  %s %s" % (name, detail))


def read(rel):
    return (BASE / rel).read_text(encoding="utf-8")


def main():
    print("== embedding 模块 ==")
    emb = read("embedding.py")
    check("模型版本常量", "MODEL_VERSION" in emb and "bge-small-zh-v1.5" in emb)
    check("512 维", "512" in emb)
    check("可用性检测", "def available()" in emb and "def _load()" in emb)
    check("L2 归一化", "np.linalg.norm" in emb)
    check("CLS 句向量", "out[:, 0, :]" in emb or "[:,0,:]" in emb)
    check("失败降级不抛异常", "_failed = True" in emb and "return []" in emb)

    print("== 向量表 ==")
    db = read("db.py")
    check("embedding 表 DDL", "CREATE TABLE IF NOT EXISTS embedding" in db)
    check("向量 BLOB", "`vector` BLOB" in db)
    check("内容哈希", "content_hash" in db)
    check("版本索引", "idx_model_version" in db)
    check("读向量函数", "def load_embeddings" in db)
    check("写向量函数", "def save_embeddings" in db)
    check("计数函数", "def count_embeddings" in db)

    print("== 混合检索 ==")
    rag = read("rag.py")
    check("语义检索函数", "def semantic_search" in rag)
    check("混合检索函数", "def hybrid_search" in rag)
    check("RRF 融合", "1.0 / (60 + rank)" in rag)
    check("来源标注", '["source"] = "both"' in rag and '["source"] = "semantic"' in rag)
    check("语义不可用返回空", "if not embedding.available()" in rag)
    check("点积算余弦", "np.dot(q, vec)" in rag)

    print("== 开关与接入 ==")
    common = read("services/common.py")
    check("语义开关默认 off", 'SEMANTIC_SEARCH = os.environ.get("SEMANTIC_SEARCH", "off")' in common)
    core = read("services/chat_core.py")
    check("对话按开关切换", "SEMANTIC_SEARCH" in core and
          ("rag.hybrid_search" in core or "rag.all_search" in core))
    check("降级标注", "literal(fallback)" in core)
    check("观测字段扩展", "semantic_score" in core and '"source"' in core)
    kb = read("services/kb_service.py")
    check("知识库搜索接入", ("rag.hybrid_search" in kb or "rag.all_search" in kb)
          and "semantic" in kb)

    print("== 向量化入口 ==")
    mig = read("migrate.py")
    check("embed 命令入口", 'sys.argv[1] == "embed"' in mig)
    check("三类编码", '"kb"' in mig and '"product"' in mig and '"ontology"' in mig)
    check("float32 打包", "struct.pack" in mig and "2048" in mig or "%df" in mig)

    print("== 版本与评测 ==")
    base = read("baseline.py")
    check("FLOW 已推进（023 起 1.0.0.5，024 起 1.0.0.6）",
          '"version": "1.0.0.6"' in base and "FLOW" in base)
    check("无 RAG 模块", '"prefix": "RAG"' not in base)
    cases = ROOT / "specs" / "023-向量语义检索" / "评测集.json"
    check("评测集存在", cases.exists())
    if cases.exists():
        import json
        data = json.loads(cases.read_text(encoding="utf-8"))
        check("评测集不少于 20 组", len(data.get("cases", [])) >= 20,
              "count=%d" % len(data.get("cases", [])))
        check("评测集含正确条目 id", all("relevant_id" in c for c in data.get("cases", [])))

    print("== 文档 ==")
    env = read(".env.example")
    check("env 语义开关", "SEMANTIC_SEARCH" in env)
    check("env 模型目录", "EMBEDDING_MODEL_DIR" in env)
    req = read("requirements.txt")
    check("依赖 onnxruntime", "onnxruntime" in req)
    check("依赖 numpy", "numpy" in req)
    check("依赖 tokenizers", "tokenizers" in req)

    print("\n规格 023 静态自检：%d 通过，%d 失败" % (ok, fail))
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
