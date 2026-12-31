/* 围棋对战浮层（原生 JS，无依赖；状态由 /api/go/* 内存房间服务裁决） */
(function () {
  'use strict';
  if (window.GoWidget) return;
  window.GoWidget = { mount: mount, toggle: toggle, close: close };

  var ROOT_ID = 'chat-widget-root';
  var ENTRY_ID = 'gw-entry';
  var PANEL_ID = 'gw-panel';
  var STYLE_ID = 'gw-style';
  var VISITOR_KEY = 'cw_visitor_id';
  var PANEL_POS_KEY = 'gw_panel_pos';
  var AI_UID = '__go_ai__';
  var POLL_MS = 1500;
  var SIZE = 19;
  var CELL = 30;
  var PAD = 15;
  var CANVAS = PAD * 2 + CELL * (SIZE - 1);
  var state = null;
  var since = 0;
  var timer = null;
  var fxTimer = null;
  var uid = '';
  var advice = null;
  var adviceLoading = false;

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

  function shortName(id) {
    if (id === AI_UID) return '围棋AI';
    return id === uid ? '你' : ('访客' + String(id || '').slice(-4));
  }

  function css() {
    return [
      '#' + PANEL_ID + '{position:fixed;pointer-events:auto;z-index:1001;width:min(760px,calc(100vw - 24px));height:min(660px,calc(100vh - 24px));background:#fff;border:1px solid var(--color-border-light,#eff0f1);border-radius:10px;box-shadow:0 8px 24px -8px rgba(0,0,0,.10);display:flex;flex-direction:column;overflow:hidden;transform-origin:bottom right;transition:opacity .18s,transform .18s;font-family:var(--ant-font,-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",Arial,sans-serif);color:#1f2329}',
      '#' + PANEL_ID + '.hidden{opacity:0;transform:scale(.94) translateY(10px);pointer-events:none;visibility:hidden}',
      '#' + PANEL_ID + '.gw-shake{animation:gw-shake .45s ease}',
      '@keyframes gw-shake{0%,100%{transform:translateX(0)}20%{transform:translateX(-7px)}40%{transform:translateX(6px)}60%{transform:translateX(-4px)}80%{transform:translateX(3px)}}',
      '.gw-head{padding:12px 16px;border-bottom:1px solid #eff0f1;display:flex;align-items:center;gap:10px;flex:0 0 auto;background:#fafbfc;cursor:move;touch-action:none;user-select:none;-webkit-user-select:none}',
      '.gw-head.gw-dragging{cursor:grabbing}',
      '.gw-title{font-size:15px;font-weight:600;flex:1}',
      '.gw-count{font-size:12px;color:#646a73;background:#f2f3f5;border-radius:12px;padding:3px 9px}',
      '.gw-close{border:0;background:transparent;font-size:20px;line-height:1;cursor:pointer;color:#646a73;padding:2px 6px;border-radius:4px}',
      '.gw-close:hover{background:#f2f3f5}',
      '.gw-body{flex:1;min-height:0;display:flex;gap:12px;padding:12px;overflow:hidden}',
      '.gw-board-wrap{flex:1;min-width:0;display:flex;align-items:center;justify-content:center;background:#e8c989;border-radius:8px;overflow:hidden;position:relative}',
      '#gw-board{width:auto;height:auto;max-width:100%;max-height:100%;cursor:crosshair;touch-action:manipulation}',
      '.gw-side{width:236px;flex:0 0 236px;display:flex;flex-direction:column;gap:10px;overflow-y:auto}',
      '.gw-card{border:1px solid #eff0f1;border-radius:8px;padding:10px;background:#fafbfc}',
      '.gw-card-h{font-size:12px;font-weight:600;color:#646a73;margin-bottom:8px;display:flex;justify-content:space-between}',
      '.gw-seat{display:flex;align-items:center;gap:8px;padding:7px 8px;border:1px solid #e5e6eb;border-radius:6px;background:#fff;margin-bottom:6px;font-size:12.5px}',
      '.gw-seat.mine{border-color:#3370ff;background:#f0f5ff}',
      '.gw-seat.ai{border-color:#bed3ff;background:#f4f8ff}',
      '.gw-av{width:28px;height:28px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:17px;flex:0 0 28px;color:#fff}',
      '.gw-seat-n{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}',
      '.gw-tag{font-size:11px;color:#646a73;white-space:nowrap}',
      '.gw-tag.on{color:#00b42a;font-weight:600}',
      '.gw-kick{border:1px solid #f53f3f;color:#f53f3f;background:#fff;border-radius:4px;font-size:11px;padding:2px 6px;cursor:pointer}',
      '.gw-kick:disabled{opacity:.4;cursor:not-allowed}',
      '.gw-queue-list{display:flex;flex-wrap:wrap;gap:5px;min-height:28px}',
      '.gw-q{width:26px;height:26px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:15px;color:#fff;position:relative}',
      '.gw-q.mine{outline:2px solid #3370ff;outline-offset:1px}',
      '.gw-empty{font-size:11.5px;color:#8f959e;padding:4px 0}',
      '.gw-status{font-size:12.5px;line-height:1.5;padding:8px 10px;border-radius:6px;background:#f0f5ff;color:#1d4ed8}',
      '.gw-actions{display:flex;flex-wrap:wrap;gap:6px}',
      '.gw-btn{border:1px solid #dee0e3;background:#fff;border-radius:6px;padding:6px 10px;font-size:12.5px;cursor:pointer;color:#1f2329}',
      '.gw-btn:hover{background:#f5f6f7}',
      '.gw-btn.primary{background:#3370ff;border-color:#3370ff;color:#fff}',
      '.gw-btn.primary:hover{background:#4e83fd}',
      '.gw-btn.ai{background:#f0f5ff;border-color:#3370ff;color:#2454d8;font-weight:600}',
      '.gw-btn.ai:hover{background:#e4edff}',
      '.gw-btn.danger{background:#f53f3f;border-color:#f53f3f;color:#fff}',
      '.gw-btn:disabled{opacity:.45;cursor:not-allowed}',
      '.gw-advice{display:none;border:1px solid #bed3ff;background:#f4f8ff;border-radius:8px;padding:10px}',
      '.gw-advice.show{display:block}',
      '.gw-advice-h{font-size:12px;font-weight:600;color:#2454d8;display:flex;justify-content:space-between;align-items:center;margin-bottom:6px}',
      '.gw-advice-move{font-size:13px;font-weight:700;color:#1f2329}',
      '.gw-advice-line{font-size:12px;color:#4e5969;line-height:1.55;margin-top:4px;word-break:break-word}',
      '.gw-advice-stale{font-size:11px;color:#b45309;margin-top:6px}',
      '.gw-taunt-row{display:flex;gap:6px}',
      '.gw-input{flex:1;min-width:0;border:1px solid #dee0e3;border-radius:6px;padding:6px 8px;font-size:12px;outline:none}',
      '.gw-bubble{position:absolute;left:50%;top:18%;transform:translateX(-50%);background:rgba(31,35,41,.86);color:#fff;padding:10px 16px;border-radius:16px;font-size:15px;font-weight:600;white-space:nowrap;animation:gw-pop .45s ease;pointer-events:none;z-index:4}',
      '@keyframes gw-pop{0%{opacity:0;transform:translateX(-50%) scale(.6) translateY(12px)}60%{opacity:1;transform:translateX(-50%) scale(1.08) translateY(-4px)}100%{opacity:1;transform:translateX(-50%) scale(1) translateY(0)}}',
      '#gw-fx{position:absolute;inset:0;background:rgba(15,23,42,.62);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;color:#fff;z-index:6;pointer-events:none;animation:gw-fx-in .3s ease}',
      '#gw-fx.hidden{display:none}',
      '.gw-fx-emoji{font-size:64px;animation:gw-bounce 1s ease infinite}',
      '.gw-fx-text{font-size:22px;font-weight:700;text-shadow:0 2px 12px rgba(0,0,0,.4)}',
      '.gw-fx-sub{font-size:13px;opacity:.85}',
      '@keyframes gw-bounce{0%,100%{transform:translateY(0) scale(1)}50%{transform:translateY(-14px) scale(1.12)}}',
      '@keyframes gw-fx-in{from{opacity:0}to{opacity:1}}',
      '#gw-toast{position:absolute;left:50%;bottom:16px;transform:translateX(-50%);background:rgba(31,35,41,.82);color:#fff;padding:6px 12px;border-radius:6px;font-size:12px;z-index:7;pointer-events:none;white-space:nowrap}',
      '#gw-toast.hidden{display:none}'
    ].join('');
  }

  function panel() { return document.getElementById(PANEL_ID); }

  function loadPanelPos() {
    try {
      var raw = window.localStorage.getItem(PANEL_POS_KEY);
      if (!raw) return null;
      var v = JSON.parse(raw);
      if (v && typeof v.left === 'number' && typeof v.top === 'number') return v;
    } catch (e) {}
    return null;
  }

  function savePanelPos(left, top) {
    try { window.localStorage.setItem(PANEL_POS_KEY, JSON.stringify({ left: Math.round(left), top: Math.round(top) })); } catch (e) {}
  }

  function clampPanelPos(left, top, p) {
    var pw = p.offsetWidth || 760, ph = p.offsetHeight || 660;
    return {
      left: Math.max(8, Math.min(left, window.innerWidth - pw - 8)),
      top: Math.max(8, Math.min(top, window.innerHeight - ph - 8))
    };
  }

  function positionPanel() {
    var p = panel(), entry = document.getElementById(ENTRY_ID);
    if (!p || !entry) return;
    var saved = loadPanelPos();
    if (saved) {
      var fixed = clampPanelPos(saved.left, saved.top, p);
      p.style.left = fixed.left + 'px';
      p.style.top = fixed.top + 'px';
      p.style.right = 'auto';
      p.style.bottom = 'auto';
      p.dataset.gwManualPos = '1';
      return;
    }
    p.dataset.gwManualPos = '';
    if (window.ChatWidget && window.ChatWidget.anchorPanel) {
      window.ChatWidget.anchorPanel(entry, p);
      return;
    }
    var r = entry.getBoundingClientRect();
    var pw = p.offsetWidth || 360, ph = p.offsetHeight || 520;
    var flipX = (r.right - pw < 8), flipY = (r.top - ph - 14 < 8);
    var left = Math.max(8, Math.min(flipX ? r.left : (r.right - pw), window.innerWidth - pw - 8));
    var top = Math.max(8, Math.min(flipY ? (r.bottom + 14) : (r.top - ph - 14), window.innerHeight - ph - 8));
    p.style.left = left + 'px';
    p.style.top = top + 'px';
    p.style.right = 'auto';
    p.style.bottom = 'auto';
    p.style.transformOrigin = (flipY ? 'top' : 'bottom') + ' ' + (flipX ? 'left' : 'right');
  }

  function startPanelDrag(e) {
    if (e.button != null && e.button !== 0) return;
    if (e.target && e.target.closest && e.target.closest('.gw-close')) return;
    var p = panel(), head = e.currentTarget;
    if (!p) return;
    var sx = e.clientX, sy = e.clientY;
    var r = p.getBoundingClientRect();
    var ox = r.left, oy = r.top;
    var handle = head;
    var moved = false;

    function onMove(ev) {
      var dx = ev.clientX - sx, dy = ev.clientY - sy;
      if (!moved) {
        if (Math.abs(dx) <= 3 && Math.abs(dy) <= 3) return;
        moved = true;
        handle.classList.add('gw-dragging');
        try { handle.setPointerCapture(ev.pointerId); } catch (err) {}
        p.dataset.gwManualPos = '1';
      }
      ev.preventDefault();
      var next = clampPanelPos(ox + dx, oy + dy, p);
      p.style.left = next.left + 'px';
      p.style.top = next.top + 'px';
      p.style.right = 'auto';
      p.style.bottom = 'auto';
    }
    function onEnd(ev) {
      handle.classList.remove('gw-dragging');
      try { handle.releasePointerCapture(ev.pointerId); } catch (err) {}
      handle.removeEventListener('pointermove', onMove);
      handle.removeEventListener('pointerup', onEnd);
      handle.removeEventListener('pointercancel', onEnd);
      if (moved) savePanelPos(parseFloat(p.style.left), parseFloat(p.style.top));
    }
    handle.addEventListener('pointermove', onMove);
    handle.addEventListener('pointerup', onEnd);
    handle.addEventListener('pointercancel', onEnd);
  }

  function toast(msg) {
    var el = document.getElementById('gw-toast');
    if (!el) return;
    el.textContent = msg;
    el.classList.remove('hidden');
    clearTimeout(el._t);
    el._t = setTimeout(function () { el.classList.add('hidden'); }, 2200);
  }

  function showResignFx(text, seconds) {
    var fx = document.getElementById('gw-fx');
    if (!fx) return;
    fx.innerHTML =
      '<div class="gw-fx-emoji">😎</div>' +
      '<div class="gw-fx-text"></div>' +
      '<div class="gw-fx-sub"></div>';
    fx.querySelector('.gw-fx-text').textContent = text || '对手认输';
    fx.querySelector('.gw-fx-sub').textContent = Math.max(1, Math.ceil(seconds || 6)) + ' 秒后重开棋局';
    fx.classList.remove('hidden');
    clearInterval(fxTimer);
    var end = Date.now() + (seconds || 6) * 1000;
    fxTimer = setInterval(function () {
      var left = Math.ceil((end - Date.now()) / 1000);
      var sub = fx.querySelector('.gw-fx-sub');
      if (left <= 0) {
        clearInterval(fxTimer);
        fx.classList.add('hidden');
      } else if (sub) {
        sub.textContent = left + ' 秒后重开棋局';
      }
    }, 500);
  }

  function drawBoard() {
    var cv = document.getElementById('gw-board');
    if (!cv) return;
    var dpr = window.devicePixelRatio || 1;
    cv.width = CANVAS * dpr;
    cv.height = CANVAS * dpr;
    var ctx = cv.getContext('2d');
    ctx.scale(dpr, dpr);
    ctx.fillStyle = '#e8c989';
    ctx.fillRect(0, 0, CANVAS, CANVAS);
    ctx.strokeStyle = '#5c4321';
    ctx.lineWidth = 1;
    for (var i = 0; i < SIZE; i++) {
      var pos = PAD + i * CELL;
      ctx.beginPath(); ctx.moveTo(PAD, pos); ctx.lineTo(CANVAS - PAD, pos); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(pos, PAD); ctx.lineTo(pos, CANVAS - PAD); ctx.stroke();
    }
    ctx.fillStyle = '#5c4321';
    [3, 9, 15].forEach(function (sx) {
      [3, 9, 15].forEach(function (sy) {
        ctx.beginPath();
        ctx.arc(PAD + sx * CELL, PAD + sy * CELL, 3, 0, Math.PI * 2);
        ctx.fill();
      });
    });
    var board = state && state.board;
    if (board) {
      for (var y = 0; y < SIZE; y++) {
        for (var x = 0; x < SIZE; x++) {
          var v = board[y][x];
          if (!v) continue;
          var cx = PAD + x * CELL, cy = PAD + y * CELL;
          ctx.beginPath();
          ctx.arc(cx, cy, CELL * 0.44, 0, Math.PI * 2);
          ctx.fillStyle = v === 1 ? '#1f2329' : '#fafafa';
          ctx.shadowColor = 'rgba(0,0,0,.25)';
          ctx.shadowBlur = 3;
          ctx.shadowOffsetY = 1;
          ctx.fill();
          ctx.shadowBlur = 0;
          ctx.shadowOffsetY = 0;
          ctx.strokeStyle = v === 1 ? '#000' : '#b8bcc2';
          ctx.lineWidth = 0.8;
          ctx.stroke();
        }
      }
      if (state.last_move) {
        var lx = PAD + state.last_move[0] * CELL;
        var ly = PAD + state.last_move[1] * CELL;
        ctx.beginPath();
        ctx.arc(lx, ly, 3.6, 0, Math.PI * 2);
        ctx.fillStyle = '#f53f3f';
        ctx.fill();
      }
      if (advice && advice.move && !advice.stale && state.phase === 'playing') {
        var ax = PAD + advice.move.x * CELL;
        var ay = PAD + advice.move.y * CELL;
        ctx.beginPath();
        ctx.arc(ax, ay, CELL * 0.48, 0, Math.PI * 2);
        ctx.strokeStyle = '#3370ff';
        ctx.lineWidth = 2.5;
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(ax, ay, 3.2, 0, Math.PI * 2);
        ctx.fillStyle = '#3370ff';
        ctx.fill();
      }
    }
  }

  function renderSeats() {
    var box = document.getElementById('gw-seats');
    if (!box) return;
    var html = '<div class="gw-card-h"><span>对战席位</span><span>2 席</span></div>';
    for (var i = 0; i < 2; i++) {
      var p = state.seats[i];
      html += '<div class="gw-seat' + (p && p.uid === uid ? ' mine' : '') + (p && p.is_ai ? ' ai' : '') + '">';
      if (p) {
        html += '<div class="gw-av" style="background:' + p.color_hex + '">' + p.avatar + '</div>';
        html += '<div class="gw-seat-n">' + shortName(p.uid) + '</div>';
        var tag = p.is_ai
          ? (state.phase === 'playing'
              ? (i + 1 === state.turn ? (state.ai_thinking ? 'AI 思考中' : '执子中') : '等待')
              : 'AI 坐席')
          : (p.ready
              ? (p.protected_in > 0 ? '保护 ' + Math.ceil(p.protected_in) + 's' : '已准备')
              : (state.phase === 'playing' ? (i + 1 === state.turn ? '执子中' : '等待') : '未准备'));
        html += '<span class="gw-tag' + (p.ready ? ' on' : '') + '">' + tag + '</span>';
        if (state.my_queue >= 0) {
          html += '<button class="gw-kick" data-kick="' + p.uid + '"' +
            (p.protected_in > 0 ? ' disabled' : '') + '>踢</button>';
        }
      } else {
        html += '<div class="gw-av" style="background:#c9cdd4">＋</div><div class="gw-seat-n">空席位</div>';
      }
      html += '</div>';
    }
    box.innerHTML = html;
    box.querySelectorAll('[data-kick]').forEach(function (b) {
      b.addEventListener('click', function () { post('/api/go/kick', { target: b.getAttribute('data-kick') }); });
    });
  }

  function renderQueue() {
    var box = document.getElementById('gw-queue');
    if (!box) return;
    var html = '<div class="gw-card-h"><span>排队席位</span><span>' + state.queue.length + ' / ' + state.queue_max + '</span></div><div class="gw-queue-list">';
    if (!state.queue.length) html += '<span class="gw-empty">暂无排队访客</span>';
    state.queue.forEach(function (p) {
      html += '<div class="gw-q' + (p.uid === uid ? ' mine' : '') + '" style="background:' + p.color_hex +
        '" title="' + shortName(p.uid) + '">' + p.avatar + '</div>';
    });
    html += '</div>';
    box.innerHTML = html;
  }

  function renderStatus() {
    var el = document.getElementById('gw-status');
    if (!el) return;
    var msg = '';
    if (state.phase === 'finished') {
      msg = state.reason === 'resign' ? '一方认输，' + Math.ceil(state.reopen_in) + ' 秒后重开并踢走对战席位' :
        '本局结束，' + Math.ceil(state.reopen_in) + ' 秒后重开';
    } else if (state.phase === 'playing') {
      var aiTurn = state.ai_seat >= 0 && state.turn === state.ai_seat + 1;
      msg = state.my_seat >= 0
        ? (state.turn === state.my_seat + 1
            ? '轮到你落子（执' + (state.my_seat === 0 ? '黑' : '白') + '）'
            : (aiTurn && state.ai_thinking ? '围棋AI 思考中…' : '对手思考中'))
        : '对局进行中，观战模式';
    } else if (state.my_seat >= 0) {
      var me = state.seats[state.my_seat];
      msg = me && me.ready
        ? (me.protected_in > 0 ? '已准备，保护剩余 ' + Math.ceil(me.protected_in) + ' 秒' : '保护结束，可再次准备')
        : '等待双方准备后开局，准备可获 10 秒保护';
    } else if (state.my_queue >= 0) {
      msg = '排队中（第 ' + (state.my_queue + 1) + ' 位），可发起踢人进入对战席位';
    } else {
      msg = state.seats.every(function (s) { return s; })
        ? '对战席位已满，进入排队'
        : (state.ai_seat >= 0 ? '点击「进入席位」与围棋AI 对弈' : '点击「进入席位」加入对局，或让 AI 先入座');
    }
    el.textContent = msg;
  }

  function renderActions() {
    var box = document.getElementById('gw-actions');
    if (!box) return;
    var html = '';
    var aiInSeat = state.ai_seat >= 0;
    html += '<button class="gw-btn ai" data-act="ai-seat"' +
      (state.phase === 'playing' && !aiInSeat ? ' disabled title="对局进行中"' : '') + '>' +
      (aiInSeat ? 'AI 离开对战坐席' : 'AI 进入对战坐席') + '</button>';
    if (state.my_seat < 0 && state.my_queue < 0) {
      html += '<button class="gw-btn primary" data-act="join">进入席位</button>';
    } else if (state.my_queue >= 0) {
      html += '<button class="gw-btn primary" data-act="kick">抢位入场</button>';
      html += '<button class="gw-btn" data-act="leave">离开排队</button>';
    } else {
      var me = state.seats[state.my_seat];
      if (state.phase !== 'playing') {
        var prot = me && me.protected_in > 0;
        html += '<button class="gw-btn primary" data-act="ready"' + (prot ? ' disabled' : '') + '>' +
          (prot ? '保护中 ' + Math.ceil(me.protected_in) + 's' : '准备（10秒保护）') + '</button>';
      } else {
        if (state.turn === state.my_seat + 1) {
          html += '<button class="gw-btn ai" data-act="advice"' + (adviceLoading ? ' disabled' : '') + '>' +
            (adviceLoading ? 'AI 分析中…' : 'AI支援') + '</button>';
        }
        html += '<button class="gw-btn danger" data-act="resign">认输</button>';
      }
      html += '<button class="gw-btn" data-act="leave">离开席位</button>';
    }
    box.innerHTML = html;
    box.querySelectorAll('[data-act]').forEach(function (b) {
      b.addEventListener('click', function () { act(b.getAttribute('data-act')); });
    });
  }

  function renderAdvice() {
    var box = document.getElementById('gw-advice');
    if (!box) return;
    if (!advice) { box.classList.remove('show'); box.innerHTML = ''; return; }
    var seq = advice.board_seq || 0;
    var html = '<div class="gw-advice-h"><span>AI 支援</span><span>第 ' + seq + ' 手</span></div>';
    if (advice.move && advice.move.label) {
      html += '<div class="gw-advice-move">推荐落点：' + advice.move.label + '</div>';
    } else {
      html += '<div class="gw-advice-move">推荐落点：需自行判断</div>';
    }
    if (advice.win_rate) html += '<div class="gw-advice-line"><b>胜率判断：</b>' + advice.win_rate + '</div>';
    if (advice.reason) html += '<div class="gw-advice-line"><b>理由：</b>' + advice.reason + '</div>';
    if (advice.risk) html += '<div class="gw-advice-line"><b>风险提示：</b>' + advice.risk + '</div>';
    if (!advice.win_rate && !advice.reason && advice.text) {
      html += '<div class="gw-advice-line"></div>';
    }
    if (advice.stale) html += '<div class="gw-advice-stale">棋局已变化，请重新点击 AI 支援获取最新建议</div>';
    box.innerHTML = html;
    var plain = box.querySelector('.gw-advice-line:empty');
    if (plain && advice.text) plain.textContent = advice.text;
    box.classList.add('show');
  }

  function updateAdviceState() {
    if (!advice || !state) return;
    if (advice.board_seq !== state.seq) advice.stale = true;
  }

  function requestAdvice() {
    if (adviceLoading) return;
    adviceLoading = true;
    renderActions();
    var box = document.getElementById('gw-advice');
    if (box) {
      box.classList.add('show');
      box.innerHTML = '<div class="gw-advice-h"><span>AI 支援</span></div>' +
        '<div class="gw-advice-line">正在阅读当前棋局…</div>';
    }
    fetch('/api/go/advice', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ uid: uid })
    }).then(function (r) { return r.json(); }).then(function (d) {
      if (!d || !d.ok) {
        toast((d && d.error) || 'AI 支援暂不可用');
        advice = null;
        renderAdvice();
        return;
      }
      advice = d;
      if (state && advice.board_seq !== state.seq) advice.stale = true;
      renderAdvice();
      drawBoard();
    }).catch(function () {
      toast('网络异常');
      advice = null;
      renderAdvice();
    }).then(function () {
      adviceLoading = false;
      renderActions();
    });
  }

  function handleEvents(events) {
    (events || []).forEach(function (e) {
      if (e.kind === 'taunt') {
        var wrap = document.querySelector('.gw-board-wrap');
        if (wrap) {
          var bubble = document.createElement('div');
          bubble.className = 'gw-bubble';
          bubble.textContent = shortName(e.actor) + '：' + e.text;
          wrap.appendChild(bubble);
          setTimeout(function () { if (bubble.parentNode) bubble.parentNode.removeChild(bubble); }, 2600);
        }
        var p = panel();
        if (p) {
          p.classList.remove('gw-shake');
          void p.offsetWidth;
          p.classList.add('gw-shake');
        }
      } else if (e.kind === 'resign_taunt') {
        showResignFx(shortName(e.actor) + '：' + e.text, state.reopen_in || 6);
      } else if (e.kind === 'capture') {
        toast(e.text);
      } else if (e.kind === 'reopen') {
        toast(e.text);
      } else if (e.kind === 'kick') {
        toast('席位变动：' + e.text);
      } else if (e.kind === 'queue') {
        toast('排队席位已满，可发起抢位');
      } else if (e.kind === 'ai_seat' || e.kind === 'ai_error') {
        toast(e.text);
      }
    });
  }

  function render() {
    if (!state) return;
    updateAdviceState();
    var cnt = document.getElementById('gw-count');
    if (cnt) {
      var playing = state.seats.filter(function (s) { return !!s; }).length;
      cnt.textContent = '对战 ' + playing + '/2 · 排队 ' + state.queue.length + '/' + state.queue_max;
    }
    drawBoard();
    renderSeats();
    renderQueue();
    renderStatus();
    renderActions();
    renderAdvice();
  }

  var firstSync = true;

  function sync() {
    var p = panel();
    if (!p || p.classList.contains('hidden')) return;
    fetch('/api/go/state?uid=' + encodeURIComponent(uid) + '&since=' + since)
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (!data || !data.ok) return;
        var oldPhase = state && state.phase;
        state = data;
        since = data.seq || since;
        render();
        if (oldPhase === 'playing' && data.phase === 'finished' && data.reason === 'resign') {
          var last = (data.events || []).filter(function (e) { return e.kind === 'resign_taunt'; }).pop();
          if (last) showResignFx(shortName(last.actor) + '：' + last.text, data.reopen_in || 6);
        }
        if (data.phase === 'waiting' && oldPhase === 'finished') {
          var fx = document.getElementById('gw-fx');
          if (fx) fx.classList.add('hidden');
        }
        if (!firstSync) handleEvents(data.events || []);
        firstSync = false;
      })
      .catch(function () {});
  }

  function post(path, extra) {
    var payload = Object.assign({ uid: uid }, extra || {});
    return fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    }).then(function (r) { return r.json(); }).then(function (data) {
      if (data && data.ok) {
        var changedSeq = state ? state.seq : 0;
        state = data;
        since = data.seq || since;
        render();
        if (data.events && data.events.length > 0) {
          handleEvents(data.events.filter(function (e) { return e.seq > changedSeq; }));
        }
      } else {
        toast((data && data.error) || '操作失败');
        sync();
      }
      return data;
    }).catch(function () { toast('网络异常'); });
  }

  function act(name) {
    if (name === 'ai-seat') {
      var aiIn = state && state.ai_seat >= 0;
      return post('/api/go/ai-seat', { mode: aiIn ? 'leave' : 'join' });
    }
    if (name === 'advice') return requestAdvice();
    if (name === 'join') return post('/api/go/join');
    if (name === 'leave') return post('/api/go/leave');
    if (name === 'ready') return post('/api/go/ready');
    if (name === 'kick') return post('/api/go/kick');
    if (name === 'resign') {
      var input = document.getElementById('gw-taunt-input');
      return post('/api/go/resign', { text: input ? input.value.trim() : '' });
    }
    if (name === 'taunt') {
      var el = document.getElementById('gw-taunt-input');
      var text = el ? el.value.trim() : '';
      if (el) el.value = '';
      return post('/api/go/taunt', { text: text });
    }
  }

  function mount() {
    if (document.getElementById(PANEL_ID)) return;
    if (!document.getElementById(STYLE_ID)) {
      var st = document.createElement('style');
      st.id = STYLE_ID;
      st.textContent = css();
      document.head.appendChild(st);
    }
    var root = document.getElementById(ROOT_ID);
    if (!root) return;
    uid = visitorId();
    root.insertAdjacentHTML('afterbegin',
      '<section class="gw-panel hidden" id="' + PANEL_ID + '" aria-label="围棋对战">' +
        '<div class="gw-head">' +
          '<div class="gw-title">围棋对战 · 19 路</div>' +
          '<div class="gw-count" id="gw-count">对战 0/2 · 排队 0/10</div>' +
          '<button class="gw-close" id="gw-close" title="收起">&times;</button>' +
        '</div>' +
        '<div class="gw-body">' +
          '<div class="gw-board-wrap"><canvas id="gw-board"></canvas></div>' +
          '<div class="gw-side">' +
            '<div class="gw-card" id="gw-seats"></div>' +
            '<div class="gw-card" id="gw-queue"></div>' +
            '<div class="gw-status" id="gw-status">点击进入席位</div>' +
            '<div class="gw-actions" id="gw-actions"></div>' +
            '<div class="gw-advice" id="gw-advice"></div>' +
            '<div class="gw-card gw-taunt">' +
              '<div class="gw-card-h"><span>嘲讽</span></div>' +
              '<div class="gw-taunt-row">' +
                '<input class="gw-input" id="gw-taunt-input" maxlength="40" placeholder="说点什么，留空随机">' +
                '<button class="gw-btn" data-act="taunt">发送</button>' +
              '</div>' +
            '</div>' +
          '</div>' +
        '</div>' +
        '<div id="gw-fx" class="hidden"></div>' +
        '<div id="gw-toast" class="hidden"></div>' +
      '</section>');
    var p = panel();
    p.querySelector('.gw-head').addEventListener('pointerdown', startPanelDrag);
    document.getElementById('gw-close').addEventListener('click', close);
    p.querySelectorAll('[data-act]').forEach(function (b) {
      b.addEventListener('click', function () { act(b.getAttribute('data-act')); });
    });
    document.getElementById('gw-board').addEventListener('click', function (e) {
      if (!state || state.phase !== 'playing' || state.my_seat < 0) return;
      if (state.turn !== state.my_seat + 1) { toast('尚未轮到你'); return; }
      var cv = e.currentTarget;
      var r = cv.getBoundingClientRect();
      var x = Math.round(((e.clientX - r.left) / r.width * CANVAS - PAD) / CELL);
      var y = Math.round(((e.clientY - r.top) / r.height * CANVAS - PAD) / CELL);
      if (x < 0 || x >= SIZE || y < 0 || y >= SIZE) return;
      post('/api/go/move', { x: x, y: y });
    });
    window.addEventListener('resize', function () {
      if (p.classList.contains('hidden')) return;
      positionPanel();
      drawBoard();
    });
    positionPanel();
    drawBoard();
  }

  function toggle() {
    var p = panel();
    if (!p) { mount(); p = panel(); }
    if (!p) return;
    var hidden = p.classList.toggle('hidden');
    if (!hidden) {
      positionPanel();
      since = 0;
      firstSync = true;
      sync();
      clearInterval(timer);
      timer = setInterval(sync, POLL_MS);
    } else {
      clearInterval(timer);
      timer = null;
    }
  }

  function close() {
    var p = panel();
    if (p && !p.classList.contains('hidden')) toggle();
  }
})();
