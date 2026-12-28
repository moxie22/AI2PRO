# -*- coding: utf-8 -*-
"""安装基线递增 pre-commit 钩子（clone 后执行一次）。"""
import os
import shutil
import stat
import subprocess
import sys


def main():
    repo = subprocess.check_output(["git", "rev-parse", "--show-toplevel"]).decode("utf-8").strip()
    src = os.path.join(repo, "tools", "pre-commit")
    dst = os.path.join(repo, ".git", "hooks", "pre-commit")
    if not os.path.isfile(src):
        raise SystemExit("缺少 tools/pre-commit")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(src, dst)
    os.chmod(dst, os.stat(dst).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    print("已安装 pre-commit 钩子：", dst)
    return 0


if __name__ == "__main__":
    sys.exit(main())
