# -*- coding: utf-8 -*-
"""商品审核规则数据层：加载类目池、属性模板、品牌库、单位库与禁售/放行清单。

数据来自两份治理 Excel（商品治理结果.xlsx、违禁词与不可售品牌品类清单.xlsx），
以 gzip JSON 形式随 services/ 挂载，不依赖知识库向量检索，确保规则命中可精确举证。
"""
import gzip
import json
import re
import threading
import unicodedata
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "audit_data"
_LOCK = threading.RLock()
_CACHE = {}

_ALIAS_SPLIT = re.compile(r"[；;、,，/()（）\[\]【】]+")
_SPACE_RE = re.compile(r"\s+")


def _load(name):
    with _LOCK:
        if name in _CACHE:
            return _CACHE[name]
        p = DATA_DIR / (name + ".json.gz")
        if not p.exists():
            raise FileNotFoundError("商品审核规则数据缺失：" + str(p))
        with gzip.open(p, "rb") as f:
            obj = json.loads(f.read().decode("utf-8"))
        _CACHE[name] = obj
        return obj


def norm(value):
    """SOP 硬约束 7：去首尾空格、全角转半角、英文不分大小写、中文括号转半角。不做同义改写。"""
    s = unicodedata.normalize("NFKC", str(value if value is not None else "")).strip()
    return s.lower()


def norm_compact(value):
    """品牌/单位/属性值比对用：在 norm 基础上去掉内部空白与常见标点变体。"""
    s = norm(value)
    return _SPACE_RE.sub("", s)


def aliases(value):
    """把一个映射库字段拆成别名集合，同时保留整串写法。"""
    s = str(value or "").strip()
    if not s:
        return []
    out = [s]
    for part in _ALIAS_SPLIT.split(s):
        t = part.strip()
        if t and t not in out:
            out.append(t)
    return out


def meta():
    return _load("meta")


def catalog():
    """类目编码 -> [一级,二级,三级,四级,税率,税收货物名称,匹配状态]"""
    return _load("catalog")


def attribute_master():
    """属性代码 -> [名称,类型,必填档位,身份层级,量纲/对象引用,值域形态,全量枚举值]"""
    return _load("attr_master")


def cat_attrs():
    """类目编码 -> [属性代码]"""
    return _load("cat_attrs")


def cat_attr_specs():
    """类目编码 -> {属性代码: [属性值, 属性说明]}"""
    return _load("cat_attr_specs")


def attr_name_overrides():
    """属性代码 -> 挂载表中的属性名称（与属性主数据不同名时）"""
    return _load("attr_name_overrides")


def units():
    return _load("units")


def brands():
    return _load("brands")


def rules():
    return _load("rules")


