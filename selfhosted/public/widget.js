/* 悬浮客服组件（原生 JS，无依赖） */
(function () {
  'use strict';
  if (window.ChatWidget) return;
  window.ChatWidget = { mount: mount };

  var STYLE_ID = 'cw-style';
  var ROOT_ID = 'chat-widget-root';
  var SIZE_KEY = 'cw_panel_size';
  var MIN_W = 300, MIN_H = 360;
  var history = [];
  var busy = false;
  var botName = '客服';
  var welcome = '你好，有什么可以帮你？';

  function css() {
    return [
      '#' + ROOT_ID + ' *{box-sizing:border-box;font-family:var(--ant-font,-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",Arial,sans-serif)}',
      '#' + ROOT_ID + '{position:fixed;right:24px;bottom:24px;z-index:1000;display:flex;flex-direction:column;align-items:flex-end;gap:14px}',
      '.cw-panel{--cw-h:520px;width:360px;height:520px;max-width:calc(100vw - 32px);max-height:calc(100vh - 96px);background:#fff;border-radius:var(--ant-radius-lg,8px);box-shadow:0 12px 32px -8px rgba(0,0,0,.12),0 8px 24px rgba(0,0,0,.06);display:flex;flex-direction:column;position:relative;transform-origin:bottom right;transition:opacity .18s,transform .18s}',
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
      '.cw-head{padding:16px 18px;background:var(--color-primary,#3370ff);color:#fff;display:flex;align-items:center;gap:10px;flex:0 0 auto}',
      '.cw-avatar{width:34px;height:34px;border-radius:50%;background:rgba(255,255,255,.22);display:flex;align-items:center;justify-content:center;font-weight:600;font-size:15px}',
      '.cw-meta{flex:1;min-width:0}',
      '.cw-name{font-size:15px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
      '.cw-online{font-size:12px;opacity:.85;display:flex;align-items:center;gap:5px}',
      '.cw-online .dot{width:6px;height:6px;border-radius:50%;background:var(--color-success,#2ea121);display:inline-block}',
      '.cw-close{border:0;background:transparent;color:#fff;font-size:20px;line-height:1;cursor:pointer;padding:2px 6px;border-radius:4px}',
      '.cw-close:hover{background:rgba(255,255,255,.18)}',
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
      '.cw-fab{width:56px;height:56px;border-radius:50%;background:var(--color-primary,#3370ff);border:0;cursor:pointer;box-shadow:0 6px 16px -8px rgba(51,112,255,.6),0 8px 24px rgba(0,0,0,.12);display:flex;align-items:center;justify-content:center;position:relative;transition:transform .18s,background .2s}',
      '.cw-fab:hover{background:var(--color-primary-hover,#4e83fd);transform:translateY(-2px)}',
      '.cw-fab svg{width:26px;height:26px;fill:none;stroke:#fff;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}',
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

  function send() {
    if (busy) return;
    var input = document.getElementById('cw-input');
    var text = input.value.trim();
    if (!text) return;
    busy = true;
    var btn = document.getElementById('cw-send');
    btn.disabled = true;
    input.value = '';
    addMsg('user', text);
    history.push({ role: 'user', content: text });
    var msgs = document.getElementById('cw-msgs');
    var pending = document.createElement('div');
    pending.className = 'cw-row bot';
    var pb = document.createElement('div');
    pb.className = 'cw-bubble';
    pb.textContent = '思考中…';
    pending.appendChild(pb);
    msgs.appendChild(pending);
    msgs.scrollTop = msgs.scrollHeight;
    fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ messages: history })
    }).then(function (r) { return r.json(); }).then(function (data) {
      pending.remove();
      var reply = data.reply || ('出错了：' + (data.error || '请求失败'));
      addMsg('bot', reply, data.trace);
      history.push({ role: 'assistant', content: reply });
    }).catch(function (e) {
      pending.remove();
      addMsg('bot', '连接失败：' + e.message);
    }).finally(function () {
      busy = false;
      btn.disabled = false;
      input.focus();
    });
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
        var a = document.getElementById('cw-avatar');
        if (a) a.textContent = botName.charAt(0);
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
          '<div class="cw-avatar" id="cw-avatar">客</div>' +
          '<div class="cw-meta">' +
            '<div class="cw-name" id="cw-name">客服</div>' +
            '<div class="cw-online"><span class="dot"></span>在线</div>' +
          '</div>' +
          '<button class="cw-close" id="cw-close" title="收起">&times;</button>' +
        '</div>' +
        '<div class="cw-msgs" id="cw-msgs"></div>' +
        '<div class="cw-foot">' +
          '<input class="cw-input" id="cw-input" placeholder="输入你的问题" aria-label="输入消息">' +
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
        '<svg viewBox="0 0 24 24"><path d="M21 11.5a8.4 8.4 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.4 8.4 0 0 1-3.8-.9L3 21l1.9-5.7a8.4 8.4 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.4 8.4 0 0 1 3.8-.9h.5a8.5 8.5 0 0 1 8 8v.5z"/></svg>' +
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
    document.getElementById('cw-send').addEventListener('click', send);
    document.getElementById('cw-input').addEventListener('keydown', function (e) {
      if (e.key === 'Enter') send();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        var panel = document.getElementById('cw-panel');
        if (panel && !panel.classList.contains('hidden')) panel.classList.add('hidden');
      }
    });
    loadConfig();
  }
})();
