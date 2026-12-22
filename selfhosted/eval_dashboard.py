# -*- coding: utf-8 -*-
"""规格 025 工作台看板评测：会话切分边界、指标公式、目标值口径。不产截图。

用固定样本验证 spec 中约定的计算口径，结果写入规格目录随规格归档。
"""
import datetime
import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import visitlog

ok = 0
fail = 0
results = []


def check(name, cond, detail=""):
    global ok, fail
    if cond:
        ok += 1
        print("  ok  %s" % name)
    else:
        fail += 1
        print("FAIL  %s %s" % (name, detail))
    results.append({"name": name, "pass": bool(cond), "detail": detail})


def hit_rate(hits, total):
    return round(hits / total * 100, 1) if total else 0


def avg_ms(samples):
    total = sum(samples)
    return round(total / len(samples)) if samples else 0


def coverage(part, total):
    return round(part / total * 100, 1) if total else 0


def main():
    print("== 会话切分（30 分钟窗口）==")
    now = datetime.datetime(2026, 12, 22, 10, 0, 0)
    check("间隔 20 分钟归为同一会话",
          visitlog.should_new_session("2026-12-22 09:40:00", now) is False)
    check("间隔 30 分钟整归为同一会话",
          visitlog.should_new_session("2026-12-22 09:30:00", now) is False)
    check("间隔 35 分钟新建会话",
          visitlog.should_new_session("2026-12-22 09:25:00", now) is True)
    check("无历史时间新建会话",
          visitlog.should_new_session("", now) is True)
    check("脏时间值新建会话",
          visitlog.should_new_session("not-a-time", now) is True)

    print("== 指标公式 ==")
    check("命中率 92/100=92%", hit_rate(92, 100) == 92.0)
    check("命中率 0 分母=0%", hit_rate(0, 0) == 0)
    check("未命中占比 8/100=8%", round(100 - hit_rate(92, 100), 1) == 8.0)
    check("应答耗时 (10+12+14)/3=12 秒", avg_ms([10000, 12000, 14000]) == 12000)
    check("图片覆盖 870/1000=87%", coverage(870, 1000) == 87.0)
    check("向量覆盖 920/1000=92%", coverage(920, 1000) == 92.0)
    check("配置就绪 4/4=100%", coverage(4, 4) == 100.0)

    print("== 目标值口径 ==")
    check("命中率目标 90%：92 达标", hit_rate(92, 100) >= 90)
    check("命中率目标 90%：85 未达标", hit_rate(85, 100) < 90)
    check("耗时目标 1 分钟：12 秒达标", avg_ms([12000]) <= 60000)
    check("耗时目标 1 分钟：72 秒未达标", avg_ms([72000]) > 60000)

    print("\n通过 %d，失败 %d" % (ok, fail))
    out = BASE.parent / "specs" / "025-工作台一屏看板" / "评测结果.json"
    out.write_text(json.dumps({"total": ok + fail, "passed": ok, "failed": fail,
                               "cases": results}, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print("结果写入:", out)
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
