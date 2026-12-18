"""从保利项目本体标准目录抽取客服可读的品类知识。

输入：本体标准 md 目录（默认 C:\\保利项目\\本体建模\\商品知识库）
输出：data/ontology.json —— 品类对象数组，供 ontology_tool.py 检索

抽取规则：
  1. 主体字段取文末 JSON 代码块（ontologyId/name/nameEn/categoryCode/
     categoryAttrs/disjointWith/exclusions 等）。
  2. 同义词 JSON 里没有，从正文补抽：
     a) "| 类级同义词 | 原表述 | 归一词 |" 表格行
     b) "## 三、术语归一词表" 下第一行 "原表述 | 归一"
  3. 7 份 JSON 字符串里嵌了未转义的中文引号，先修复再解析。
  4. 解析失败的本体会记录进日志，不静默丢弃。

只读源文件，不修改本体标准。本地运行，不进服务器。
"""
import os
import re
import json
import sys

SRC_DIR = r"C:\保利项目\本体建模\商品知识库"
OUT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "data", "ontology.json")
LOG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "data", "ontology_extract.log")


def fix_bad_quotes(s):
    """修复 JSON 字符串值里未转义的中文引号 "..."（7 份 261111 批次的问题）。

    做法：在字符串值内部，把成对出现的英文双引号（内容是中文短语）替换成中文书名号样式，
    避免破坏 JSON 结构。只处理形如 '更名为"执行标准"' 这种夹在中文里的引号。
    """
    out = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == '"':
            # 判断这个引号是字符串定界符还是内容引号：
            # 定界符前面通常是 : [ , 或空白；内容引号前面是中文字符
            prev = out[-1] if out else ""
            if prev and '\u4e00' <= prev <= '\u9fff':
                # 内容引号：找到下一个引号，整段替换为中文引号
                j = s.find('"', i + 1)
                if j != -1 and j - i <= 40:
                    inner = s[i + 1:j]
                    if any('\u4e00' <= ch <= '\u9fff' for ch in inner):
                        out.append("\u201c" + inner + "\u201d")
                        i = j + 1
                        continue
        out.append(c)
        i += 1
    return "".join(out)


def extract_synonyms(text):
    """从正文补抽类级同义词，返回同义词列表。"""
    syns = []
    # 规则 a：| 类级同义词 | 原表述 | 归一词 |
    m = re.search(r"\|\s*类级同义词\s*\|\s*([^|]+?)\s*\|\s*[^|]*?\s*\|", text)
    if m:
        syns = [x.strip() for x in re.split(r"[、,，]", m.group(1)) if x.strip()]
    # 规则 b：术语归一词表下第一行（原表述 | 归一）
    if not syns:
        m = re.search(r"##\s*三[、.]?\s*术语归一词表.*?\n(.*?)(?=\n##|\Z)", text, re.S)
        if m:
            for line in m.group(1).splitlines():
                if "|" not in line or "---" in line or "原表述" in line:
                    continue
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                if len(cells) >= 2 and ("、" in cells[0] or "," in cells[0]):
                    syns = [x.strip() for x in re.split(r"[、,，]", cells[0]) if x.strip()]
                    break
    # 去掉与品类名相同的、以及带括号说明的归一结果残留
    return syns


def pick(item, key, default=None):
    v = item.get(key, default)
    return v if v is not None else default


def extract_examples(text):
    """从正文属性表抓数值型属性的示例值，形如 '如 1.0 / 1.5 / 1.8'。

    数值型属性在 JSON 里只有 type/unit，没有可选值；示例值只写在正文的
    '值域/单位' 列。返回 {属性名: [示例值]}。
    """
    result = {}
    for line in text.splitlines():
        if "|" not in line:
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 5:
            continue
        name = cells[1]
        domain = cells[4]
        m = re.search(r"如\s*([0-9][0-9./\s]*|[^\s，。]+(?:\s*/\s*[^\s，。]+)+)", domain)
        if m and name:
            vals = [v.strip() for v in re.split(r"[/／]", m.group(1)) if v.strip()]
            vals = [v for v in vals if re.search(r"\d", v)]
            if vals:
                result[name] = vals[:8]
    return result


def build_entry(d, text, fname):
    """把一份本体 JSON + 正文转成客服知识条目。"""
    examples = extract_examples(text)
    attrs = []
    for a in d.get("categoryAttrs") or []:
        attrs.append({
            "name": a.get("name", ""),
            "type": a.get("type", ""),
            "unit": a.get("unit", ""),
            "values": a.get("values") or [],
            "examples": examples.get(a.get("name", ""), []),
            "required": bool(a.get("required")),
            "note": a.get("note", ""),
        })
    exclusions = []
    for e in (d.get("exclusions") or []):
        exclusions.append(e if isinstance(e, str) else json.dumps(e, ensure_ascii=False))
    syns = extract_synonyms(text)
    name = pick(d, "name", "")
    # 英文名也作为检索词
    en = pick(d, "nameEn", "") or ""
    if en and en not in syns:
        syns.append(en)
    # 归一结果（品类名本身）确保能命中
    all_terms = [name] + [s for s in syns if s and s != name]
    return {
        "ontologyId": pick(d, "ontologyId", ""),
        "name": name,
        "categoryCode": pick(d, "categoryCode", ""),
        "categoryPath": pick(d, "categoryPath", "") or "",
        "synonyms": syns,
        "terms": all_terms,
        "attrs": attrs,
        "exclusions": exclusions,
        "disjointWith": pick(d, "disjointWith", []) or [],
        "source": fname,
    }


def main():
    if not os.path.isdir(SRC_DIR):
        print("源目录不存在：" + SRC_DIR)
        sys.exit(1)
    files = sorted(f for f in os.listdir(SRC_DIR)
                   if f.endswith(".md") and "本体标准" in f)
    entries = []
    skipped = []
    fix_count = 0
    for fname in files:
        text = open(os.path.join(SRC_DIR, fname), "rb").read().decode("utf-8", "replace")
        m = re.search(r"```json\s*(.*?)```", text, re.S)
        if not m:
            skipped.append((fname, "无 JSON 代码块"))
            continue
        raw = m.group(1)
        try:
            d = json.loads(raw)
        except Exception:
            fixed = fix_bad_quotes(raw)
            try:
                d = json.loads(fixed)
                fix_count += 1
            except Exception as e2:
                skipped.append((fname, "JSON 修复后仍失败: " + str(e2)[:60]))
                continue
        entries.append(build_entry(d, text, fname))

    os.makedirs(os.path.dirname(OUT_FILE), exist_ok=True)
    payload = {
        "count": len(entries),
        "source": SRC_DIR,
        "items": entries,
    }
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))

    lines = [
        "本体抽取日志",
        "源文件数: %d" % len(files),
        "成功: %d" % len(entries),
        "引号修复后成功: %d" % fix_count,
        "跳过: %d" % len(skipped),
        "输出: %s" % OUT_FILE,
        "",
    ]
    for fname, reason in skipped:
        lines.append("跳过 %s | %s" % (fname, reason))
    with open(LOG_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    size_mb = os.path.getsize(OUT_FILE) / 1048576
    print("源文件: %d" % len(files))
    print("成功: %d（其中引号修复 %d）" % (len(entries), fix_count))
    print("跳过: %d" % len(skipped))
    print("输出: %s（%.1f MB）" % (OUT_FILE, size_mb))
    print("日志: %s" % LOG_FILE)
    for fname, reason in skipped:
        print("  跳过 %s | %s" % (fname, reason))


if __name__ == "__main__":
    main()
