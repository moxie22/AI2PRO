# -*- coding: utf-8 -*-
"""技能中心导出图片断言：PNG 产物、文件名、画布内容、按钮区一致性；不产截图文件。"""
import base64
import json
import os
import shutil
import subprocess
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from verify_037 import CDP, wait_for, EDGE, BASE
from verify_wiki_dom import login_token

PORT = 9254
PROFILE = os.path.join(os.environ.get("TEMP", r"C:\Windows\Temp"),
                       "wb_verify_skill_export_" + str(os.getpid()))
TOKEN = login_token()


def check(name, cond, detail=""):
    assert cond, "FAIL %s %s" % (name, detail)
    print("OK  ", name, detail, flush=True)


PROBE = r'''
window.__errs=[];
window.addEventListener('error',e=>window.__errs.push(String(e.message)));
window.addEventListener('unhandledrejection',e=>window.__errs.push('REJ:'+String(e.reason)));
window.__exportProbe={texts:[],downloads:[],images:[]};
const _ft=CanvasRenderingContext2D.prototype.fillText;
CanvasRenderingContext2D.prototype.fillText=function(t,x,y,...r){
  window.__exportProbe.texts.push(String(t));
  return _ft.call(this,t,x,y,...r);
};
const _td=HTMLCanvasElement.prototype.toDataURL;
HTMLCanvasElement.prototype.toDataURL=function(...a){
  const url=_td.apply(this,a);
  window.__exportProbe.images.push({url:url,w:this.width,h:this.height});
  return url;
};
const _clk=HTMLAnchorElement.prototype.click;
HTMLAnchorElement.prototype.click=function(...a){
  if(this.download) window.__exportProbe.downloads.push(this.download);
  return _clk.apply(this,a);
};
'''


def main():
    proc = subprocess.Popen([
        EDGE, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-http-cache",
        "--window-size=1600,1000",
        "--remote-debugging-port=%d" % PORT, "--remote-allow-origins=*",
        "--user-data-dir=" + PROFILE, BASE + "/login",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        targets = wait_for(lambda: json.load(urllib.request.urlopen(
            "http://127.0.0.1:%d/json" % PORT, timeout=3)))
        page = next(t for t in targets if t.get("type") == "page")
        c = CDP(page["webSocketDebuggerUrl"])
        c.call("Page.enable")
        c.call("Page.addScriptToEvaluateOnNewDocument", {"source": PROBE})
        wait_for(lambda: c.eval("document.querySelector('.auth-panel') !== null"))
        c.eval("localStorage.setItem('cs_auth_token', %s)" % json.dumps(TOKEN))
        c.eval("location.href = '/admin/skills'")
        wait_for(lambda: c.eval("document.querySelectorAll('#skillList .sk-item').length >= 3"), timeout=25)

        bar = c.eval("""(() => {
          const btns=Array.from(document.querySelectorAll('.sk-canvas-head .ui-row-actions button'));
          const t=document.querySelector('#exportSkillImage');
          const boxes=btns.map(b=>b.getBoundingClientRect());
          return {
            count:btns.length, has:!!t, text:t&&t.innerText.trim(), cls:t&&t.className,
            sameHeight:boxes.every(b=>Math.abs(b.height-boxes[0].height)<1),
            sameRow:boxes.every(b=>Math.abs(b.top-boxes[0].top)<1),
            vw:window.innerWidth,
            boxes:boxes.map(b=>[Math.round(b.left),Math.round(b.top),Math.round(b.width)]),
            skillName:document.querySelector('#skillName').value
          };
        })()""")
        print("BAR", bar, flush=True)
        check("导出按钮位于编排工具栏", bar["has"] and bar["text"] == "导出图片" and bar["count"] >= 5, str(bar))
        check("导出按钮与同区按钮等高同行", bar["sameHeight"] and bar["sameRow"], str(bar))
        check("导出按钮沿用标准按钮样式", "ui-btn" in bar["cls"] and "ui-btn-other" in bar["cls"], str(bar["cls"]))

        c.eval("window.__exportProbe={texts:[],downloads:[],images:[]};document.querySelector('#exportSkillImage').click()")
        wait_for(lambda: c.eval("window.__exportProbe.images.length > 0"), timeout=10)
        p = c.eval("""(() => {
          const q=window.__exportProbe, img=q.images[q.images.length-1];
          return {texts:q.texts, downloads:q.downloads, url:img.url, w:img.w, h:img.h,
                  errs:window.__errs||[]};
        })()""")
        url = p.pop("url")
        check("导出生成 PNG 数据", url.startswith("data:image/png;base64,"), url[:30])
        raw = base64.b64decode(url.split(",", 1)[1])
        check("PNG 文件头与体积有效", raw[:8] == b"\x89PNG\r\n\x1a\n" and len(raw) > 20000,
              "bytes=%d" % len(raw))
        check("导出图为 2 倍高清", p["w"] >= 1520 and p["h"] >= 760, "%dx%d" % (p["w"], p["h"]))
        check("下载文件名含技能名与编排图",
              p["downloads"] and p["downloads"][-1].endswith("_编排图.png")
              and bar["skillName"] in p["downloads"][-1], str(p["downloads"]))
        joined = " | ".join(p["texts"])
        for token in (bar["skillName"], "商品咨询", "query_products", "query_ontology", "说明", "要求"):
            check("图片包含「%s」" % token, token in joined, joined[:180])
        check("导出过程零运行时错误", not p["errs"], str(p["errs"]))

        # 编辑节点名后重新导出，内容随编排同步
        c.eval("""(() => {
          const el=document.querySelector('#nodeName');
          el.value='导出校验节点';
          el.dispatchEvent(new Event('input',{bubbles:true}));
          window.__exportProbe={texts:[],downloads:[],images:[]};
          document.querySelector('#exportSkillImage').click();
        })()""")
        wait_for(lambda: c.eval("window.__exportProbe.images.length > 0"), timeout=10)
        p2 = c.eval("""(() => ({texts:window.__exportProbe.texts,
                                errs:window.__errs||[]}))()""")
        check("导出图反映未保存的编排改动", "导出校验节点" in " | ".join(p2["texts"]), str(p2["texts"][:10]))
        check("再次导出零运行时错误", not p2["errs"], str(p2["errs"]))
        print("SKILL_EXPORT_ALL_ASSERTIONS_PASSED", flush=True)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        shutil.rmtree(PROFILE, ignore_errors=True)


if __name__ == "__main__":
    main()
