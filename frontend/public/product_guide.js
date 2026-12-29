/* 商品导购智能体浮层（原生单文件，无依赖；只读调用商品中心导购接口） */
(function () {
  'use strict';
  if (window.ProductGuideWidget) return;
  window.ProductGuideWidget = { mount: mount, toggle: toggle, close: close };

  var PANEL_ID = 'pg-panel';
  var STYLE_ID = 'pg-style';
  var ENTRY_ID = 'pg-entry';
  var POS_KEY = 'pg_panel_pos';
  var VISITOR_KEY = 'cw_visitor_id';
  var busy = false;
  var history = [];
  var contextIds = [];
  var samples = ['推荐一款激光打印机', '随便推荐几款工程车灯', '有没有 24V 的工程车灯？', '第二款和第三款有什么区别'];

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
      return 'v-guide-' + Math.random().toString(36).slice(2, 10);
    }
  }

  function css() {
    return [
      '#' + PANEL_ID + '{position:fixed;pointer-events:auto;z-index:1001;width:min(590px,calc(100vw - 24px));height:min(640px,calc(100vh - 96px));background:#fff;border:1px solid var(--color-border-light,#eff0f1);border-radius:10px;box-shadow:0 8px 24px -8px rgba(0,0,0,.12);display:flex;flex-direction:column;overflow:hidden;transform-origin:bottom right;transition:opacity .18s,transform .18s;font-family:var(--ant-font,-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",Arial,sans-serif);color:#1f2329}',
      '#' + PANEL_ID + '.hidden{opacity:0;transform:scale(.94) translateY(10px);pointer-events:none;visibility:hidden}',
      '.pg-head{padding:12px 16px;border-bottom:1px solid #eff0f1;display:flex;align-items:center;gap:10px;flex:0 0 auto;background:#fafbfc;cursor:move;touch-action:none;user-select:none;-webkit-user-select:none}',
      '.pg-head.pg-dragging{cursor:grabbing}',
      '.pg-title{font-size:15px;font-weight:600;flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
      '.pg-tag{font-size:11px;color:#1f5f8b;background:#eef7fc;border-radius:12px;padding:3px 9px;white-space:nowrap}',
      '.pg-close{border:0;background:transparent;font-size:20px;line-height:1;cursor:pointer;color:#646a73;padding:2px 6px;border-radius:4px}',
      '.pg-close:hover{background:#f2f3f5}',
      '.pg-body{flex:1;min-height:0;overflow-y:auto;overflow-x:hidden;overscroll-behavior:contain;-webkit-overflow-scrolling:touch;padding:14px 16px;background:#f7f8fa;display:flex;flex-direction:column;gap:12px}',
      '.pg-body>*{flex:0 0 auto;min-height:auto}',
      '.pg-row{display:flex;gap:8px}',
      '.pg-row.user{justify-content:flex-end}',
      '.pg-bubble{max-width:86%;padding:9px 12px;border-radius:10px;line-height:1.65;white-space:pre-wrap;word-break:break-word;font-size:13px;background:#fff;border:1px solid #eff0f1;border-top-left-radius:3px}',
      '.pg-row.user .pg-bubble{background:#1f5f8b;color:#fff;border:0;border-top-left-radius:10px;border-top-right-radius:3px}',
      '.pg-bubble.err{background:#fff2f0;border-color:#ffccc7;color:#cb2634}',
      '.pg-think{max-width:92%;flex:0 0 auto;background:#f7f8fa;border:1px solid #eceef1;border-radius:9px;overflow:hidden}',
      '.pg-think summary{cursor:pointer;list-style:none;padding:8px 10px;font-size:12px;color:#646a73;user-select:none;display:flex;align-items:center;gap:6px}',
      '.pg-think summary::-webkit-details-marker{display:none}',
      '.pg-think summary:before{content:"▸";font-size:11px;color:#8f959e;display:inline-block;transition:transform .15s}',
      '.pg-think[open] summary:before{transform:rotate(90deg)}',
      '.pg-think-body{padding:8px 10px 10px;font-size:12px;line-height:1.65;color:#646a73;white-space:pre-wrap;word-break:break-word;max-height:220px;overflow:auto;border-top:1px solid #eff0f1}',
      '.pg-src{max-width:86%;background:#fff;border:1px solid #eff0f1;border-radius:8px;padding:8px 10px;font-size:12px;color:#646a73}',
      '.pg-src summary{cursor:pointer;color:#1f5f8b;user-select:none}',
      '.pg-src-item{padding:7px 0;border-top:1px solid #f0f1f3;line-height:1.55}',
      '.pg-src-item:first-of-type{border-top:0}',
      '.pg-src-name{font-weight:600;color:#1f2329}',
      '.pg-src-meta{color:#8f959e;margin-top:2px}',
      '.pg-prods{display:flex;flex-direction:column;gap:8px;max-width:92%}',
      '.pg-prod{display:flex;gap:10px;background:#fff;border:1px solid #eceef1;border-radius:12px;padding:10px;box-shadow:0 1px 4px rgba(0,0,0,.03);cursor:pointer;transition:border-color .15s,box-shadow .15s}',
      '.pg-prod:hover{border-color:#b9d2e4;box-shadow:0 4px 14px rgba(31,95,139,.10)}',
      '.pg-detail{position:absolute;inset:0;z-index:20;background:rgba(31,35,41,.32);display:flex;align-items:flex-end;justify-content:center;padding:10px}',
      '.pg-detail.hidden{display:none}',
      '.pg-detail-card{width:100%;max-height:90%;background:#fff;border-radius:14px;display:flex;flex-direction:column;overflow:hidden;box-shadow:0 8px 24px rgba(0,0,0,.18)}',
      '.pg-detail-head{display:flex;align-items:center;justify-content:space-between;padding:10px 14px;border-bottom:1px solid #eff0f1;font-size:14px;font-weight:600;flex:0 0 auto}',
      '.pg-detail-body{overflow:auto;padding:12px 14px 14px}',
      '.pg-detail-cover{width:100%;height:128px;border-radius:10px;background:#f7f8fa;display:flex;align-items:center;justify-content:center;overflow:hidden;color:#9aa0a8;font-size:12px}',
      '.pg-detail-cover img{width:100%;height:100%;object-fit:contain;display:block;padding:4px;box-sizing:border-box}',
      '.pg-detail-name{font-size:15px;font-weight:600;line-height:1.45;color:#1f2329;margin:10px 0 3px;word-break:break-word}',
      '.pg-detail-meta{font-size:12px;color:#8f959e;line-height:1.55}',
      '.pg-detail-block{margin-top:10px;font-size:12.5px;line-height:1.6;color:#3c4148}',
      '.pg-detail-label{font-size:12px;font-weight:600;color:#1f2329;margin-bottom:5px}',
      '.pg-spec-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px}',
      '.pg-spec{background:#f7f8fa;border-radius:7px;padding:6px 8px;min-width:0}',
      '.pg-spec-k{display:block;font-size:10.5px;color:#8f959e;line-height:1.35;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}',
      '.pg-spec-v{display:block;font-size:12px;color:#1f2329;line-height:1.45;margin-top:1px;word-break:break-word}',
      '.pg-prod-img{width:80px;height:80px;flex:0 0 auto;border-radius:9px;background:#f7f8fa;border:1px solid #f0f1f3;overflow:hidden;display:flex;align-items:center;justify-content:center;font-size:11px;color:#9aa0a8}',
      '.pg-prod-img img{width:100%;height:100%;object-fit:contain;display:block;padding:2px;box-sizing:border-box}',
      '.pg-prod-main{min-width:0;flex:1;display:flex;flex-direction:column}',
      '.pg-prod-head{display:flex;align-items:flex-start;gap:6px}',
      '.pg-rank{font-size:10px;font-weight:600;color:#1f5f8b;background:#eef7fc;border-radius:5px;padding:1px 6px;flex:0 0 auto;line-height:1.6;margin-top:1px}',
      '.pg-prod-name{font-size:13px;font-weight:600;line-height:1.45;color:#1f2329;word-break:break-word;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}',
      '.pg-prod-meta{font-size:11.5px;color:#8f959e;line-height:1.5;margin-top:3px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}',
      '.pg-chips{display:flex;flex-wrap:wrap;gap:4px;margin-top:6px}',
      '.pg-chip{font-size:11px;color:#646a73;background:#f2f3f5;border-radius:5px;padding:2px 6px;line-height:1.4}',
      '.pg-prod-reason{font-size:11.5px;color:#3c4148;line-height:1.5;margin-top:6px;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}',
      '.pg-prod-foot{display:flex;justify-content:flex-end;align-items:center;margin-top:6px}',
      '.pg-prod-link{font-size:11.5px;color:#1f5f8b;font-weight:500}',
      '.pg-follow{margin-top:12px;padding-top:10px;border-top:1px solid #eff0f1}',
      '.pg-follow-title{font-size:12px;font-weight:600;color:#646a73;margin-bottom:8px}',
      '.pg-follow-chips{display:flex;flex-wrap:wrap;gap:6px}',
      '.pg-follow-chip{border:1px solid #dbe7f1;background:#fff;color:#1f5f8b;border-radius:16px;padding:6px 12px;font-size:12px;line-height:1.35;cursor:pointer;font-family:inherit;transition:background .15s,border-color .15s}',
      '.pg-follow-chip:hover{background:#eef7fc;border-color:#a9c8dc}',
      '.pg-cmp{margin-top:12px;border:1px solid #e3ebf2;border-radius:10px;padding:10px;background:#fafcfe}',
      '.pg-cmp-head{display:flex;align-items:center;justify-content:space-between;font-size:12.5px;font-weight:600;color:#1f2329;margin-bottom:8px}',
      '.pg-cmp-back{border:0;background:transparent;color:#1f5f8b;font-size:12px;cursor:pointer;padding:2px 4px;font-family:inherit}',
      '.pg-cmp-list{display:flex;flex-direction:column;gap:6px}',
      '.pg-cmp-item{display:flex;align-items:center;gap:8px;width:100%;border:1px solid #e6e8eb;background:#fff;border-radius:8px;padding:8px;cursor:pointer;text-align:left;font-family:inherit}',
      '.pg-cmp-item:hover{border-color:#8fb7d4;background:#f4fafe}',
      '.pg-cmp-thumb{width:44px;height:44px;flex:0 0 44px;border-radius:6px;background:#f3f5f7;overflow:hidden;display:flex;align-items:center;justify-content:center;font-size:10px;color:#9aa0a8}',
      '.pg-cmp-thumb img{width:100%;height:100%;object-fit:contain;display:block;padding:2px;box-sizing:border-box}',
      '.pg-cmp-main{min-width:0;flex:1}',
      '.pg-cmp-name{font-size:12.5px;font-weight:600;color:#1f2329;line-height:1.45;word-break:break-word}',
      '.pg-cmp-meta{font-size:11px;color:#646a73;margin-top:2px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}',
      '.pg-samples{display:flex;flex-wrap:wrap;gap:6px;margin-top:2px}',
      '.pg-sample{border:1px solid #d6e4f0;background:#fff;color:#1f5f8b;border-radius:14px;padding:5px 10px;font-size:12px;cursor:pointer}',
      '.pg-sample:hover{background:#eef7fc}',
      '.pg-wait{color:#8f959e}',
      '.pg-foot{flex:0 0 auto;border-top:1px solid #eff0f1;background:#fff;padding:10px 14px 12px}',
      '.pg-input-row{display:flex;gap:8px;align-items:flex-end}',
      '.pg-input{flex:1;min-width:0;border:1px solid #dee0e3;border-radius:8px;padding:9px 11px;font-size:13px;outline:none;font-family:inherit;color:#1f2329;resize:none;min-height:40px;max-height:110px;line-height:1.5}',
      '.pg-input:focus{border-color:#1f5f8b;box-shadow:0 0 0 2px rgba(31,95,139,.10)}',
      '.pg-send{border:0;border-radius:7px;padding:9px 15px;font-size:13px;font-weight:500;cursor:pointer;background:#1f5f8b;color:#fff;white-space:nowrap}',
      '.pg-send:hover{background:#184b6e}',
      '.pg-send:disabled{opacity:.55;cursor:not-allowed}',
      '.pg-hint{font-size:11px;color:#8f959e;line-height:1.5;margin-top:6px}',
      '.pg-toast{position:absolute;left:50%;bottom:16px;transform:translateX(-50%);background:rgba(31,35,41,.84);color:#fff;padding:6px 12px;border-radius:6px;font-size:12px;z-index:7;pointer-events:none;white-space:nowrap;display:none}',
      '.pg-toast.show{display:block}',
      '.pg-fab{background:rgba(31,95,139,.74)!important}',
      '.pg-fab:hover{background:rgba(24,75,110,.92)!important}'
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
    var pw = p.offsetWidth || 590;
    var ph = p.offsetHeight || 600;
    var left = (r.right - pw < 8) ? r.left : (r.right - pw);
    var top = (r.top - ph - 14 < 8) ? (r.bottom + 14) : (r.top - ph - 14);
    p.style.left = Math.max(8, Math.min(left, window.innerWidth - pw - 8)) + 'px';
    p.style.top = Math.max(8, Math.min(top, window.innerHeight - ph - 8)) + 'px';
    p.style.right = 'auto';
    p.style.bottom = 'auto';
    p.style.transformOrigin = ((r.top - ph - 14 < 8) ? 'top' : 'bottom') + ' ' + ((r.right - pw < 8) ? 'left' : 'right');
  }

  function toast(text) {
    var box = document.getElementById('pg-toast');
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

  function scrollBottom() {
    var body = document.getElementById('pg-body');
    if (body) body.scrollTop = body.scrollHeight;
  }

  function addMsg(role, text, kind) {
    var body = document.getElementById('pg-body');
    if (!body) return null;
    var row = document.createElement('div');
    row.className = 'pg-row ' + role;
    var bubble = document.createElement('div');
    bubble.className = 'pg-bubble' + (kind ? ' ' + kind : '');
    bubble.textContent = text || '';
    row.appendChild(bubble);
    body.appendChild(row);
    scrollBottom();
    return row;
  }

  function addThinking(text, ms) {
    var body = document.getElementById('pg-body');
    if (!body || !text) return null;
    var details = document.createElement('details');
    details.className = 'pg-think';
    var summary = document.createElement('summary');
    var sec = Math.max(1, Math.round((ms || 0) / 1000));
    summary.textContent = '已深度思考（用时 ' + sec + ' 秒）';
    var box = document.createElement('div');
    box.className = 'pg-think-body';
    box.textContent = text;
    details.appendChild(summary);
    details.appendChild(box);
    body.appendChild(details);
    scrollBottom();
    return details;
  }

  function openDetail(p, products) {
    var box = document.getElementById('pg-detail');
    var body = document.getElementById('pg-detail-body');
    if (!p || !box || !body) return;
    body.innerHTML = '';
    var cover = document.createElement('div');
    cover.className = 'pg-detail-cover';
    var url = String(p.imageUrl || p.image || '').trim();
    if (url) {
      var img = document.createElement('img');
      img.alt = p.name || '商品图片';
      img.src = url;
      img.addEventListener('error', function () { cover.textContent = '暂无图片'; });
      cover.appendChild(img);
    } else {
      cover.textContent = '暂无图片';
    }
    body.appendChild(cover);
    var name = document.createElement('div');
    name.className = 'pg-detail-name';
    name.textContent = productName(p);
    body.appendChild(name);
    if (p.category) {
      var cat = document.createElement('div');
      cat.className = 'pg-detail-meta';
      cat.textContent = p.category;
      body.appendChild(cat);
    }
    var attrs = (p.attrs || []).filter(function (a) { return a && a.name && a.value; });
    if (attrs.length) {
      var attrBlock = document.createElement('div');
      attrBlock.className = 'pg-detail-block';
      var al = document.createElement('div');
      al.className = 'pg-detail-label';
      al.textContent = '商品属性';
      attrBlock.appendChild(al);
      var specs = document.createElement('div');
      specs.className = 'pg-spec-grid';
      attrs.forEach(function (a) {
        var item = document.createElement('div');
        item.className = 'pg-spec';
        var k = document.createElement('span');
        k.className = 'pg-spec-k';
        k.textContent = a.name;
        var v = document.createElement('span');
        v.className = 'pg-spec-v';
        v.textContent = a.value;
        item.appendChild(k);
        item.appendChild(v);
        specs.appendChild(item);
      });
      attrBlock.appendChild(specs);
      body.appendChild(attrBlock);
    }
    [['推荐理由', p.reason], ['适合场景', p.suitable], ['注意事项', p.note]].forEach(function (pair) {
      if (!pair[1]) return;
      var block = document.createElement('div');
      block.className = 'pg-detail-block';
      var label = document.createElement('div');
      label.className = 'pg-detail-label';
      label.textContent = pair[0];
      var text = document.createElement('div');
      text.textContent = pair[1];
      block.appendChild(label);
      block.appendChild(text);
      body.appendChild(block);
    });
    var followLabel = productName(p);
    var related = (products || []).filter(function (x) { return x && x.id && x.id !== p.id; });
    var follow = document.createElement('div');
    follow.className = 'pg-follow';
    var ftitle = document.createElement('div');
    ftitle.className = 'pg-follow-title';
    ftitle.textContent = '继续了解这款';
    follow.appendChild(ftitle);
    var chips = document.createElement('div');
    chips.className = 'pg-follow-chips';
    function addOption(title, handler) {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'pg-follow-chip';
      btn.textContent = title;
      btn.addEventListener('click', handler);
      chips.appendChild(btn);
    }
    addOption('适合场景', function () {
      askFollow('「' + followLabel + '」适合什么场景？', [p.id]);
    });
    addOption('优缺点', function () {
      askFollow('「' + followLabel + '」有什么优缺点？', [p.id]);
    });
    addOption('同类替代', function () {
      askFollow('除了「' + followLabel + '」，还有哪些同类商品可以考虑？', [p.id]);
    });
    if (related.length) {
      addOption('对比另一款', function () {
        showComparePicker(p, related);
      });
    }
    follow.appendChild(chips);
    body.appendChild(follow);
    box.classList.remove('hidden');
  }

  function showComparePicker(p, related) {
    var body = document.getElementById('pg-detail-body');
    if (!body) return;
    var old = document.getElementById('pg-cmp-box');
    if (old) old.parentNode.removeChild(old);
    var box = document.createElement('div');
    box.id = 'pg-cmp-box';
    box.className = 'pg-cmp';
    var head = document.createElement('div');
    head.className = 'pg-cmp-head';
    var title = document.createElement('span');
    title.textContent = '选择要对比的另一款';
    var back = document.createElement('button');
    back.type = 'button';
    back.className = 'pg-cmp-back';
    back.textContent = '收起';
    back.addEventListener('click', function () { box.parentNode && box.parentNode.removeChild(box); });
    head.appendChild(title);
    head.appendChild(back);
    box.appendChild(head);
    var list = document.createElement('div');
    list.className = 'pg-cmp-list';
    var labelA = productName(p);
    related.forEach(function (o) {
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'pg-cmp-item';
      var thumb = document.createElement('div');
      thumb.className = 'pg-cmp-thumb';
      var url = String(o.imageUrl || o.image || '').trim();
      if (url) {
        var im = document.createElement('img');
        im.alt = o.name || '商品图片';
        im.src = url;
        im.addEventListener('error', function () { thumb.textContent = '暂无图片'; });
        thumb.appendChild(im);
      } else {
        thumb.textContent = '暂无图片';
      }
      var main = document.createElement('div');
      main.className = 'pg-cmp-main';
      var nm = document.createElement('div');
      nm.className = 'pg-cmp-name';
      nm.textContent = (o.rank ? 'TOP ' + o.rank + ' · ' : '') + productName(o);
      var meta = document.createElement('div');
      meta.className = 'pg-cmp-meta';
      var attrs = (o.attrs || []).filter(function (a) { return a && a.name && a.value; }).slice(0, 2).map(function (a) { return a.name + ' ' + a.value; }).join(' · ');
      meta.textContent = attrs || (o.category || '点击与当前款对比');
      main.appendChild(nm);
      main.appendChild(meta);
      btn.appendChild(thumb);
      btn.appendChild(main);
      btn.addEventListener('click', function () {
        var labelB = productName(o);
        askFollow('对比「' + labelA + '」和「' + labelB + '」的区别', [p.id, o.id]);
      });
      list.appendChild(btn);
    });
    box.appendChild(list);
    body.appendChild(box);
    if (box.scrollIntoView) box.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }

  function askFollow(text, focusIds) {
    closeDetail();
    sendText(text, focusIds);
  }

  function closeDetail() {
    var box = document.getElementById('pg-detail');
    if (box) box.classList.add('hidden');
  }

  function productName(p) {
    var name = String((p && p.name) || '').trim();
    var brand = String((p && p.brand) || '').trim();
    if (!name) return brand || '未命名商品';
    if (!brand) return name;
    return name.toLowerCase().indexOf(brand.toLowerCase()) === 0 ? name : brand + ' ' + name;
  }

  function addProducts(products) {
    var body = document.getElementById('pg-body');
    if (!body || !products || !products.length) return;
    var box = document.createElement('div');
    box.className = 'pg-prods';
    products.forEach(function (p, i) {
      var card = document.createElement('div');
      card.className = 'pg-prod';
      var imgBox = document.createElement('div');
      imgBox.className = 'pg-prod-img';
      var url = String(p.imageUrl || p.image || '').trim();
      if (url) {
        var img = document.createElement('img');
        img.alt = p.name || '商品图片';
        img.loading = 'lazy';
        img.src = url;
        img.addEventListener('error', function () {
          imgBox.textContent = '暂无图片';
        });
        imgBox.appendChild(img);
      } else {
        imgBox.textContent = '暂无图片';
      }
      var main = document.createElement('div');
      main.className = 'pg-prod-main';
      var head = document.createElement('div');
      head.className = 'pg-prod-head';
      var rank = document.createElement('span');
      rank.className = 'pg-rank';
      rank.textContent = 'TOP ' + (p.rank || i + 1);
      var name = document.createElement('span');
      name.className = 'pg-prod-name';
      name.textContent = productName(p);
      head.appendChild(rank);
      head.appendChild(name);
      main.appendChild(head);
      if (p.category) {
        var cat = document.createElement('div');
        cat.className = 'pg-prod-meta';
        cat.textContent = p.category;
        main.appendChild(cat);
      }
      var attrs = (p.attrs || []).filter(function (a) { return a && a.name && a.value; }).slice(0, 3);
      if (attrs.length) {
        var chips = document.createElement('div');
        chips.className = 'pg-chips';
        attrs.forEach(function (a) {
          var chip = document.createElement('span');
          chip.className = 'pg-chip';
          chip.textContent = a.name + ' ' + a.value;
          chips.appendChild(chip);
        });
        main.appendChild(chips);
      }
      if (p.reason) {
        var reason = document.createElement('div');
        reason.className = 'pg-prod-reason';
        reason.textContent = '推荐：' + p.reason;
        main.appendChild(reason);
      }
      var foot = document.createElement('div');
      foot.className = 'pg-prod-foot';
      var link = document.createElement('span');
      link.className = 'pg-prod-link';
      link.textContent = '查看详情 →';
      foot.appendChild(link);
      main.appendChild(foot);
      card.addEventListener('click', function () { openDetail(p, products); });
      card.setAttribute('role', 'button');
      card.setAttribute('tabindex', '0');
      card.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openDetail(p, products); }
      });
      card.appendChild(imgBox);
      card.appendChild(main);
      box.appendChild(card);
    });
    body.appendChild(box);
    scrollBottom();
  }

  function renderSamples() {
    var box = document.getElementById('pg-samples');
    if (!box) return;
    box.innerHTML = '';
    samples.forEach(function (text) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'pg-sample';
      b.textContent = text;
      b.addEventListener('click', function () {
        var input = document.getElementById('pg-input');
        input.value = text;
        send();
      });
      box.appendChild(b);
    });
  }

  function send() {
    if (busy) return;
    var input = document.getElementById('pg-input');
    var text = String(input.value || '').trim();
    if (!text) { toast('请输入导购需求'); return; }
    sendText(text);
  }

  function sendText(text, focusIds) {
    if (busy) return;
    text = String(text || '').trim();
    if (!text) return;
    busy = true;
    var input = document.getElementById('pg-input');
    var btn = document.getElementById('pg-send');
    if (btn) btn.disabled = true;
    if (input) input.value = '';
    addMsg('user', text);
    closeDetail();
    var samplesBox = document.getElementById('pg-samples');
    if (samplesBox) samplesBox.style.display = 'none';
    var wait = addMsg('bot', '正在深度思考并筛选商品…', 'pg-wait');
    var waitBubble = wait ? wait.querySelector('.pg-bubble') : null;
    var startedAt = Date.now();
    var payload = {
      message: text,
      history: history.slice(-8),
      context_ids: contextIds
    };
    if (focusIds && focusIds.length) payload.focus_ids = focusIds.slice(0, 5);
    api('/api/products/guide/chat', payload).then(function (res) {
      var d = res.data || {};
      if (wait && wait.parentNode) wait.parentNode.removeChild(wait);
      if (!d.ok) {
        addMsg('bot', d.error || ('请求失败（' + res.status + '）'), 'err');
        return;
      }
      if (d.thinking) {
        addThinking(d.thinking, d.thinking_ms || (Date.now() - startedAt));
      }
      addMsg('bot', d.reply || '暂时没有可展示的回复');
      if (d.products && d.products.length && (d.type === 'recommend' || d.type === 'compare')) {
        addProducts(d.products);
      }
      history.push({ role: 'user', content: text });
      history.push({ role: 'assistant', content: d.reply || '' });
      if (history.length > 12) history = history.slice(-12);
      contextIds = Array.isArray(d.context_ids) ? d.context_ids : [];
      if (d.model_note) toast(d.model_note);
    }).catch(function (e) {
      if (wait && wait.parentNode) wait.parentNode.removeChild(wait);
      addMsg('bot', '请求失败：' + (e && e.message ? e.message : '网络异常'), 'err');
    }).then(function () {
      busy = false;
      if (btn) btn.disabled = false;
      if (input) input.focus();
    });
  }

  function startDrag(e) {
    if (e.target.closest('button')) return;
    var p = panel();
    if (!p) return;
    var rect = p.getBoundingClientRect();
    var sx = e.clientX, sy = e.clientY, ox = rect.left, oy = rect.top;
    var head = p.querySelector('.pg-head');
    head.classList.add('pg-dragging');
    var move = function (ev) {
      p.style.left = Math.max(8, Math.min(ox + ev.clientX - sx, window.innerWidth - p.offsetWidth - 8)) + 'px';
      p.style.top = Math.max(8, Math.min(oy + ev.clientY - sy, window.innerHeight - p.offsetHeight - 8)) + 'px';
      p.style.right = 'auto';
      p.style.bottom = 'auto';
    };
    var up = function () {
      head.classList.remove('pg-dragging');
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
    p.setAttribute('aria-label', '商品导购智能体');
    p.dataset.gwManualPos = '1';
    p.innerHTML =
      '<div class="pg-head">' +
        '<div class="pg-title">商品导购智能体</div>' +
        '<span class="pg-tag">选品助手</span>' +
        '<button class="pg-close" id="pg-close" title="收起">&times;</button>' +
      '</div>' +
      '<div class="pg-body" id="pg-body">' +
        '<div class="pg-row bot"><div class="pg-bubble">你好，我是商品导购智能体。告诉我品类、品牌、用途或关键属性，我从商品库帮你筛选合适商品；也可以说“随便推荐几款”。</div></div>' +
        '<div class="pg-samples" id="pg-samples"></div>' +
      '</div>' +
      '<div class="pg-foot">' +
        '<div class="pg-input-row">' +
          '<textarea class="pg-input" id="pg-input" rows="1" placeholder="描述你的选品需求，例如：推荐一款 24V 工程车灯" maxlength="1000"></textarea>' +
          '<button class="pg-send" id="pg-send" type="button">发送</button>' +
        '</div>' +
      '</div>' +
      '<div class="pg-toast" id="pg-toast"></div>' +
      '<div class="pg-detail hidden" id="pg-detail" role="dialog" aria-modal="true" aria-label="商品详情">' +
        '<div class="pg-detail-card">' +
          '<div class="pg-detail-head"><span>商品详情</span><button class="pg-close" id="pg-detail-close" type="button" title="关闭">&times;</button></div>' +
          '<div class="pg-detail-body" id="pg-detail-body"></div>' +
                  '</div>' +
      '</div>';
    document.body.appendChild(p);
    document.getElementById('pg-detail-close').addEventListener('click', closeDetail);
    document.getElementById('pg-detail').addEventListener('click', function (e) {
      if (e.target === this) closeDetail();
    });
    document.getElementById('pg-close').addEventListener('click', close);
    document.getElementById('pg-send').addEventListener('click', send);
    document.getElementById('pg-input').addEventListener('keydown', function (e) {
      if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); }
    });
    p.querySelector('.pg-head').addEventListener('pointerdown', startDrag);
    window.addEventListener('resize', function () {
      if (!p.classList.contains('hidden')) anchor();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && !p.classList.contains('hidden')) close();
    });
    renderSamples();
    anchor();
  }

  function toggle() {
    var p = panel();
    if (!p) { mount(); p = panel(); }
    if (!p) return;
    var hidden = p.classList.toggle('hidden');
    if (!hidden) {
      anchor();
      var input = document.getElementById('pg-input');
      if (input) input.focus();
    }
  }

  function close() {
    closeDetail();
    var p = panel();
    if (p) p.classList.add('hidden');
  }
})();