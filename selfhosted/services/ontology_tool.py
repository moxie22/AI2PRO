"""商品本体检索工具：给客服读商品品类知识。

两层检索：
  召回层 —— 只在品类名称、同义词、英文名、类目路径上比对，回答"客户问的是哪个品类"。
            相似度低于门槛就返回未覆盖，不用相近品类硬凑。
  检索层 —— 在召回的候选品类内部，按客户问题取相关片段：
            问规格取属性及可选值，问区别取边界说明，问定义取类目定义。

知识文件 data/ontology.json 为服务器运行态数据，每次调用重新读取，改完即生效。
只用 Python 标准库。文件缺失或损坏时返回未覆盖提示，不让客服崩掉。
"""
import json
import re
from pathlib import Path
import calc_cache
import db

_HERE = Path(__file__).resolve().parent
DATA = (_HERE.parent if _HERE.name == "services" else _HERE) / "data" / "ontology.json"

_TOKEN_RE = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]", re.I)
_ZH_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")

# 召回时忽略的虚词和问句套话，避免"螺丝的规格有哪些"里"的/有哪些"稀释命中率
_STOPWORDS = set("的 了 和 与 及 或 在 是 有 个 些 哪 什么 怎么 多少 多大 请问 我想 一下 "
                 "关于 这个 那个 可以 帮我 告诉 一下 的 吗 呢 吧 啊 规格 参数 区别 介绍".split())

# 召回门槛：低于这个分就当作没命中，避免"螺丝"被答成"螺丝批"
RECALL_MIN = 0.34
RECALL_TOP = 3

# 检索层维度关键词：客户问哪个方面，就取哪部分内容
_SPEC_WORDS = ("规格", "参数", "容量", "功率", "材质", "尺寸", "颜色", "功能",
               "多少", "多大", "有哪", "可选", "单位", "型号", "配置", "重量", "电压")
_DIFF_WORDS = ("区别", "不同", "差别", "比较", "对比", "和", "与", "vs", "还是",
               "容易混", "分不清", "哪种")
_DEF_WORDS = ("是什么", "定义", "什么叫", "了解", "介绍")


def _tokens(text):
    s = (text or "").lower()
    toks = set(_TOKEN_RE.findall(s))
    for run in _ZH_RUN_RE.findall(s):
        for i in range(len(run) - 1):
            toks.add(run[i:i + 2])
    return toks


def load():
    """读取本体知识：MySQL 优先，缺连接参数时回退文件，损坏返回空列表。"""
    if db.mysql_enabled():
        return db.load_ontology()
    if not DATA.exists():
        return []
    try:
        data = json.loads(DATA.read_text(encoding="utf-8"))
    except Exception:
        return []
    return data.get("items") if isinstance(data, dict) else (data if isinstance(data, list) else [])


def count():
    """后台状态显示用：本体条目数，复用轻量检索索引避免扫主键索引。"""
    if db.mysql_enabled():
        index = db.ensure_ontology_search_index()
        if index is not None:
            return len(index)
        try:
            conn = db._connect()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) FROM ontology")
                    return int(cur.fetchone()[0])
            finally:
                conn.close()
        except Exception:
            pass
    return len(load())


