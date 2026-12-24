# -*- coding: utf-8 -*-
"""Linux ECS 统一部署入口：刷新更新日志，SFTP 上传前端产物与指定后端文件并重启容器。

用法：
  python deploy_linux.py --host <ip> --key <key> [services/common.py,services/chat_core.py,...]
  python deploy_linux.py --host <ip> --password <pwd>
  set LINUX_HOST=... 后可直接：python deploy_linux.py services/common.py

环境变量：LINUX_HOST / LINUX_USER / LINUX_PASSWORD / LINUX_KEY / LINUX_PORT
"""
import argparse
import getpass
import hashlib
import os
import re
import sys
import time

for _k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
    os.environ.pop(_k, None)

import paramiko
import refresh_changelog

SRC = r"C:\Users\wfx21\AppData\Local\Temp\ai2pro_push"
DIST = os.path.join(SRC, "frontend", "dist")
SEP = os.path.join(SRC, "selfhosted")
CHANGELOG_DATA = os.path.join(SEP, "services", "changelog_data.json")
REMOTE_BASE_DEFAULT = "/opt/cs-bot/repo/selfhosted"
REMOTE_WEB_DEFAULT = "/opt/cs-bot/web/dist"


def asset_pairs(remote_web):
    html = open(os.path.join(DIST, "index.html"), encoding="utf-8").read()
    names = re.findall(r"(?:assets/)?[A-Za-z0-9_.-]+\.(?:js|css)", html)
    pairs = [(os.path.join(DIST, "index.html"), remote_web.rstrip("/") + "/index.html")]
    for name in names:
        if name == "index.html":
            continue
        rel = name if name.startswith("assets/") else "assets/" + name
        pairs.append((os.path.join(DIST, rel.replace("/", os.sep)),
                      remote_web.rstrip("/") + "/" + rel))
    pairs.append((os.path.join(DIST, "widget.js"), remote_web.rstrip("/") + "/widget.js"))
    return pairs


def connect(args):
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    kw = dict(hostname=args.host, port=args.port, username=args.user, timeout=20)
    if args.key:
        kw["key_filename"] = args.key
    elif args.password:
        kw["password"] = args.password
    else:
        kw["password"] = getpass.getpass("SSH password: ")
    client.connect(**kw)
    return client


def exec_cmd(client, cmd, timeout=300):
    stdin, stdout, stderr = client.exec_command(cmd, timeout=timeout)
    out = stdout.read().decode("utf-8", "ignore")
    err = stderr.read().decode("utf-8", "ignore")
    code = stdout.channel.recv_exit_status()
    return code, out, err


def upload(client, sftp, local, remote):
    data = open(local, "rb").read()
    local_sha = hashlib.sha256(data).hexdigest()
    parent = remote.rsplit("/", 1)[0]
    exec_cmd(client, 'mkdir -p "%s"' % parent)
    with sftp.open(remote, "wb") as f:
        f.write(data)
    code, out, _ = exec_cmd(client, 'sha256sum "%s"' % remote)
    remote_sha = out.split()[0] if code == 0 else ""
    if remote_sha.lower() != local_sha.lower():
        raise RuntimeError("SHA mismatch %s: local=%s remote=%s" % (remote, local_sha, remote_sha))
    print("OK  %-42s %8d bytes  sha=%s" % (remote.rsplit("/", 1)[-1], len(data), local_sha[:16]), flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("spec", nargs="?", default="", help="逗号分隔的后端相对路径")
    p.add_argument("--host", default=os.environ.get("LINUX_HOST", ""))
    p.add_argument("--user", default=os.environ.get("LINUX_USER", "root"))
    p.add_argument("--password", default=os.environ.get("LINUX_PASSWORD", ""))
    p.add_argument("--key", default=os.environ.get("LINUX_KEY", ""))
    p.add_argument("--port", type=int, default=int(os.environ.get("LINUX_PORT", "22")))
    p.add_argument("--remote-base", default=REMOTE_BASE_DEFAULT)
    p.add_argument("--remote-web", default=REMOTE_WEB_DEFAULT)
    args = p.parse_args()
    if not args.host:
        raise SystemExit("ERROR: --host or LINUX_HOST is required")

    refresh_changelog.generate(days=7, out=CHANGELOG_DATA)

    rels = [x.strip().replace("\\", "/") for x in args.spec.split(",") if x.strip()]
    targets = asset_pairs(args.remote_web)
    for rel in rels:
        targets.append((os.path.join(SEP, rel.replace("/", os.sep)),
                        args.remote_base.rstrip("/") + "/" + rel))
    targets.append((CHANGELOG_DATA, args.remote_base.rstrip("/") + "/services/changelog_data.json"))

    seen = set()
    unique = []
    for local, remote in targets:
        if remote in seen:
            continue
        seen.add(remote)
        unique.append((local, remote))

    client = connect(args)
    try:
        sftp = client.open_sftp()
        for local, remote in unique:
            if not os.path.exists(local):
                raise FileNotFoundError(local)
            upload(client, sftp, local, remote)
        sftp.close()

        if os.environ.get("SKIP_RESTART", "").strip() == "1":
            print("SKIP_RESTART=1, 跳过容器重启", flush=True)
            return

        cd = 'cd "%s"' % args.remote_base
        for svc in ("chat", "product", "file", "kb", "admin", "go"):
            code, out, err = exec_cmd(client, '%s && docker compose --env-file .env restart %s' % (cd, svc))
            print("restart %s rc=%d" % (svc, code), flush=True)
        time.sleep(4)
        code, out, err = exec_cmd(client, '%s && docker compose --env-file .env restart gateway' % cd)
        print("restart gateway rc=%d" % code, flush=True)
        time.sleep(5)
        code, out, err = exec_cmd(client, '%s && docker compose --env-file .env ps --format "{{.Name}} {{.Status}}"' % cd)
        print(out.strip() or err.strip(), flush=True)
        print("DONE", flush=True)
    finally:
        client.close()


if __name__ == "__main__":
    main()
