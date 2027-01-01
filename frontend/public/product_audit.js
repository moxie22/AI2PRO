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
  var batches = [];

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
      '.pa-label{font-size:12px;font-weight:600;color:#646a73;margin-bottom:6px}',
      '.pa-drop{border:1px dashed #c9cdd4;border-radius:8px;background:#fafbfc;padding:14px;display:flex;flex-direction:column;gap:6px;align-items:flex-start;cursor:pointer;transition:border-color .18s,background .18s}',
      '.pa-drop:hover,.pa-drop.over{border-color:#3370ff;background:#f0f5ff}',
      '.pa-file{font-size:13px;color:#1f2329;font-weight:500;word-break:break-all}',
      '.pa-actions{display:flex;gap:8px;align-items:center;flex-wrap:wrap}',
      '.pa-btn{border:0;border-radius:6px;padding:7px 14px;font-size:13px;font-weight:500;cursor:pointer;transition:background .18s,opacity .18s}',
      '.pa-btn-primary{background:#3370ff;color:#fff}',
      '.pa-btn-primary:hover{background:#245bdb}',
      '.pa-btn-secondary{background:#f2f3f5;color:#1f2329}',
      '.pa-btn-secondary:hover{background:#e5e6eb}',
      '.pa-btn:disabled{opacity:.55;cursor:not-allowed}',
      '.pa-btn-sm{padding:5px 10px;font-size:12px}',
      '.pa-msg{font-size:12px;line-height:1.5;border-radius:6px;padding:8px 10px;display:none}',
      '.pa-msg.show{display:block}',
      '.pa-msg.err{background:#fff2f0;border:1px solid #ffccc7;color:#cb2634}',
      '.pa-msg.info{background:#f0f5ff;border:1px solid #d6e4ff;color:#245bdb}',
      '.pa-section{border-top:1px solid #eff0f1;padding-top:12px;display:none;flex-direction:column;gap:10px}',
      '.pa-section.show{display:flex}',
      '.pa-kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}',
      '.pa-kpi{border:1px solid #eff0f1;border-radius:6px;padding:8px 10px;background:#fafbfc}',
      '.pa-kpi-v{font-size:18px;font-weight:600;line-height:1.2}',
      '.pa-kpi-l{font-size:11px;color:#8f959e;margin-top:3px}',
      '.pa-pass{color:#00a870}',
      '.pa-review{color:#ed7b2f}',
      '.pa-reject{color:#cb2634}',
      '.pa-list{display:flex;flex-direction:column;gap:6px;max-height:220px;overflow:auto}',
      '.pa-item{border:1px solid #eff0f1;border-radius:6px;padding:8px 10px;font-size:12px;line-height:1.6}',
      '.pa-item-head{display:flex;gap:8px;align-items:center;flex-wrap:wrap}',
      '.pa-badge{font-size:11px;border-radius:10px;padding:1px 7px;white-space:nowrap}',
      '.pa-badge.pass{background:#e8f8f2;color:#00a870}',
      '.pa-badge.review{background:#fff3e8;color:#c96a1b}',
      '.pa-badge.reject{background:#fff0ee;color:#cb2634}',
      '.pa-item-title{font-weight:600;color:#1f2329;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}',
      '.pa-item-note{color:#646a73;margin-top:4px;word-break:break-word}',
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

  function downloadUrl(path) { return path; }

  function lastFile() {
    try { return window.localStorage.getItem(FILE_KEY) || ''; } catch (e) { return ''; }
  }
  function setLastFile(name) {
    try { window.localStorage.setItem(FILE_KEY, name || ''); } catch (e) {}
  }

  function showFile(file) {
    var el = document.getElementById('pa-file');
    if (el) el.textContent = file ? file.name : '点击选择或拖入商品清单';
    var btn = document.getElementById('pa-run');
    if (btn) btn.disabled = busy || !file;
  }

  function renderBatch(batch) {
    currentBatch = batch;
    var box = document.getElementById('pa-result');
    if (!box || !batch) return;
    var s = batch.summary || {};
    var cls = function (v) {
      return v === '通过' ? 'pass' : (v === '待复核' ? 'review' : 'reject');
    };
    var kpis = [
      ['总条数', s.total || 0, ''],
      ['通过', s.pass || 0, 'pa-pass'],
      ['待复核', s.review || 0, 'pa-review'],
      ['不通过', s.reject || 0, 'pa-reject']
    ].map(function (k) {
      return '<div class="pa-kpi"><div class="pa-kpi-v ' + k[2] + '">' + k[1] + '</div><div class="pa-kpi-l">' + k[0] + '</div></div>';
    }).join('');
    var items = (batch.results || []).slice(0, 20).map(function (r) {
      return '<div class="pa-item"><div class="pa-item-head">'
        + '<span class="pa-badge ' + cls(r.conclusion) + '">' + esc(r.conclusion) + '</span>'
        + '<span class="pa-item-title">' + esc(r.title || '（无标题）') + '</span></div>'
        + '<div class="pa-item-note">' + esc(r.explain || '') + '</div>'
        + (r.modification && r.modification !== '无' ? '<div class="pa-item-note">修改要求：' + esc(r.modification) + '</div>' : '')
        + '</div>';
    }).join('');
    var bid = encodeURIComponent(batch.id);
    box.innerHTML =
      '<div class="pa-label">审核汇总 · ' + esc(batch.name || '') + '（' + esc(batch.created_at || '') + '）</div>'
      + '<div class="pa-kpis">' + kpis + '</div>'
      + '<div class="pa-label">逐条结果</div>'
      + '<div class="pa-list">' + items + '</div>'
      + '<div class="pa-foot">'
      + '<a class="pa-download" href="' + downloadUrl('/api/product-audit/report?id=' + bid + '&format=html') + '">下载审核结果报告</a>'
      + '<a class="pa-download alt" href="' + downloadUrl('/api/product-audit/details?id=' + bid) + '">下载审核明细</a>'
      + '</div>';
    box.classList.add('show');
    anchor();
  }

  function renderBatches() {
    var box = document.getElementById('pa-batches');
    if (!box) return;
    if (!batches.length) { box.classList.remove('show'); return; }
    box.innerHTML = '<div class="pa-label">历史审核批次</div><div class="pa-list">'
      + batches.map(function (b) {
        var s = b.summary || {};
        return '<div class="pa-item"><div class="pa-item-head">'
          + '<span class="pa-item-title">' + esc(b.name || b.id) + '</span>'
          + '<button class="pa-btn pa-btn-secondary pa-btn-sm" data-batch="' + esc(b.id) + '" type="button">查看</button></div>'
          + '<div class="pa-item-note">' + esc(b.created_at || '') + ' · 通过 ' + (s.pass || 0)
          + ' / 待复核 ' + (s.review || 0) + ' / 不通过 ' + (s.reject || 0) + '</div></div>';
      }).join('') + '</div>';
    box.classList.add('show');
    box.querySelectorAll('[data-batch]').forEach(function (btn) {
      btn.addEventListener('click', function () { loadBatch(btn.getAttribute('data-batch')); });
    });
  }

  function loadBatches() {
    apiFetch('/api/product-audit/batches', { cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(function (d) { batches = d.items || []; renderBatches(); })
      .catch(function () {});
  }

  function loadBatch(id) {
    apiFetch('/api/product-audit/result?id=' + encodeURIComponent(id), { cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (d && d.batch) { renderBatch(d.batch); }
        else message('审核批次不存在', 'err');
      })
      .catch(function () { message('载入批次失败', 'err'); });
  }

  function run() {
    if (busy) return;
    var input = document.getElementById('pa-file-input');
    var file = input && input.files && input.files[0];
    if (!file) { message('请先选择商品清单文件', 'err'); return; }
    if (file.size > 30 * 1024 * 1024) { message('文件超过 30MB 上限', 'err'); return; }
    busy = true;
    var btn = document.getElementById('pa-run');
    btn.disabled = true;
    btn.textContent = '审核中…';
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
        setLastFile(file.name);
        renderBatch({ id: d.id, name: file.name, created_at: '', summary: d.summary,
                      maturity: d.maturity, results: d.results || [] });
        loadBatch(d.id);
        loadBatches();
      })
      .catch(function () { message('网络异常或审核超时，请稍后重试', 'err'); })
      .then(function () {
        busy = false;
        btn.disabled = false;
        btn.textContent = '开始审核';
      });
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
          '<div class="pa-file" id="pa-file">点击选择或拖入商品清单</div>' +
        '</div>' +
        '<div class="pa-actions">' +
          '<button class="pa-btn pa-btn-primary" id="pa-run" type="button" disabled>开始审核</button>' +
        '</div>' +
        '<div class="pa-msg" id="pa-msg"></div>' +
        '<div class="pa-section" id="pa-result"></div>' +
        '<div class="pa-section" id="pa-batches"></div>' +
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
    loadBatches();
  }

  function toggle() {
    var p = panel();
    if (!p) { mount(); p = panel(); }
    var hidden = p.classList.toggle('hidden');
    if (!hidden) {
      anchor();
      loadBatches();
    }
  }

  function close() {
    var p = panel();
    if (p) p.classList.add('hidden');
  }
})();
