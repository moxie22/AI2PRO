# -*- coding: utf-8 -*-
"""部署前刷新更新日志数据：从 GitHub 抓取最近提交，按北京时区聚合成按日倒序 JSON。

输出与 selfhosted/services/changelog_data.json 结构一致，供 changelog_service.py 按日游标分页读取。
"""
import argparse
import datetime as dt
import json
import os
import urllib.request

for _k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
    os.environ.pop(_k, None)

REPO = "moxie22/AI2PRO"
# 更新日志跟随实际部署的分支，避免默认分支 main 落后时看不到功能分支提交
BRANCH = (os.environ.get("CHANGELOG_BRANCH") or os.environ.get("GITHUB_REF_NAME") or "feat/product-center").strip()
SOURCE = "https://github.com/%s/commits/%s" % (REPO, BRANCH)
API = "https://api.github.com/repos/%s/commits" % REPO
BJ = dt.timezone(dt.timedelta(hours=8))
DEFAULT_OUT = os.path.join(
    os.environ.get("TEMP", r"C:\Users\wfx21\AppData\Local\Temp"),
    "ai2pro_push", "selfhosted", "services", "changelog_data.json",
)


def fetch(days=7, max_pages=5):
    cutoff = (dt.datetime.now(BJ) - dt.timedelta(days=days)).date()
    commits = []
    for page in range(1, max_pages + 1):
        url = "%s?sha=%s&per_page=100&page=%d" % (API, BRANCH, page)
        req = urllib.request.Request(url, headers={"User-Agent": "workbuddy-changelog"})
        with urllib.request.urlopen(req, timeout=25) as resp:
            batch = json.load(resp)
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
                "message": c["commit"]["message"].splitlines()[0],
                "time": ts.strftime("%H:%M"),
                "url": c["html_url"],
                "author": author,
                "date": ts.strftime("%Y-%m-%d"),
                "_ts": ts,
            })
        if stop:
            break
    return commits, cutoff


def build(days=7):
    commits, cutoff = fetch(days)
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
    print("changelog refreshed: %s  %d days / %d commits (since %s) -> %s"
          % (data["generated_at"], data["total_days"], data["total_commits"], cutoff, out), flush=True)
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--out", default=DEFAULT_OUT)
    a = p.parse_args()
    generate(a.days, a.out)
