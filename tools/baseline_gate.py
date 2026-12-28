# -*- coding: utf-8 -*-
"""基线递增门禁：提交前与 CI 共用的一套规则。

权威数据源为仓库已提交版本（HEAD / 暂存区），不读工作区脏文件。
检查内容：
1. selfhosted/baseline.py、selfhosted/services/baseline.py、docs/版本基线.md 三处一致
2. 模块前缀为四字母白名单，版本号为四段个位数字
3. 有活跃代码改动时，必须同次提交按 next_version 规则递增对应模块基线
4. 最近一次基线递增提交之后，无活跃代码提交

用法：
  python baseline_gate.py --check-head   # CI / 上线门禁（读 HEAD）
  python baseline_gate.py --staged       # pre-commit hook（读暂存区）
"""
import os
import re
import subprocess
import sys

WHITELIST = {"WORK", "CHAT", "ITEM", "FLOW", "SYST"}
BASE_FILES = ("selfhosted/baseline.py",
              "selfhosted/services/baseline.py",
              "docs/版本基线.md")
ACTIVE_DIRS = ("frontend/src/", "frontend/public/", "selfhosted/services/")
ACTIVE_FILES = ("selfhosted/Caddyfile", "selfhosted/docker-compose.windows.yml")
VER_RE = re.compile(r'"prefix":\s*"([A-Z]+)",\s*"version":\s*"(\d+\.\d+\.\d+\.\d+)"')
DOC_RE = re.compile(r"\|\s*[^|]+\|\s*([A-Z]+)\s*\|\s*([A-Z]+)(\d+\.\d+\.\d+\.\d+)\s*\|")
_DIGIT_RE = re.compile(r"^\d+\.\d+\.\d+\.\d+$")


def next_version(version):
    parts = [int(p) for p in version.split(".")]
    for i in range(3, -1, -1):
        parts[i] += 1
        if parts[i] <= 9:
            break
        parts[i] = 0
    return ".".join(str(p) for p in parts)


def git(repo, *args, check=True):
    cmd = ["git", "-C", repo, "-c", "core.quotepath=false"] + list(args)
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if check and p.returncode != 0:
        raise RuntimeError("git %s: %s" % (" ".join(args), p.stderr.decode("utf-8", "ignore").strip()))
    return p.stdout.decode("utf-8", "ignore")


