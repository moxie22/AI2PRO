/* 股票智能体浮层（原生单文件，无依赖；调用工具中心 get_stock_quote / get_stock_kline） */
(function () {
  'use strict';
  if (window.StockWidget) return;
  window.StockWidget = { mount: mount, toggle: toggle, close: close };

  var PANEL_ID = 'sa-panel';
  var STYLE_ID = 'sa-style';
  var ENTRY_ID = 'sa-entry';
  var POS_KEY = 'sa_panel_pos';
  var VISITOR_KEY = 'cw_visitor_id';
  var PERIODS = [
    { key: 'year', label: '年' },
    { key: 'month', label: '月' },
    { key: 'day', label: '日' },
    { key: 'hour', label: '时' },
    { key: 'minute', label: '分' }
  ];
  var UP = '#e5484d', DOWN = '#18a058', FLAT = '#8f959e';
  var busy = false;
  var codes = [];
  var currentCode = '';
  var period = 'day';
  var currentQuote = null;
  var currentKline = null;
  var hoverIndex = -1;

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
      '#' + PANEL_ID + '{position:fixed;pointer-events:auto;z-index:1001;width:min(560px,calc(100vw - 24px));max-height:calc(100vh - 96px);background:#fff;border:1px solid var(--color-border-light,#eff0f1);border-radius:10px;box-shadow:0 8px 24px -8px rgba(0,0,0,.10);display:flex;flex-direction:column;overflow:hidden;transform-origin:bottom right;transition:opacity .18s,transform .18s;font-family:var(--ant-font,-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",Arial,sans-serif);color:#1f2329}',
      '#' + PANEL_ID + '.hidden{opacity:0;transform:scale(.94) translateY(10px);pointer-events:none;visibility:hidden}',
      '.sa-head{padding:12px 16px;border-bottom:1px solid #eff0f1;display:flex;align-items:center;gap:10px;flex:0 0 auto;background:#fafbfc;cursor:move;touch-action:none;user-select:none;-webkit-user-select:none}',
      '.sa-head.sa-dragging{cursor:grabbing}',
      '.sa-title{font-size:15px;font-weight:600;flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
      '.sa-tag{font-size:11px;color:#7e2a30;background:#fdf0f0;border-radius:12px;padding:3px 9px;white-space:nowrap}',
      '.sa-close{border:0;background:transparent;font-size:20px;line-height:1;cursor:pointer;color:#646a73;padding:2px 6px;border-radius:4px}',
      '.sa-close:hover{background:#f2f3f5}',
      '.sa-body{padding:14px 16px 16px;overflow:auto;display:flex;flex-direction:column;gap:12px}',
      '.sa-label{font-size:12px;font-weight:600;color:#646a73;margin-bottom:6px}',
      '.sa-input-row{display:flex;gap:8px}',
      '.sa-code-input{flex:1;min-width:0;border:1px solid #dee0e3;border-radius:6px;padding:8px 10px;font-size:13px;outline:none;font-family:inherit;color:#1f2329}',
      '.sa-code-input:focus{border-color:#7e2a30;box-shadow:0 0 0 2px rgba(126,42,48,.10)}',
      '.sa-btn{border:0;border-radius:6px;padding:8px 15px;font-size:13px;font-weight:500;cursor:pointer;white-space:nowrap;transition:background .18s,opacity .18s}',
      '.sa-btn:disabled{opacity:.55;cursor:not-allowed}',
      '.sa-btn-primary{background:#7e2a30;color:#fff}',
      '.sa-btn-primary:hover{background:#682126}',
      '.sa-hint{font-size:12px;color:#8f959e;line-height:1.5}',
      '.sa-codes{display:flex;gap:6px;flex-wrap:wrap;min-height:24px;align-items:center}',
      '.sa-chip{display:inline-flex;align-items:center;gap:5px;border:1px solid #dee0e3;border-radius:14px;padding:3px 8px;font-size:12px;color:#1f2329;background:#fff;cursor:pointer}',
      '.sa-chip:hover{border-color:#7e2a30;color:#7e2a30}',
      '.sa-chip.active{border-color:#7e2a30;background:#fdf0f0;color:#7e2a30;font-weight:600}',
      '.sa-chip-x{color:#8f959e;font-size:13px;line-height:1;padding:0 2px}',
      '.sa-chip-x:hover{color:#cb2634}',
      '.sa-empty{font-size:12px;color:#8f959e}',
      '.sa-msg{font-size:12px;line-height:1.5;border-radius:6px;padding:8px 10px;display:none}',
      '.sa-msg.show{display:block}',
      '.sa-msg.err{background:#fff2f0;border:1px solid #ffccc7;color:#cb2634}',
      '.sa-msg.info{background:#f0f5ff;border:1px solid #d6e4ff;color:#245bdb}',
      '.sa-periods{display:flex;gap:6px;align-items:center}',
      '.sa-period{border:1px solid #dee0e3;background:#fafbfc;color:#646a73;border-radius:6px;padding:5px 14px;font-size:12px;cursor:pointer}',
      '.sa-period:hover{border-color:#7e2a30;color:#7e2a30}',
      '.sa-period.active{background:#7e2a30;border-color:#7e2a30;color:#fff;font-weight:600}',
      '.sa-quote{display:none;border:1px solid #eff0f1;border-radius:8px;padding:12px;background:#fafbfc}',
      '.sa-quote.show{display:block}',
      '.sa-quote-top{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap}',
      '.sa-quote-name{font-size:15px;font-weight:600}',
      '.sa-quote-code{font-size:12px;color:#8f959e;font-family:var(--font-mono,monospace)}',
      '.sa-price{font-size:26px;font-weight:700;margin-left:auto;font-variant-numeric:tabular-nums}',
      '.sa-change{font-size:13px;font-weight:600;font-variant-numeric:tabular-nums}',
      '.sa-up{color:' + UP + '}',
      '.sa-down{color:' + DOWN + '}',
      '.sa-flat{color:' + FLAT + '}',
      '.sa-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px 12px;margin-top:10px;padding-top:10px;border-top:1px solid #eff0f1}',
      '.sa-cell{font-size:12px;color:#646a73;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
      '.sa-cell b{display:block;font-size:13px;color:#1f2329;font-weight:600;margin-top:2px;font-variant-numeric:tabular-nums}',
      '.sa-source{font-size:11px;color:#8f959e;margin-top:8px;line-height:1.5}',
      '.sa-chart-wrap{border:1px solid #eff0f1;border-radius:8px;padding:8px;background:#fff;display:none}',
      '.sa-chart-wrap.show{display:block}',
      '#sa-canvas{width:100%;height:260px;display:block;cursor:crosshair}',
      '.sa-chart-legend{display:flex;gap:12px;font-size:11px;color:#8f959e;padding:4px 2px 0;flex-wrap:wrap}',
      '.sa-toast{position:absolute;left:50%;bottom:14px;transform:translateX(-50%);background:rgba(31,35,41,.82);color:#fff;padding:6px 12px;border-radius:6px;font-size:12px;z-index:7;pointer-events:none;white-space:nowrap;display:none}',
      '.sa-toast.show{display:block}'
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
    var pw = p.offsetWidth || 560;
    var ph = p.offsetHeight || 520;
    var left = (r.right - pw < 8) ? r.left : (r.right - pw);
    var top = (r.top - ph - 14 < 8) ? (r.bottom + 14) : (r.top - ph - 14);
    p.style.left = Math.max(8, Math.min(left, window.innerWidth - pw - 8)) + 'px';
    p.style.top = Math.max(8, Math.min(top, window.innerHeight - ph - 8)) + 'px';
    p.style.right = 'auto';
    p.style.bottom = 'auto';
    p.style.transformOrigin = ((r.top - ph - 14 < 8) ? 'top' : 'bottom') + ' ' + ((r.right - pw < 8) ? 'left' : 'right');
  }

  function message(text, kind) {
    var box = document.getElementById('sa-msg');
    if (!box) return;
    box.textContent = text || '';
    box.className = 'sa-msg' + (text ? ' show ' + (kind || 'info') : '');
  }

  function toast(text) {
    var box = document.getElementById('sa-toast');
    if (!box) return;
    box.textContent = text;
    box.classList.add('show');
    setTimeout(function () { box.classList.remove('show'); }, 2200);
  }

  function api(path, payload) {
    var headers = { 'Content-Type': 'application/json' };
    var token = '';
    try { token = window.localStorage.getItem('cs_auth_token') || ''; } catch (e) {}
    if (token) headers['Authorization'] = 'Bearer ' + token;
    return fetch(path, {
      method: 'POST',
      headers: headers,
      body: JSON.stringify(Object.assign({ visitor_id: visitorId() }, payload || {}))
    }).then(function (r) { return r.json().then(function (d) { return { status: r.status, data: d }; }); });
  }

  function apiGet(path) {
    var headers = {};
    var token = '';
    try { token = window.localStorage.getItem('cs_auth_token') || ''; } catch (e) {}
    if (token) headers['Authorization'] = 'Bearer ' + token;
    return fetch(path + '?visitor_id=' + encodeURIComponent(visitorId()), { headers: headers })
      .then(function (r) { return r.json(); });
  }

  function fmtNum(v, digits) {
    var n = Number(v);
    if (!isFinite(n)) return '—';
    return n.toFixed(digits === undefined ? 2 : digits);
  }

  function fmtAmount(v) {
    var n = Number(v);
    if (!isFinite(n) || !n) return '—';
    if (n >= 1e8) return (n / 1e8).toFixed(2) + '亿';
    if (n >= 1e4) return (n / 1e4).toFixed(2) + '万';
    return String(Math.round(n));
  }

  function cls(n) {
    return n > 0 ? 'sa-up' : (n < 0 ? 'sa-down' : 'sa-flat');
  }

  function renderCodes() {
    var box = document.getElementById('sa-codes');
    if (!box) return;
    box.innerHTML = '';
    if (!codes.length) {
      var empty = document.createElement('span');
      empty.className = 'sa-empty';
      empty.textContent = '暂无已保存代码，输入 6 位代码查看行情后自动记住（最多 5 个）';
      box.appendChild(empty);
      return;
    }
    codes.forEach(function (c) {
      var chip = document.createElement('span');
      chip.className = 'sa-chip' + (c === currentCode ? ' active' : '');
      chip.setAttribute('data-code', c);
      var label = document.createElement('span');
      label.textContent = c.replace(/^(sh|sz)/, '').toUpperCase();
      chip.appendChild(label);
      var x = document.createElement('span');
      x.className = 'sa-chip-x';
      x.textContent = '×';
      x.title = '移除';
      x.addEventListener('click', function (e) {
        e.stopPropagation();
        removeCode(c);
      });
      chip.appendChild(x);
      chip.addEventListener('click', function () {
        document.getElementById('sa-code').value = c.replace(/^(sh|sz)/, '');
        query(c);
      });
      box.appendChild(chip);
    });
  }

  function loadCodes() {
    return apiGet('/api/stock/codes').then(function (d) {
      codes = (d && d.ok && Array.isArray(d.data && d.data.codes)) ? d.data.codes : [];
      renderCodes();
    }).catch(function () {});
  }

  function rememberCode(code) {
    return api('/api/stock/codes', { action: 'add', code: code }).then(function (res) {
      var d = res.data || {};
      if (d.ok && d.data && Array.isArray(d.data.codes)) {
        codes = d.data.codes;
        renderCodes();
      } else if (d.error) {
        message(d.error, 'err');
      }
    }).catch(function () {});
  }

  function removeCode(code) {
    return api('/api/stock/codes', { action: 'remove', code: code }).then(function (res) {
      var d = res.data || {};
      if (d.ok && d.data && Array.isArray(d.data.codes)) {
        codes = d.data.codes;
        if (code === currentCode) currentCode = '';
        renderCodes();
        toast('已移除 ' + code.replace(/^(sh|sz)/, '').toUpperCase());
      }
    }).catch(function () {});
  }

  function renderPeriods() {
    var box = document.getElementById('sa-periods');
    if (!box) return;
    box.innerHTML = '';
    PERIODS.forEach(function (p) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'sa-period' + (p.key === period ? ' active' : '');
      b.textContent = p.label;
      b.setAttribute('data-period', p.key);
      b.addEventListener('click', function () {
        if (period === p.key && currentKline) return;
        period = p.key;
        renderPeriods();
        if (currentCode) query(currentCode);
      });
      box.appendChild(b);
    });
  }

  function renderQuote(q) {
    var box = document.getElementById('sa-quote');
    if (!box) return;
    if (!q) { box.classList.remove('show'); return; }
    box.classList.add('show');
    var change = Number(q.change || 0), pct = Number(q.change_pct || 0);
    var sign = change > 0 ? '+' : '';
    var c = cls(change);
    document.getElementById('sa-quote-name').textContent = q.name || q.code;
    document.getElementById('sa-quote-code').textContent = q.code + ' · ' + (q.market || '');
    var price = document.getElementById('sa-price');
    price.textContent = fmtNum(q.price);
    price.className = 'sa-price ' + c;
    var ch = document.getElementById('sa-change');
    ch.textContent = sign + fmtNum(change) + '  ' + sign + fmtNum(pct) + '%';
    ch.className = 'sa-change ' + c;
    var cells = [
      ['今开', fmtNum(q.open)], ['最高', fmtNum(q.high)], ['最低', fmtNum(q.low)],
      ['昨收', fmtNum(q.prev_close)], ['成交量', fmtAmount(q.volume) + '手'],
      ['成交额', fmtAmount(q.amount)], ['换手率', fmtNum(q.turnover) + '%'],
      ['市盈率', fmtNum(q.pe)], ['总市值', fmtAmount(q.market_cap)]
    ];
    document.getElementById('sa-grid').innerHTML = cells.map(function (x) {
      return '<div class="sa-cell">' + x[0] + '<b>' + x[1] + '</b></div>';
    }).join('');
    document.getElementById('sa-source').textContent =
      '来源：' + (q.source || '行情源') + ' · 数据时点：' + (q.updated_at || '未提供') +
      ' · 单位：人民币元（CNY） · 仅供行情查看，不构成投资建议';
  }

  function drawChart() {
    var canvas = document.getElementById('sa-canvas');
    if (!canvas) return;
    var wrap = canvas.parentElement;
    var w = Math.max(300, Math.floor(wrap.clientWidth - 16));
    var h = 260;
    var dpr = window.devicePixelRatio || 1;
    canvas.width = w * dpr;
    canvas.height = h * dpr;
    var ctx = canvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    var bars = (currentKline && currentKline.bars) || [];
    if (!bars.length) return;
    if (hoverIndex >= bars.length) hoverIndex = -1;

    var padL = 8, padR = 54, padT = 12, volH = 46, padB = 24;
    var chartH = h - padT - volH - padB - 16;
    var plotW = w - padL - padR;
    var volTop = padT + chartH + 16;
    var hi = -Infinity, lo = Infinity, maxVol = 0;
    bars.forEach(function (b) {
      if (b.h > hi) hi = b.h;
      if (b.l < lo) lo = b.l;
      if (b.v > maxVol) maxVol = b.v;
    });
    var span = (hi - lo) || 1;
    hi += span * 0.06;
    lo -= span * 0.06;
    span = hi - lo;
    var yOf = function (v) { return padT + (hi - v) / span * chartH; };
    var step = plotW / bars.length;
    var bw = Math.max(1.5, Math.min(12, step * 0.62));
    var xOf = function (i) { return padL + i * step + step / 2; };

    ctx.strokeStyle = '#f0f1f3';
    ctx.fillStyle = '#8f959e';
    ctx.font = '11px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif';
    ctx.lineWidth = 1;
    for (var g = 0; g <= 4; g++) {
      var gy = padT + chartH * g / 4;
      ctx.beginPath(); ctx.moveTo(padL, gy); ctx.lineTo(padL + plotW, gy); ctx.stroke();
      var gv = hi - span * g / 4;
      ctx.fillText(fmtNum(gv), padL + plotW + 6, gy + 4);
    }

    function ma(n, i) {
      if (i < n - 1) return null;
      var s = 0;
      for (var k = i - n + 1; k <= i; k++) s += Number(bars[k].c || 0);
      return s / n;
    }
    function drawMa(n, color) {
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      var started = false;
      for (var i = 0; i < bars.length; i++) {
        var v = ma(n, i);
        if (v === null) continue;
        if (!started) { ctx.moveTo(xOf(i), yOf(v)); started = true; }
        else ctx.lineTo(xOf(i), yOf(v));
      }
      ctx.stroke();
    }

    bars.forEach(function (b, i) {
      var o = Number(b.o), c = Number(b.c), hh = Number(b.h), ll = Number(b.l);
      var color = c > o ? UP : (c < o ? DOWN : FLAT);
      var x = xOf(i);
      ctx.strokeStyle = color;
      ctx.fillStyle = color;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(x, yOf(hh)); ctx.lineTo(x, yOf(ll));
      ctx.stroke();
      var top = yOf(Math.max(o, c)), bh = Math.max(1, Math.abs(yOf(o) - yOf(c)));
      ctx.fillRect(x - bw / 2, top, bw, bh);
      var vh = maxVol > 0 ? (Number(b.v || 0) / maxVol * volH) : 0;
      ctx.globalAlpha = 0.55;
      ctx.fillRect(x - bw / 2, volTop + volH - vh, bw, vh);
      ctx.globalAlpha = 1;
    });
    drawMa(5, '#e6a23c');
    drawMa(10, '#8b5cf6');
    drawMa(20, '#3370ff');

    ctx.fillStyle = '#8f959e';
    var tickCount = Math.min(5, bars.length);
    for (var t = 0; t < tickCount; t++) {
      var idx = Math.round(t * (bars.length - 1) / Math.max(1, tickCount - 1));
      var label = String(bars[idx].t || '').slice(5);
      ctx.fillText(label, Math.min(padL + idx * step - 14, padL + plotW - 42), h - 6);
    }

    if (hoverIndex >= 0 && hoverIndex < bars.length) {
      var hx = xOf(hoverIndex);
      ctx.strokeStyle = '#c9cdd4';
      ctx.setLineDash([3, 3]);
      ctx.beginPath(); ctx.moveTo(hx, padT); ctx.lineTo(hx, volTop + volH); ctx.stroke();
      ctx.setLineDash([]);
      var b = bars[hoverIndex];
      var txt = b.t + '  开 ' + fmtNum(b.o) + '  高 ' + fmtNum(b.h) +
        '  低 ' + fmtNum(b.l) + '  收 ' + fmtNum(b.c);
      ctx.font = '11px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif';
      var tw = ctx.measureText(txt).width + 14;
      var bx = Math.max(padL, Math.min(hx - tw / 2, padL + plotW - tw));
      ctx.fillStyle = 'rgba(31,35,41,.86)';
      ctx.fillRect(bx, padT, tw, 22);
      ctx.fillStyle = '#fff';
      ctx.fillText(txt, bx + 7, padT + 15);
    }
  }

  function query(raw) {
    if (busy) return;
    var code = String(raw || document.getElementById('sa-code').value || '').trim();
    if (!code) { message('请输入 6 位 A 股股票代码', 'err'); return; }
    busy = true;
    var btn = document.getElementById('sa-query');
    if (btn) btn.disabled = true;
    message('正在查询行情与 K 线…', 'info');
    api('/api/stock/query', { code: code, period: period }).then(function (res) {
      var d = res.data || {};
      if (!d.ok) {
        message(d.error || '查询失败', 'err');
        return;
      }
      message('');
      currentCode = d.quote.symbol || code;
      currentQuote = d.quote;
      currentKline = d.kline;
      hoverIndex = -1;
      renderQuote(d.quote);
      var wrap = document.getElementById('sa-chart-wrap');
      if (d.kline && d.kline.bars && d.kline.bars.length) {
        wrap.classList.add('show');
        document.getElementById('sa-chart-source').textContent =
          d.kline.period_label + ' · ' + d.kline.source + ' · 共 ' + d.kline.bars.length + ' 根';
        drawChart();
      } else {
        wrap.classList.remove('show');
        message(d.kline_error || '当前周期暂无 K 线数据', 'err');
      }
      renderCodes();
      rememberCode(currentCode);
    }).catch(function (e) {
      message('请求失败：' + (e && e.message ? e.message : '网络异常'), 'err');
    }).then(function () {
      busy = false;
      if (btn) btn.disabled = false;
    });
  }

  function startDrag(e) {
    if (e.target.closest('button')) return;
    var p = panel();
    if (!p) return;
    var rect = p.getBoundingClientRect();
    var sx = e.clientX, sy = e.clientY, ox = rect.left, oy = rect.top;
    var head = p.querySelector('.sa-head');
    head.classList.add('sa-dragging');
    var move = function (ev) {
      p.style.left = Math.max(8, Math.min(ox + ev.clientX - sx, window.innerWidth - p.offsetWidth - 8)) + 'px';
      p.style.top = Math.max(8, Math.min(oy + ev.clientY - sy, window.innerHeight - p.offsetHeight - 8)) + 'px';
      p.style.right = 'auto';
      p.style.bottom = 'auto';
    };
    var up = function () {
      head.classList.remove('sa-dragging');
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
      try {
        window.localStorage.setItem(POS_KEY, JSON.stringify({ left: p.offsetLeft, top: p.offsetTop }));
      } catch (err) {}
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
  }

  function mount() {
    if (document.getElementById(PANEL_ID) || !document.getElementById(ENTRY_ID)) return;
    if (!document.getElementById(STYLE_ID)) {
      var st = document.createElement('style');
      st.id = STYLE_ID;
      st.textContent = css();
      document.head.appendChild(st);
    }
    var p = document.createElement('section');
    p.id = PANEL_ID;
    p.className = 'hidden';
    p.setAttribute('aria-label', '股票智能体');
    p.innerHTML =
      '<div class="sa-head">' +
        '<div class="sa-title">股票智能体</div>' +
        '<span class="sa-tag">工具中心 · 行情查询</span>' +
        '<button class="sa-close" id="sa-close" title="收起">&times;</button>' +
      '</div>' +
      '<div class="sa-body">' +
        '<div>' +
          '<div class="sa-label">股票代码</div>' +
          '<div class="sa-input-row">' +
            '<input class="sa-code-input" id="sa-code" type="text" placeholder="输入 A 股 6 位代码，例如 600519" maxlength="12">' +
            '<button class="sa-btn sa-btn-primary" id="sa-query" type="button">查看行情</button>' +
          '</div>' +
          '<div class="sa-hint">沪深 A 股；系统按用户记住最多 5 个代码，点击下方代码可切换查看。</div>' +
        '</div>' +
        '<div class="sa-codes" id="sa-codes"></div>' +
        '<div class="sa-msg" id="sa-msg"></div>' +
        '<div class="sa-quote" id="sa-quote">' +
          '<div class="sa-quote-top">' +
            '<span class="sa-quote-name" id="sa-quote-name"></span>' +
            '<span class="sa-quote-code" id="sa-quote-code"></span>' +
            '<span class="sa-price" id="sa-price"></span>' +
            '<span class="sa-change" id="sa-change"></span>' +
          '</div>' +
          '<div class="sa-grid" id="sa-grid"></div>' +
          '<div class="sa-source" id="sa-source"></div>' +
        '</div>' +
        '<div class="sa-periods" id="sa-periods"></div>' +
        '<div class="sa-chart-wrap" id="sa-chart-wrap">' +
          '<canvas id="sa-canvas"></canvas>' +
          '<div class="sa-chart-legend"><span>红涨绿跌 · 不复权</span><span style="color:#e6a23c">MA5</span><span style="color:#8b5cf6">MA10</span><span style="color:#3370ff">MA20</span><span id="sa-chart-source"></span></div>' +
        '</div>' +
      '</div>' +
      '<div class="sa-toast" id="sa-toast"></div>';
    document.body.appendChild(p);
    document.getElementById('sa-close').addEventListener('click', close);
    document.getElementById('sa-query').addEventListener('click', function () { query(); });
    document.getElementById('sa-code').addEventListener('keydown', function (e) {
      if (e.key === 'Enter') { e.preventDefault(); query(); }
    });
    document.getElementById('sa-canvas').addEventListener('mousemove', function (e) {
      var bars = (currentKline && currentKline.bars) || [];
      if (!bars.length) return;
      var r = this.getBoundingClientRect();
      var plotW = r.width - 8 - 54;
      var idx = Math.floor((e.clientX - r.left - 8) / (plotW / bars.length));
      if (idx !== hoverIndex) { hoverIndex = Math.max(0, Math.min(bars.length - 1, idx)); drawChart(); }
    });
    document.getElementById('sa-canvas').addEventListener('mouseleave', function () {
      if (hoverIndex !== -1) { hoverIndex = -1; drawChart(); }
    });
    p.querySelector('.sa-head').addEventListener('pointerdown', startDrag);
    window.addEventListener('resize', function () {
      if (!p.classList.contains('hidden')) { anchor(); drawChart(); }
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !p.classList.contains('hidden')) close();
    });
    renderPeriods();
    renderCodes();
    anchor();
  }

  function toggle() {
    var p = panel();
    if (!p) { mount(); p = panel(); }
    var hidden = p.classList.toggle('hidden');
    if (!hidden) {
      anchor();
      loadCodes();
      document.getElementById('sa-code').focus();
    }
  }

  function close() {
    var p = panel();
    if (p) p.classList.add('hidden');
  }
})();
