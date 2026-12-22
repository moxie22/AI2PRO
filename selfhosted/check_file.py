# -*- coding: utf-8 -*-
"""规格 024 静态自检：文件服务的结构、解析、检索、降级、版本断言。不产截图。

检查范围：文件服务接口、两张表 DDL、路径穿越防护、文档解析、向量增量写入、
检索接入、开关、商品图片兼容、版本、评测集、配置与依赖。
"""
from pathlib import Path
import json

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
    print("== 文件服务接口 ==")
    fs = read("services/file_service.py")
    check("上传接口", '"/api/file/upload"' in fs)
    check("下载接口", '"/api/file/download"' in fs)
    check("列表接口", '"/api/file/list"' in fs)
    check("删除接口", "def do_DELETE" in fs)
    check("口令校验", "_authorized" in fs and "X-Admin-Token" in fs)
    check("哈希命名", "hashlib.sha256" in fs)
    check("分目录", "BIZ_DIRS" in fs and 'products' in fs and 'docs' in fs)
    check("路径穿越防护", "is_relative_to" in fs and "rel_path" in fs)
    check("去重复用", "duplicated" in fs and "get_file_by_hash" in fs)
    check("服务开关降级", "FILE_SERVICE" in fs and "503" in fs)

    print("== 后台解析任务 ==")
    check("后台线程", "threading.Thread" in fs and "_doc_worker" in fs)
    check("扫描间隔", "DOC_SCAN_INTERVAL" in fs)
    check("待解析扫描", "parse_pending_once" in fs and "pending_docs" in fs)
    check("解析状态流转", "set_parse_status" in fs and "failed" in fs)
    check("逐文件编码", "save_chunks" in fs and "upsert_embeddings" in fs)

    print("== 数据表 ==")
    db = read("db.py")
    check("file 表 DDL", "CREATE TABLE IF NOT EXISTS `file`" in db)
    check("file_chunk 表 DDL", "CREATE TABLE IF NOT EXISTS `file_chunk`" in db)
    check("哈希唯一索引", "uk_content_hash" in db)
    check("元数据读写", all(f in db for f in ("insert_file", "get_file_by_hash",
                                          "get_file_by_id", "list_files", "delete_file")))
    check("切片读写", "def save_chunks" in db and "def load_doc_items" in db)
    check("增量向量写入", "def upsert_embeddings" in db and "ON DUPLICATE KEY UPDATE" in db)

    print("== 文档解析 ==")
    dp = read("docparse.py")
    check("PDF 用 pypdf", "from pypdf import PdfReader" in dp)
    check("Word 用 python-docx", "from docx import Document" in dp)
    check("切片 500 字", "CHUNK_SIZE = 500" in dp)
    check("重叠 50 字", "CHUNK_OVERLAP = 50" in dp)
    check("失败抛异常", "raise ValueError" in dp)
    check("扩展名白名单", '".pdf"' in dp and '".docx"' in dp)

    print("== 检索接入 ==")
    rag = read("rag.py")
    check("文档路检索", "def doc_hybrid_search" in rag)
    check("两路融合", "def all_search" in rag and "doc_enabled" in rag)
    check("文档来源标注", '"source" == "doc"' in rag or '"source") == "doc"' in rag)
    check("上下文带文件名", "文档《" in rag and "chunk_index" in rag)
    core = read("services/chat_core.py")
    check("对话接入文档检索", "rag.all_search" in core and "doc_enabled" in core)
    check("观测字段扩展", "file_name" in core and "rrf_score" in core)
    kb = read("services/kb_service.py")
    check("知识库搜索接入文档", "rag.all_search" in kb and "doc_enabled" in kb)
    check("文档检索接口", '"/api/doc/search"' in kb)

    print("== 路由与端口 ==")
    common = read("services/common.py")
    check("文件服务开关默认 off",
          'FILE_SERVICE = os.environ.get("FILE_SERVICE", "off")' in common)
    check("文件服务端口", 'FILE_PORT", "8105"' in common)
    check("文件路由前缀", '("/api/file", "file")' in common)
    check("文档检索路由", '("/api/doc/search", "kb")' in common)

    print("== 商品图片兼容 ==")
    prod = read("products.py")
    check("URL 原样返回", 'key.startswith(("data:", "http://", "https://", "/"))' in prod)

    print("== 版本 ==")
    base = read("baseline.py")
    check("FLOW 推进 1.0.0.6", '"prefix": "FLOW", "version": "1.0.0.6"' in base)
    check("ITEM 推进 1.0.0.7", '"prefix": "ITEM", "version": "1.0.0.7"' in base)
    vdoc = (ROOT / "docs" / "版本基线.md").read_text(encoding="utf-8")
    check("版本基线一致", "FLOW1.0.0.7" in vdoc and "ITEM1.0.0.9" in vdoc)

    print("== 配置与依赖 ==")
    env = read(".env.example")
    check("env 文件服务开关", "FILE_SERVICE=off" in env)
    check("env 文件目录", "FILE_DIR" in env)
    req = read("requirements.txt")
    check("依赖 pypdf", "pypdf" in req)
    check("依赖 python-docx", "python-docx" in req)
    cw = read("docker-compose.windows.yml")
    check("compose file 服务", "services/file_service.py" in cw and "C:/cs-bot/files" in cw)
    check("compose 模型挂载", "C:/cs-bot/models:C:/app/models:ro" in cw)
    cg = read("docker-compose.yml")
    check("compose 非win file 服务", "services/file_service.py" in cg and "/app/files" in cg)

    print("== 评测集 ==")
    cases = ROOT / "specs" / "024-文件服务" / "评测集.json"
    check("评测集存在", cases.exists())
    if cases.exists():
        data = json.loads(cases.read_text(encoding="utf-8"))
        cs = data.get("cases", [])
        check("评测集不少于 10 组", len(cs) >= 10, "count=%d" % len(cs))
        check("评测集含正确切片标识", all("relevant_id" in c for c in cs))
        check("命中率目标 80%", "0.8" in str(data.get("target", "")) or data.get("target") == 0.8)

    print("\n规格 024 静态自检：%d 通过，%d 失败" % (ok, fail))
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