def paginate(page=1, size=20, q=""):
    """后台浏览用：分页返回本体条目完整标准。

    q 为空时按原顺序；非空时按名称/别名/术语/编码做子串匹配。
    返回 {total, page, size, pages, items}。
    """
    kw = (q or "").strip().lower()
    try:
        psize = max(1, min(100, int(size)))
    except (TypeError, ValueError):
        psize = 20
    # 直接按库分页或粗筛，避免为 20 条展示传输并解析全部 26MB 本体
    if db.mysql_enabled():
        try:
            db.ensure_ontology_search_index()
            conn = db._connect()
            try:
                with conn.cursor() as cur:
                    if kw:
                        index = db.ensure_ontology_search_index()
                        if index is None:
                            # 索引不可用时退回原路径，保证检索功能不中断
                            cur.execute("SELECT `payload` FROM ontology WHERE LOWER(`payload`) LIKE %s",
                                        ("%" + kw + "%",))
                            matched = []
                            for (payload,) in cur.fetchall():
                                try:
                                    it = json.loads(payload)
                                except Exception:
                                    continue
                                fields = [it.get("name", ""), it.get("ontologyId", ""),
                                          it.get("categoryCode", "")]
                                fields += list(it.get("synonyms") or []) + list(it.get("terms") or [])
                                if any(kw in str(f).lower() for f in fields):
                                    matched.append(it)
                            total = len(matched)
                            pages = max(1, (total + psize - 1) // psize)
                            try:
                                pnum = max(1, min(pages, int(page)))
                            except (TypeError, ValueError):
                                pnum = 1
                            return {"total": total, "page": pnum, "size": psize,
                                    "pages": pages,
                                    "items": matched[(pnum - 1) * psize:pnum * psize]}
                        hit_ids = [oid for oid, fields in index
                                   if any(kw in str(f) for f in fields)]
                        total = len(hit_ids)
                        pages = max(1, (total + psize - 1) // psize)
                        try:
                            pnum = max(1, min(pages, int(page)))
                        except (TypeError, ValueError):
                            pnum = 1
                        page_ids = hit_ids[(pnum - 1) * psize:pnum * psize]
                        items = []
                        if page_ids:
                            ph = ",".join(["%s"] * len(page_ids))
                            cur.execute("SELECT `payload` FROM ontology WHERE `id` IN (" + ph + ") "
                                        "ORDER BY `id`", page_ids)
                            for (payload,) in cur.fetchall():
                                try:
                                    items.append(json.loads(payload))
                                except Exception:
                                    continue
                        return {"total": total, "page": pnum, "size": psize,
                                "pages": pages, "items": items}
                    index = db.ensure_ontology_search_index()
                    if index is not None:
                        total = len(index)
                    else:
                        cur.execute("SELECT COUNT(*) FROM ontology")
                        total = int(cur.fetchone()[0])
                    pages = max(1, (total + psize - 1) // psize)
                    try:
                        pnum = max(1, min(pages, int(page)))
                    except (TypeError, ValueError):
                        pnum = 1
                    cur.execute("SELECT `payload` FROM ontology ORDER BY `id` LIMIT %s OFFSET %s",
                                (psize, (pnum - 1) * psize))
                    items = []
                    for (payload,) in cur.fetchall():
                        try:
                            items.append(json.loads(payload))
                        except Exception:
                            continue
                    return {"total": total, "page": pnum, "size": psize,
                            "pages": pages, "items": items}
            finally:
                conn.close()
        except Exception:
            pass
    items = load()
    if kw:
        def match(it):
            fields = [it.get("name", ""), it.get("ontologyId", ""),
                      it.get("categoryCode", "")]
            fields += list(it.get("synonyms") or []) + list(it.get("terms") or [])
            return any(kw in str(f).lower() for f in fields)
        items = [it for it in items if match(it)]
    total = len(items)
    try:
        size = max(1, min(100, int(size)))
    except (TypeError, ValueError):
        size = 20
    pages = max(1, (total + size - 1) // size)
    try:
        page = max(1, min(pages, int(page)))
    except (TypeError, ValueError):
        page = 1
    start = (page - 1) * size
    return {
        "total": total,
        "page": page,
        "size": size,
        "pages": pages,
        "items": items[start:start + size],
    }


def _recall_score(query, item):
    """召回打分：只比品类词，品类名命中额外加权。"""
    q = _tokens(query) - _tokens(" ".join(_STOPWORDS))
    if not q:
        return 0.0
    terms = [item.get("name", "")] + list(item.get("synonyms") or [])
    body = _tokens(" ".join(terms))
    hit = q & body
    if not hit:
        return 0.0
    base = len(hit) / len(q)
    name = item.get("name", "")
    name_hit = len(q & _tokens(name)) / len(q)
    # 查询词整段出现在品类名或同义词里，是最强信号（"保健壶"整词命中养生壶同义词）
    qset = set(q)
    exact = 0.0
    for term in [name] + list(item.get("synonyms") or []):
        toks = _tokens(term)
        tset = set(toks)
        if len(tset) >= 2 and tset.issubset(qset):
            exact = 0.5
            break
        if len(qset) >= 2 and qset.issubset(tset):
            exact = max(exact, 0.4)
            break
    return round(base + 0.6 * name_hit + exact, 4)


def recall(query, items, top_k=RECALL_TOP, min_score=RECALL_MIN):
    """召回层：返回最相似的候选品类。"""
    ranked = []
    for it in items:
        s = _recall_score(query, it)
        if s >= min_score:
            ranked.append((s, it))
    ranked.sort(key=lambda x: -x[0])
    picked = ranked[:top_k]
    # 去串味：若第一名明显领先（分差超过 0.15），只保留第一名。
    # 例：问"养生壶容量"时"养生茶饮"靠"养生"二字上榜，应剔除。
    if len(picked) > 1 and picked[0][0] - picked[1][0] > 0.15:
        picked = picked[:1]
    return picked


def _pick_facet(query, item):
    """检索层：按问题维度从候选品类里取相关片段。"""
    parts = []
    name = item.get("name", "")

    want_diff = any(w in query for w in _DIFF_WORDS)
    want_def = any(w in query for w in _DEF_WORDS)
    want_spec = any(w in query for w in _SPEC_WORDS)

    # 定义 / 归属
    if want_def or not (want_diff or want_spec):
        path = item.get("categoryPath") or "/".join(item.get("subClassOf", [])[::-1])
        if path:
            parts.append("类目归属：%s" % path)
        ex = item.get("exclusions") or []
        if ex and want_def:
            parts.append("易混淆与边界：" + "；".join(str(x) for x in ex[:4]))

    # 规格属性：全给或按问题里提到的属性名筛
    if want_spec or not want_diff:
        attrs = item.get("attrs") or []
        picked = attrs
        if want_spec:
            mentioned = [a for a in attrs if a.get("name") and a["name"] in query]
            if mentioned:
                picked = mentioned
        lines = []
        for a in picked[:12]:
            if not a.get("name"):
                continue
            vals = a.get("values") or []
            examples = a.get("examples") or []
            unit = ("，单位" + a["unit"]) if a.get("unit") else ""
            if vals:
                lines.append("%s：%s%s" % (a["name"], "、".join(str(v) for v in vals[:8]), unit))
            elif examples:
                lines.append("%s：如 %s%s" % (a["name"], " / ".join(str(v) for v in examples[:8]), unit))
            else:
                lines.append("%s：%s%s" % (a["name"], a.get("type", ""), unit))
        if lines:
            parts.append("品类规格（共 %d 项属性）：\n%s" % (len(attrs), "\n".join(lines)))

    # 品类区别：取边界与易混淆说明
    if want_diff:
        ex = item.get("exclusions") or []
        disjoint = item.get("disjointWith") or []
        if ex:
            parts.append("与相近品类的边界：" + "；".join(str(x) for x in ex[:5]))
        elif disjoint:
            parts.append("互斥品类：" + "、".join(str(x) for x in disjoint[:8]))
        parts.append("提示：本条说明的是品类层面的区别，具体商品请以商品页参数为准。")

    return parts


def query(query_text, top_k=RECALL_TOP):
    """主入口：两层检索，返回结构化结果。"""
    qt = (query_text or "").strip()
    if not qt:
        return {"ok": False, "error": "缺少查询内容"}
    ck = "onto:query:%s:%s" % (top_k, qt)
    hit = calc_cache.get(ck)
    if hit is not None:
        return hit
    out = _query_uncached(qt, top_k)
    calc_cache.set(ck, out)
    return out


def _query_uncached(qt, top_k):
    items = load()
    if not items:
        return {"ok": False, "error": "本体知识未加载"}

    cands = recall(qt, items, top_k=top_k)
    if not cands:
        return {
            "ok": True,
            "found": False,
            "answer": "本体知识库里没有这个问题的相关品类，无法回答。请不要编造。",
            "hits": [],
        }

    blocks = []
    hits = []
    for score, item in cands:
        facets = _pick_facet(qt, item)
        if not facets:
            continue
        name = item.get("name", "")
        syns = item.get("synonyms") or []
        head = "品类：%s" % name
        if syns:
            head += "（也叫 %s）" % "、".join(str(x) for x in syns[:5])
        blocks.append(head + "\n" + "\n".join(facets))
        hits.append({"name": name, "score": score,
                     "source": item.get("source", name)})

    if not blocks:
        return {
            "ok": True,
            "found": False,
            "answer": "本体知识里没有这个问题的相关内容，无法回答。请不要编造。",
            "hits": [],
        }

    answer = (
        "以下是从商品本体知识检索到的品类信息，请据此回答。"
        "问规格时按'这个品类通常有 X/Y/Z 等规格，你需要哪一种？'的方式回答，"
        "并说明这是品类共性、具体商品以商品页为准；没有的信息不要编造。\n\n"
        + "\n\n".join(blocks)
    )
    return {"ok": True, "found": True, "answer": answer, "hits": hits}