class RuleBook:
    """一次性构建索引，避免每条商品重复遍历全量规则。"""

    def __init__(self):
        self.catalog = catalog()
        self.attr_master = attribute_master()
        self.cat_attrs = cat_attrs()
        self.cat_attr_specs = cat_attr_specs()
        self.name_overrides = attr_name_overrides()
        self.units = units()
        self.brands = brands()
        self.rules = rules()
        self.meta = meta()

        # 类目路径索引：路径文本 -> 编码；末级名称 -> [编码]
        self.path_to_code = {}
        self.leaf_to_codes = {}
        for code, lv in self.catalog.items():
            path = ">".join(lv[:4])
            self.path_to_code[path] = code
            self.leaf_to_codes.setdefault(lv[3], []).append(code)

        # 单位索引：规范化写法 -> [单位记录]
        self.unit_index = {}
        for u in self.units:
            code, zh, role, alias_str, conv = u
            for w in [code, zh] + aliases(alias_str):
                k = norm_compact(w)
                if k:
                    self.unit_index.setdefault(k, []).append(u)
        self.sales_units = {norm_compact(u[0]): u for u in self.units if u[2] == "销售单位"}

        # 品牌索引：规范化写法 -> [品牌记录]
        self.brand_index = {}
        for b in self.brands:
            code, zh, alias_str = b
            for w in [code, zh] + aliases(alias_str):
                k = norm_compact(w)
                if k:
                    self.brand_index.setdefault(k, []).append(b)

        # 生效规则（保留全部字段原文用于举证）
        self.banned = [x for x in self.rules["banned_words"] if x[2] == "是"]
        self.unsellable_brands = [x for x in self.rules["unsellable_brands"] if x[2] == "是"]
        self.unsellable_categories = [x for x in self.rules["unsellable_categories"] if x[2] == "是"]
        self.whitelist = [x for x in self.rules["whitelist"] if x[2] == "是"]

        # 白名单去重（同名多条保留所有规则族与理由，输出时取首条并注明同词多条）
        self.white_map = {}
        for w in self.whitelist:
            self.white_map.setdefault(norm_compact(w[0]), w)

        # 词级最大匹配词典：white > ban > other
        entries = {}

        def put(word, kind, payload):
            k = norm_compact(word)
            if not k or len(k) < 1:
                return
            cur = entries.setdefault(k[0], {})
            if kind == "white":
                cur[k] = (kind, payload)
            elif kind == "ban" and cur.get(k, ("", None))[0] != "white":
                cur[k] = (kind, payload)
            elif kind == "other" and k not in cur:
                cur[k] = (kind, payload)

        for w in self.whitelist:
            put(w[0], "white", w)
        for b in self.banned:
            # 模式类写法含 + / 空格描述，不做字面词级匹配
            if any(ch in b[0] for ch in ("+", "/")):
                continue
            put(b[0], "ban", b)
        for lv in self.catalog.values():
            for name in lv[:4]:
                put(name, "other", None)
        for b in self.brands:
            for w in [b[1], b[0]] + aliases(b[2]):
                if len(norm_compact(w)) >= 2:
                    put(w, "other", None)
        for u in self.units:
            for w in [u[1], u[0]] + aliases(u[3]):
                if len(norm_compact(w)) >= 2:
                    put(w, "other", None)
        for a in self.attr_master.values():
            if len(norm_compact(a[0])) >= 2:
                put(a[0], "other", None)
        # 常见语境词：保证“酒”作为“酒店”的构词成分不算命中（SOP 示例四）
        for w in ("酒店", "酒店用品", "酒店家具", "酒店枕头", "酒店拖鞋", "酒红", "料酒",
                  "酒精", "碘酒", "酒曲", "酒石酸", "最生活", "工具枪", "热风枪",
                  "枪式摄像机", "消防枪", "泡沫枪", "儿童玩具枪", "防爆工具", "防爆灯具",
                  "防爆电器", "防爆对讲机", "军迷服饰", "军迷鞋靴", "旅游鞋", "观光车",
                  "观光电梯", "娱乐音箱", "按摩器", "按摩锤", "足浴盆", "水族器材",
                  "鱼缸", "宠物食品用品", "中华铅笔", "中华牙膏", "绿植盆栽", "花卉盆栽"):
            put(w, "other", None)
        for w in self.whitelist:
            put(w[0], "white", w)

        # 按首字符 + 词长分桶，词级扫描复杂度 O(n * max_word_len)，避免逐字符遍历上万词条
        self.lexicon = {}
        self.lexicon_maxlen = {}
        for first, words in entries.items():
            buckets = {}
            for word, pair in words.items():
                buckets.setdefault(len(word), {})[word] = pair
            self.lexicon[first] = buckets
            self.lexicon_maxlen[first] = max(buckets)

    def attr_name(self, code):
        return self.name_overrides.get(code) or (self.attr_master.get(code) or [""])[0]

    def category_of(self, code):
        return self.catalog.get(str(code or "").strip())

    def category_template(self, code):
        key = str(code or "").strip()
        codes = self.cat_attrs.get(key) or []
        specs = self.cat_attr_specs.get(key) or {}
        return [(c, self.attr_name(c), (self.attr_master.get(c) or []), specs.get(c, ["", ""]))
                for c in codes]

    def attr_spec(self, code, attr_code):
        return (self.cat_attr_specs.get(str(code or "").strip()) or {}).get(attr_code, ["", ""])

    def match_brand(self, value):
        """返回 (品牌记录, 匹配方式)；品牌原值、代码、中文名、别名全匹配。"""
        v = norm_compact(value)
        if not v:
            return None, ""
        hit = self.brand_index.get(v)
        if hit:
            return hit[0], "精确匹配"
        # 如 deli(得力) / 得力（deli） 等组合写法，按分隔符拆短词后查索引
        for token in _ALIAS_SPLIT.split(v):
            t = token.strip()
            if t and t in self.brand_index:
                return self.brand_index[t][0], "别名命中"
        return None, ""

    def match_unit(self, value, role=None):
        v = norm_compact(value)
        if not v:
            return None
        hits = self.unit_index.get(v) or []
        if role:
            role_hits = [x for x in hits if x[2] == role]
            if role_hits:
                return role_hits[0]
        return hits[0] if hits else None

    def word_scan(self, text):
        """词级最大匹配扫描：返回 [(词, kind, payload)]，whitelist 优先于 banned，长词优先于短词。"""
        s = norm_compact(text)
        out = []
        i = 0
        n = len(s)
        while i < n:
            c = s[i]
            buckets = self.lexicon.get(c)
            if not buckets:
                i += 1
                continue
            matched = None
            max_len = min(self.lexicon_maxlen[c], n - i)
            for ln in range(max_len, 0, -1):
                bucket = buckets.get(ln)
                if bucket:
                    cand = bucket.get(s[i:i + ln])
                    if cand is not None:
                        matched = (s[i:i + ln], cand[0], cand[1], ln)
                        break
            if matched:
                word, kind, payload, ln = matched
                out.append((word, kind, payload))
                i += ln
            else:
                i += 1
        return out

    def banned_hits(self, text, scene, fields_label):
        """按影响场景做词级精确命中与白名单放行判定，返回 (命中列表, 放行列表)。"""
        if not text:
            return [], []
        scene_norm = str(scene or "")
        hits, released = [], []
        seen_hit = set()
        seen_rel = set()
        for word, kind, payload in self.word_scan(text):
            if kind == "white" and payload:
                w = payload[0]
                if norm_compact(w) not in seen_rel:
                    seen_rel.add(norm_compact(w))
                    released.append({
                        "word": w, "family": payload[3], "reason": payload[1],
                        "source": payload[4], "field": fields_label,
                    })
            elif kind == "ban" and payload:
                b = payload
                # 影响场景列不扩大比对范围：仅类目名时只查类目名字段
                if "仅类目名" in scene_norm and "标题" in fields_label:
                    continue
                key = (norm_compact(b[0]), b[3])
                if key not in seen_hit:
                    seen_hit.add(key)
                    hits.append({
                        "word": b[0], "field": fields_label, "scene": scene_norm,
                        "basis": b[3], "active": b[2],
                    })
        return hits, released

    def semantic_candidates(self, product):
        """步骤 3-2 候选召回：按 SOP 三条判据生成不可售品类语义候选与证据。"""
        cat_path = str(product.get("类目完整路径") or "")
        cat_name = str(product.get("类目名称") or "")
        title = str(product.get("商品标题") or "")
        detail = str(product.get("商品详情") or "")
        attrs = str(product.get("属性值") or "")
        haystack = " ".join([cat_path, cat_name, title, detail, attrs])
        hay_norm = norm_compact(haystack)
        path_norm = norm_compact(cat_path + " " + cat_name)
        cands = []
        for item in self.unsellable_categories:
            name, has_cat, active, basis = item
            n = norm_compact(name)
            if not n:
                continue
            reasons = []
            # 判据①：品类名与类目完整路径任一级名称相同（或已确认同义写法）
            if any(n == norm_compact(lv) for lv in cat_path.split(">") if lv.strip()):
                reasons.append("①品类名与类目路径某级名称相同")
            # 判据②：品类名作为构词成分出现在路径里，或路径级名为其上下位词
            if len(n) >= 2 and n in path_norm:
                if "①" not in " ".join(reasons):
                    reasons.append("②品类名作为构词成分出现在类目路径中")
            # 判据③：判断依据原文里的商品例词出现在类目路径、标题、详情、属性值里
            evidence_terms = self._basis_terms(basis)
            hit_terms = [t for t in evidence_terms if len(t) >= 2 and norm_compact(t) in hay_norm]
            if hit_terms:
                reasons.append("③判断依据例词命中：" + "、".join(hit_terms[:4]))
            if reasons:
                cands.append({
                    "category": name, "basis": basis, "reasons": reasons,
                    "criteria": [r[0] for r in reasons],
                    "evidence_terms": hit_terms[:6],
                })
        cands.sort(key=lambda x: (-len(x["reasons"]), -len(x["category"])))
        return cands[:8]

    @staticmethod
    def _basis_terms(basis):
        """从判断依据原文里提取商品例词（证据：后的商品名称片段）。"""
        text = str(basis or "")
        terms = []
        m = re.search(r"证据[：:]\s*(.*?)(?:\n|历史订单|$)", text, re.S)
        if m:
            seg = m.group(1)
            for tok in re.findall(r"[\u4e00-\u9fa5A-Za-z]{2,}", seg):
                if (not re.search(r"[\u4e00-\u9fa5]", tok)
                        or tok.lower() in ("ml", "kg", "cm", "mm", "pc", "pcs", "set", "vs", "og")):
                    continue
                if tok not in terms and not tok.startswith(("商城", "京东", "平台", "证据", "历史订单", "金额")):
                    terms.append(tok)
        return terms[:20]


_BOOK = None


def get_book():
    global _BOOK
    if _BOOK is None:
        with _LOCK:
            if _BOOK is None:
                _BOOK = RuleBook()
    return _BOOK
