# -*- coding: utf-8 -*-
"""部署前刷新更新日志数据：从 GitHub 所有活跃分支抓取提交，按北京时区聚合成按日倒序 JSON。

输出与 selfhosted/services/changelog_data.json 结构一致，供 changelog_service.py 按日游标分页读取。
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import time
import urllib.parse
import urllib.request

for _k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
    os.environ.pop(_k, None)

REPO = "moxie22/AI2PRO"
SOURCE = "https://github.com/%s/commits" % REPO
API = "https://api.github.com/repos/%s" % REPO
BJ = dt.timezone(dt.timedelta(hours=8))
DEFAULT_OUT = os.path.join(
    os.environ.get("TEMP", r"C:\Users\wfx21\AppData\Local\Temp"),
    "ai2pro_push", "selfhosted", "services", "changelog_data.json",
)


def _token():
    if os.environ.get("GITHUB_TOKEN"):
        return os.environ["GITHUB_TOKEN"].strip()
    try:
        p = subprocess.run(["git", "credential-manager", "get"],
                           input="protocol=https\nhost=github.com\n",
                           text=True, capture_output=True, timeout=10)
        for line in p.stdout.splitlines():
            if line.startswith("password="):
                return line.split("=", 1)[1].strip()
    except Exception:
        pass
    return None


def api_json(path):
    headers = {"User-Agent": "workbuddy-changelog"}
    tok = _token()
    if tok:
        headers["Authorization"] = "Bearer " + tok
    req = urllib.request.Request(API + path, headers=headers)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception:
            if attempt == 2:
                raise
            time.sleep(1 + attempt)


def branches():
    """枚举仓库全部分支；CHANGELOG_BRANCHES 可显式限定逗号分隔的分支清单。"""
    explicit = os.environ.get("CHANGELOG_BRANCHES", "").strip()
    if explicit:
        return [b.strip() for b in explicit.split(",") if b.strip()]
    try:
        data = api_json("/branches?per_page=100")
        names = [b["name"] for b in data if b.get("name")]
    except Exception:
        names = []
    for fallback in ("main", "feat/product-center"):
        if fallback not in names:
            names.append(fallback)
    return names


def fetch_branch(branch, cutoff, max_pages=5):
    commits = []
    for page in range(1, max_pages + 1):
        batch = api_json("/commits?sha=%s&per_page=100&page=%d" % (
            urllib.parse.quote(branch, safe=""), page))
        if not batch:
            break
        stop = False
        for c in batch:
            ts = dt.datetime.fromisoformat(c["commit"]["author"]["date"].replace("Z", "+00:00")).astimezone(BJ)
            if ts.date() < cutoff:
                stop = True
                break
            author = (c.get("author") or {}).get("login") or c["commit"]["author"]["name"]
            commits.append({
                "sha": c["sha"][:7],
                "_full_sha": c["sha"],
                "message": c["commit"]["message"].splitlines()[0],
                "time": ts.strftime("%H:%M"),
                "url": c["html_url"],
                "author": author,
                "date": ts.strftime("%Y-%m-%d"),
                "_ts": ts,
            })
        if stop:
            break
    return commits


def fetch(days=7, max_pages=5):
    cutoff = (dt.datetime.now(BJ) - dt.timedelta(days=days)).date()
    branch_names = branches()
    seen = {}
    for branch in branch_names:
        for c in fetch_branch(branch, cutoff, max_pages):
            seen.setdefault(c["_full_sha"], c)
    result = sorted(seen.values(), key=lambda x: x["_ts"], reverse=True)
    return result, cutoff, branch_names


def build(days=7):
    commits, cutoff, branch_names = fetch(days)
    by_day = {}
    for c in commits:
        by_day.setdefault(c["date"], []).append(c)
    out_days = []
    for date in sorted(by_day, reverse=True):
        items = sorted(by_day[date], key=lambda x: x["_ts"], reverse=True)
        out_days.append({
            "date": date,
            "count": len(items),
            "items": [{k: v for k, v in it.items() if not k.startswith("_")} for it in items],
        })
    return {
        "source": SOURCE,
        "branches": branch_names,
        "generated_at": dt.datetime.now(BJ).strftime("%Y-%m-%d %H:%M"),
        "total_commits": sum(d["count"] for d in out_days),
        "total_days": len(out_days),
        "days": out_days,
    }, cutoff


def generate(days=7, out=DEFAULT_OUT):
    data, cutoff = build(days)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print("changelog refreshed: %s  %d days / %d commits (since %s, branches=%s) -> %s"
          % (data["generated_at"], data["total_days"], data["total_commits"],
             cutoff, ",".join(data["branches"]), out), flush=True)
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--out", default=DEFAULT_OUT)
    a = p.parse_args()
    generate(a.days, a.out)
