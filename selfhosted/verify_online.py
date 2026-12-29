# -*- coding: utf-8 -*-
"""规格 022 线上验收：对外 8000 页面路径与 12 个 API 全量可达性检查。
不产截图，全部用 HTTP 状态码 + 响应体结构断言。用法：
  python verify_online.py --base http://<服务器公网IP>:8000
"""
import argparse
import json
import urllib.request
import urllib.error
from urllib.parse import quote

BASE = "http://<服务器公网IP>:8000"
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


def get(path, timeout=15):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "cs-verify/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read(), resp.headers


def main():
    global BASE
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--semantic", action="store_true", help="语义检索开启时额外校验")
    ap.add_argument("--file", action="store_true", help="文件服务开启时额外校验")
    args = ap.parse_args()
    BASE = args.base.rstrip("/")

    print("== 页面路径（对外零改动）==")
    for path in ("/", "/chat", "/admin", "/admin/overview", "/admin/service",
                 "/admin/products", "/admin/governance", "/admin/ontology",
                 "/admin/kb", "/admin/tools"):
        try:
            st, body, h = get(path)
            check("页面 " + path, st == 200 and b"<div id=\"app\">" in body,
                  "status=%d len=%d" % (st, len(body)))
        except Exception as e:
            check("页面 " + path, False, str(e)[:120])

    print("== 静态资源 ==")
    for path in ("/widget.js", "/earth.gif", "/hero.mp4", "/hero-poster.jpg"):
        try:
            st, body, h = get(path)
            check("资源 " + path, st in (200, 206) and len(body) > 0,
                  "status=%d len=%d" % (st, len(body)))
        except Exception as e:
            check("资源 " + path, False, str(e)[:120])

    print("== 构建产物 ==")
    try:
        st, body, h = get("/")
        text = body.decode("utf-8", "ignore")
        check("index 引用 assets js", "/assets/" in text and ".js" in text)
        check("index 引用 assets css", ".css" in text)
        # 取 js/css 实际路径
        import re
        assets = re.findall(r'/(assets/[^"\']+\.(?:js|css))', text)
        for a in assets:
            try:
                s2, b2, _ = get("/" + a)
                check("产物 " + a, s2 == 200 and len(b2) > 0, "status=%d" % s2)
            except Exception as e:
                check("产物 " + a, False, str(e)[:100])
    except Exception as e:
        check("构建产物断言", False, str(e)[:120])

    print("== 12 个 API ==")
    api_gets = [
        ("/api/config", lambda d: "bot_name" in d),
        ("/api/tools", lambda d: "tools" in d),
        ("/api/status", lambda d: "ok" in d),
        ("/api/baseline", lambda d: "modules" in d and len(d["modules"]) >= 6),
        ("/api/kb", lambda d: "items" in d),
        ("/api/kb/search?q=" + quote("拿铁"), lambda d: "hits" in d),
        ("/api/ontology/list?page=1&size=5&q=", lambda d: "items" in d),
        ("/api/ontology/search?q=" + quote("养生壶"), lambda d: isinstance(d, (dict, list))),
        ("/api/products?page=1&size=5&q=", lambda d: "items" in d),
        ("/api/products/detail?id=none", lambda d: isinstance(d, dict)),
    ]
    for path, validator in api_gets:
        try:
            st, body, h = get(path)
            data = json.loads(body.decode("utf-8"))
            check("API " + path, st == 200 and validator(data), "status=%d" % st)
        except Exception as e:
            check("API " + path, False, str(e)[:120])

    print("== 版本基线 ==")
    try:
        st, body, _ = get("/api/baseline")
        data = json.loads(body.decode("utf-8"))
        mods = {m["key"]: m["version"] for m in data.get("modules", [])}
        check("FRONT 模块 FRONT1.0.0.4", mods.get("front") == "FRONT1.0.0.4", str(mods))
        check("FLOW 模块 FLOW1.0.0.7", mods.get("orchestration") == "FLOW1.0.0.7", str(mods))
        check("ITEM 模块 ITEM1.0.0.9", mods.get("product") == "ITEM1.0.0.9", str(mods))
        check("SYST 模块 SYST1.0.0.9", mods.get("system") == "SYST1.0.0.9", str(mods))
    except Exception as e:
        check("版本基线断言", False, str(e)[:120])

    if args.semantic:
        print("== 语义检索（规格 023）==")
        try:
            st, body, _ = get("/api/kb/search?q=" + quote("你们几点关门"))
            data = json.loads(body.decode("utf-8"))
            check("语义开关已开启", data.get("semantic") is True, str(data.get("semantic")))
            hits = data.get("hits", [])
            check("口语问法有命中", len(hits) > 0, "hits=%d" % len(hits))
            check("命中带来源标注", all(h.get("source") for h in hits),
                  str([h.get("source") for h in hits]))
        except Exception as e:
            check("语义检索断言", False, str(e)[:120])

    if args.file:
        print("== 文件服务（规格 024）==")
        try:
            st, body, _ = get("/api/file/status")
            data = json.loads(body.decode("utf-8"))
            check("文件服务已开启", st == 200 and data.get("ok") is True, "status=%d" % st)
        except Exception as e:
            check("文件服务断言", False, str(e)[:120])
        try:
            st, body, _ = get("/api/file/list?biz_type=doc")
            data = json.loads(body.decode("utf-8"))
            check("文件列表接口可达", st == 200 and "items" in data, "status=%d" % st)
        except Exception as e:
            check("文件列表断言", False, str(e)[:120])
        try:
            st, body, _ = get("/api/doc/search?q=" + quote("测试"))
            data = json.loads(body.decode("utf-8"))
            check("文档检索接口可达", st == 200 and "hits" in data, "status=%d" % st)
        except Exception as e:
            check("文档检索断言", False, str(e)[:120])

    print("\n线上验收：%d 通过，%d 失败" % (ok, fail))
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
