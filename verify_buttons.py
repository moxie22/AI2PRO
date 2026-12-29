# -*- coding: utf-8 -*-
"""按钮组件标准化上线 DOM 断言：14 视图全量覆盖，单一 .ui-btn 体系，不产截图。"""
import json
import os
import subprocess
import sys
import time
import urllib.request

from verify_037 import CDP, wait_for, EDGE, BASE
from verify_components import login_token

PORT = 9232
PROFILE = os.path.join(os.environ.get("TEMP", r"C:\Windows\Temp"), "wb_verify_btn_" + str(os.getpid()))
VIEWS = ["overview", "service", "conversations", "products", "governance",
         "category-standards", "kb", "tools", "skills", "agents", "users",
         "roles", "permissions", "connectors"]
PATHS = ["/admin/" + v for v in VIEWS]

JS = r"""(() => {
  const vis = e => { const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
    return r.width > 2 && r.height > 2 && cs.display !== 'none' && cs.visibility !== 'hidden'; };
  const fp = e => { const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
    return { h: +r.height.toFixed(1), w: +r.width.toFixed(1), fs: cs.fontSize,
             br: cs.borderRadius, ws: cs.whiteSpace }; };
  const all = [...document.querySelectorAll('button,a.ui-btn')].filter(vis);
  const cls = all.map(e => String(e.className || ''));
  const std = all.filter(e => /\bui-btn\b/.test(String(e.className || '')));
  const icon = all.filter(e => /\bui-btn-icon\b/.test(String(e.className || '')));
  const link = all.filter(e => /\bui-btn-link\b/.test(String(e.className || '')));
  const pagers = [...document.querySelectorAll('.ui-pager-item,.ui-pager-jump-go,.ui-pager-size,.ui-pager-jump-input')].filter(vis);
  return {
    active: document.querySelector('.app')?.getAttribute('view') || '',
    btns: std.length,
    bad: std.filter(e => !/\bui-btn-link\b/.test(String(e.className || '')))
      .map(e => ({t: (e.textContent || '').trim().slice(0, 20), c: e.className, ...fp(e)}))
      .filter(x => x.h !== 30 || x.fs !== '12px' || x.ws !== 'nowrap' || x.br !== '6px'),
    iconBad: icon.map(e => ({c: e.className, ...fp(e)})).filter(x => x.h !== 30 || x.w !== 30),
    linkBad: link.map(e => ({c: e.className, ...fp(e)})).filter(x => x.fs !== '12px' || x.ws !== 'nowrap'),
    legacy: cls.filter(c => /ui-btn-sm|ui-btn-default|ant-btn|ab-back|ui-icon-btn|ui-link-btn|wiki-mini|pd-copy/.test(c)),
    primaries: std.filter(e => /\bui-btn-primary\b/.test(String(e.className || '')))
      .map(e => (e.textContent || '').trim().slice(0, 20)),
    pagerBad: pagers.map(e => ({c: e.className, ...fp(e)})).filter(x => x.h !== 30),
    bar: [...document.querySelectorAll('.action-bar .ui-btn')].filter(vis).map(fp)
  };
})()"""


def wait_nav(c, selector, timeout=25):
    wait_for(lambda: c.eval("document.querySelector(%s) !== null" % json.dumps(selector)), timeout=timeout)


def wait_view(c, view, timeout=30):
    cond = ("document.querySelector('.app')?.getAttribute('view') === %s && "
            "[...document.querySelectorAll('button,a.ui-btn')].some(e => "
            "e.getBoundingClientRect().height > 2 && /\\bui-btn\\b/.test(String(e.className||'')))") % json.dumps(view)
    try:
        wait_for(lambda: c.eval(cond), timeout=timeout)
    except AssertionError:
        print('WAIT_VIEW TIMEOUT', view, c.eval("JSON.stringify({url:location.href,app:document.querySelector('.app')?.getAttribute('view'),btns:document.querySelectorAll('button').length,ui:[...document.querySelectorAll('.ui-btn')].filter(e=>e.getBoundingClientRect().height>2).length})"))
        raise


def main():
    token = login_token()
    proc = subprocess.Popen([
        EDGE, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-http-cache",
        "--remote-debugging-port=%d" % PORT, "--remote-allow-origins=*",
        "--user-data-dir=" + PROFILE, BASE + "/login",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        targets = wait_for(lambda: json.load(urllib.request.urlopen(
            "http://127.0.0.1:%d/json" % PORT, timeout=3)))
        c = CDP(next(t for t in targets if t.get("type") == "page")["webSocketDebuggerUrl"])
        c.call("Page.enable")
        c.eval("window.__errs=[];window.addEventListener('error',e=>window.__errs.push(String(e.message)));"
               "window.addEventListener('unhandledrejection',e=>window.__errs.push('REJ:'+String(e.reason)));")
        wait_for(lambda: c.eval("document.querySelector('.auth-panel') !== null"))
        c.eval("localStorage.setItem('cs_auth_token', %s)" % json.dumps(token))

        total = 0
        for v in VIEWS:
            path = "/admin/" + v
            c.eval("location.href=" + json.dumps(BASE + path))
            wait_view(c, v)
            c.eval("window.__errs=[];window.addEventListener('error',e=>window.__errs.push(String(e.message)));"
                   "window.addEventListener('unhandledrejection',e=>window.__errs.push('REJ:'+String(e.reason)));")
            r = c.eval(JS)
            for _ in range(5):
                if r['btns'] > 0 and r['active']:
                    break
                time.sleep(0.5)
                r = c.eval(JS)
            assert r["btns"] > 0, (path, 'no visible buttons rendered')
            total += r["btns"]
            print("%-32s btns=%-3d bad=%d legacy=%d primary=%d iconBad=%d linkBad=%d pagerBad=%d" % (
                path, r["btns"], len(r["bad"]), len(r["legacy"]), len(r["primaries"]),
                len(r["iconBad"]), len(r["linkBad"]), len(r["pagerBad"])), flush=True)
            assert not r["bad"], (path, r["bad"])
            assert not r["legacy"], (path, r["legacy"])
            assert not r["iconBad"], (path, r["iconBad"])
            assert not r["linkBad"], (path, r["linkBad"])
            assert len(r["primaries"]) <= 1, (path, r["primaries"])
            assert not r["pagerBad"], (path, r["pagerBad"])
            assert all(x["h"] == 30 for x in r["bar"]), (path, r["bar"])
            assert not c.eval("window.__errs || []"), (path, c.eval("window.__errs || []"))

        # 弹窗底部按钮同样走标准尺寸
        c.eval("location.href=" + json.dumps(BASE + "/admin/users"))
        wait_nav(c, "#view-users.active")
        time.sleep(0.45)
        c.eval("""(() => { const b = [...document.querySelectorAll('button')]
          .find(x => x.textContent.includes('新建用户')); if (b) b.click(); })()""")
        wait_nav(c, ".ui-modal-foot .ui-btn")
        modal = c.eval("""(() => [...document.querySelectorAll('.ui-modal-foot .ui-btn')]
          .map(e => { const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
            return {h: +r.height.toFixed(1), fs: cs.fontSize, ws: cs.whiteSpace, br: cs.borderRadius}; }))()""")
        print("modal foot buttons:", modal)
        assert modal and all(x["h"] == 30 and x["fs"] == "12px" and x["ws"] == "nowrap"
                             and x["br"] == "6px" for x in modal), modal

        errs = c.eval("window.__errs")
        print("TOTAL BUTTONS", total, "RUNTIME ERRORS", errs)
        assert not errs, errs
        print("BUTTON BASELINE OK")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    main()
