# -*- coding: utf-8 -*-
"""模块版本基线数据源。

各模块版本号的权威基线见 docs/版本基线.md，本文件是系统内同源数据，
随 selfhosted/*.py 一起被自动更新同步到服务器。修改版本时两处保持一致。
"""

import re

# 模块基线：name 展示名，prefix 固定前缀，version 当前版本号（不含前缀）
BASELINE = {
    "workspace": {"name": "工作台", "prefix": "WORK", "version": "1.0.2.7"},
    "service":   {"name": "客服中心", "prefix": "CHAT", "version": "1.0.1.2"},
    "product":   {"name": "商品中心", "prefix": "ITEM", "version": "1.0.0.9"},
    "orchestration": {"name": "编排中心", "prefix": "FLOW", "version": "1.0.2.0"},
    "system":    {"name": "系统管理", "prefix": "SYST", "version": "1.0.1.6"},
}

RULE = "四段十进制个位，从最右段起加1，满10归0向左进1，前缀不变。"

_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+\.\d+$")


def full_version(key):
    """返回带前缀的完整版本号，如 WORK1.0.0.1。"""
    item = BASELINE[key]
    return item["prefix"] + item["version"]


def next_version(version):
    """计算四段十进制版本号的下一位，逐段进位。

    输入形如 '1.0.0.1'，每段必须是 0-9 的个位。
    满 10 归 0 向左进 1：'1.0.0.9' -> '1.0.1.0'。
    不合法输入抛 ValueError。
    """
    if not _VERSION_RE.match(version):
        raise ValueError("invalid version: " + str(version))
    parts = [int(p) for p in version.split(".")]
    if any(p < 0 or p > 9 for p in parts):
        raise ValueError("segment out of range 0-9: " + version)
    # 从最右段起加一并逐段进位
    for i in range(3, -1, -1):
        parts[i] += 1
        if parts[i] <= 9:
            break
        parts[i] = 0
        # 继续向左进位；若最高段也溢出，循环自然结束（超出四段范围，规格不覆盖）
    return ".".join(str(p) for p in parts)


def payload():
    """返回接口用的数据结构。"""
    mods = []
    for key, item in BASELINE.items():
        mods.append({
            "key": key,
            "name": item["name"],
            "prefix": item["prefix"],
            "version": full_version(key),
            "next": item["prefix"] + next_version(item["version"]),
        })
    return {"rule": RULE, "modules": mods}


def _self_test():
    cases = {
        "1.0.0.1": "1.0.0.2",
        "1.0.0.9": "1.0.1.0",
        "1.0.9.9": "1.1.0.0",
        "1.9.9.9": "2.0.0.0",
        "0.0.0.9": "0.0.1.0",
    }
    for src, want in cases.items():
        got = next_version(src)
        assert got == want, "%s -> %s, expected %s" % (src, got, want)
    for bad in ("1.0.0", "1.0.0.10", "v1.0.0.1", "1.0.0.a"):
        try:
            next_version(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("should reject: " + bad)


if __name__ == "__main__":
    _self_test()
    print("基线版本（python 自测通过）")
    for m in payload()["modules"]:
        print("  %-6s %s  下一位 %s" % (m["name"], m["version"], m["next"]))
