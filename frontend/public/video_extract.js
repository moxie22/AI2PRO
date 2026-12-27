/* 视频提取智能体浮层（原生单文件，无依赖；调用工具中心 extract_video 工具） */
(function () {
  'use strict';
  if (window.VideoExtractWidget) return;
  window.VideoExtractWidget = { mount: mount, toggle: toggle, close: close };

  var PANEL_ID = 've-panel';
  var STYLE_ID = 've-style';
  var ENTRY_ID = 've-entry';
  var POS_KEY = 've_panel_pos';
  var VISITOR_KEY = 'cw_visitor_id';
  var busy = false;
  var current = null;

  function visitorId() {
    try {
      var v = window.localStorage.getItem(VISITOR_KEY);
      if (v) return v;
      v = (window.crypto && window.crypto.randomUUID)
        ? window.crypto.randomUUID()
        : ('v-' + Date.now() + '-' + Math.random().toString(36).slice(2, 10));
      window.localStorage.setItem(VISITOR_KEY, v);
      return v;
    } catch (e) {
      return 'v-anon-' + Math.random().toString(36).slice(2, 10);
    }
  }

  function css() {
    return [
      '#' + PANEL_ID + '{position:fixed;pointer-events:auto;z-index:1001;width:min(480px,calc(100vw - 24px));max-height:calc(100vh - 96px);background:#fff;border:1px solid var(--color-border-light,#eff0f1);border-radius:10px;box-shadow:0 8px 24px -8px rgba(0,0,0,.10);display:flex;flex-direction:column;overflow:hidden;transform-origin:bottom right;transition:opacity .18s,transform .18s;font-family:var(--ant-font,-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",Arial,sans-serif);color:#1f2329}',
      '#' + PANEL_ID + '.hidden{opacity:0;transform:scale(.94) translateY(10px);pointer-events:none;visibility:hidden}',
      '.ve-head{padding:12px 16px;border-bottom:1px solid #eff0f1;display:flex;align-items:center;gap:10px;flex:0 0 auto;background:#fafbfc;cursor:move;touch-action:none;user-select:none;-webkit-user-select:none}',
      '.ve-head.ve-dragging{cursor:grabbing}',
      '.ve-title{font-size:15px;font-weight:600;flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
      '.ve-tag{font-size:11px;color:#3370ff;background:#f0f5ff;border-radius:12px;padding:3px 9px;white-space:nowrap}',
      '.ve-close{border:0;background:transparent;font-size:20px;line-height:1;cursor:pointer;color:#646a73;padding:2px 6px;border-radius:4px}',
      '.ve-close:hover{background:#f2f3f5}',
      '.ve-body{padding:14px 16px 16px;overflow:auto;display:flex;flex-direction:column;gap:12px}',
      '.ve-label{font-size:12px;font-weight:600;color:#646a73;margin-bottom:6px}',
      '.ve-url{width:100%;min-height:64px;resize:vertical;border:1px solid #dee0e3;border-radius:6px;padding:8px 10px;font-size:13px;line-height:1.5;outline:none;font-family:inherit;color:#1f2329}',
      '.ve-url:focus{border-color:#3370ff;box-shadow:0 0 0 2px rgba(51,112,255,.12)}',
      '.ve-hint{font-size:12px;color:#8f959e;line-height:1.5}',
      '.ve-actions{display:flex;gap:8px;align-items:center}',
      '.ve-btn{border:0;border-radius:6px;padding:8px 16px;font-size:13px;font-weight:500;cursor:pointer;transition:background .18s,opacity .18s}',
      '.ve-btn-primary{background:#3370ff;color:#fff}',
      '.ve-btn-primary:hover{background:#245bdb}',
      '.ve-btn:disabled{opacity:.55;cursor:not-allowed}',
      '.ve-btn-secondary{background:#f2f3f5;color:#1f2329}',
      '.ve-btn-secondary:hover{background:#e5e6eb}',
      '.ve-msg{font-size:12px;line-height:1.5;border-radius:6px;padding:8px 10px;display:none}',
      '.ve-msg.show{display:block}',
      '.ve-msg.err{background:#fff2f0;border:1px solid #ffccc7;color:#cb2634}',
      '.ve-msg.info{background:#f0f5ff;border:1px solid #d6e4ff;color:#245bdb}',
      '.ve-result{border-top:1px solid #eff0f1;padding-top:12px;display:none;flex-direction:column;gap:10px}',
      '.ve-result.show{display:flex}',
      '.ve-video{width:100%;max-height:360px;background:#000;border-radius:8px;display:block;outline:none}',
      '.ve-meta{display:flex;flex-direction:column;gap:4px}',
      '.ve-meta-title{font-size:14px;font-weight:600;color:#1f2329;line-height:1.4;word-break:break-word}',
      '.ve-meta-sub{font-size:12px;color:#646a73;display:flex;gap:12px;flex-wrap:wrap}',
      '.ve-foot{display:flex;gap:8px;align-items:center}',
      '.ve-save{display:inline-flex;align-items:center;justify-content:center;text-decoration:none;background:#3370ff;color:#fff;border-radius:6px;padding:8px 16px;font-size:13px;font-weight:500}',
      '.ve-save:hover{background:#245bdb}',
      '.ve-toast{position:absolute;left:50%;bottom:14px;transform:translateX(-50%);background:rgba(31,35,41,.82);color:#fff;padding:6px 12px;border-radius:6px;font-size:12px;z-index:7;pointer-events:none;white-space:nowrap;display:none}',
      '.ve-toast.show{display:block}'
    ].join('');
  }

  function panel() { return document.getElementById(PANEL_ID); }

  function savedPos() {
    try {
      var raw = window.localStorage.getItem(POS_KEY);
      if (!raw) return null;
      var v = JSON.parse(raw);
      if (v && typeof v.left === 'number' && typeof v.top === 'number') return v;
    } catch (e) {}
    return null;
  }

  function anchor() {
    var p = panel(), entry = document.getElementById(ENTRY_ID);
    if (!p || !entry) return;
    var manual = savedPos();
    if (manual) {
      p.style.left = Math.max(8, Math.min(manual.left, window.innerWidth - p.offsetWidth - 8)) + 'px';
      p.style.top = Math.max(8, Math.min(manual.top, window.innerHeight - p.offsetHeight - 8)) + 'px';
      p.style.right = 'auto';
      p.style.bottom = 'auto';
      return;
    }
    var r = entry.getBoundingClientRect();
    var pw = p.offsetWidth || 480;
    var ph = p.offsetHeight || 420;
    var left = (r.right - pw < 8) ? r.left : (r.right - pw);
    var top = (r.top - ph - 14 < 8) ? (r.bottom + 14) : (r.top - ph - 14);
    p.style.left = Math.max(8, Math.min(left, window.innerWidth - pw - 8)) + 'px';
    p.style.top = Math.max(8, Math.min(top, window.innerHeight - ph - 8)) + 'px';
    p.style.right = 'auto';
    p.style.bottom = 'auto';
    p.style.transformOrigin = ((r.top - ph - 14 < 8) ? 'top' : 'bottom') + ' ' + ((r.right - pw < 8) ? 'left' : 'right');
  }

  function message(text, kind) {
    var box = document.getElementById('ve-msg');
    if (!box) return;
    box.textContent = text || '';
    box.className = 've-msg' + (text ? ' show ' + (kind || 'info') : '');
  }

  function toast(text) {
    var box = document.getElementById('ve-toast');
    if (!box) return;
    box.textContent = text;
    box.classList.add('show');
    setTimeout(function () { box.classList.remove('show'); }, 2200);
  }

  function fmtDuration(sec) {
    var n = Math.max(0, parseInt(sec || 0, 10));
    var m = Math.floor(n / 60), s = n % 60;
    return m + ':' + (s < 10 ? '0' + s : s);
  }

  function fmtSize(bytes) {
    var n = Math.max(0, parseInt(bytes || 0, 10));
    if (!n) return '';
    if (n < 1024 * 1024) return (n / 1024).toFixed(0) + ' KB';
    return (n / 1024 / 1024).toFixed(1) + ' MB';
  }

  function resetResult() {
    var video = document.getElementById('ve-video');
    if (video) {
      video.pause();
      video.removeAttribute('src');
      video.load();
    }
    current = null;
    var box = document.getElementById('ve-result');
    if (box) box.classList.remove('show');
  }

  function renderResult(d) {
    current = d;
    var box = document.getElementById('ve-result');
    if (!box) return;
    document.getElementById('ve-video').src = d.preview_url;
    document.getElementById('ve-meta-title').textContent = d.title || '抖音视频';
    document.getElementById('ve-meta-sub').textContent =
      (d.author ? '作者：' + d.author : '') +
      ' · 时长 ' + fmtDuration(d.duration) +
      (d.size ? ' · ' + fmtSize(d.size) : '') +
      ' · 平台 ' + (d.platform || '抖音');
    var save = document.getElementById('ve-save');
    save.href = d.download_url;
    save.setAttribute('download', (d.title || '抖音视频').replace(/[\\/:*?"<>|]/g, '_').slice(0, 60) + '.mp4');
    box.classList.add('show');
    anchor();
  }

  function extract() {
    if (busy) return;
    var input = document.getElementById('ve-url');
    var url = (input.value || '').trim();
    if (!url) { message('请先粘贴抖音视频链接或分享文案', 'err'); input.focus(); return; }
    busy = true;
    var btn = document.getElementById('ve-extract');
    btn.disabled = true;
    btn.textContent = '提取中…';
    resetResult();
    message('正在解析视频链接并获取无水印视频…', 'info');
    fetch('/api/video/extract', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url: url, visitor_id: visitorId() })
    }).then(function (r) { return r.json().then(function (d) { return { status: r.status, data: d }; }); })
      .then(function (res) {
        var d = res.data || {};
        if (res.status >= 400 || !d.ok || !d.data) {
          message(d.error || '提取失败，请确认链接为公开抖音视频后重试', 'err');
          return;
        }
        message('');
        renderResult(d.data);
        toast('视频提取完成');
      }).catch(function () {
        message('网络异常，请稍后重试', 'err');
      }).then(function () {
        busy = false;
        btn.disabled = false;
        btn.textContent = '提取视频';
      });
  }

  function startDrag(e) {
    if (e.button != null && e.button !== 0) return;
    var p = panel(), head = e.currentTarget;
    var sx = e.clientX, sy = e.clientY;
    var fr = p.getBoundingClientRect();
    var ox = fr.left, oy = fr.top;
    var moved = false;
    head.classList.add('ve-dragging');
    function onMove(ev) {
      var dx = ev.clientX - sx, dy = ev.clientY - sy;
      if (!moved) {
        if (Math.abs(dx) <= 3 && Math.abs(dy) <= 3) return;
        moved = true;
        try { head.setPointerCapture(ev.pointerId); } catch (err) {}
      }
      ev.preventDefault();
      p.style.left = Math.max(8, Math.min(ox + dx, window.innerWidth - fr.width - 8)) + 'px';
      p.style.top = Math.max(8, Math.min(oy + dy, window.innerHeight - fr.height - 8)) + 'px';
      p.style.right = 'auto';
      p.style.bottom = 'auto';
    }
    function onEnd(ev) {
      head.classList.remove('ve-dragging');
      try { head.releasePointerCapture(ev.pointerId); } catch (err) {}
      head.removeEventListener('pointermove', onMove);
      head.removeEventListener('pointerup', onEnd);
      head.removeEventListener('pointercancel', onEnd);
      if (moved) {
        try { window.localStorage.setItem(POS_KEY, JSON.stringify({
          left: parseFloat(p.style.left) || ox, top: parseFloat(p.style.top) || oy
        })); } catch (err) {}
      }
    }
    head.addEventListener('pointermove', onMove);
    head.addEventListener('pointerup', onEnd);
    head.addEventListener('pointercancel', onEnd);
  }

  function mount() {
    if (panel()) return;
    if (!document.getElementById(STYLE_ID)) {
      var st = document.createElement('style');
      st.id = STYLE_ID;
      st.textContent = css();
      document.head.appendChild(st);
    }
    var p = document.createElement('section');
    p.id = PANEL_ID;
    p.className = 'hidden';
    p.setAttribute('aria-label', '视频提取智能体');
    p.innerHTML =
      '<div class="ve-head">' +
        '<div class="ve-title">视频提取智能体</div>' +
        '<span class="ve-tag">工具中心 · extract_video</span>' +
        '<button class="ve-close" id="ve-close" title="收起">&times;</button>' +
      '</div>' +
      '<div class="ve-body">' +
        '<div>' +
          '<div class="ve-label">视频链接</div>' +
          '<textarea class="ve-url" id="ve-url" placeholder="粘贴抖音视频链接或完整分享文案，例如 https://v.douyin.com/xxxxx/"></textarea>' +
          '<div class="ve-hint">当前支持抖音公开视频；提取后可在下方预览并保存到本地。</div>' +
        '</div>' +
        '<div class="ve-actions">' +
          '<button class="ve-btn ve-btn-primary" id="ve-extract" type="button">提取视频</button>' +
          '<button class="ve-btn ve-btn-secondary" id="ve-clear" type="button">清空</button>' +
        '</div>' +
        '<div class="ve-msg" id="ve-msg"></div>' +
        '<div class="ve-result" id="ve-result">' +
          '<video class="ve-video" id="ve-video" controls playsinline preload="metadata"></video>' +
          '<div class="ve-meta">' +
            '<div class="ve-meta-title" id="ve-meta-title"></div>' +
            '<div class="ve-meta-sub" id="ve-meta-sub"></div>' +
          '</div>' +
          '<div class="ve-foot">' +
            '<a class="ve-save" id="ve-save" href="#" download="抖音视频.mp4">保存到本地</a>' +
          '</div>' +
        '</div>' +
      '</div>' +
      '<div class="ve-toast" id="ve-toast"></div>';
    document.body.appendChild(p);
    document.getElementById('ve-close').addEventListener('click', close);
    document.getElementById('ve-extract').addEventListener('click', extract);
    document.getElementById('ve-clear').addEventListener('click', function () {
      document.getElementById('ve-url').value = '';
      message('');
      resetResult();
    });
    document.getElementById('ve-url').addEventListener('keydown', function (e) {
      if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); extract(); }
    });
    document.querySelector('.ve-head').addEventListener('pointerdown', startDrag);
    window.addEventListener('resize', function () {
      if (!p.classList.contains('hidden')) anchor();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !p.classList.contains('hidden')) close();
    });
    anchor();
  }

  function toggle() {
    var p = panel();
    if (!p) { mount(); p = panel(); }
    var hidden = p.classList.toggle('hidden');
    if (hidden) {
      var video = document.getElementById('ve-video');
      if (video) video.pause();
    } else {
      anchor();
      document.getElementById('ve-url').focus();
    }
  }

  function close() {
    var p = panel();
    if (p) p.classList.add('hidden');
    var video = document.getElementById('ve-video');
    if (video) video.pause();
  }
})();
