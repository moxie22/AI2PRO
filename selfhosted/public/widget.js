/* 悬浮客服组件（原生 JS，无依赖） */
(function () {
  'use strict';
  if (window.ChatWidget) return;
  window.ChatWidget = { mount: mount };

  var STYLE_ID = 'cw-style';
  var ROOT_ID = 'chat-widget-root';
  var SIZE_KEY = 'cw_panel_size';
  var VISITOR_KEY = 'cw_visitor_id';
  var MIN_W = 300, MIN_H = 360;
  var history = [];
  var busy = false;
  var botName = '客服';
  var welcome = '你好，有什么可以帮你？';

  function visitorId() {
    try {
      var id = window.localStorage.getItem(VISITOR_KEY);
      if (id) return id;
      id = (window.crypto && window.crypto.randomUUID)
        ? window.crypto.randomUUID()
        : ('v-' + Date.now() + '-' + Math.random().toString(36).slice(2, 10));
      window.localStorage.setItem(VISITOR_KEY, id);
      return id;
    } catch (e) {
      return 'v-anon-' + Math.random().toString(36).slice(2, 10);
    }
  }

  function entryName() {
    var p = (window.location.pathname || '').toLowerCase();
    if (p.indexOf('home') !== -1) return '首页';
    if (p.indexOf('index') !== -1 || p === '/' || p === '') return '客服页';
    return '其他';
  }

  function css() {
    return [
      '#' + ROOT_ID + ' *{box-sizing:border-box;font-family:var(--ant-font,-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",Arial,sans-serif)}',
      '#' + ROOT_ID + '{position:fixed;right:24px;bottom:24px;z-index:1000;display:flex;flex-direction:column;align-items:flex-end;gap:14px}',
      '.cw-panel{--cw-h:520px;width:360px;height:520px;max-width:calc(100vw - 32px);max-height:calc(100vh - 96px);background:#fff;border:1px solid var(--color-border-light,#eff0f1);border-radius:10px;overflow:hidden;box-shadow:0 8px 24px -8px rgba(0,0,0,.10);display:flex;flex-direction:column;position:relative;transform-origin:bottom right;transition:opacity .18s,transform .18s}',
      '.cw-panel.hidden{opacity:0;transform:scale(.92) translateY(10px);pointer-events:none;position:absolute;bottom:60px;right:0}',
      '.cw-rz{position:absolute;z-index:5;touch-action:none}',
      '.cw-rz.n{top:0;left:14px;right:14px;height:7px;cursor:ns-resize}',
      '.cw-rz.s{bottom:0;left:14px;right:14px;height:7px;cursor:ns-resize}',
      '.cw-rz.w{left:0;top:14px;bottom:14px;width:7px;cursor:ew-resize}',
      '.cw-rz.e{right:0;top:14px;bottom:14px;width:7px;cursor:ew-resize}',
      '.cw-rz.nw{top:0;left:0;width:14px;height:14px;cursor:nwse-resize}',
      '.cw-rz.ne{top:0;right:0;width:14px;height:14px;cursor:nesw-resize}',
      '.cw-rz.sw{bottom:0;left:0;width:14px;height:14px;cursor:nesw-resize}',
      '.cw-rz.se{bottom:0;right:0;width:16px;height:16px;cursor:nwse-resize}',
      '.cw-rz.se::after{content:"";position:absolute;right:3px;bottom:3px;width:8px;height:8px;border-right:2px solid var(--color-text-disabled,#bbbfc4);border-bottom:2px solid var(--color-text-disabled,#bbbfc4);border-radius:0 0 2px 0}',
      '.cw-panel.resizing{transition:none;user-select:none}',
      '.cw-head{padding:13px 16px;background:#fff;color:var(--color-text,#1f2329);display:flex;align-items:center;gap:10px;flex:0 0 auto;border-bottom:1px solid var(--color-border-light,#eff0f1)}',
      '.cw-name{flex:1;min-width:0;font-size:14px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--color-text,#1f2329)}',
      '.cw-close{border:0;background:transparent;color:var(--color-text-secondary,#646a73);font-size:20px;line-height:1;cursor:pointer;padding:2px 6px;border-radius:4px}',
      '.cw-close:hover{background:var(--color-bg-layout,#f5f6f7)}',
      '.cw-msgs{flex:1;overflow-y:auto;padding:16px;background:var(--color-bg-layout,#f5f6f7)}',
      '.cw-row{display:flex;margin-bottom:14px}',
      '.cw-row.user{justify-content:flex-end}',
      '.cw-bubble{max-width:82%;padding:9px 13px;border-radius:10px;line-height:1.65;white-space:pre-wrap;word-break:break-word;font-size:13.5px;background:#fff;border:1px solid var(--color-border-light,#eff0f1);border-top-left-radius:3px;color:var(--color-text,#1f2329)}',
      '.cw-row.user .cw-bubble{background:var(--color-primary,#3370ff);color:#fff;border:0;border-top-left-radius:10px;border-top-right-radius:3px}',
      '.cw-foot{padding:12px 14px;background:#fff;border-top:1px solid var(--color-border-light,#eff0f1);display:flex;gap:8px;flex:0 0 auto}',
      '.cw-input{flex:1;min-width:0;border:1px solid var(--color-border,#dee0e3);border-radius:6px;padding:8px 11px;font-size:13.5px;outline:none;transition:all .2s}',
      '.cw-input:focus{border-color:var(--color-primary,#3370ff);box-shadow:0 0 0 2px var(--color-primary-bg,rgba(51,112,255,.1))}',
      '.cw-send{border:0;background:var(--color-primary,#3370ff);color:#fff;border-radius:6px;padding:0 16px;font-size:13.5px;cursor:pointer;font-weight:500}',
      '.cw-send:hover{background:var(--color-primary-hover,#4e83fd)}',
      '.cw-send:disabled{opacity:.55;cursor:not-allowed}',
      '.cw-mic{border:1px solid var(--color-border,#dee0e3);background:#fff;color:var(--color-text-secondary,#646a73);border-radius:6px;width:36px;flex:0 0 36px;cursor:pointer;display:flex;align-items:center;justify-content:center;padding:0}',
      '.cw-mic svg{width:17px;height:17px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}',
      '.cw-mic.on{color:var(--color-danger,#f54a45);border-color:var(--color-danger,#f54a45)}',
      '.cw-mic:disabled{opacity:.4;cursor:not-allowed}',
      '.cw-options{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}',
      '.cw-opt{padding:5px 10px;border:1px solid var(--color-primary,#3370ff);border-radius:var(--radius-pill,999px);background:var(--color-primary-bg,rgba(51,112,255,.08));color:var(--color-primary,#3370ff);font-size:12.5px;cursor:pointer}',
      '.cw-opt:hover{background:var(--color-primary,#3370ff);color:#fff}',
      '.cw-fab{width:52px;height:52px;border-radius:50%;background:rgba(0,0,0,.38);border:1px solid rgba(255,255,255,.55);cursor:pointer;box-shadow:0 6px 16px -8px rgba(0,0,0,.32);display:flex;align-items:center;justify-content:center;position:relative;color:#fff;backdrop-filter:blur(4px);-webkit-backdrop-filter:blur(4px);transition:background .18s,transform .18s}',
      '.cw-fab:hover{background:rgba(0,0,0,.55)}',
      '.cw-fab:active{transform:scale(.94)}',
      '.cw-fab svg{width:24px;height:24px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}',
      '.cw-badge{position:absolute;top:-2px;right:-2px;min-width:18px;height:18px;padding:0 5px;border-radius:9px;background:var(--color-danger,#f54a45);color:#fff;font-size:11px;line-height:18px;text-align:center;border:2px solid #fff;display:none}',
      '.cw-badge.show{display:block}',
      '.cw-row.bot.with-trace{flex-direction:column;align-items:stretch}',
      '.cw-row.bot.with-trace .cw-bubble{max-width:100%;align-self:flex-start}',
      '.cw-trace{width:100%;margin-top:6px;border:1px solid var(--color-border-light,#eff0f1);border-radius:6px;overflow:hidden;background:var(--color-bg-layout,#f5f6f7)}',
      '.cw-trace>summary{cursor:pointer;padding:7px 11px;font-size:12px;color:var(--color-text-secondary,#646a73);list-style:none;display:flex;align-items:center;gap:8px;user-select:none}',
      '.cw-trace>summary::-webkit-details-marker{display:none}',
      '.cw-trace>summary::before{content:"▸";font-size:11px;color:var(--color-text-tertiary,#8f959e);transition:transform .15s}',
      '.cw-trace[open]>summary::before{transform:rotate(90deg)}',
      '.cw-trace>summary:hover{background:var(--color-bg-hover,rgba(31,35,41,.06))}',
      '.cw-trace-body{padding:2px 11px 11px;border-top:1px solid var(--color-border-light,#eff0f1)}',
      '.cw-trace-round{padding:9px 0;border-bottom:1px solid var(--color-border-light,#eff0f1)}',
      '.cw-trace-round:last-child{border-bottom:0}',
      '.cw-trace-h{font-size:12px;font-weight:600;color:var(--color-primary,#3370ff);margin-bottom:6px;display:flex;gap:10px;flex-wrap:wrap}',
      '.cw-trace-h span{font-weight:400;color:var(--color-text-tertiary,#8f959e)}',
      '.cw-trace-sec{margin-top:6px}',
      '.cw-trace-lbl{font-size:11px;color:var(--color-text-tertiary,#8f959e);margin-bottom:3px;font-weight:600}',
      '.cw-trace-pre{margin:0;padding:7px 9px;background:#fff;border:1px solid var(--color-border-light,#eff0f1);border-radius:4px;font-size:11.5px;line-height:1.55;color:var(--color-text-secondary,#646a73);white-space:pre-wrap;word-break:break-word;max-height:clamp(84px,calc(var(--cw-h,520px) * .3),260px);overflow:auto;font-family:ui-monospace,SFMono-Regular,Consolas,monospace}',
      '.cw-trace-tool{padding:7px 9px;background:#fff;border:1px solid var(--color-border-light,#eff0f1);border-radius:4px;margin-bottom:6px}',
      '.cw-trace-tool b{font-size:11.5px;color:var(--color-primary,#3370ff)}',
      '.cw-trace-usage{font-size:11px;color:var(--color-text-tertiary,#8f959e);margin-top:6px}',
      '.cw-wait{display:inline-flex;align-items:center;gap:8px;color:var(--color-text-secondary,#646a73)}',
      '.cw-wait-dots{display:inline-flex;gap:3px}',
      '.cw-wait-dots i{width:5px;height:5px;border-radius:50%;background:var(--color-text-tertiary,#8f959e);animation:cwBlink 1.2s infinite ease-in-out}',
      '.cw-wait-dots i:nth-child(2){animation-delay:.18s}',
      '.cw-wait-dots i:nth-child(3){animation-delay:.36s}',
      '@keyframes cwBlink{0%,60%,100%{opacity:.3}30%{opacity:1}}',
      '.cw-caret{display:inline-block;width:2px;height:1.05em;vertical-align:-2px;margin-left:2px;background:var(--color-primary,#3370ff);animation:cwCaret .8s steps(1) infinite}',
      '@keyframes cwCaret{0%,50%{opacity:1}51%,100%{opacity:0}}',
      '.cw-actions{display:flex;gap:2px;margin-top:6px;align-self:flex-start}',
      '.cw-act{border:0;background:transparent;cursor:pointer;padding:5px;border-radius:5px;color:var(--color-text-tertiary,#8f959e);line-height:1;display:inline-flex;align-items:center;justify-content:center}',
      '.cw-act:hover{background:var(--color-bg-hover,rgba(31,35,41,.06));color:var(--color-text-secondary,#646a73)}',
      '.cw-act.on{color:var(--color-primary,#3370ff);background:var(--color-primary-bg,rgba(51,112,255,.1))}',
      '.cw-act svg{width:15px;height:15px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}',
      '.cw-card{width:100%;align-self:stretch;margin-top:8px;border:1px solid var(--color-border,#dee0e3);border-radius:8px;background:#fff;overflow:hidden}',
      '.cw-card-hd{padding:9px 12px;background:var(--color-bg-layout,#f5f6f7);border-bottom:1px solid var(--color-border-light,#eff0f1);display:flex;align-items:center;gap:7px;font-size:12.5px;font-weight:600;color:var(--color-text,#1f2329)}',
      '.cw-card-hd svg{width:15px;height:15px;fill:none;stroke:var(--color-primary,#3370ff);stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}',
      '.cw-card-bd{padding:10px 12px}',
      '.cw-card-note{font-size:11px;color:var(--color-text-tertiary,#8f959e);margin-bottom:9px}',
      '.cw-flow-step{display:flex;align-items:center;gap:9px;padding:6px 0;font-size:12px;color:var(--color-text,#1f2329)}',
      '.cw-flow-step+.cw-flow-step{border-top:1px solid var(--color-border-light,#eff0f1)}',
      '.cw-flow-dot{width:8px;height:8px;border-radius:50%;flex:0 0 auto;background:var(--color-text-disabled,#bbbfc4)}',
      '.cw-flow-dot.done{background:var(--color-success,#2ea121)}',
      '.cw-flow-dot.doing{background:var(--color-warning,#ff8800)}',
      '.cw-flow-name{flex:1;min-width:0}',
      '.cw-flow-status{font-size:11px;color:var(--color-text-tertiary,#8f959e);flex:0 0 auto}',
      '.cw-result-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}',
      '.cw-result-item{background:var(--color-bg-layout,#f5f6f7);border-radius:6px;padding:7px 9px;min-width:0}',
      '.cw-result-label{font-size:11px;color:var(--color-text-tertiary,#8f959e);margin-bottom:2px}',
      '.cw-result-value{font-size:12px;color:var(--color-text,#1f2329);word-break:break-word}',
      '.cw-field-row{display:flex;justify-content:space-between;gap:10px;padding:6px 0;font-size:12px;color:var(--color-text,#1f2329)}',
      '.cw-field-row+.cw-field-row{border-top:1px solid var(--color-border-light,#eff0f1)}',
      '.cw-field-type{font-size:11px;color:var(--color-text-tertiary,#8f959e)}',
      '.cw-err-card{width:100%;align-self:stretch;margin-top:6px;border:1px solid var(--color-danger,#f54a45);border-radius:8px;background:#fff;overflow:hidden}',
      '.cw-err-hd{padding:9px 12px;background:var(--color-primary-bg,rgba(51,112,255,.1));border-bottom:1px solid var(--color-border-light,#eff0f1);font-size:12.5px;font-weight:600;color:var(--color-danger,#f54a45)}',
      '.cw-err-bd{padding:10px 12px;font-size:12px;line-height:1.6;color:var(--color-text-secondary,#646a73);white-space:pre-wrap;word-break:break-word}',
      '.cw-retry{margin-top:9px;border:0;background:var(--color-primary,#3370ff);color:#fff;border-radius:6px;padding:6px 13px;font-size:12px;cursor:pointer}',
      '.cw-retry:hover{background:var(--color-primary-hover,#4e83fd)}',
      '.cw-stream-list{max-height:clamp(120px,calc(var(--cw-h,520px) * .45),360px);overflow-y:auto}',
      '@media(max-width:420px){.cw-panel{width:calc(100vw - 32px)}#' + ROOT_ID + '{right:16px;bottom:16px}}'
    ].join('\n');
  }

  function preBlock(label, text) {
    var sec = document.createElement('div');
    sec.className = 'cw-trace-sec';
    var lbl = document.createElement('div');
    lbl.className = 'cw-trace-lbl';
    lbl.textContent = label;
    var pre = document.createElement('pre');
    pre.className = 'cw-trace-pre';
    pre.textContent = text;
    sec.appendChild(lbl);
    sec.appendChild(pre);
    return sec;
  }

  function renderTrace(trace) {
    if (!trace || Object.prototype.toString.call(trace.rounds) !== '[object Array]' || !trace.rounds.length) return null;
    var det = document.createElement('details');
    det.className = 'cw-trace';
    var sum = document.createElement('summary');
    var toolCount = 0;
    trace.rounds.forEach(function (r) { toolCount += (r.tool_calls ? r.tool_calls.length : 0); });
    sum.textContent = '查看链路 · ' + (trace.total_ms != null ? trace.total_ms + 'ms' : '—')
      + ' · ' + trace.rounds.length + ' 轮 · ' + toolCount + ' 次工具';
    det.appendChild(sum);
    var body = document.createElement('div');
    body.className = 'cw-trace-body';
    trace.rounds.forEach(function (r) {
      var rd = document.createElement('div');
      rd.className = 'cw-trace-round';
      var h = document.createElement('div');
      h.className = 'cw-trace-h';
      h.textContent = '第 ' + r.round + ' 轮';
      var ms = document.createElement('span');
      ms.textContent = '模型 ' + (r.model_ms != null ? r.model_ms + 'ms' : '—')
        + ' · 本轮 ' + (r.round_ms != null ? r.round_ms + 'ms' : '—');
      h.appendChild(ms);
      rd.appendChild(h);
      (r.input || []).forEach(function (m) {
        rd.appendChild(preBlock('输入 · ' + (m.role || ''), m.content == null ? '' : String(m.content)));
      });
      if (r.output) rd.appendChild(preBlock('输出', r.output));
      (r.tool_calls || []).forEach(function (tc) {
        var box = document.createElement('div');
        box.className = 'cw-trace-tool';
        var b = document.createElement('b');
        b.textContent = '工具 · ' + tc.name + (tc.ms != null ? ' · ' + tc.ms + 'ms' : '');
        box.appendChild(b);
        box.appendChild(preBlock('参数', JSON.stringify(tc.params == null ? {} : tc.params, null, 2)));
        box.appendChild(preBlock('返回', JSON.stringify(tc.result == null ? {} : tc.result, null, 2)));
        rd.appendChild(box);
      });
      body.appendChild(rd);
    });
    if (trace.usage) {
      var u = trace.usage;
      var ub = document.createElement('div');
      ub.className = 'cw-trace-usage';
      ub.textContent = u.total != null
        ? ('Token · 输入 ' + (u.prompt == null ? '—' : u.prompt)
           + ' · 输出 ' + (u.completion == null ? '—' : u.completion) + ' · 合计 ' + u.total)
        : (u.note || 'Token · 接口未提供');
      body.appendChild(ub);
    }
    det.appendChild(body);
    return det;
  }

  function loadSize() {
    try {
      var raw = window.localStorage.getItem(SIZE_KEY);
      if (!raw) return null;
      var s = JSON.parse(raw);
      if (s && typeof s.w === 'number' && typeof s.h === 'number') return s;
    } catch (e) {}
    return null;
  }

  function saveSize(w, h) {
    try { window.localStorage.setItem(SIZE_KEY, JSON.stringify({ w: Math.round(w), h: Math.round(h) })); } catch (e) {}
  }

  function clampSize(panel, w, h) {
    var maxW = Math.max(MIN_W, window.innerWidth - 32);
    var maxH = Math.max(MIN_H, window.innerHeight - 96);
    return {
      w: Math.min(maxW, Math.max(MIN_W, w)),
      h: Math.min(maxH, Math.max(MIN_H, h))
    };
  }

  function applySize(panel, w, h) {
    var s = clampSize(panel, w, h);
    panel.style.width = s.w + 'px';
    panel.style.height = s.h + 'px';
    panel.style.setProperty('--cw-h', s.h + 'px');
  }

  function startResize(e, dir) {
    if (e.button != null && e.button !== 0) return;
    e.preventDefault();
    e.stopPropagation();
    var panel = document.getElementById('cw-panel');
    if (!panel) return;
    var rect = panel.getBoundingClientRect();
    var sx = e.clientX, sy = e.clientY;
    var sw = rect.width, sh = rect.height;
    var handle = e.currentTarget;
    panel.classList.add('resizing');
    try { handle.setPointerCapture(e.pointerId); } catch (err) {}

    function onMove(ev) {
      var dx = ev.clientX - sx, dy = ev.clientY - sy;
      var w = sw, h = sh;
      if (dir.indexOf('e') !== -1) w = sw + dx;
      if (dir.indexOf('w') !== -1) w = sw - dx;
      if (dir.indexOf('s') !== -1) h = sh + dy;
      if (dir.indexOf('n') !== -1) h = sh - dy;
      applySize(panel, w, h);
    }
    function onEnd(ev) {
      panel.classList.remove('resizing');
      try { handle.releasePointerCapture(ev.pointerId); } catch (err) {}
      handle.removeEventListener('pointermove', onMove);
      handle.removeEventListener('pointerup', onEnd);
      handle.removeEventListener('pointercancel', onEnd);
      var finalW = panel.getBoundingClientRect().width;
      var finalH = panel.getBoundingClientRect().height;
      saveSize(finalW, finalH);
    }
    handle.addEventListener('pointermove', onMove);
    handle.addEventListener('pointerup', onEnd);
    handle.addEventListener('pointercancel', onEnd);
  }

  var ICON_PATHS = {
    copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1"/>',
    like: '<path d="M7 10v10H4V10z"/><path d="M7 10l4-6c1.4 0 2 1 2 2l-1 4h6c1.2 0 1.9 1 1.7 2l-1.6 7c-.2 1-1 1.6-2 1.6H7"/>',
    dislike: '<path d="M7 4v10H4V4z"/><path d="M7 14l4 6c1.4 0 2-1 2-2l-1-4h6c1.2 0 1.9-1 1.7-2l-1.6-7C17.9 4 17.1 3.4 16 3.4H7"/>',
    retry: '<path d="M20 11a8 8 0 1 0-2.3 6.3"/><path d="M20 4v7h-7"/>',
    flow: '<rect x="2" y="3" width="7" height="5" rx="1"/><rect x="15" y="3" width="7" height="5" rx="1"/><rect x="15" y="16" width="7" height="5" rx="1"/><path d="M5.5 8v7a4 4 0 0 0 4 4H15M9 3h6"/>',
    result: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 9h10M7 13h6"/>',
    binding: '<path d="M9 12H5a4 4 0 0 1 0-8h4M15 20h4a4 4 0 0 0 0-8h-4M8 16h8"/>',
    mic: '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v4M8 22h8"/>'
  };

  function icon(name) {
    var ns = 'http://www.w3.org/2000/svg';
    var svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.innerHTML = ICON_PATHS[name] || '';
    return svg;
  }

  function renderCard(card) {
    var wrap = document.createElement('div');
    wrap.className = 'cw-card';
    var hd = document.createElement('div');
    hd.className = 'cw-card-hd';
    hd.appendChild(icon(card.type === 'flow' ? 'flow' : card.type === 'result' ? 'result' : 'binding'));
    var title = document.createElement('span');
    title.textContent = card.title || '运行结果';
    hd.appendChild(title);
    var bd = document.createElement('div');
    bd.className = 'cw-card-bd';
    var note = document.createElement('div');
    note.className = 'cw-card-note';
    note.textContent = '示例数据，非真实执行结果';
    bd.appendChild(note);
    if (card.type === 'flow') {
      var list = document.createElement('div');
      list.className = 'cw-stream-list';
      (card.steps || []).forEach(function (s) {
        var row = document.createElement('div');
        row.className = 'cw-flow-step';
        var dot = document.createElement('span');
        dot.className = 'cw-flow-dot' + (s.status === '完成' ? ' done' : s.status === '进行中' ? ' doing' : '');
        var name = document.createElement('span');
        name.className = 'cw-flow-name';
        name.textContent = s.name || '';
        var st = document.createElement('span');
        st.className = 'cw-flow-status';
        st.textContent = (s.status || '') + (s.ms != null ? ' · ' + s.ms + 'ms' : '');
        row.appendChild(dot); row.appendChild(name); row.appendChild(st);
        list.appendChild(row);
      });
      bd.appendChild(list);
    } else if (card.type === 'result') {
      if (card.summary) {
        var sm = document.createElement('div');
        sm.className = 'cw-card-note';
        sm.textContent = card.summary;
        bd.appendChild(sm);
      }
      var grid = document.createElement('div');
      grid.className = 'cw-result-grid';
      (card.items || []).forEach(function (it) {
        var cell = document.createElement('div');
        cell.className = 'cw-result-item';
        var lb = document.createElement('div');
        lb.className = 'cw-result-label';
        lb.textContent = it.label || '';
        var vl = document.createElement('div');
        vl.className = 'cw-result-value';
        vl.textContent = it.value == null ? '' : String(it.value);
        cell.appendChild(lb); cell.appendChild(vl);
        grid.appendChild(cell);
      });
      bd.appendChild(grid);
    } else {
      if (card.source) {
        var src = document.createElement('div');
        src.className = 'cw-card-note';
        src.textContent = '数据源 · ' + card.source;
        bd.appendChild(src);
      }
      (card.fields || []).forEach(function (f) {
        var row = document.createElement('div');
        row.className = 'cw-field-row';
        var nm = document.createElement('span');
        nm.textContent = f.name || '';
        var tp = document.createElement('span');
        tp.className = 'cw-field-type';
        tp.textContent = f.type || '';
        row.appendChild(nm); row.appendChild(tp);
        bd.appendChild(row);
      });
    }
    wrap.appendChild(hd); wrap.appendChild(bd);
    return wrap;
  }

  function appendActions(row, text, slice) {
    var act = document.createElement('div');
    act.className = 'cw-actions';
    [['copy', '复制'], ['like', '赞'], ['dislike', '踩'], ['retry', '重新生成']].forEach(function (item) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'cw-act';
      b.title = item[1];
      b.setAttribute('aria-label', item[1]);
      b.appendChild(icon(item[0]));
      b.addEventListener('click', function () {
        if (item[0] === 'copy') {
          var done = function () {
            var old = b.title; b.title = '已复制';
            setTimeout(function () { b.title = old; }, 1200);
          };
          if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(text).then(done, function () {});
          }
        } else if (item[0] === 'like' || item[0] === 'dislike') {
          var on = !b.classList.contains('on');
          Array.prototype.forEach.call(act.querySelectorAll('.cw-act'), function (x) { x.classList.remove('on'); });
          if (on) b.classList.add('on');
        } else if (item[0] === 'retry') {
          runChat(slice.slice());
        }
      });
      act.appendChild(b);
    });
    row.appendChild(act);
  }

  function typeText(el, text, done) {
    var i = 0;
    var caret = document.createElement('span');
    caret.className = 'cw-caret';
    el.textContent = '';
    var msgs = document.getElementById('cw-msgs');
    var timer = setInterval(function () {
      i += 3;
      el.textContent = text.slice(0, i);
      if (i < text.length) el.appendChild(caret);
      if (msgs) msgs.scrollTop = msgs.scrollHeight;
      if (i >= text.length) {
        clearInterval(timer);
        done();
      }
    }, 24);
  }

  function addMsg(role, text, trace) {
    var msgs = document.getElementById('cw-msgs');
    var row = document.createElement('div');
    row.className = 'cw-row ' + (role === 'user' ? 'user' : 'bot');
    var b = document.createElement('div');
    b.className = 'cw-bubble';
    b.textContent = text;
    row.appendChild(b);
    if (role !== 'user') {
      var tr = renderTrace(trace);
      if (tr) { row.classList.add('with-trace'); row.appendChild(tr); }
    }
    msgs.appendChild(row);
    msgs.scrollTop = msgs.scrollHeight;
  }

  function waitBubble(msgs) {
    var pending = document.createElement('div');
    pending.className = 'cw-row bot';
    var pb = document.createElement('div');
    pb.className = 'cw-bubble cw-wait';
    pb.appendChild(document.createTextNode('正在处理'));
    var dots = document.createElement('span');
    dots.className = 'cw-wait-dots';
    for (var i = 0; i < 3; i++) dots.appendChild(document.createElement('i'));
    pb.appendChild(dots);
    pending.appendChild(pb);
    msgs.appendChild(pending);
    msgs.scrollTop = msgs.scrollHeight;
    return pending;
  }

  function errorCard(message, slice) {
    var row = document.createElement('div');
    row.className = 'cw-row bot';
    var card = document.createElement('div');
    card.className = 'cw-err-card';
    var hd = document.createElement('div');
    hd.className = 'cw-err-hd';
    hd.textContent = '请求失败';
    var bd = document.createElement('div');
    bd.className = 'cw-err-bd';
    bd.textContent = message || '未知错误';
    var retry = document.createElement('button');
    retry.type = 'button';
    retry.className = 'cw-retry';
    retry.textContent = '重新生成';
    retry.addEventListener('click', function () { runChat(slice.slice()); });
    bd.appendChild(retry);
    card.appendChild(hd); card.appendChild(bd);
    row.appendChild(card);
    return row;
  }

  function runChat(slice, selectedOption, inputSource) {
    if (busy) return;
    busy = true;
    var btn = document.getElementById('cw-send');
    btn.disabled = true;
    var msgs = document.getElementById('cw-msgs');
    var pending = waitBubble(msgs);
    var body = { messages: slice, visitor_id: visitorId(), entry: entryName(),
      input_source: inputSource || 'text', selected_option: selectedOption || '' };
    fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    }).then(function (r) { return r.json(); }).then(function (data) {
      pending.remove();
      if (data.error) {
        msgs.appendChild(errorCard('出错了：' + data.error, slice));
        msgs.scrollTop = msgs.scrollHeight;
        return;
      }
      var reply = data.reply || '';
      var row = document.createElement('div');
      row.className = 'cw-row bot';
      var bub = document.createElement('div');
      bub.className = 'cw-bubble';
      row.appendChild(bub);
      msgs.appendChild(row);
      typeText(bub, reply, function () {
        appendActions(row, reply, slice);
        var tr = renderTrace(data.trace);
        if (tr) { row.classList.add('with-trace'); row.appendChild(tr); }
        (data.cards || []).forEach(function (c) { row.appendChild(renderCard(c)); });
        var opts = (data.route && data.route.options) || [];
        if (opts.length) {
          var box = document.createElement('div');
          box.className = 'cw-options';
          opts.forEach(function (o) {
            var b = document.createElement('button');
            b.type = 'button';
            b.className = 'cw-opt';
            b.textContent = o.label || o.value || '';
            b.addEventListener('click', function () {
              if (busy) return;
              var val = o.value || o.label || '';
              var input = document.getElementById('cw-input');
              input.value = '';
              addMsg('user', val);
              history.push({ role: 'user', content: val });
              runChat(history.slice(), val);
            });
            box.appendChild(b);
          });
          row.appendChild(box);
        }
        msgs.scrollTop = msgs.scrollHeight;
      });
      history.push({ role: 'assistant', content: reply });
    }).catch(function (e) {
      pending.remove();
      msgs.appendChild(errorCard('连接失败：' + e.message, slice));
      msgs.scrollTop = msgs.scrollHeight;
    }).finally(function () {
      busy = false;
      btn.disabled = false;
      document.getElementById('cw-input').focus();
    });
  }

  var voiceState = { rec: null, supported: false };

  function send(source) {
    if (busy) return;
    var input = document.getElementById('cw-input');
    var text = input.value.trim();
    if (!text) return;
    input.value = '';
    addMsg('user', text);
    history.push({ role: 'user', content: text });
    runChat(history.slice(), '', source || 'text');
  }

  function toggleVoice() {
    var btn = document.getElementById('cw-mic');
    if (!btn || !voiceState.supported) return;
    if (voiceState.rec) {
      voiceState.rec.stop();
      voiceState.rec = null;
      btn.classList.remove('on');
      return;
    }
    var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) return;
    var rec = new SR();
    rec.lang = 'zh-CN';
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    var input = document.getElementById('cw-input');
    rec.onresult = function (e) {
      var text = e.results[0][0].transcript || '';
      input.value = text;
      input.focus();
    };
    rec.onerror = function () { btn.classList.remove('on'); voiceState.rec = null; };
    rec.onend = function () { btn.classList.remove('on'); voiceState.rec = null; };
    try {
      rec.start();
      voiceState.rec = rec;
      btn.classList.add('on');
    } catch (e) {
      btn.classList.remove('on');
    }
  }

  function toggle() {
    var panel = document.getElementById('cw-panel');
    var hidden = panel.classList.toggle('hidden');
    if (!hidden) {
      var badge = document.getElementById('cw-badge');
      if (badge) badge.classList.remove('show');
      document.getElementById('cw-input').focus();
    }
  }

  function loadConfig() {
    fetch('/api/config').then(function (r) { return r.json(); }).then(function (cfg) {
      if (cfg.bot_name) {
        botName = cfg.bot_name;
        var n = document.getElementById('cw-name');
        if (n) n.textContent = botName;
      }
      if (cfg.welcome) {
        welcome = cfg.welcome;
        var input = document.getElementById('cw-input');
        if (input) input.placeholder = welcome;
        if (history.length === 0) addMsg('bot', welcome);
      }
    }).catch(function () {});
  }

  function mount(opts) {
    opts = opts || {};
    if (document.getElementById(ROOT_ID)) return;
    if (!document.getElementById(STYLE_ID)) {
      var style = document.createElement('style');
      style.id = STYLE_ID;
      style.textContent = css();
      document.head.appendChild(style);
    }
    var root = document.createElement('div');
    root.id = ROOT_ID;
    root.innerHTML =
      '<section class="cw-panel hidden" id="cw-panel" aria-label="客服对话">' +
        '<div class="cw-head">' +
          '<div class="cw-name" id="cw-name">客服</div>' +
          '<button class="cw-close" id="cw-close" title="收起">&times;</button>' +
        '</div>' +
        '<div class="cw-msgs" id="cw-msgs"></div>' +
        '<div class="cw-foot">' +
          '<input class="cw-input" id="cw-input" placeholder="输入你的问题" aria-label="输入消息">' +
          '<button class="cw-mic" id="cw-mic" title="语音输入" aria-label="语音输入" disabled>' + icon('mic') + '</button>' +
          '<button class="cw-send" id="cw-send">发送</button>' +
        '</div>' +
        '<div class="cw-rz n" data-rz="n"></div>' +
        '<div class="cw-rz s" data-rz="s"></div>' +
        '<div class="cw-rz w" data-rz="w"></div>' +
        '<div class="cw-rz e" data-rz="e"></div>' +
        '<div class="cw-rz nw" data-rz="nw"></div>' +
        '<div class="cw-rz ne" data-rz="ne"></div>' +
        '<div class="cw-rz sw" data-rz="sw"></div>' +
        '<div class="cw-rz se" data-rz="se"></div>' +
      '</section>' +
      '<button class="cw-fab" id="cw-fab" title="联系客服" aria-label="联系客服">' +
        '<svg viewBox="0 0 24 24"><path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5 8 8 0 0 1-3.4-.8L4 20l1.6-4.6a7.5 7.5 0 1 1 14.4-3.9z"/><circle cx="9" cy="11.5" r=".7" fill="currentColor" stroke="none"/><circle cx="12.5" cy="11.5" r=".7" fill="currentColor" stroke="none"/><circle cx="16" cy="11.5" r=".7" fill="currentColor" stroke="none"/></svg>' +
        '<span class="cw-badge" id="cw-badge"></span>' +
      '</button>';
    document.body.appendChild(root);

    var panel = document.getElementById('cw-panel');
    var saved = loadSize();
    if (saved) applySize(panel, saved.w, saved.h);
    panel.querySelectorAll('[data-rz]').forEach(function (h) {
      h.addEventListener('pointerdown', function (e) { startResize(e, h.getAttribute('data-rz')); });
    });
    window.addEventListener('resize', function () {
      var r = panel.getBoundingClientRect();
      applySize(panel, r.width, r.height);
    });

    document.getElementById('cw-fab').addEventListener('click', toggle);
    document.getElementById('cw-close').addEventListener('click', toggle);
    document.getElementById('cw-send').addEventListener('click', function () { send('text'); });
    document.getElementById('cw-input').addEventListener('keydown', function (e) {
      if (e.key === 'Enter') send('text');
    });
    var mic = document.getElementById('cw-mic');
    voiceState.supported = !!(window.SpeechRecognition || window.webkitSpeechRecognition);
    if (voiceState.supported) {
      mic.disabled = false;
      mic.addEventListener('click', toggleVoice);
    } else {
      mic.title = '浏览器不支持语音输入';
    }
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        var panel = document.getElementById('cw-panel');
        if (panel && !panel.classList.contains('hidden')) panel.classList.add('hidden');
      }
    });
    loadConfig();
  }
})();