def read_blob(repo, rel, staged=False):
    """从暂存区（:path）或 HEAD（HEAD:path）读取文件，不读工作区。"""
    spec = (":" if staged else "HEAD:") + rel
    p = subprocess.run(["git", "-C", repo, "show", spec],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        return None
    return p.stdout.decode("utf-8", "ignore")


def parse_versions(text, rel):
    if text is None:
        return None
    if rel.endswith(".md"):
        return dict((p, p + v) for p, _, v in DOC_RE.findall(text))
    return dict((p, p + v) for p, v in VER_RE.findall(text))


def validate_versions(versions, where):
    errs = []
    if not versions:
        return ["%s 未解析到任何模块版本" % where]
    for prefix, full in versions.items():
        ver = full[len(prefix):]
        if prefix not in WHITELIST or len(prefix) != 4:
            errs.append("%s 含非法前缀 %s（仅允许 %s）" % (where, prefix, "/".join(sorted(WHITELIST))))
        if not _DIGIT_RE.match(ver) or any(int(x) > 9 for x in ver.split(".")):
            errs.append("%s 版本号格式非法：%s" % (where, full))
    return errs


def is_active(path):
    p = path.replace("\\", "/")
    if p in BASE_FILES:
        return False
    if p in ACTIVE_FILES or p.startswith(ACTIVE_DIRS):
        return True
    return p.startswith("selfhosted/") and p.endswith(".py") and "/" not in p[len("selfhosted/"):]


def changed_active(repo, staged=False, since=None, until="HEAD"):
    if staged:
        files = git(repo, "diff", "--cached", "--name-only").splitlines()
    elif since:
        files = git(repo, "diff", "--name-only", since, until).splitlines()
    else:
        return []
    return [f for f in files if f and is_active(f)]


def validate_increment(old, new):
    """只允许按 next_version 逐位递增；允许补齐/移除非法前缀，不允许回退或跳变。"""
    errs = []
    grown = []
    for prefix, full in new.items():
        ver = full[len(prefix):]
        if prefix in old:
            base = old[prefix][len(prefix):]
            if ver == base:
                continue
            if ver == next_version(base):
                grown.append(prefix)
            else:
                errs.append("%s 版本 %s 不是 %s 的下一位（应为 %s）" % (prefix, full, old[prefix], prefix + next_version(base)))
        else:
            grown.append(prefix)
    for prefix, full in old.items():
        if prefix not in new and prefix in WHITELIST:
            errs.append("标准模块 %s 被移除" % prefix)
    if not grown:
        errs.append("至少有一个模块版本号需要按规则递增")
    return errs


def check_head(repo):
    ok = True
    versions = {}
    for rel in BASE_FILES:
        text = read_blob(repo, rel)
        if text is None:
            print("FAIL HEAD 缺少 %s" % rel, flush=True)
            ok = False
            continue
        v = parse_versions(text, rel)
        versions[rel] = v
        for e in validate_versions(v, "HEAD:" + rel):
            print("FAIL %s" % e, flush=True)
            ok = False
    vals = list(versions.values())
    if all(v is not None for v in vals) and len(set(tuple(sorted(v.items())) for v in vals)) != 1:
        print("FAIL 三处基线不一致: %s" % " | ".join("%s=%s" % (k, v) for k, v in versions.items()), flush=True)
        ok = False
    else:
        print("PASS 三处基线文件一致 %s" % json_like(vals[0] if vals else {}), flush=True)

    # 最近一次基线递增提交之后不得有活跃代码提交
    last = git(repo, "log", "-1", "--format=%h", "--", "selfhosted/baseline.py").strip()
    parent = git(repo, "rev-parse", last + "^").strip() if last else ""
    pending = changed_active(repo, since=last) if last else []
    if pending:
        print("FAIL 基线提交 %s 之后有 %d 次活跃代码提交: %s" % (last, len(pending), ",".join(pending[:12])), flush=True)
        ok = False
    elif not last:
        print("FAIL 找不到基线提交", flush=True)
        ok = False
    else:
        print("PASS 迭代未漏递增基线（基线提交 %s）" % last, flush=True)

    # 基线提交本身必须构成合法递增
    old_text = git(repo, "show", parent + ":selfhosted/baseline.py") if parent else ""
    old = parse_versions(old_text, "selfhosted/baseline.py")
    new = parse_versions(read_blob(repo, "selfhosted/baseline.py"), "selfhosted/baseline.py")
    if old and new:
        errs = validate_increment(old, new)
        for e in errs:
            print("FAIL 基线提交 %s 递增不合法：%s" % (last, e), flush=True)
            ok = False
        if not errs:
            print("PASS 基线递增符合 next_version 规则", flush=True)
    return ok


def check_staged(repo):
    ok = True
    staged_files = git(repo, "diff", "--cached", "--name-only").splitlines()
    active = [f for f in staged_files if f and is_active(f)]
    versions = {}
    for rel in BASE_FILES:
        text = read_blob(repo, rel, staged=True)
        if text is None:
            print("FAIL 暂存区缺失 %s" % rel, flush=True)
            ok = False
            continue
        v = parse_versions(text, rel)
        versions[rel] = v
        for e in validate_versions(v, "暂存区:" + rel):
            print("FAIL %s" % e, flush=True)
            ok = False
    vals = list(versions.values())
    if all(v is not None for v in vals) and len(set(tuple(sorted(v.items())) for v in vals)) != 1:
        print("FAIL 暂存区三处基线不一致", flush=True)
        ok = False
    else:
        print("PASS 暂存区三处基线一致 %s" % json_like(vals[0] if vals else {}), flush=True)
    if not active:
        print("PASS 本次提交无活跃代码改动", flush=True)
        return ok
    old = parse_versions(read_blob(repo, "selfhosted/baseline.py"), "selfhosted/baseline.py")
    new = versions.get("selfhosted/baseline.py")
    if old and new:
        errs = validate_increment(old, new)
        for e in errs:
            print("FAIL 活跃代码提交必须同时递增基线：%s" % e, flush=True)
            ok = False
        if not errs:
            print("PASS 活跃代码提交已携带合法基线递增（%d 个文件）" % len(active), flush=True)
    return ok


def json_like(d):
    return " ".join("%s=%s" % (k, v) for k, v in sorted(d.items()))


def main():
    repo = os.environ.get("BASELINE_GATE_REPO") or os.getcwd()
    if "--check-head" in sys.argv:
        ok = check_head(repo)
    elif "--staged" in sys.argv:
        ok = check_staged(repo)
    else:
        print(__doc__)
        return 2
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
