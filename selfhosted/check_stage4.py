# -*- coding: utf-8 -*-
"""阶段四部署层验证（规格 021）。不产截图，本机无 Docker 时全部静态/逻辑断言。

- Dockerfile/compose/.dockerignore/.env 模板结构断言
- 密钥与运行态数据边界：不进镜像、不进仓库、卷挂载
- 部署入口版本核对：一致/不一致/缺失/不可达四路
- 回滚触发：核对失败自动调用回滚；--no-rollback 不回滚
- 单机脚本保留可切换：server.py 与 启动客服.bat 仍在
"""
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import baseline
import deploy

ok = 0


def check(name, cond, detail=""):
    global ok
    assert cond, "FAIL %s %s" % (name, detail)
    ok += 1
    print("  ok  %s" % name)


class DryRunner(deploy.Runner):
    def __init__(self):
        super().__init__(dry_run=True)


def main():
    print("== 部署文件结构 ==")
    for f in ("Dockerfile", "docker-compose.yml", ".dockerignore", ".env.example", "deploy.py"):
        check("存在 " + f, (BASE / f).exists())
    df = (BASE / "Dockerfile").read_text(encoding="utf-8")
    compose = (BASE / "docker-compose.yml").read_text(encoding="utf-8")
    dignore = (BASE / ".dockerignore").read_text(encoding="utf-8")
    envtpl = (BASE / ".env.example").read_text(encoding="utf-8")

    print("== 镜像边界 ==")
    check("基础镜像 python:3.13-slim", "python:3.13-slim" in df)
    check("依赖独立层", "COPY requirements.txt" in df and "pip install" in df)
    check("镜像含 services 目录", "COPY services/ services/" in df)
    check("镜像含网关默认命令", 'CMD ["python", "services/gateway.py"]' in df)
    check("视频不进镜像（dockerignore）", "public/hero.mp4" in dignore)
    check("运行态 JSON 不进镜像（dockerignore）", "data/*.json" in dignore)
    check("示例模板例外放行", "!data/*.example.json" in dignore)
    check(".env 不进镜像", ".env" in dignore)
    check("前端目录进镜像 public/", "COPY public/*.html public/*.css public/*.js public/" in df)
    check("admin 视图进镜像", "COPY public/admin/ public/admin/" in df)

    print("== compose 编排 ==")
    for svc in ("gateway", "chat", "kb", "product", "admin", "go", "mysql", "redis"):
        check("服务 " + svc, ("\n  %s:" % svc) in compose)
    for key in ("gateway", "chat", "kb", "product", "admin"):
        check("%s 用统一镜像" % key, "cs-bot:local" in compose)
    # 规格 022：网关宿主机映射退到 8100，对外 8000 交给 Caddy
    wincompose_early = (BASE / "docker-compose.windows.yml").read_text(encoding="utf-8")
    check("gateway 映射端口", "8100:8000" in compose and "8100:8000" in wincompose_early)
    check("业务服务监听 0.0.0.0", compose.count('SERVICE_BIND: "0.0.0.0"') == 6)
    check("gateway 按服务名转发", all(("%s_HOST: %s" % (k.upper(), k)) in compose
                                   for k in ("chat", "kb", "product", "admin")))
    check("密钥必填校验", compose.count("ADMIN_TOKEN:?") >= 4 and compose.count("DEEPSEEK_KEY:?") >= 2)
    check("数据卷挂载", compose.count("./data:/app/data") == 6)
    check("前端整目录只读挂载", "./public:/app/public:ro" in compose)
    check("数据库可选 profile", 'profiles: ["infra"]' in compose)
    check("run_all 仍能一键起（单机/本地）", (BASE / "services" / "run_all.py").exists())

    print("== 前后端独立更新 ==")
    wincompose = (BASE / "docker-compose.windows.yml").read_text(encoding="utf-8")
    # Linux 与 Windows 两套 compose 都要把 services 整目录挂载覆盖镜像（单服务重启才生效）
    check("Linux 挂 services 目录", compose.count("./services:/app/services:ro") == 6)
    check("Windows 挂 services 目录", wincompose.count("./services:C:/app/services:ro") == 6)
    check("Windows 前端整目录挂载", "./public:C:/app/public:ro" in wincompose)
    # 单服务更新脚本存在且逻辑正确
    check("update_service.py 存在", (BASE / "update_service.py").exists())
    upd = (BASE / "update_service.py").read_text(encoding="utf-8")
    for svc in ("gateway", "chat", "kb", "product", "admin"):
        check("更新脚本含服务 " + svc, '"%s": "%s"' % (svc, svc) in upd)
    check("更新脚本只 restart 不重建", "restart" in upd and '"restart"' in upd)
    check("更新脚本拒绝未挂载", "mount_ok" in upd and "拒绝重启" in upd)
    check("更新脚本含前端刷新路径", "frontend" in upd and "刷新浏览器" in upd)
    # 服务代码挂载只覆盖 services/，共享数据模块仍走镜像（边界声明在脚本注释里）
    check("独立更新边界已声明", "共享模块" in upd and "deploy.py up" in upd)

    print("== 环境变量边界 ==")
    for key in ("DEEPSEEK_KEY", "ADMIN_TOKEN", "MYSQL_HOST", "MYSQL_PASSWORD", "REDIS_HOST", "REDIS_PASSWORD"):
        check("env 模板含 " + key, key in envtpl)
    check("env 模板未写真实 key", "sk-你的key" in envtpl and "sk-" in envtpl)
    check("ADMIN_SHELL 开关在模板", "ADMIN_SHELL=on" in envtpl)

    print("== 版本核对逻辑 ==")
    exp = deploy.expected_versions()
    work_ver = "WORK" + baseline.BASELINE["workspace"]["version"]
    check("期望版本来自 baseline", exp["workspace"] == work_ver)
    check("核对一致 → 通过", deploy.compare(exp, dict(exp)) == [])
    check("核对不一致 → 差异", any("workspace: 线上 WORK1.0.0.0 != 期望 " + work_ver in d
          for d in deploy.compare(exp, dict(exp, workspace="WORK1.0.0.0"))))
    check("核对缺失 → 差异", any("workspace: 缺失" in d
          for d in deploy.compare(exp, {k: v for k, v in exp.items() if k != "workspace"})))

    # 四路 verify：一致 / 不一致 / 不可达 / 重试后成功
    orig = deploy.fetch_baseline
    try:
        deploy.fetch_baseline = lambda url, timeout=5: dict(exp)
        okv, dv, av = deploy.verify("http://x", retries=0)
        check("verify 一致路", okv is True and dv == [] and av == dict(exp))

        deploy.fetch_baseline = lambda url, timeout=5: dict(exp, workspace="WORK9.9.9.9")
        okv, dv, _ = deploy.verify("http://x", retries=0)
        check("verify 不一致路", okv is False and len(dv) == 1)

        def boom(url, timeout=5):
            raise RuntimeError("connection refused")
        deploy.fetch_baseline = boom
        okv, dv, _ = deploy.verify("http://x", retries=0)
        check("verify 不可达路", okv is False and "connection refused" in dv[0])

        calls = {"n": 0}
        def flaky(url, timeout=5):
            calls["n"] += 1
            if calls["n"] < 2:
                raise RuntimeError("not ready")
            return dict(exp)
        deploy.fetch_baseline = flaky
        okv, dv, _ = deploy.verify("http://x", retries=2, interval=0)
        check("verify 重试后成功", okv is True and calls["n"] == 2)
    finally:
        deploy.fetch_baseline = orig

    print("== 部署入口演练 ==")
    class Args:
        url = "http://x"
        retries = 0
        interval = 0
        no_rollback = False

    # up 演练：核对一致，不回滚
    deploy.fetch_baseline = lambda url, timeout=5: dict(exp)
    r = DryRunner()
    rc = deploy.do_up(Args(), r)
    check("up 一致返回 0", rc == 0)
    check("up 调用 compose up -d --build", any("up" in c and "-d" in c and "--build" in c for c, _ in r.calls))
    check("up 一致不回滚", not any("down" in c for c, _ in r.calls))

    # up 演练：核对不一致，自动回滚
    deploy.fetch_baseline = lambda url, timeout=5: dict(exp, workspace="WORK1.0.0.0")
    r = DryRunner()
    rc = deploy.do_up(Args(), r)
    check("up 不一致返回 2", rc == 2)
    check("up 不一致触发回滚（compose down）", any("down" in c for c, _ in r.calls))

    # no-rollback 演练
    args_nr = Args(); args_nr.no_rollback = True
    r = DryRunner()
    rc = deploy.do_up(args_nr, r)
    check("no-rollback 不回滚", rc == 2 and not any("down" in c for c, _ in r.calls))

    # rollback 演练
    r = DryRunner()
    rc = deploy.do_rollback(Args(), r, reason="test")
    check("rollback 返回 0", rc == 0)
    check("rollback 停容器", any("down" in c for c, _ in r.calls))
    deploy.fetch_baseline = orig

    print("== 回滚开关 ==")
    check("单体 admin.html 已排除出仓库", "selfhosted/public/admin.html" in (BASE.parent / ".gitignore").read_text(encoding="utf-8"))
    check("server.py 单机入口保留", (BASE / "server.py").exists())
    check("启动客服.bat 保留", (BASE / "启动客服.bat").exists())
    check("ADMIN_SHELL 回滚开关在网关", "shell_enabled" in (BASE / "admin_view.py").read_text(encoding="utf-8"))

    print("\n阶段四静态验证全部通过：%d 项断言" % ok)


if __name__ == "__main__":
    main()
