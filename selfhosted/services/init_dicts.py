# -*- coding: utf-8 -*-
"""把 DEFAULT_CONFIG 中的初始词典写入线上配置，仅补齐空字段，不覆盖已有内容。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import common
import db

PAIRS = (
    ("preprocessor", "corrections"),
    ("preprocessor", "aliases"),
    ("entity_recognizer", "dict"),
    ("entity_recognizer", "regex"),
    ("ner", "type_map"),
)


def main():
    cfg = db.load_config()
    defaults = common.DEFAULT_CONFIG
    changed = []
    for sec, key in PAIRS:
        node = cfg.get(sec) if isinstance(cfg.get(sec), dict) else None
        if node is None:
            node = {}
            cfg[sec] = node
        if not node.get(key):
            node[key] = defaults[sec][key]
            changed.append(sec + "." + key)
    er = cfg.get("entity_recognizer") or {}
    if er.get("types") == ["brand", "category", "product_id", "city", "date"]:
        er["types"] = defaults["entity_recognizer"]["types"]
        changed.append("entity_recognizer.types")
    if changed:
        db.save_config(cfg)
    print("INIT_DICTS " + (",".join(changed) if changed else "no change"), flush=True)


if __name__ == "__main__":
    main()
