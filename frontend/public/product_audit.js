/* 商品审核智能体浮层（原生单文件，无依赖；调用 /api/product-audit/*） */
(function () {
  'use strict';
  if (window.ProductAuditWidget) return;
  window.ProductAuditWidget = { mount: mount, toggle: toggle, close: close };

  var PANEL_ID = 'pa-panel';
  var STYLE_ID = 'pa-style';
  var ENTRY_ID = 'pa-entry';
  var POS_KEY = 'pa_panel_pos';
  var FILE_KEY = 'pa_last_file';
  var busy = false;
  var currentBatch = null;

  function css() {
    return [
      '#' + PANEL_ID + '{position:fixed;pointer-events:auto;z-index:1001;width:min(620px,calc(100vw - 24px));max-height:calc(100vh - 96px);background:#fff;border:1px solid var(--color-border-light,#eff0f1);border-radius:10px;box-shadow:0 8px 24px -8px rgba(0,0,0,.10);display:flex;flex-direction:column;overflow:hidden;transform-origin:bottom right;transition:opacity .18s,transform .18s;font-family:var(--ant-font,-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",Arial,sans-serif);color:#1f2329}',
      '#' + PANEL_ID + '.hidden{opacity:0;transform:scale(.94) translateY(10px);pointer-events:none;visibility:hidden}',
      '.pa-head{padding:12px 16px;border-bottom:1px solid #eff0f1;display:flex;align-items:center;gap:10px;flex:0 0 auto;background:#fafbfc;cursor:move;touch-action:none;user-select:none;-webkit-user-select:none}',
      '.pa-head.pa-dragging{cursor:grabbing}',
      '.pa-title{font-size:15px;font-weight:600;flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
      '.pa-close{border:0;background:transparent;font-size:20px;line-height:1;cursor:pointer;color:#646a73;padding:2px 6px;border-radius:4px}',
      '.pa-close:hover{background:#f2f3f5}',
      '.pa-body{padding:14px 16px 16px;overflow:auto;display:flex;flex-direction:column;gap:12px}',
      '.pa-drop{position:relative;border:1px dashed #c9cdd4;border-radius:8px;background:#fafbfc;padding:16px;display:flex;align-items:center;gap:10px;cursor:pointer;overflow:hidden;transition:border-color .18s,background .18s}',
      '.pa-drop:hover,.pa-drop.over{border-color:#3370ff;background:#f0f5ff}',
      '.pa-drop.has-file{border-style:solid;border-color:#b6d0ff;background:#f5f9ff;border-left:3px solid #3370ff}',
      '.pa-drop.busy{cursor:progress}',
      '.pa-drop.busy::before{content:"";position:absolute;left:0;top:0;height:2px;width:35%;background:#3370ff;animation:paProg 1.1s ease-in-out infinite}',
      '@keyframes paProg{0%{left:-35%}100%{left:100%}}',
      '.pa-drop-ico{width:28px;height:28px;flex:0 0 28px;color:#8f959e;display:flex;align-items:center;justify-content:center}',
      '.pa-drop.has-file .pa-drop-ico{color:#3370ff}',
      '.pa-drop-ico svg{width:24px;height:24px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}',
      '.pa-file{font-size:13px;color:#8f959e;font-weight:500;word-break:break-all;flex:1;min-width:0}',
      '.pa-drop.has-file .pa-file{color:#1f2329}',
      '.pa-actions{display:flex;gap:8px;align-items:center}',
      '.pa-btn{border:0;border-radius:6px;padding:8px 16px;font-size:13px;font-weight:500;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;gap:7px;transition:background .18s,opacity .18s}',
      '.pa-btn-primary{background:#3370ff;color:#fff}',
      '.pa-btn-primary:hover{background:#245bdb}',
      '.pa-btn:disabled{opacity:.55;cursor:not-allowed}',
      '.pa-spinner{display:none;width:12px;height:12px;border:2px solid rgba(255,255,255,.45);border-top-color:#fff;border-radius:50%;animation:paSpin .7s linear infinite}',
      '.pa-drop.busy ~ .pa-actions .pa-spinner{display:inline-block}',
      '.pa-drop.busy ~ .pa-actions .pa-btn-label{display:none}',
      '@keyframes paSpin{to{transform:rotate(360deg)}}',
      '.pa-msg{font-size:12px;line-height:1.5;border-radius:6px;padding:8px 10px;display:none}',
      '.pa-msg.show{display:block}',
      '.pa-msg.err{background:#fff2f0;border:1px solid #ffccc7;color:#cb2634}',
      '.pa-result{display:none;flex-direction:column;gap:10px}',
      '.pa-result.show{display:flex}',
      '.pa-bar{display:flex;height:6px;border-radius:3px;overflow:hidden;background:#f2f3f5}',
      '.pa-bar span{display:block;height:100%}',
      '.pa-bar .pass{background:#00a870}',
      '.pa-bar .review{background:#ed7b2f}',
      '.pa-bar .reject{background:#cb2634}',
      '.pa-bar-nums{display:flex;gap:14px;font-size:12px;color:#646a73;font-variant-numeric:tabular-nums}',
      '.pa-bar-nums b{font-weight:600;color:#1f2329;margin-left:4px}',
      '.pa-bar-nums .dot{display:inline-block;width:7px;height:7px;border-radius:50%;margin-right:5px;vertical-align:1px}',
      '.pa-bar-nums .dot.pass{background:#00a870}',
      '.pa-bar-nums .dot.review{background:#ed7b2f}',
      '.pa-bar-nums .dot.reject{background:#cb2634}',
      '.pa-bar-nums .pass b{color:#00a870}',
      '.pa-bar-nums .review b{color:#ed7b2f}',
      '.pa-bar-nums .reject b{color:#cb2634}',
      '.pa-steps{display:grid;grid-template-columns:repeat(8,minmax(0,1fr));gap:5px}',
      '.pa-step{border:0;border-top:3px solid #c9cdd4;border-radius:5px;background:#f7f8fa;padding:6px 2px;cursor:pointer;text-align:center;font-family:inherit;transition:background .15s,border-color .15s}',
      '.pa-step:hover{background:#eef3ff}',
      '.pa-step.active{background:#eef3ff}',
      '.pa-step .sn{display:block;font-size:11px;font-weight:600;color:#1f2329}',
      '.pa-step .sh{display:block;font-size:11px;color:#8f959e;font-variant-numeric:tabular-nums;margin-top:2px}',
      '.pa-step.has-reject{border-top-color:#cb2634}',
      '.pa-step.has-review{border-top-color:#ed7b2f}',
      '.pa-step.has-pass{border-top-color:#00a870}',
      '.pa-step-detail{display:none;background:#f7f8fa;border:1px solid #eff0f1;border-radius:6px;padding:8px 10px;font-size:12px;line-height:1.6;color:#646a73}',
      '.pa-step-detail.show{display:block}',
      '.pa-step-detail div+div{margin-top:4px;color:#1f2329}',
      '.pa-list{display:flex;flex-direction:column;gap:6px;max-height:260px;overflow:auto}',
      '.pa-item{border:1px solid #eff0f1;border-left:3px solid #c9cdd4;border-radius:6px;padding:8px 10px;font-size:12px;line-height:1.6}',
      '.pa-item.pass{border-left-color:#00a870}',
      '.pa-item.review{border-left-color:#ed7b2f}',
      '.pa-item.reject{border-left-color:#cb2634}',
      '.pa-item-head{display:flex;gap:8px;align-items:center;flex-wrap:wrap}',
      '.pa-badge{font-size:11px;border-radius:10px;padding:1px 7px;white-space:nowrap}',
      '.pa-badge.pass{background:#e8f8f2;color:#00a870}',
      '.pa-badge.review{background:#fff3e8;color:#c96a1b}',
      '.pa-badge.reject{background:#fff0ee;color:#cb2634}',
      '.pa-item-title{font-weight:600;color:#1f2329;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}',
      '.pa-item-note{color:#646a73;margin-top:4px;word-break:break-word}',
      '.pa-mod{margin-top:5px;padding:4px 8px;background:#fff7f6;border-left:2px solid #cb2634;border-radius:0 4px 4px 0;color:#cb2634;word-break:break-word}',
      '.pa-foot{display:flex;gap:8px;flex-wrap:wrap;align-items:center}',
      '.pa-download{display:inline-flex;align-items:center;justify-content:center;text-decoration:none;background:#3370ff;color:#fff;border-radius:6px;padding:7px 14px;font-size:13px;font-weight:500}',
      '.pa-download:hover{background:#245bdb}',
      '.pa-download.alt{background:#f2f3f5;color:#1f2329}',
      '.pa-download.alt:hover{background:#e5e6eb}'
    ].join('');
  }

  function panel() { return document.getElementById(PANEL_ID); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function savedPos() {
    try {
      var v = JSON.parse(window.localStorage.getItem(POS_KEY) || 'null');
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
    var pw = p.offsetWidth || 620;
    var ph = p.offsetHeight || 480;
    var flipY = (r.top - ph - 14 < 8);
    var flipX = (r.right - pw < 8);
    var left = flipX ? r.left : (r.right - pw);
    var top = flipY ? (r.bottom + 14) : (r.top - ph - 14);
    p.style.left = Math.max(8, Math.min(left, window.innerWidth - pw - 8)) + 'px';
    p.style.top = Math.max(8, Math.min(top, window.innerHeight - ph - 8)) + 'px';
    p.style.right = 'auto';
    p.style.bottom = 'auto';
    p.style.transformOrigin = (flipY ? 'top' : 'bottom') + ' ' + (flipX ? 'left' : 'right');
  }

  function message(text, kind) {
    var box = document.getElementById('pa-msg');
    if (!box) return;
    box.textContent = text || '';
    box.className = 'pa-msg' + (text ? ' show ' + (kind || 'info') : '');
  }

  function tokenHeader() {
    try {
      var t = window.localStorage.getItem('cs_auth_token');
      return t ? { 'Authorization': 'Bearer ' + t } : {};
    } catch (e) { return {}; }
  }

  function apiFetch(url, opts) {
    opts = opts || {};
    var headers = Object.assign({}, tokenHeader(), opts.headers || {});
    return fetch(url, Object.assign({}, opts, { headers: headers }));
  }

  function downloadFile(url, name) {
    apiFetch(url, { cache: 'no-store' })
      .then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.blob();
      })
      .then(function (blob) {
        var href = URL.createObjectURL(blob);
        var a = document.createElement('a');
        a.href = href;
        a.download = name;
        document.body.appendChild(a);
        a.click();
        a.remove();
        window.setTimeout(function () { URL.revokeObjectURL(href); }, 3000);
      })
      .catch(function () { message('下载失败，请重新登录后再试', 'err'); });
  }

  function showFile(file) {
    var drop = document.getElementById('pa-drop');
    var el = document.getElementById('pa-file');
    if (drop) drop.classList.toggle('has-file', !!file);
    if (el) el.textContent = file ? file.name : '选择商品清单';
    var btn = document.getElementById('pa-run');
    if (btn) btn.disabled = busy || !file;
  }

  function setBusy(on) {
    busy = on;
    var drop = document.getElementById('pa-drop');
    var btn = document.getElementById('pa-run');
    if (drop) drop.classList.toggle('busy', on);
    if (btn) {
      btn.disabled = on || !(document.getElementById('pa-file-input') || {}).files ||
                     !((document.getElementById('pa-file-input') || {}).files || []).length;
      btn.setAttribute('aria-busy', on ? 'true' : 'false');
    }
  }

  function renderBatch(batch) {
    currentBatch = batch;
    var box = document.getElementById('pa-result');
    if (!box || !batch) return;
    var s = batch.summary || {};
    var cls = function (v) {
      return v === '通过' ? 'pass' : (v === '待复核' ? 'review' : 'reject');
    };
    var n = { pass: s.pass || 0, review: s.review || 0, reject: s.reject || 0 };
    var total = n.pass + n.review + n.reject || 1;
    var bar = ['pass', 'review', 'reject'].map(function (k) {
      return n[k] ? '<span class="' + k + '" style="width:' + (n[k] / total * 100) + '%"></span>' : '';
    }).join('');
    var nums = ['pass', 'review', 'reject'].map(function (k) {
      return '<span class="' + k + '"><i class="dot ' + k + '"></i>' +
        (k === 'pass' ? '通过' : k === 'review' ? '待复核' : '不通过') + '<b>' + n[k] + '</b></span>';
    }).join('');
    var trace = (batch.skill_trace && batch.skill_trace.steps) || [];
    var stepsHtml = trace.length ? '<div class="pa-steps">' + trace.map(function (t) {
      var c = t.counts || {};
      var tone = c['不通过'] ? 'has-reject' : (c['待复核'] ? 'has-review' : (c['通过'] ? 'has-pass' : ''));
      return '<button type="button" class="pa-step ' + tone + '" data-step="' + esc(t.step) + '" title="' + esc(t.name) + '">'
        + '<span class="sn">' + esc(t.step) + '</span>'
        + '<span class="sh">' + (t.hits || 0) + '</span></button>';
    }).join('') + '</div><div class="pa-step-detail" id="pa-step-detail"></div>' : '';
    var items = (batch.results || []).slice(0, 20).map(function (r) {
      var c = cls(r.conclusion);
      return '<div class="pa-item ' + c + '"><div class="pa-item-head">'
        + '<span class="pa-badge ' + c + '">' + esc(r.conclusion) + '</span>'
        + '<span class="pa-item-title">' + esc(r.title || '（无标题）') + '</span></div>'
        + (r.explain ? '<div class="pa-item-note">' + esc(r.explain) + '</div>' : '')
        + (r.modification && r.modification !== '无' ? '<div class="pa-mod">' + esc(r.modification) + '</div>' : '')
        + '</div>';
    }).join('');
    var bid = encodeURIComponent(batch.id);
    box.innerHTML =
      '<div class="pa-bar">' + bar + '</div>'
      + '<div class="pa-bar-nums">' + nums + '</div>'
      + stepsHtml
      + '<div class="pa-list">' + items + '</div>'
      + '<div class="pa-foot">'
      + '<a class="pa-download" href="/api/product-audit/report?id=' + bid + '&format=html" data-dl="商品审核结果报告.html">下载审核结果报告</a>'
      + '<a class="pa-download alt" href="/api/product-audit/details?id=' + bid + '" data-dl="商品审核明细.xlsx">下载审核明细</a>'
      + '</div>';
    box.classList.add('show');
    box.querySelectorAll('.pa-download').forEach(function (a) {
      a.addEventListener('click', function (e) {
        e.preventDefault();
        downloadFile(a.getAttribute('href'), a.getAttribute('data-dl') || 'download');
      });
    });
    if (trace.length) {
      var detail = document.getElementById('pa-step-detail');
      box.querySelectorAll('.pa-step').forEach(function (btn) {
        btn.addEventListener('click', function () {
          var key = btn.getAttribute('data-step');
          box.querySelectorAll('.pa-step').forEach(function (b) { b.classList.toggle('active', b === btn); });
          var t = trace.filter(function (x) { return String(x.step) === key; })[0] || {};
          var c = t.counts || {};
          detail.innerHTML = '<div>' + esc(t.step) + ' · ' + esc(t.name)
            + ' · 通过 ' + (c['通过'] || 0) + ' / 待复核 ' + (c['待复核'] || 0)
            + ' / 不通过 ' + (c['不通过'] || 0) + '</div>'
            + (t.samples || []).map(function (x) { return '<div>' + esc(x) + '</div>'; }).join('');
          detail.classList.add('show');
          anchor();
        });
      });
    }
    anchor();
  }

  function loadLatest() {
    apiFetch('/api/product-audit/latest', { cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(function (d) { if (d && d.batch) renderBatch(d.batch); })
      .catch(function () {});
  }

  function run() {
    if (busy) return;
    var input = document.getElementById('pa-file-input');
    var file = input && input.files && input.files[0];
    if (!file) { message('请先选择商品清单文件', 'err'); return; }
    if (file.size > 30 * 1024 * 1024) { message('文件超过 30MB 上限', 'err'); return; }
    setBusy(true);
    var form = new FormData();
    form.append('file', file);
    apiFetch('/api/product-audit/run', { method: 'POST', body: form })
      .then(function (r) { return r.json().then(function (d) { return { status: r.status, data: d }; }); })
      .then(function (res) {
        var d = res.data || {};
        if (res.status >= 400 || !d.ok) {
          message(d.error || '审核失败，请检查清单字段后重试', 'err');
          return;
        }
        message('');
        try { window.localStorage.setItem(FILE_KEY, file.name || ''); } catch (e) {}
        loadLatest();
      })
      .catch(function () { message('网络异常或审核超时，请稍后重试', 'err'); })
      .then(function () { setBusy(false); });
  }

  function startDrag(e) {
    if (e.button != null && e.button !== 0) return;
    var p = panel(), head = e.currentTarget;
    var sx = e.clientX, sy = e.clientY;
    var fr = p.getBoundingClientRect();
    var ox = fr.left, oy = fr.top;
    var moved = false;
    head.classList.add('pa-dragging');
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
      head.classList.remove('pa-dragging');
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
    p.setAttribute('aria-label', '商品审核智能体');
    p.innerHTML =
      '<div class="pa-head">' +
        '<div class="pa-title">商品审核智能体</div>' +
        '<button class="pa-close" id="pa-close" title="收起">&times;</button>' +
      '</div>' +
      '<div class="pa-body">' +
        '<div class="pa-drop" id="pa-drop">' +
          '<input type="file" id="pa-file-input" accept=".xlsx,.csv" style="display:none">' +
          '<span class="pa-drop-ico"><svg viewBox="0 0 24 24"><path d="M12 16V4m0 0L7.5 8.5M12 4l4.5 4.5"/><path d="M4 15v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/></svg></span>' +
          '<span class="pa-file" id="pa-file">选择商品清单</span>' +
        '</div>' +
        '<div class="pa-actions">' +
          '<button class="pa-btn pa-btn-primary" id="pa-run" type="button" disabled><i class="pa-spinner"></i><span class="pa-btn-label">开始审核</span></button>' +
        '</div>' +
        '<div class="pa-msg" id="pa-msg"></div>' +
        '<div class="pa-result" id="pa-result"></div>' +
      '</div>';
    document.body.appendChild(p);
    document.getElementById('pa-close').addEventListener('click', close);
    var fileInput = document.getElementById('pa-file-input');
    var drop = document.getElementById('pa-drop');
    drop.addEventListener('click', function () { fileInput.click(); });
    drop.addEventListener('dragover', function (e) { e.preventDefault(); drop.classList.add('over'); });
    drop.addEventListener('dragleave', function () { drop.classList.remove('over'); });
    drop.addEventListener('drop', function (e) {
      e.preventDefault();
      drop.classList.remove('over');
      if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]) {
        try { fileInput.files = e.dataTransfer.files; } catch (err) {}
        showFile(e.dataTransfer.files[0]);
      }
    });
    fileInput.addEventListener('change', function () {
      showFile(fileInput.files && fileInput.files[0]);
    });
    document.getElementById('pa-run').addEventListener('click', run);
    document.querySelector('.pa-head').addEventListener('pointerdown', startDrag);
    window.addEventListener('resize', function () {
      if (!p.classList.contains('hidden')) anchor();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !p.classList.contains('hidden')) close();
    });
    anchor();
    loadLatest();
  }

  function toggle() {
    var p = panel();
    if (!p) { mount(); p = panel(); }
    var hidden = p.classList.toggle('hidden');
    if (!hidden) {
      anchor();
      loadLatest();
    }
  }

  function close() {
    var p = panel();
    if (p) p.classList.add('hidden');
  }
})();
