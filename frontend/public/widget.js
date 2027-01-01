/* 悬浮客服组件（原生 JS，无依赖） */
(function () {
  'use strict';
  if (window.ChatWidget) return;
  window.ChatWidget = { mount: mount, anchorPanel: anchorPanel, close: close, playMood: playLauncherMood };

  var STYLE_ID = 'cw-style';
  var ROOT_ID = 'chat-widget-root';
  var SIZE_KEY = 'cw_panel_size';
  var POS_KEY = 'cw_widget_pos';
  var POS_KEY_GO = 'gw_widget_pos';
  var POS_KEY_VE = 've_widget_pos';
  var POS_KEY_SA = 'sa_widget_pos';
  var POS_KEY_PG = 'pg_widget_pos';
  var POS_KEY_PA = 'pa_widget_pos';
  var LAUNCHER_KEY = 'ai_launcher_pos';
  var customSkin = null;
  var PET_ATLAS = { url: '/pets/nailong/spritesheet.webp', cols: 8, rows: 11, cw: 192, ch: 208, frames: [7, 8, 8, 4, 5, 8, 6, 6, 6, 8, 8], durs: [210, 92, 92, 140, 122, 190, 205, 96, 190, 150, 150] };
  var petAtlasReady = false;
  var petAtlasImg = null;
  var petAtlasRaf = 0;
  var petAtlasLastKey = '';
  var petAtlasLook = -1;
  var petAtlasTrack = { row: 0, loop: true, hold: -1, startedAt: 0 };
  var petLastAutoAction = '';
  var petWatchLook = 0;
  var petWatchLastAt = 0;
  var petLastWatchBubbleAt = 0;
  var petPendingWatchEl = null;
  var petPendingWatchTimer = null;
  var launcherMoodTimer = null;
  var petBubbleTimer = null;
  var petHoverTimer = null;
  var petHovered = false;
  var petPointerRaf = 0;
  var petPointerX = 0;
  var petPointerY = 0;
  var petLastBubbleAt = 0;
  var petLastInteractAt = 0;
  var petIdleTimer = null;
  var petActionTimer = null;
  var petFxTimer = null;
  var petWalkRaf = 0;
  var petThrowRaf = 0;
  var petActiveAction = '';
  var PANEL_POS_KEY = 'cw_panel_pos';
  var DRAFT_KEY = 'cw_input_draft';
  var MIN_W = 300, MIN_H = 360;
  var history = [];
  var busy = false;
  var suppressClick = { chat: false, go: false, video_extract: false, stock: false, product_guide: false, product_audit: false };
  var botName = '客服';
  var welcome = '你好，有什么可以帮你？';
  var pendingFiles = [];
  var recognition = null;
  var inputSource = 'text';
  var stopTyping = false;
  var abortCtrl = null;
  var voiceMode = false;
  var voicePending = '';
  var voiceTimer = null;
  var voiceRestartTimer = null;
  var voiceStarting = false;
  var speaking = false;
  var speakSeq = 0;

  function css() {
    return [
      '#' + ROOT_ID + ' *{box-sizing:border-box;font-family:var(--ant-font,-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",Arial,sans-serif)}',
      '#' + ROOT_ID + '{position:fixed;inset:0;z-index:1000;pointer-events:none}',
      '.cw-entry{position:fixed;right:24px;bottom:24px;pointer-events:none!important;touch-action:none;visibility:hidden!important;opacity:0!important;width:52px;height:52px;will-change:transform}',
      '#cw-entry,#gw-entry,#ve-entry,#sa-entry,#pg-entry,#pa-entry{right:24px;bottom:24px}',
      '.cw-panel{--cw-h:520px;width:360px;height:520px;max-width:calc(100vw - 32px);max-height:calc(100vh - 96px);background:#fff;border:1px solid var(--color-border-light,#eff0f1);border-radius:10px;overflow:hidden;box-shadow:0 8px 24px -8px rgba(0,0,0,.10);display:flex;flex-direction:column;position:fixed;pointer-events:auto;transform-origin:bottom right;transition:opacity .18s,transform .18s}',
      '.cw-panel.hidden{opacity:0;transform:scale(.92) translateY(10px);pointer-events:none;visibility:hidden}',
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
      '.cw-head{padding:13px 16px;background:#fff;color:var(--color-text,#1f2329);display:flex;align-items:center;gap:10px;flex:0 0 auto;border-bottom:1px solid var(--color-border-light,#eff0f1);cursor:move;touch-action:none;user-select:none;-webkit-user-select:none}',
      '.cw-head.cw-dragging{cursor:grabbing}',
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
      '.cw-send.stop{background:var(--color-text-secondary,#646a73)}',
      '.cw-send.stop:hover{background:var(--color-text,#1f2329)}',
      '.cw-foot{flex-wrap:wrap;gap:8px}',
      '.cw-tools{display:flex;gap:4px;flex:0 0 auto;align-items:center}',
      '.cw-tool{border:1px solid var(--color-border,#dee0e3);background:#fff;color:var(--color-text-secondary,#646a73);border-radius:6px;width:34px;height:34px;padding:0;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;transition:background .15s,color .15s,border-color .15s}',
      '.cw-tool:hover:not(:disabled){background:var(--color-bg-layout,#f5f6f7);color:var(--color-primary,#3370ff);border-color:var(--color-primary,#3370ff)}',
      '.cw-tool:disabled{opacity:.45;cursor:not-allowed}',
      '.cw-tool.rec{background:var(--color-danger,#f54a45);border-color:var(--color-danger,#f54a45);color:#fff;animation:cwRec 1.2s infinite ease-in-out}',
      '@keyframes cwRec{0%,100%{box-shadow:0 0 0 0 rgba(245,74,69,.4)}50%{box-shadow:0 0 0 5px rgba(245,74,69,0)}}',
      '.cw-tool svg{width:17px;height:17px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}',
      '.cw-tip{width:100%;font-size:11.5px;color:var(--color-text-tertiary,#8f959e);display:none;line-height:1.5}',
      '.cw-tip.show{display:block}',
      '.cw-draft-atts{width:100%;display:none;flex-wrap:wrap;gap:6px}',
      '.cw-draft-atts.show{display:flex}',
      '.cw-draft-att{display:inline-flex;align-items:center;gap:6px;max-width:100%;padding:4px 7px;border:1px solid var(--color-border,#dee0e3);border-radius:5px;background:var(--color-bg-layout,#f5f6f7);font-size:11.5px;color:var(--color-text,#1f2329)}',
      '.cw-draft-att span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:170px}',
      '.cw-draft-att em{font-style:normal;color:var(--color-text-tertiary,#8f959e);flex:0 0 auto}',
      '.cw-draft-att b{border:0;background:transparent;cursor:pointer;color:var(--color-text-tertiary,#8f959e);font-size:14px;line-height:1;padding:0 2px}',
      '.cw-draft-att b:hover{color:var(--color-danger,#f54a45)}',
      '.cw-atts{display:flex;flex-direction:column;gap:6px;margin-top:6px;max-width:82%}',
      '.cw-row.user .cw-atts{align-items:flex-end}',
      '.cw-att-img{display:block;max-width:210px;max-height:180px;border-radius:7px;cursor:zoom-in;border:1px solid var(--color-border-light,#eff0f1)}',
      '.cw-att-video{max-width:230px;max-height:190px;border-radius:7px;display:block;background:#000}',
      '.cw-att-pdf{width:230px;height:170px;border:1px solid var(--color-border,#dee0e3);border-radius:7px;background:#fff}',
      '.cw-att-wrap{position:relative;display:inline-block}',
      '.cw-att-zoom{position:absolute;right:5px;top:5px;border:0;border-radius:4px;padding:2px 6px;font-size:11px;background:rgba(0,0,0,.55);color:#fff;cursor:pointer}',
      '.cw-att-file{display:flex;align-items:center;gap:9px;min-width:190px;max-width:240px;padding:8px 10px;border:1px solid var(--color-border,#dee0e3);border-radius:7px;background:#fff;text-decoration:none;color:var(--color-text,#1f2329)}',
      '.cw-att-file:hover{border-color:var(--color-primary,#3370ff)}',
      '.cw-att-ico{flex:0 0 auto;width:28px;height:30px;border-radius:4px;background:var(--color-primary-bg,rgba(51,112,255,.1));color:var(--color-primary,#3370ff);font-size:10px;font-weight:700;display:flex;align-items:center;justify-content:center}',
      '.cw-att-meta{min-width:0;flex:1}',
      '.cw-att-name{font-size:12px;font-weight:500;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
      '.cw-att-size{font-size:11px;color:var(--color-text-tertiary,#8f959e);margin-top:2px}',
      '.cw-lightbox{position:fixed;inset:0;z-index:1100;background:rgba(0,0,0,.72);display:none;align-items:center;justify-content:center;padding:24px}',
      '.cw-lightbox.show{display:flex}',
      '.cw-lightbox img,.cw-lightbox iframe{max-width:92vw;max-height:88vh;border:0;border-radius:6px;background:#fff}',
      '.cw-lightbox-close{position:absolute;right:20px;top:16px;border:0;background:rgba(255,255,255,.18);color:#fff;width:34px;height:34px;border-radius:50%;font-size:20px;line-height:1;cursor:pointer}',
      '.gw-fab{background:rgba(24,92,64,.72)!important}',
      '.gw-fab:hover{background:rgba(24,92,64,.9)!important}',
      '.ve-fab{background:rgba(24,72,108,.72)!important}',
      '.ve-fab:hover{background:rgba(24,72,108,.9)!important}',
      '.sa-fab{background:rgba(126,42,48,.72)!important}',
      '.sa-fab:hover{background:rgba(126,42,48,.9)!important}',
      '.pg-fab{background:rgba(31,95,139,.74)!important}',
      '.pg-fab:hover{background:rgba(24,75,110,.92)!important}',
      '.pa-fab{background:rgba(15,110,86,.76)!important}',
      '.pa-fab:hover{background:rgba(12,86,67,.92)!important}',
      '.cw-entry.off{display:none!important}',
      '.cw-fab{width:52px;height:52px;border-radius:50%;background:rgba(0,0,0,.38);border:1px solid rgba(255,255,255,.55);cursor:grab;touch-action:none;box-shadow:0 6px 16px -8px rgba(0,0,0,.32);display:flex;align-items:center;justify-content:center;position:relative;color:#fff;backdrop-filter:blur(4px);-webkit-backdrop-filter:blur(4px);transition:background .18s,transform .18s}',
      '.cw-entry.cw-dragging,.cw-entry.cw-dragging .cw-fab{cursor:grabbing}',
      '.cw-fab:hover{background:rgba(0,0,0,.55)}',
      '.cw-fab:active{transform:scale(.94)}',
      '.cw-fab svg{width:24px;height:24px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}',
      '.ai-launcher{position:fixed;right:20px;bottom:20px;width:60px;height:60px;pointer-events:auto;touch-action:none;z-index:30;will-change:transform}',
      '.ai-launcher.has-skin{right:14px;bottom:0;width:112px;height:128px}',
      '.ai-launcher.off{display:none!important}',
      '.ai-core{position:absolute;inset:0;border:0;border-radius:50%;cursor:grab;padding:0;background:radial-gradient(circle at 32% 28%,#7dd3fc 0%,#3b82f6 32%,#4f46e5 64%,#1e1b4b 100%);box-shadow:0 0 0 1px rgba(125,211,252,.55),0 8px 26px rgba(59,130,246,.5),inset 0 1px 2px rgba(255,255,255,.6);display:flex;align-items:center;justify-content:center;color:#fff;transition:transform .25s cubic-bezier(.34,1.56,.64,1),box-shadow .25s}',
      '.ai-core:hover{transform:scale(1.07);box-shadow:0 0 0 1px rgba(125,211,252,.85),0 10px 32px rgba(59,130,246,.7)}',
      '.ai-core:active{transform:scale(.94)}',
      '.ai-launcher.cw-dragging .ai-core{cursor:grabbing;transform:scale(.92)}',
      '.ai-core::before{content:"";position:absolute;inset:-5px;border-radius:50%;background:conic-gradient(from 0deg,transparent 0deg,rgba(56,189,248,.9) 80deg,rgba(168,85,247,.9) 160deg,transparent 240deg);filter:blur(5px);opacity:.75;z-index:-1;animation:aiSpin 3.2s linear infinite;pointer-events:none}',
      '.ai-core::after{content:"";position:absolute;inset:0;border-radius:50%;border:1px solid rgba(255,255,255,.45);box-shadow:inset 0 0 12px rgba(255,255,255,.25);pointer-events:none;z-index:3}',
      '.ai-skin-wrap{position:absolute;inset:0;border-radius:0;overflow:visible;pointer-events:none;z-index:1;transform:translate3d(var(--ai-skin-px,0px),var(--ai-skin-py,0px),0) rotate(var(--ai-skin-tilt,0deg)) scale(var(--ai-skin-scale,1));transition:transform .18s ease-out;background:transparent}',
      '.ai-skin-img{display:none;width:100%;height:100%;object-fit:contain;object-position:center bottom;user-select:none;-webkit-user-drag:none;pointer-events:none;transform-origin:50% 82%;animation:aiSkinIdle 3.4s ease-in-out infinite;will-change:transform;filter:drop-shadow(0 5px 5px rgba(15,23,42,.16))}',
      '.ai-launcher.has-skin .ai-skin-img{display:block}',
      '.ai-launcher.has-skin .ai-skin-img.ai-pet-canvas{display:none}',
      '.ai-launcher.has-skin.has-atlas .ai-skin-img.ai-pet-canvas{display:block}',
      '.ai-launcher.has-atlas #ai-skin-img{display:none!important}',
      '.ai-launcher.has-skin .ai-core>svg{display:none}',
      '.ai-launcher.has-skin .ai-core{background:transparent!important;box-shadow:none!important;border-radius:18px;overflow:visible;cursor:grab;padding:0}',
      '.ai-launcher.has-skin .ai-core:hover{transform:scale(1.035);box-shadow:none!important}',
      '.ai-launcher.has-skin .ai-core:active{transform:scale(.96)}',
      '.ai-launcher.has-skin.pet-near .ai-core{box-shadow:none!important}',
      '.ai-launcher.has-skin .ai-core:focus-visible{outline:2px solid #60a5fa;outline-offset:4px}',
      '.ai-launcher.has-skin .ai-core::before,.ai-launcher.has-skin .ai-core::after{display:none!important}',
      '.ai-launcher.has-skin .ai-pet-shadow{bottom:-2px;width:74px;height:11px;margin-left:-37px;opacity:.55}',
      '.ai-launcher.has-skin .ai-status{bottom:calc(100% - 4px)}',
      '.ai-launcher.has-skin .ai-pet-bubble{bottom:calc(100% - 2px)}',
      '.ai-launcher.has-skin .ai-pet-bubble.below{bottom:auto;top:calc(100% + 2px)}',
      '.ai-launcher.has-skin .ai-pet-fx{top:44%}',
      '.ai-launcher.open .ai-skin-img{animation:aiSkinOpen .5s cubic-bezier(.34,1.56,.64,1)}',
      '.ai-launcher.cw-dragging .ai-skin-img{animation:none}',
      '.ai-launcher.ai-mood-hop .ai-skin-img{animation:aiSkinHop .62s cubic-bezier(.34,1.56,.64,1)}',
      '.ai-launcher.ai-mood-wiggle .ai-skin-img{animation:aiSkinWiggle .55s ease-in-out}',
      '.ai-launcher.ai-mood-think .ai-skin-img{animation:aiSkinThink .9s ease-in-out}',
      '.ai-launcher.ai-mood-pet .ai-skin-img{animation:aiSkinPet .9s cubic-bezier(.34,1.56,.64,1)}',
      '.ai-launcher.ai-mood-drop .ai-skin-img{animation:aiSkinDrop .72s cubic-bezier(.34,1.56,.64,1)}',
      '.ai-pet-shadow{position:absolute;left:50%;bottom:-9px;width:40px;height:10px;margin-left:-20px;border-radius:50%;background:radial-gradient(ellipse at center,rgba(15,23,42,.34),rgba(15,23,42,0) 72%);opacity:0;pointer-events:none;z-index:0;transition:opacity .2s,transform .25s}',
      '.ai-launcher.has-skin .ai-pet-shadow{opacity:.85;animation:aiPetShadow 3.4s ease-in-out infinite}',
      '.ai-launcher.has-skin.cw-dragging .ai-pet-shadow{opacity:.35;transform:scale(.7);animation:none}',
      '.ai-launcher.ai-mood-hop .ai-pet-shadow,.ai-launcher.ai-mood-pet .ai-pet-shadow,.ai-launcher.ai-mood-drop .ai-pet-shadow{animation:aiPetShadowJump .62s ease-out}',
      '.ai-pet-bubble{position:absolute;left:50%;bottom:72px;transform:translate(-50%,6px) scale(.9);max-width:150px;padding:6px 10px;border-radius:12px;background:#fff;color:#1f2937;border:1px solid rgba(148,163,184,.28);box-shadow:0 8px 22px rgba(15,23,42,.18);font-size:12px;line-height:1.35;font-weight:600;white-space:nowrap;pointer-events:none;opacity:0;z-index:8;transition:opacity .16s,transform .22s cubic-bezier(.34,1.56,.64,1);font-family:var(--ant-font,-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",Arial,sans-serif)}',
      '.ai-pet-bubble::after{content:"";position:absolute;left:50%;bottom:-4px;width:8px;height:8px;margin-left:-4px;background:#fff;border-right:1px solid rgba(148,163,184,.28);border-bottom:1px solid rgba(148,163,184,.28);transform:rotate(45deg)}',
      '.ai-pet-bubble.show{opacity:1;transform:translate(-50%,0) scale(1)}',
      '.ai-pet-bubble.below{bottom:auto;top:72px}',
      '.ai-pet-bubble.below::after{bottom:auto;top:-4px;transform:rotate(225deg)}',
      '.ai-pet-fx{position:absolute;left:50%;top:50%;width:0;height:0;pointer-events:none;z-index:9}',
      '.ai-pet-fx-item{position:absolute;left:0;top:0;font-size:12px;font-weight:800;line-height:1;pointer-events:none;animation:aiPetFx .95s cubic-bezier(.22,.61,.36,1) forwards;text-shadow:0 1px 3px rgba(255,255,255,.85)}',
      '.ai-pet-fx-item.fx-heart{color:#ff5d8f}',
      '.ai-pet-fx-item.fx-star{color:#f5b301}',
      '.ai-pet-fx-item.fx-zzz{color:#60a5fa;font-style:italic}',
      '.ai-pet-fx-item.fx-spark{color:#38bdf8}',
      '.ai-pet-menu{position:absolute;right:0;bottom:calc(100% - 2px);min-width:112px;padding:6px;border-radius:12px;background:rgba(15,23,42,.93);border:1px solid rgba(148,163,184,.28);box-shadow:0 12px 28px rgba(15,23,42,.28);display:flex;flex-direction:column;gap:2px;opacity:0;visibility:hidden;transform:translateY(6px) scale(.96);transform-origin:bottom right;pointer-events:none;transition:opacity .15s,transform .18s,visibility .15s;z-index:12}',
      '.ai-pet-menu.show{opacity:1;visibility:visible;transform:none;pointer-events:auto}',
      '.ai-pet-menu.below{bottom:auto;top:calc(100% - 2px);transform-origin:top right}',
      '.ai-pet-menu button{appearance:none;border:0;background:transparent;color:#e2e8f0;font-size:12px;font-weight:600;line-height:1.3;padding:7px 10px;border-radius:8px;text-align:left;cursor:pointer;white-space:nowrap}',
      '.ai-pet-menu button:hover{background:rgba(125,211,252,.16);color:#fff}',
      '.ai-launcher.ai-pet-walk .ai-skin-img{animation:aiPetWalk .54s ease-in-out infinite}',
      '.ai-launcher.ai-pet-wave .ai-skin-img{animation:aiPetWave 1.25s ease-in-out}',
      '.ai-launcher.ai-pet-peek .ai-skin-img{animation:aiPetPeek 1.7s ease-in-out}',
      '.ai-launcher.ai-pet-sleep .ai-skin-img{animation:aiPetSleep 3.2s ease-in-out infinite}',
      '.ai-launcher.ai-pet-look .ai-skin-img{animation:aiPetLook 2.4s ease-in-out}',
      '.ai-launcher.ai-pet-think .ai-skin-img{animation:aiPetThink 1.7s ease-in-out infinite}',
      '.ai-launcher.ai-pet-watch .ai-skin-img{animation:aiPetWatch 2.6s ease-in-out infinite}',
      '.ai-launcher.ai-pet-sulk .ai-skin-img{animation:aiPetSulk 2.4s ease-in-out}',
      '.ai-launcher.ai-pet-thrown .ai-skin-img{animation:none}',
      '@keyframes aiPetLook{0%,100%{transform:rotate(0) translateY(0)}25%{transform:rotate(-3deg) translateX(-2px)}55%{transform:rotate(3deg) translateX(2px)}80%{transform:rotate(-1deg)}}',
      '@keyframes aiPetThink{0%,100%{transform:rotate(0) translateY(0)}50%{transform:rotate(2.5deg) translateY(-2px) scale(1.02)}}',
      '@keyframes aiPetWatch{0%,100%{transform:rotate(0) translateY(0)}35%{transform:rotate(-2.5deg) translateY(-1px)}70%{transform:rotate(2.5deg) translateY(-1px)}}',
      '@keyframes aiPetSulk{0%,100%{transform:rotate(0) translateY(0)}30%{transform:rotate(-4deg) translateY(1px)}62%{transform:rotate(4deg) translateY(1px)}}',
      '@keyframes aiPetWalk{0%,100%{transform:translateY(0) rotate(-5deg) scale(1)}25%{transform:translateY(-5px) rotate(3deg) scale(.97,1.04)}50%{transform:translateY(0) rotate(5deg) scale(1)}75%{transform:translateY(-5px) rotate(-3deg) scale(.97,1.04)}}',
      '@keyframes aiPetWave{0%,100%{transform:rotate(0) translateY(0)}15%{transform:rotate(9deg) translateY(-2px) scale(1.03)}35%{transform:rotate(-9deg) translateY(0) scale(1.03)}55%{transform:rotate(8deg) translateY(-2px) scale(1.03)}75%{transform:rotate(-7deg) translateY(0) scale(1.02)}}',
      '@keyframes aiPetPeek{0%,100%{transform:translateY(0)}28%,52%{transform:translateY(64%) rotate(-3deg)}74%{transform:translateY(-7%) scale(1.04)}}',
      '@keyframes aiPetSleep{0%,100%{transform:translateY(2px) rotate(-3deg) scale(1.03,.93)}50%{transform:translateY(3px) rotate(-2deg) scale(1.055,.9)}}',
      '@keyframes aiSkinIdle{0%,100%{transform:translateY(0) scale(1) rotate(-1.2deg)}30%{transform:translateY(-1.5px) scale(1.045) rotate(1.4deg)}65%{transform:translateY(-.5px) scale(1.02) rotate(-.8deg)}}',
      '@keyframes aiSkinOpen{0%{transform:scale(1)}35%{transform:scale(.9,.86)}70%{transform:scale(1.06,1.05)}100%{transform:scale(1)}}',
      '@keyframes aiSkinHop{0%,100%{transform:translateY(0) scale(1)}28%{transform:translateY(-7px) scale(.94,1.06)}60%{transform:translateY(0) scale(1.07,.91)}82%{transform:translateY(-1px) scale(.99,1.02)}100%{transform:translateY(0) scale(1)}}',
      '@keyframes aiSkinWiggle{0%,100%{transform:rotate(0)}18%{transform:rotate(-8deg) scale(1.05)}42%{transform:rotate(7deg) scale(1.05)}66%{transform:rotate(-4deg) scale(1.02)}84%{transform:rotate(2deg)}}',
      '@keyframes aiSkinThink{0%,100%{transform:rotate(0) translateY(0)}50%{transform:rotate(4deg) translateY(-2px) scale(1.04)}}',
      '@keyframes aiSkinPet{0%,100%{transform:scale(1) rotate(0)}18%{transform:translateY(-4px) rotate(-2.5deg)}42%{transform:translateY(0) rotate(2.5deg)}68%{transform:translateY(-2px) rotate(-1.5deg)}86%{transform:translateY(0) rotate(1deg)}100%{transform:scale(1) rotate(0)}}',
      '@keyframes aiSkinDrop{0%{transform:translateY(-4px) scale(.92,1.06)}38%{transform:translateY(0) scale(1.12,.86)}64%{transform:translateY(-2px) scale(.96,1.05)}82%{transform:translateY(0) scale(1.03,.97)}100%{transform:scale(1)}}',
      '@keyframes aiPetFx{0%{opacity:0;transform:translate(0,0) scale(.4) rotate(0)}18%{opacity:1}100%{opacity:0;transform:translate(var(--fx-dx,0px),var(--fx-dy,-34px)) scale(var(--fx-sc,1)) rotate(var(--fx-rot,0deg))}}',
      '@keyframes aiPetShadow{0%,100%{transform:scaleX(1);opacity:.75}50%{transform:scaleX(.8);opacity:.5}}',
      '@keyframes aiPetShadowJump{0%,100%{transform:scaleX(1);opacity:.75}35%{transform:scaleX(.55);opacity:.35}68%{transform:scaleX(1.12);opacity:.85}100%{transform:scaleX(1);opacity:.75}}',
      '@media (prefers-reduced-motion:reduce){.ai-skin-img{animation:none!important}.ai-core::before{animation:none!important}.ai-pet-fx-item,.ai-pet-shadow{animation:none!important}}',
      '.ai-core svg{width:28px;height:28px;position:relative;z-index:2;fill:currentColor;filter:drop-shadow(0 0 6px rgba(255,255,255,.8));transition:transform .45s cubic-bezier(.34,1.56,.64,1)}',
      '.ai-launcher.open .ai-core svg{transform:rotate(90deg) scale(.9)}',
      '@keyframes aiSpin{to{transform:rotate(360deg)}}',
      '@keyframes aiPulse{0%,100%{box-shadow:0 0 0 0 rgba(59,130,246,.45),0 8px 26px rgba(59,130,246,.5)}50%{box-shadow:0 0 0 10px rgba(59,130,246,0),0 8px 26px rgba(59,130,246,.5)}}',
      '.ai-launcher.open .ai-core{animation:aiPulse 1.8s ease-out infinite}',
      '.ai-radar{position:absolute;left:50%;top:50%;width:60px;height:60px;margin:-30px 0 0 -30px;border-radius:50%;border:1px solid rgba(56,189,248,.85);pointer-events:none;opacity:0;z-index:0}',
      '.ai-launcher.open .ai-radar{animation:aiRadar .55s ease-out forwards}',
      '@keyframes aiRadar{0%{transform:scale(1);opacity:.8}100%{transform:scale(4.2);opacity:0}}',
      '.ai-agent{position:absolute;left:50%;top:50%;width:48px;height:48px;border-radius:50%;border:1px solid rgba(148,163,184,.42);background:linear-gradient(145deg,#334155,#1e293b 58%,#0f172a);box-shadow:0 6px 16px rgba(15,23,42,.28),inset 0 1px 1px rgba(255,255,255,.18);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:1px;cursor:pointer;padding:0;color:#e2e8f0;opacity:0;pointer-events:none;transform:translate(-50%,-50%) scale(.2);transition:transform .46s cubic-bezier(.34,1.56,.64,1),opacity .25s,box-shadow .2s,border-color .2s;z-index:2}',
      '.ai-launcher.open .ai-agent{opacity:1;pointer-events:auto;transform:translate(calc(-50% + var(--tx,0px)),calc(-50% + var(--ty,0px))) scale(1);transition-delay:var(--d,0ms)}',
      '.ai-agent:hover{border-color:rgba(125,211,252,.72);box-shadow:0 8px 20px rgba(56,189,248,.25),0 0 0 1px rgba(125,211,252,.45),inset 0 1px 1px rgba(255,255,255,.22)}',
      '.ai-launcher.open .ai-agent:hover{transform:translate(calc(-50% + var(--tx,0px)),calc(-50% + var(--ty,0px))) scale(1.05)}',
      '.ai-agent-ico{width:20px;height:20px;display:flex;align-items:center;justify-content:center;color:#bae6fd;filter:drop-shadow(0 0 3px rgba(56,189,248,.35))}',
      '.ai-agent-ico svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}',
      '.ai-agent-txt{font-size:8.5px;line-height:1.1;color:#e2e8f0;font-weight:600;letter-spacing:0;white-space:nowrap;font-family:var(--ant-font,-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",Arial,sans-serif)}',
      '.ai-agent.off{display:none!important}',
      '.ai-status{position:absolute;right:4px;bottom:70px;display:inline-flex;align-items:center;gap:5px;padding:4px 9px;border-radius:999px;background:rgba(15,23,42,.82);color:#e0f2fe;font-size:10.5px;line-height:1.4;white-space:nowrap;box-shadow:0 4px 14px rgba(15,23,42,.28);border:1px solid rgba(125,211,252,.35);backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);pointer-events:none;opacity:0;transform:translateY(4px);transition:opacity .2s,transform .2s;font-family:var(--ant-font,-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",Arial,sans-serif)}',
      '.ai-status.show{opacity:.95;transform:none}',
      '.ai-status i{width:6px;height:6px;border-radius:50%;background:#38bdf8;box-shadow:0 0 8px #38bdf8;display:inline-block;animation:aiDot 1.8s infinite}',
      '@keyframes aiDot{0%,100%{opacity:1}50%{opacity:.35}}',
      '.ai-launcher.open .ai-status{opacity:0;transform:translateY(4px)}',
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
      '.cw-options{display:flex;flex-wrap:wrap;gap:8px;margin-top:9px;max-width:82%}',
      '.cw-option{border:1px solid var(--color-primary,#3370ff);background:var(--color-bg,#fff);color:var(--color-primary,#3370ff);border-radius:14px;padding:7px 13px;font-size:13px;line-height:1.4;cursor:pointer;max-width:100%;text-align:left;transition:background .15s,color .15s,border-color .15s}',
      '.cw-option:hover{background:var(--color-primary,#3370ff);color:#fff}',
      '.cw-option:active{transform:scale(.97)}',
      '.cw-option:disabled{opacity:.5;cursor:default;border-color:var(--color-border,#dee0e3);color:var(--color-text-tertiary,#8f959e)}',
      '.cw-option:disabled:hover{background:var(--color-bg,#fff);color:var(--color-text-tertiary,#8f959e)}',
      '.cw-option.chosen,.cw-option.chosen:disabled,.cw-option.chosen:disabled:hover{background:var(--color-primary,#3370ff);color:#fff;border-color:var(--color-primary,#3370ff);opacity:1}',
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
      '.cw-card.cw-prod{padding:10px 12px;display:flex;gap:11px;align-items:flex-start}',
      '.cw-prod-img{width:66px;height:66px;flex:0 0 auto;border-radius:6px;object-fit:cover;background:var(--color-bg-layout,#f5f6f7);border:1px solid var(--color-border-light,#eff0f1)}',
      '.cw-prod-img.ph{display:flex;align-items:center;justify-content:center;color:var(--color-text-disabled,#bbbfc4);font-size:20px}',
      '.cw-prod-main{flex:1;min-width:0}',
      '.cw-prod-title{font-size:13px;font-weight:600;line-height:1.45;color:var(--color-text,#1f2329);word-break:break-word}',
      '.cw-prod-code{display:inline-block;margin-top:5px;font-size:11px;color:var(--color-text-tertiary,#8f959e);cursor:pointer;border:0;background:transparent;padding:0}',
      '.cw-prod-code:hover{color:var(--color-primary,#3370ff)}',
      '.cw-prod-meta{margin-top:4px;font-size:11px;color:var(--color-text-secondary,#646a73);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
      '.cw-prod-price{margin-top:4px;font-size:13px;font-weight:600;color:var(--color-danger,#f54a45)}',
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

  function loadPanelPos() {
    try {
      var raw = window.localStorage.getItem(PANEL_POS_KEY);
      if (!raw) return null;
      var p = JSON.parse(raw);
      if (p && typeof p.left === 'number' && typeof p.top === 'number') return p;
    } catch (e) {}
    return null;
  }

  function savePanelPos(left, top) {
    try { window.localStorage.setItem(PANEL_POS_KEY, JSON.stringify({ left: Math.round(left), top: Math.round(top) })); } catch (e) {}
  }

  function clampPanelInView(panel) {
    if (!panel) return;
    var rect = panel.getBoundingClientRect();
    var maxL = Math.max(8, window.innerWidth - rect.width - 8);
    var maxT = Math.max(8, window.innerHeight - rect.height - 8);
    var left = Math.min(Math.max(rect.left, 8), maxL);
    var top = Math.min(Math.max(rect.top, 8), maxT);
    panel.style.left = left + 'px';
    panel.style.top = top + 'px';
    panel.style.right = 'auto';
    panel.style.bottom = 'auto';
  }

  function startPanelDrag(e) {
    if (e.button != null && e.button !== 0) return;
    if (e.target && e.target.closest('button')) return;
    var panel = document.getElementById('cw-panel');
    if (!panel) return;
    var head = e.currentTarget;
    var rect = panel.getBoundingClientRect();
    var sx = e.clientX, sy = e.clientY;
    var sl = rect.left, st = rect.top;
    var moved = false;
    var finished = false;
    var pid = e.pointerId;
    head.classList.add('cw-dragging');
    try { head.setPointerCapture(pid); } catch (err) {}
    function onMove(ev) {
      if (pid != null && ev.pointerId !== pid) return;
      var dx = ev.clientX - sx, dy = ev.clientY - sy;
      if (!moved && Math.abs(dx) <= 2 && Math.abs(dy) <= 2) return;
      moved = true;
      ev.preventDefault();
      var left = Math.min(Math.max(sl + dx, 8), Math.max(8, window.innerWidth - rect.width - 8));
      var top = Math.min(Math.max(st + dy, 8), Math.max(8, window.innerHeight - rect.height - 8));
      panel.style.left = left + 'px';
      panel.style.top = top + 'px';
      panel.style.right = 'auto';
      panel.style.bottom = 'auto';
      panel.dataset.gwManualPos = '1';
    }
    function onEnd(ev) {
      if (finished) return;
      finished = true;
      head.classList.remove('cw-dragging');
      try { head.releasePointerCapture(pid); } catch (err) {}
      head.removeEventListener('pointermove', onMove);
      head.removeEventListener('pointerup', onEnd);
      head.removeEventListener('pointercancel', onEnd);
      head.removeEventListener('lostpointercapture', onEnd);
      if (moved) savePanelPos(parseFloat(panel.style.left), parseFloat(panel.style.top));
    }
    head.addEventListener('pointermove', onMove);
    head.addEventListener('pointerup', onEnd);
    head.addEventListener('pointercancel', onEnd);
    head.addEventListener('lostpointercapture', onEnd);
  }

  function loadPos(key) {
    try {
      var raw = window.localStorage.getItem(key);
      if (!raw) return { x: 0, y: 0 };
      var p = JSON.parse(raw);
      if (p && typeof p.x === 'number' && typeof p.y === 'number') return { x: p.x, y: p.y };
    } catch (e) {}
    return { x: 0, y: 0 };
  }

  var launcherPos = loadPos(LAUNCHER_KEY);
  var launcherOpen = false;
  var suppressLauncherClick = false;
  var launcherClickTimer = null;
  var statusResetTimer = null;
  var pos = { launcher: launcherPos, chat: launcherPos, go: launcherPos, video_extract: launcherPos, stock: launcherPos, product_guide: launcherPos, product_audit: launcherPos };
  var ENTRY_IDS = { chat: 'cw-entry', go: 'gw-entry', video_extract: 've-entry', stock: 'sa-entry', product_guide: 'pg-entry', product_audit: 'pa-entry' };
  var PANEL_IDS = { chat: 'cw-panel', go: 'gw-panel', video_extract: 've-panel', stock: 'sa-panel', product_guide: 'pg-panel', product_audit: 'pa-panel' };
  var POS_KEYS = { chat: POS_KEY, go: POS_KEY_GO, video_extract: POS_KEY_VE, stock: POS_KEY_SA, product_guide: POS_KEY_PG, product_audit: POS_KEY_PA };

  function savePosLocal(key) {
    var next = { x: Math.round(pos[key].x), y: Math.round(pos[key].y) };
    var storeKey = POS_KEYS[key] || (key === 'launcher' ? LAUNCHER_KEY : key);
    try { window.localStorage.setItem(storeKey, JSON.stringify(next)); } catch (e) {}
    return next;
  }

  function savePos(key) {
    var next = savePosLocal(key);
    fetch('/api/config').then(function (r) { return r.json(); }).then(function (cfg) {
      cfg.entries = cfg.entries || {};
      cfg.entries.pos = cfg.entries.pos || {};
      cfg.entries.pos[key] = next;
      return fetch('/api/config', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(cfg)
      });
    }).catch(function () {});
  }

  // 面板相对所属入口定位：浮在入口上方并右对齐，空间不足时自动翻转，与客服聊天窗口一致
  function anchorPanel(entry, panel) {
    if (!entry || !panel) return;
    if (panel.dataset && panel.dataset.gwManualPos === '1') return;
    var r = entry.getBoundingClientRect();
    var pw = panel.offsetWidth || parseFloat(panel.style.width) || 360;
    var ph = panel.offsetHeight || parseFloat(panel.style.height) || 520;
    var flipX = (r.right - pw < 8);
    var flipY = (r.top - ph - 14 < 8);
    var left = flipX ? r.left : (r.right - pw);
    var top = flipY ? (r.bottom + 14) : (r.top - ph - 14);
    left = Math.max(8, Math.min(left, window.innerWidth - pw - 8));
    top = Math.max(8, Math.min(top, window.innerHeight - ph - 8));
    panel.style.left = left + 'px';
    panel.style.top = top + 'px';
    panel.style.right = 'auto';
    panel.style.bottom = 'auto';
    panel.style.transformOrigin = (flipY ? 'top' : 'bottom') + ' ' + (flipX ? 'left' : 'right');
  }

  function layoutFan() {
    var launcher = document.getElementById('ai-launcher');
    var core = document.getElementById('ai-core');
    if (!launcher || !core) return;
    var r = core.getBoundingClientRect();
    var cx = r.left + r.width / 2;
    var cy = r.top + r.height / 2;
    var dx = cx > window.innerWidth / 2 ? -1 : 1;
    var dy = cy > window.innerHeight / 2 ? -1 : 1;
    var margin = 46;
    var availX = dx < 0 ? cx - margin : window.innerWidth - cx - margin;
    var availY = dy < 0 ? cy - margin : window.innerHeight - cy - margin;
    // 单层规则扇形展开：统一半径 + 等角度间隔，避免按钮互叠，也保持扇形整齐顺序
    var radius = Math.max(148, Math.min(236, Math.min(availX, availY) / 0.99));
    var visible = [];
    launcher.querySelectorAll('.ai-agent').forEach(function (el) {
      if (!el.classList.contains('off')) visible.push(el);
    });
    var n = visible.length;
    var span = n <= 1 ? 0 : Math.min(82, 19 * (n - 1));
    var startDeg = 45 - span / 2;
    visible.forEach(function (el, i) {
      var deg = n <= 1 ? 45 : (startDeg + i * span / (n - 1));
      var rad = deg * Math.PI / 180;
      var tx = dx * radius * Math.cos(rad);
      var ty = dy * radius * Math.sin(rad);
      var bx = Math.min(Math.max(cx + tx, margin - 6), window.innerWidth - (margin - 6));
      var by = Math.min(Math.max(cy + ty, margin - 6), window.innerHeight - (margin - 6));
      el.style.setProperty('--tx', (bx - cx).toFixed(1) + 'px');
      el.style.setProperty('--ty', (by - cy).toFixed(1) + 'px');
      el.style.setProperty('--d', (i * 45) + 'ms');
    });
  }

  function applyPos(key) {
    var launcher = document.getElementById('ai-launcher');
    var lw = (launcher && launcher.offsetWidth) || 60;
    var lh = (launcher && launcher.offsetHeight) || 60;
    var cs = launcher ? window.getComputedStyle(launcher) : null;
    var cssRight = cs ? parseFloat(cs.right) : 20;
    var cssBottom = cs ? parseFloat(cs.bottom) : 20;
    if (!isFinite(cssRight)) cssRight = 20;
    if (!isFinite(cssBottom)) cssBottom = 20;
    var baseLeft = window.innerWidth - cssRight - lw;
    var baseTop = window.innerHeight - cssBottom - lh;
    var petMode = !!(launcher && launcher.classList.contains('has-skin'));
    var left = Math.min(Math.max(baseLeft + launcherPos.x, 8), window.innerWidth - lw - 8);
    var top = Math.min(Math.max(baseTop + launcherPos.y, 8), window.innerHeight - lh - (petMode ? 0 : 8));
    launcherPos.x = left - baseLeft;
    launcherPos.y = top - baseTop;
    var shift = 'translate3d(' + launcherPos.x + 'px,' + launcherPos.y + 'px,0)';
    if (launcher) launcher.style.transform = shift;
    Object.keys(ENTRY_IDS).forEach(function (k) {
      var entry = document.getElementById(ENTRY_IDS[k]);
      if (!entry) return;
      entry.style.transform = shift;
      var panel = document.getElementById(PANEL_IDS[k]);
      if (!panel) return;
      if (k === 'chat' && !panel.classList.contains('hidden')) return;
      anchorPanel(entry, panel);
    });
    if (launcherOpen) layoutFan();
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
      if (panel.classList.contains('hidden')) anchorPanel(document.getElementById('cw-entry'), panel);
      else clampPanelInView(panel);
    }
    handle.addEventListener('pointermove', onMove);
    handle.addEventListener('pointerup', onEnd);
    handle.addEventListener('pointercancel', onEnd);
  }

  function startDrag(e, key) {
    if (e.button != null && e.button !== 0) return;
    var entry = e.currentTarget;
    var panel = document.getElementById(PANEL_IDS[key]);
    var p = pos[key];
    var sx = e.clientX, sy = e.clientY;
    var ox = p.x, oy = p.y;
    var fr = entry.getBoundingClientRect();
    var moved = false;
    var finished = false;
    var pid = e.pointerId;
    // 按下即捕获指针，避免指针移出入口后丢失 pointerup 导致监听残留、鼠标经过就触发拖动
    try { entry.setPointerCapture(pid); } catch (err) {}
    entry.classList.add('cw-dragging');

    function onMove(ev) {
      if (pid != null && ev.pointerId !== pid) return;
      var dx = ev.clientX - sx, dy = ev.clientY - sy;
      if (!moved) {
        if (Math.abs(dx) <= 4 && Math.abs(dy) <= 4) return;
        moved = true;
      }
      ev.preventDefault();
      var left = Math.min(Math.max(fr.left + dx, 8), window.innerWidth - fr.width - 8);
      var top = Math.min(Math.max(fr.top + dy, 8), window.innerHeight - fr.height - 8);
      p.x = ox + (left - fr.left);
      p.y = oy + (top - fr.top);
      entry.style.transform = 'translate3d(' + p.x + 'px,' + p.y + 'px,0)';
      if (panel) anchorPanel(entry, panel);
    }
    function onEnd(ev) {
      if (finished) return;
      finished = true;
      entry.classList.remove('cw-dragging');
      try { entry.releasePointerCapture(pid); } catch (err) {}
      entry.removeEventListener('pointermove', onMove);
      entry.removeEventListener('pointerup', onEnd);
      entry.removeEventListener('pointercancel', onEnd);
      entry.removeEventListener('lostpointercapture', onEnd);
      if (moved) {
        suppressClick[key] = true;
        setTimeout(function () { suppressClick[key] = false; }, 120);
        savePos(key);
      }
    }
    entry.addEventListener('pointermove', onMove);
    entry.addEventListener('pointerup', onEnd);
    entry.addEventListener('pointercancel', onEnd);
    entry.addEventListener('lostpointercapture', onEnd);
  }

  function setStatus(text, holdMs) {
    var box = document.getElementById('ai-status');
    var el = box ? box.querySelector('span') : null;
    if (!box || !el) return;
    if (statusResetTimer) { clearTimeout(statusResetTimer); statusResetTimer = null; }
    if (!text || text === 'AI 中枢') {
      box.classList.remove('show');
      el.textContent = '';
      return;
    }
    el.textContent = text;
    box.classList.add('show');
    if (holdMs) {
      statusResetTimer = setTimeout(function () {
        showOrHideStatus();
      }, holdMs);
    }
  }
  function showOrHideStatus() {
    var box = document.getElementById('ai-status');
    if (box) box.classList.remove('show');
  }

  function playLauncherMood(mood) {
    var launcher = document.getElementById('ai-launcher');
    if (!launcher || !launcher.classList.contains('has-skin')) return;
    var map = { bounce: 'hop', happy: 'hop', hop: 'hop', alert: 'wiggle', wiggle: 'wiggle', think: 'think', pet: 'pet', drop: 'drop' };
    var all = ['ai-mood-hop', 'ai-mood-wiggle', 'ai-mood-think', 'ai-mood-pet', 'ai-mood-drop'];
    var cls = map[mood] || '';
    all.forEach(function (name) { launcher.classList.remove(name); });
    void launcher.offsetWidth;
    if (cls) launcher.classList.add('ai-mood-' + cls);
    if (launcherMoodTimer) { clearTimeout(launcherMoodTimer); launcherMoodTimer = null; }
    if (cls) {
      launcherMoodTimer = setTimeout(function () {
        launcherMoodTimer = null;
        launcher.classList.remove.apply(launcher.classList, all);
      }, (cls === 'pet' || cls === 'drop') ? 1050 : 950);
    }
  }

  var PET_LINES = {
    open: ['来啦～', '选一个吧', '在呢在呢', '有什么需要？'],
    close: ['随叫随到～', '拜拜～', '我先待着'],
    pet: ['嘿嘿～', '好舒服～', '再来一下', '摸摸头～', '最喜欢你啦'],
    pick: ['哇！要去哪？', '轻点拎～', '起飞咯～'],
    drop: ['到啦～', '放我下来啦～', '站稳了！'],
    reset: ['回家啦～', '归位！'],
    sleep: ['打个盹…', '好困…', 'Zzz…'],
    wake: ['睡醒啦～', '我醒啦～', '精神满满！'],
    happy: ['耶！', '好开心～', '跳一个！'],
    wave: ['嗨～', '你好呀～', '看到你啦～'],
    sulk: ['哼～', '不理你了', '有点无聊…'],
    watch: ['在写什么呀？', '我看看～', '好认真呀', '需要帮忙吗？'],
    idle: ['戳我玩呀', '今天也要加油', '我在呢', '摸鱼中…', '要不要聊聊天']
  };
  function pickPetLine(kind) {
    var arr = PET_LINES[kind] || PET_LINES.idle;
    return arr[Math.floor(Math.random() * arr.length)];
  }
  function showPetBubble(text, ms) {
    var launcher = document.getElementById('ai-launcher');
    var bubble = document.getElementById('ai-pet-bubble');
    if (!launcher || !bubble || !launcher.classList.contains('has-skin') || !text) return;
    var rect = launcher.getBoundingClientRect();
    var below = rect.top < 96 && (window.innerHeight - rect.bottom) > 96;
    bubble.classList.toggle('below', below);
    bubble.textContent = text;
    bubble.classList.remove('show');
    void bubble.offsetWidth;
    bubble.classList.add('show');
    petLastBubbleAt = Date.now();
    if (petBubbleTimer) clearTimeout(petBubbleTimer);
    petBubbleTimer = setTimeout(function () {
      petBubbleTimer = null;
      bubble.classList.remove('show');
    }, ms || 1500);
  }
  function emitPetFx(kind, count) {
    var host = document.getElementById('ai-pet-fx');
    var launcher = document.getElementById('ai-launcher');
    if (!host || !launcher || !launcher.classList.contains('has-skin')) return;
    var glyphs = { heart: '♥', star: '✦', zzz: 'z', spark: '✦' };
    var n = count || 4;
    for (var i = 0; i < n; i++) {
      var s = document.createElement('span');
      s.className = 'ai-pet-fx-item fx-' + kind;
      s.textContent = glyphs[kind] || '✦';
      var dx = (Math.random() * 2 - 1) * (kind === 'zzz' ? 24 : 38);
      var dy = kind === 'zzz' ? -(30 + Math.random() * 20) : -(28 + Math.random() * 28);
      s.style.left = (Math.random() * 12 - 6).toFixed(0) + 'px';
      s.style.top = (Math.random() * 10 - 5).toFixed(0) + 'px';
      s.style.fontSize = (kind === 'zzz' ? 11 + Math.random() * 5 : 11 + Math.random() * 6).toFixed(0) + 'px';
      s.style.setProperty('--fx-dx', dx.toFixed(0) + 'px');
      s.style.setProperty('--fx-dy', dy.toFixed(0) + 'px');
      s.style.setProperty('--fx-sc', (0.85 + Math.random() * 0.45).toFixed(2));
      s.style.setProperty('--fx-rot', ((Math.random() * 2 - 1) * 38).toFixed(0) + 'deg');
      s.style.animationDelay = (i * 45) + 'ms';
      host.appendChild(s);
      (function (node, delay) {
        setTimeout(function () { if (node && node.parentNode) node.parentNode.removeChild(node); }, 1200 + delay);
      })(s, i * 45);
    }
  }
  function hasPetVisual() { return !!(customSkin || petAtlasReady); }
  function atlasAllowed() { return petAtlasReady && (!customSkin || /奶龙|奶龍|nailong/i.test(customSkin.name || '')); }
  function syncPetVisual() {
    var launcher = document.getElementById('ai-launcher');
    if (!launcher) return;
    launcher.classList.toggle('has-atlas', atlasAllowed());
    launcher.classList.toggle('has-skin', !!(customSkin || petAtlasReady));
    if (typeof applyPos === 'function') applyPos('launcher');
  }
  function petAtlasIdleNow() {
    petAtlasLook = -1;
    petAtlasTrack.row = 0;
    petAtlasTrack.loop = true;
    petAtlasTrack.hold = -1;
    petAtlasTrack.startedAt = performance.now();
  }
  function petAtlasSet(row, loop, hold) {
    petAtlasTrack.row = row || 0;
    petAtlasTrack.loop = loop !== false;
    petAtlasTrack.hold = (hold === undefined || hold === null) ? -1 : hold;
    petAtlasTrack.startedAt = performance.now();
  }
  function petLookToward(x, y, cx, cy) {
    var dx = x - cx, dy = y - cy;
    var dist = Math.sqrt(dx * dx + dy * dy) || 1;
    var ratio = Math.abs(dx) / dist;
    if (ratio < 0.28) return 0;
    var level = Math.min(4, Math.max(1, Math.round(ratio * 4)));
    return dx >= 0 ? level : -level;
  }
  function drawPetAtlasFrame(row, col, flip) {
    var canvas = document.getElementById('ai-pet-canvas');
    if (!canvas || !petAtlasImg || !petAtlasImg.complete || !petAtlasImg.naturalWidth) return;
    var ctx = canvas.getContext('2d');
    if (!ctx) return;
    var cw = PET_ATLAS.cw, ch = PET_ATLAS.ch;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.imageSmoothingEnabled = true;
    ctx.save();
    if (flip) { ctx.translate(canvas.width, 0); ctx.scale(-1, 1); }
    ctx.drawImage(petAtlasImg, col * cw, row * ch, cw, ch, 0, 0, canvas.width, canvas.height);
    ctx.restore();
  }
  function petAtlasTick(ts) {
    if (!petAtlasReady) { petAtlasRaf = 0; return; }
    petAtlasRaf = requestAnimationFrame(petAtlasTick);
    var launcher = document.getElementById('ai-launcher');
    if (!launcher || !launcher.classList.contains('has-atlas') || document.hidden) return;
    var row = 0, col = 0, flip = false;
    var drag = launcher.classList.contains('cw-dragging');
    if (petActiveAction === 'sleep') {
      row = 0; col = 3;
    } else if (drag) {
      var dn = PET_ATLAS.frames[5];
      row = 5; col = Math.floor(Math.max(0, ts - petAtlasTrack.startedAt) / 220) % dn;
    } else if (petActiveAction === 'watch') {
      row = 9; col = Math.abs(petWatchLook); flip = petWatchLook < 0;
    } else if (!petActiveAction && petAtlasLook !== -1 && !launcherOpen) {
      row = 9; col = Math.abs(petAtlasLook); flip = petAtlasLook < 0;
    } else {
      var tr = petAtlasTrack;
      var n = PET_ATLAS.frames[tr.row] || 8;
      if (tr.hold >= 0) {
        row = tr.row; col = tr.hold;
      } else {
        var dur = PET_ATLAS.durs[tr.row] || 150;
        var idx = Math.floor(Math.max(0, ts - tr.startedAt) / dur);
        if (tr.loop) {
          row = tr.row; col = idx % n;
        } else if (idx >= n) {
          petAtlasTrack.row = 0; petAtlasTrack.loop = true; petAtlasTrack.hold = -1; petAtlasTrack.startedAt = ts;
          row = 0; col = 0;
        } else {
          row = tr.row; col = idx;
        }
      }
    }
    var key = row + ':' + col + ':' + (flip ? 1 : 0);
    if (key === petAtlasLastKey) return;
    petAtlasLastKey = key;
    drawPetAtlasFrame(row, col, flip);
  }
  function initPetAtlas() {
    if (petAtlasImg) return;
    var img = new Image();
    petAtlasImg = img;
    img.decoding = 'async';
    img.onload = function () {
      petAtlasReady = true;
      syncPetVisual();
      petAtlasIdleNow();
      petAtlasLastKey = '';
      drawPetAtlasFrame(0, 0);
      if (!petAtlasRaf) petAtlasRaf = requestAnimationFrame(petAtlasTick);
      schedulePetIdle(900);
    };
    img.onerror = function () {
      petAtlasReady = false;
      petAtlasImg = null;
      syncPetVisual();
    };
    img.src = PET_ATLAS.url;
  }
  function resetPetLook() {
    var launcher = document.getElementById('ai-launcher');
    petAtlasLook = -1;
    if (!launcher) return;
    launcher.style.setProperty('--ai-skin-px', '0px');
    launcher.style.setProperty('--ai-skin-py', '0px');
    launcher.style.setProperty('--ai-skin-tilt', '0deg');
    launcher.classList.remove('pet-near');
  }
  function updatePetLook(x, y) {
    var launcher = document.getElementById('ai-launcher');
    if (!launcher || !launcher.classList.contains('has-skin') || launcher.classList.contains('cw-dragging')) return;
    var r = launcher.getBoundingClientRect();
    if (!r.width) return;
    var cx = r.left + r.width / 2;
    var cy = r.top + r.height / 2;
    var dx = x - cx, dy = y - cy;
    var dist = Math.sqrt(dx * dx + dy * dy);
    var range = 200;
    if (dist > range) { resetPetLook(); return; }
    var strength = 1 - dist / range;
    var nx = dist ? dx / dist : 0;
    var ny = dist ? dy / dist : 0;
    launcher.classList.toggle('pet-near', dist < 125);
    launcher.style.setProperty('--ai-skin-px', (nx * 4.5 * strength).toFixed(1) + 'px');
    launcher.style.setProperty('--ai-skin-py', (ny * 3.2 * strength).toFixed(1) + 'px');
    launcher.style.setProperty('--ai-skin-tilt', (nx * 7 * strength).toFixed(1) + 'deg');
    if (petAtlasReady && atlasAllowed()) {
      var onPet = x >= r.left - 4 && x <= r.right + 4 && y >= r.top - 4 && y <= r.bottom + 4;
      petAtlasLook = (onPet || dist < 40) ? -1 : petLookToward(x, y, cx, cy);
    }
  }
  function onPetPointerMove(e) {
    if (!hasPetVisual() || e.pointerType === 'touch') return;
    petPointerX = e.clientX;
    petPointerY = e.clientY;
    if (petPointerRaf) return;
    petPointerRaf = requestAnimationFrame(function () {
      petPointerRaf = 0;
      updatePetLook(petPointerX, petPointerY);
    });
  }
  function petPatted() {
    var launcher = document.getElementById('ai-launcher');
    if (!launcher || !launcher.classList.contains('has-skin') || launcher.classList.contains('cw-dragging')) return;
    if (petActiveAction && petActiveAction !== 'hop') clearPetActionState();
    else clearPetTransient();
    cancelPetIdle();
    petLastInteractAt = Date.now();
    playLauncherMood('pet');
    petAtlasSet(3, false);
    emitPetFx('heart', 5);
    showPetBubble(pickPetLine('pet'), 1700);
    schedulePetIdle(3600);
  }
  function startPetWatch(target) {
    var launcher = document.getElementById('ai-launcher');
    if (!launcher || !hasPetVisual() || petActiveAction || launcherOpen || launcher.classList.contains('cw-dragging') || document.hidden) return false;
    if (!target || !target.isConnected) return false;
    var r = target.getBoundingClientRect();
    if (!r || (!r.width && !r.height)) return false;
    if (r.bottom < 0 || r.top > window.innerHeight) return false;
    var lr = launcher.getBoundingClientRect();
    if (!lr.width) return false;
    var cx = lr.left + lr.width / 2;
    var cy = lr.top + lr.height / 2;
    var tx = r.left + Math.min(r.width * 0.5, 140);
    var ty = r.top + Math.min(r.height * 0.5, 36) + Math.min(r.height * 0.5, 36);
    if (r.height > 72) ty = r.top + r.height * 0.45;
    petWatchLook = petLookToward(tx, ty, cx, cy);
    cancelPetIdle();
    clearPetTransient();
    petActiveAction = 'watch';
    launcher.classList.add('ai-pet-watch');
    petWatchLastAt = Date.now();
    if (Date.now() - petLastWatchBubbleAt > 28000) {
      petLastWatchBubbleAt = Date.now();
      showPetBubble(pickPetLine('watch'), 1500);
    }
    if (petActionTimer) { clearTimeout(petActionTimer); petActionTimer = null; }
    petActionTimer = setTimeout(function () {
      petActionTimer = null;
      if (petActiveAction !== 'watch') return;
      launcher.classList.remove('ai-pet-watch');
      petActiveAction = '';
      petAtlasIdleNow();
      schedulePetIdle(1400 + Math.random() * 900);
    }, 2200);
    return true;
  }
  function queuePetWatch(target) {
    petPendingWatchEl = target;
    if (petPendingWatchTimer) clearTimeout(petPendingWatchTimer);
    var tries = 0;
    function attempt() {
      petPendingWatchTimer = null;
      var el = petPendingWatchEl;
      if (!el) return;
      if (startPetWatch(el)) {
        petPendingWatchEl = null;
        return;
      }
      tries += 1;
      if (tries < 7) petPendingWatchTimer = setTimeout(attempt, 450);
      else petPendingWatchEl = null;
    }
    petPendingWatchTimer = setTimeout(attempt, 350);
  }
  function onUserTyping(ev) {
    var t = ev.target;
    if (!t || t.nodeType !== 1 || !t.closest) return;
    var ed = t.closest('input, textarea, [contenteditable="true"], [contenteditable=""]');
    if (!ed) return;
    if (ed.tagName === 'INPUT') {
      var ty = String(ed.getAttribute('type') || 'text').toLowerCase();
      if (/^(password|checkbox|radio|file|submit|button|hidden|range|date|datetime-local|month|week|time|number|search|color)$/.test(ty)) return;
    }
    if (ev.type === 'keydown') {
      if (ev.ctrlKey || ev.metaKey || ev.altKey) return;
      if (ev.key && ev.key.length !== 1 && ev.key !== 'Backspace' && ev.key !== 'Enter' && ev.key !== 'Delete') return;
    }
    var now = Date.now();
    if (now - petWatchLastAt < 6500) return;
    if (!startPetWatch(ed)) queuePetWatch(ed);
  }

  function openPetMenu() {
    var launcher = document.getElementById('ai-launcher');
    var menu = document.getElementById('ai-pet-menu');
    if (!launcher || !menu || !launcher.classList.contains('has-skin') || launcher.classList.contains('cw-dragging')) return;
    cancelPetIdle();
    closeLauncher();
    var r = launcher.getBoundingClientRect();
    menu.classList.toggle('below', r.top < 230);
    menu.classList.add('show');
    petLastInteractAt = Date.now();
  }
  function closePetMenu() {
    var menu = document.getElementById('ai-pet-menu');
    if (menu) menu.classList.remove('show');
  }
  function cancelPetIdle() {
    if (petIdleTimer) { clearTimeout(petIdleTimer); petIdleTimer = null; }
  }
  function clearPetTransient() {
    if (petBubbleTimer) { clearTimeout(petBubbleTimer); petBubbleTimer = null; }
    var bubble = document.getElementById('ai-pet-bubble');
    if (bubble) {
      bubble.classList.remove('show');
      bubble.textContent = '';
    }
    var fx = document.getElementById('ai-pet-fx');
    if (fx) {
      while (fx.firstChild) fx.removeChild(fx.firstChild);
    }
  }
  function clearPetActionState() {
    var launcher = document.getElementById('ai-launcher');
    if (petActionTimer) { clearTimeout(petActionTimer); petActionTimer = null; }
    if (petFxTimer) { clearTimeout(petFxTimer); petFxTimer = null; }
    if (petWalkRaf) { cancelAnimationFrame(petWalkRaf); petWalkRaf = 0; }
    if (petThrowRaf) { cancelAnimationFrame(petThrowRaf); petThrowRaf = 0; }
    clearPetTransient();
    if (launcher) {
      var wasThrown = launcher.classList.contains('ai-pet-thrown');
      ['ai-pet-walk', 'ai-pet-wave', 'ai-pet-peek', 'ai-pet-sleep', 'ai-pet-thrown', 'ai-pet-look', 'ai-pet-think', 'ai-pet-watch', 'ai-pet-sulk'].forEach(function (c) {
        launcher.classList.remove(c);
      });
      if (wasThrown) launcher.style.setProperty('--ai-skin-tilt', '0deg');
    }
    petActiveAction = '';
    petAtlasIdleNow();
  }
  function petPickAutoAction() {
    var roll = Math.random();
    if (roll < 0.31) return 'walk';
    if (roll < 0.44) return 'look';
    if (roll < 0.56) return 'think';
    if (roll < 0.68) return 'hop';
    if (roll < 0.78) return 'wave';
    if (roll < 0.86) return 'peek';
    if (roll < 0.93) return 'sleep';
    if (roll < 0.97) return 'sulk';
    return 'walk';
  }
  function schedulePetIdle(ms) {
    cancelPetIdle();
    if (!hasPetVisual()) return;
    petIdleTimer = setTimeout(function () {
      petIdleTimer = null;
      var launcher = document.getElementById('ai-launcher');
      if (!launcher || !hasPetVisual() || launcherOpen || launcher.classList.contains('cw-dragging') || document.hidden || petActiveAction) {
        if (hasPetVisual()) schedulePetIdle(1800);
        return;
      }
      if (document.getElementById('ai-pet-menu') && document.getElementById('ai-pet-menu').classList.contains('show')) {
        schedulePetIdle(2200);
        return;
      }
      if (Date.now() - petLastInteractAt < 2800) { schedulePetIdle(1400); return; }
      var action = petPickAutoAction();
      if (action === petLastAutoAction) {
        action = petPickAutoAction();
        if (action === petLastAutoAction) action = 'look';
      }
      petLastAutoAction = action;
      petPerform(action, true);
    }, ms || (2200 + Math.random() * 2000));
  }
  function petWalk(silent) {
    var launcher = document.getElementById('ai-launcher');
    if (!launcher) return;
    petActiveAction = 'walk';
    launcher.classList.add('ai-pet-walk');
    if (!silent) emitPetFx('spark', 2);
    var r = launcher.getBoundingClientRect();
    var lw = launcher.offsetWidth || 112;
    var minLeft = 12;
    var maxLeft = Math.max(minLeft, window.innerWidth - lw - 12);
    var cur = Math.min(Math.max(r.left, minLeft), maxLeft);
    var dir = Math.random() < 0.5 ? -1 : 1;
    if (dir < 0 && cur - minLeft < 60) dir = 1;
    if (dir > 0 && maxLeft - cur < 60) dir = -1;
    if (cur >= maxLeft - 18) dir = -1;
    else if (cur <= minLeft + 18) dir = 1;
    petAtlasSet(dir > 0 ? 1 : 2, true);
    var dist = 110 + Math.random() * 170;
    var target = Math.min(maxLeft, Math.max(minLeft, cur + dir * dist));
    if (Math.abs(target - cur) < 36) target = Math.min(maxLeft, Math.max(minLeft, cur - dir * dist));
    var dx = target - cur;
    if (Math.abs(dx) < 4) {
      clearPetActionState();
      schedulePetIdle(2200);
      return;
    }
    var startPX = launcherPos.x;
    var dur = 900 + Math.min(1400, Math.abs(dx) * 3.6);
    var t0 = 0;
    function step(ts) {
      if (petActiveAction !== 'walk') return;
      if (!t0) t0 = ts;
      var p = Math.min(1, (ts - t0) / dur);
      var e = p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
      launcherPos.x = startPX + dx * e;
      applyPos('launcher');
      if (p < 1) {
        petWalkRaf = requestAnimationFrame(step);
      } else {
        petWalkRaf = 0;
        launcher.classList.remove('ai-pet-walk');
        petActiveAction = '';
        petAtlasIdleNow();
        if (!silent) petLastInteractAt = Date.now();
        savePos('launcher');
        schedulePetIdle(1800 + Math.random() * 1600);
      }
    }
    petWalkRaf = requestAnimationFrame(step);
  }
  function petThrow(vx, vy) {
    var launcher = document.getElementById('ai-launcher');
    if (!launcher) return;
    cancelPetIdle();
    clearPetActionState();
    petActiveAction = 'thrown';
    launcher.classList.add('ai-pet-thrown');
    petAtlasSet(4, true);
    var r = launcher.getBoundingClientRect();
    var lw = launcher.offsetWidth || 112;
    var lh = launcher.offsetHeight || 128;
    var x = r.left;
    var y = r.top;
    var vxV = Math.max(-2.4, Math.min(2.4, vx || 0));
    var vyV = Math.max(-2.2, Math.min(2.2, vy || 0));
    var minX = 8;
    var maxX = Math.max(minX, window.innerWidth - lw - 8);
    var minY = 6;
    var maxY = Math.max(minY, window.innerHeight - lh);
    var cs = window.getComputedStyle(launcher);
    var cssRight = parseFloat(cs.right);
    var cssBottom = parseFloat(cs.bottom);
    if (!isFinite(cssRight)) cssRight = 0;
    if (!isFinite(cssBottom)) cssBottom = 0;
    var baseLeft = window.innerWidth - cssRight - lw;
    var baseTop = window.innerHeight - cssBottom - lh;
    var last = 0;
    var startTime = 0;
    function place() {
      launcherPos.x = x - baseLeft;
      launcherPos.y = y - baseTop;
      applyPos('launcher');
    }
    function step(ts) {
      if (petActiveAction !== 'thrown') return;
      if (!last) { last = ts; startTime = ts; }
      var dt = Math.min(32, ts - last);
      last = ts;
      vyV += 0.0026 * dt;
      vxV *= Math.pow(0.995, dt / 16);
      vyV *= Math.pow(0.997, dt / 16);
      x += vxV * dt;
      y += vyV * dt;
      if (x < minX) { x = minX; vxV = Math.abs(vxV) * 0.45; }
      else if (x > maxX) { x = maxX; vxV = -Math.abs(vxV) * 0.45; }
      if (y < minY) { y = minY; vyV = Math.abs(vyV) * 0.35; }
      if (y > maxY) {
        y = maxY;
        if (vyV > 0.25) {
          vyV = -vyV * 0.42;
          vxV *= 0.7;
          emitPetFx('spark', 2);
        } else {
          vyV = 0;
          vxV *= 0.78;
        }
      }
      launcher.style.setProperty('--ai-skin-tilt', Math.max(-16, Math.min(16, vxV * 6)).toFixed(1) + 'deg');
      place();
      var settled = (y >= maxY - 0.5 && Math.abs(vyV) < 0.12 && Math.abs(vxV) < 0.06);
      var timeout = ts - startTime > 2600;
      if (!settled && !timeout) {
        petThrowRaf = requestAnimationFrame(step);
      } else {
        petThrowRaf = 0;
        launcher.classList.remove('ai-pet-thrown');
        launcher.style.setProperty('--ai-skin-tilt', '0deg');
        petActiveAction = '';
        petAtlasIdleNow();
        savePos('launcher');
        playLauncherMood('drop');
        emitPetFx('star', 4);
        showPetBubble(pickPetLine('drop'), 1300);
        petLastInteractAt = Date.now();
        schedulePetIdle(2500);
      }
    }
    petThrowRaf = requestAnimationFrame(step);
  }
  function petResetHome() {
    var launcher = document.getElementById('ai-launcher');
    if (!launcher) return;
    closePetMenu();
    if (launcherOpen) closeLauncher();
    cancelPetIdle();
    clearPetActionState();
    setStatus('');
    launcherPos.x = 0;
    launcherPos.y = 0;
    applyPos('launcher');
    savePos('launcher');
    playLauncherMood('drop');
    emitPetFx('star', 4);
    showPetBubble(pickPetLine('reset'), 1200);
    petLastInteractAt = Date.now();
    petActiveAction = 'home';
    petAtlasSet(4, true);
    petActionTimer = setTimeout(function () {
      petActionTimer = null;
      petActiveAction = '';
      petAtlasIdleNow();
      schedulePetIdle(2600);
    }, 900);
  }
  function petPerform(action, silent) {
    var launcher = document.getElementById('ai-launcher');
    if (!launcher || !launcher.classList.contains('has-skin')) return;
    if (launcher.classList.contains('cw-dragging') || petActiveAction === 'thrown') return;
    closePetMenu();
    if (launcherOpen) closeLauncher();
    cancelPetIdle();
    if (!silent) petLastInteractAt = Date.now();
    if (action === 'pet') { petPatted(); return; }
    if (action === 'home') { petResetHome(); return; }
    clearPetActionState();
    var nextDelay = silent ? (1700 + Math.random() * 1400) : 2400;
    if (action === 'hop') {
      petActiveAction = 'hop';
      petAtlasSet(4, true);
      playLauncherMood('hop');
      emitPetFx('spark', silent ? 2 : 4);
      if (!silent) showPetBubble(pickPetLine('happy'), 1200);
      petActionTimer = setTimeout(function () {
        petActionTimer = null;
        petActiveAction = '';
        petAtlasIdleNow();
        schedulePetIdle(nextDelay);
      }, 920);
      return;
    }
    if (action === 'wave') {
      petActiveAction = 'wave';
      petAtlasSet(3, true);
      launcher.classList.add('ai-pet-wave');
      if (!silent) showPetBubble(pickPetLine('wave'), 1400);
      emitPetFx('star', silent ? 2 : 3);
      petActionTimer = setTimeout(function () {
        petActionTimer = null;
        launcher.classList.remove('ai-pet-wave');
        petActiveAction = '';
        petAtlasIdleNow();
        schedulePetIdle(nextDelay);
      }, 1280);
      return;
    }
    if (action === 'look') {
      petActiveAction = 'look';
      petAtlasSet(7, true);
      launcher.classList.add('ai-pet-look');
      petActionTimer = setTimeout(function () {
        petActionTimer = null;
        launcher.classList.remove('ai-pet-look');
        petActiveAction = '';
        petAtlasIdleNow();
        schedulePetIdle(nextDelay);
      }, 2300 + Math.random() * 600);
      return;
    }
    if (action === 'think') {
      petActiveAction = 'think';
      petAtlasSet(6, true);
      launcher.classList.add('ai-pet-think');
      petActionTimer = setTimeout(function () {
        petActionTimer = null;
        launcher.classList.remove('ai-pet-think');
        petActiveAction = '';
        petAtlasIdleNow();
        schedulePetIdle(nextDelay);
      }, 2300 + Math.random() * 700);
      return;
    }
    if (action === 'sulk') {
      petActiveAction = 'sulk';
      petAtlasSet(8, true);
      launcher.classList.add('ai-pet-sulk');
      if (!silent) {
        showPetBubble(pickPetLine('sulk'), 1400);
        emitPetFx('spark', 1);
      }
      petActionTimer = setTimeout(function () {
        petActionTimer = null;
        launcher.classList.remove('ai-pet-sulk');
        petActiveAction = '';
        petAtlasIdleNow();
        schedulePetIdle(nextDelay);
      }, 2200 + Math.random() * 500);
      return;
    }
    if (action === 'peek') {
      petActiveAction = 'peek';
      launcher.classList.add('ai-pet-peek');
      if (!silent) showPetBubble('偷偷看一眼～', 1400);
      petActionTimer = setTimeout(function () {
        petActionTimer = null;
        launcher.classList.remove('ai-pet-peek');
        petActiveAction = '';
        petAtlasIdleNow();
        schedulePetIdle(nextDelay);
      }, 1750);
      return;
    }
    if (action === 'sleep') {
      petActiveAction = 'sleep';
      launcher.classList.add('ai-pet-sleep');
      if (!silent) showPetBubble(pickPetLine('sleep'), 1500);
      emitPetFx('zzz', 4);
      petFxTimer = setTimeout(function () { petFxTimer = null; emitPetFx('zzz', 3); }, 1500);
      petActionTimer = setTimeout(function () {
        petActionTimer = null;
        launcher.classList.remove('ai-pet-sleep');
        if (!silent) showPetBubble(pickPetLine('wake'), 1400);
        emitPetFx('spark', 2);
        petActiveAction = '';
        petAtlasIdleNow();
        schedulePetIdle(nextDelay + 500);
      }, silent ? 3200 : 4300);
      return;
    }
    if (action === 'walk') { petWalk(silent); }
  }

  function normalizeSkin(meta) {
    if (!meta || !meta.enabled || !meta.url) return null;
    return {
      src: String(meta.url),
      name: meta.name || '自定义形象',
      version: String(meta.version || meta.url || ''),
      updated_at: meta.updated_at || ''
    };
  }

  function applySkin(meta) {
    var next = normalizeSkin(meta);
    var launcher = document.getElementById('ai-launcher');
    if (!launcher) return;
    var changed = (!customSkin && next) || (customSkin && !next) ||
      (customSkin && next && (customSkin.src !== next.src || customSkin.version !== next.version));
    customSkin = next;
    var img = document.getElementById('ai-skin-img');
    syncPetVisual();
    if (img) {
      if (customSkin) {
        img.alt = customSkin.name || '自定义悬浮球形象';
        if (img.getAttribute('src') !== customSkin.src) img.src = customSkin.src;
      } else {
        img.removeAttribute('src');
        img.alt = '';
      }
    }
    launcher.style.setProperty('--ai-skin-scale', '1');
    resetPetLook();
    if (changed) {
      closePetMenu();
      cancelPetIdle();
      clearPetActionState();
      petAtlasIdleNow();
      if (hasPetVisual()) schedulePetIdle(1200);
    }
    if (changed && hasPetVisual()) setTimeout(function () { playLauncherMood('happy'); }, 260);
  }

  function refreshWidgetSkin() {
    fetch('/api/widget-skin', { cache: 'no-store' }).then(function (r) {
      return r.ok ? r.json() : null;
    }).then(function (meta) {
      if (!meta || typeof meta.enabled !== 'boolean') return;
      var next = normalizeSkin(meta);
      var same = (!customSkin && !next) ||
        (customSkin && next && customSkin.src === next.src && customSkin.version === next.version);
      if (!same) applySkin(meta);
    }).catch(function () {});
  }

  
  function openLauncher() {
    var launcher = document.getElementById('ai-launcher');
    if (!launcher) return;
    launcher.classList.add('open');
    launcherOpen = true;
    layoutFan();
  }

  function closeLauncher() {
    var launcher = document.getElementById('ai-launcher');
    if (launcher) launcher.classList.remove('open');
    launcherOpen = false;
  }

  function toggleLauncher() {
    if (launcherOpen) closeLauncher(); else openLauncher();
  }

  function snapLauncherToEdge() {
    var launcher = document.getElementById('ai-launcher');
    if (!launcher) return;
    var r = launcher.getBoundingClientRect();
    var isPet = launcher.classList.contains('has-skin');
    var threshold = 46;
    var bottomThreshold = isPet ? 86 : 46;
    var bottomMargin = isPet ? 0 : 16;
    var dx = 0, dy = 0;
    if (r.left < threshold) dx = 12 - r.left;
    else if (window.innerWidth - r.right < threshold) dx = (window.innerWidth - 12) - r.right;
    if (r.top < threshold) dy = 16 - r.top;
    else if (window.innerHeight - r.bottom < bottomThreshold) dy = (window.innerHeight - bottomMargin) - r.bottom;
    if (dx || dy) {
      launcherPos.x += dx;
      launcherPos.y += dy;
      applyPos('launcher');
    }
  }

  function startLauncherDrag(e) {
    if (e.button != null && e.button !== 0) return;
    var launcher = document.getElementById('ai-launcher');
    var core = document.getElementById('ai-core');
    if (!launcher || !core) return;
    var sx = e.clientX, sy = e.clientY;
    var ox = launcherPos.x, oy = launcherPos.y;
    var moved = false;
    var picked = false;
    var finished = false;
    var pid = e.pointerId;
    var lastX = sx, lastY = sy, lastT = performance.now();
    var velX = 0, velY = 0;
    // 按下立即捕获指针并绑定完整结束清理，防止指针离开核心后 pointerup 丢失，残留监听让鼠标经过也拖动
    try { core.setPointerCapture(pid); } catch (err) {}
    launcher.classList.add('cw-dragging');
    function onMove(ev) {
      if (pid != null && ev.pointerId !== pid) return;
      var dx = ev.clientX - sx, dy = ev.clientY - sy;
      if (!moved) {
        if (Math.abs(dx) <= 4 && Math.abs(dy) <= 4) return;
        moved = true;
        closeLauncher();
        if (!picked) {
          picked = true;
          launcher.classList.add('ai-pet-picked');
          launcher.style.setProperty('--ai-skin-scale', '.96');
          showPetBubble(pickPetLine('pick'), 1100);
          emitPetFx('spark', 3);
        }
      }
      ev.preventDefault();
      var now = performance.now();
      var dtv = now - lastT;
      if (dtv > 0 && dtv < 130) {
        velX = velX * 0.35 + ((ev.clientX - lastX) / dtv) * 0.65;
        velY = velY * 0.35 + ((ev.clientY - lastY) / dtv) * 0.65;
      }
      lastX = ev.clientX;
      lastY = ev.clientY;
      lastT = now;
      launcherPos.x = ox + dx;
      launcherPos.y = oy + dy;
      applyPos('launcher');
      var tilt = Math.max(-12, Math.min(12, dx / 5));
      launcher.style.setProperty('--ai-skin-tilt', tilt.toFixed(1) + 'deg');
    }
    function onEnd(ev) {
      if (finished) return;
      finished = true;
      launcher.classList.remove('cw-dragging');
      launcher.classList.remove('ai-pet-picked');
      launcher.style.setProperty('--ai-skin-scale', '1');
      resetPetLook();
      try { core.releasePointerCapture(pid); } catch (err) {}
      core.removeEventListener('pointermove', onMove);
      core.removeEventListener('pointerup', onEnd);
      core.removeEventListener('pointercancel', onEnd);
      core.removeEventListener('lostpointercapture', onEnd);
      if (moved) {
        suppressLauncherClick = true;
        setTimeout(function () { suppressLauncherClick = false; }, 180);
        if (performance.now() - lastT > 120) { velX = 0; velY = 0; }
        if (hasPetVisual()) {
          var releaseSpeed = Math.sqrt(velX * velX + velY * velY);
          if (releaseSpeed > 0.55) {
            petThrow(velX, velY);
          } else {
            cancelPetIdle();
            clearPetActionState();
            launcherPos.x = ox + (lastX - sx);
            launcherPos.y = oy + (lastY - sy);
            applyPos('launcher');
            savePos('launcher');
            playLauncherMood('drop');
            emitPetFx('star', 3);
            showPetBubble(pickPetLine('drop'), 1200);
            petLastInteractAt = Date.now();
            schedulePetIdle(2800);
          }
        } else {
          snapLauncherToEdge();
          applyPos('launcher');
          savePos('launcher');
          playLauncherMood('drop');
          emitPetFx('star', 4);
          showPetBubble(pickPetLine('drop'), 1300);
        }
      }
    }
    core.addEventListener('pointermove', onMove);
    core.addEventListener('pointerup', onEnd);
    core.addEventListener('pointercancel', onEnd);
    core.addEventListener('lostpointercapture', onEnd);
  }

  function openAgent(key) {
    closeLauncher();
    playLauncherMood('happy');
    var names = { chat: '客服', go: '围棋对战', video_extract: '视频提取', stock: '股票行情', product_guide: '商品导购', paper_writer: '论文助手', product_audit: '商品审核' };
    if (key === 'chat') {
      toggle();
      var p = document.getElementById('cw-panel');
      var opened = p && !p.classList.contains('hidden');
      setStatus(opened ? '已唤醒 · 客服' : 'AI 中枢', opened ? 6000 : 0);
      return;
    }
    close();
    if (window.GoWidget) window.GoWidget.close();
    if (window.VideoExtractWidget) window.VideoExtractWidget.close();
    if (window.StockWidget) window.StockWidget.close();
    if (window.ProductGuideWidget) window.ProductGuideWidget.close();
    if (key !== 'paper_writer' && window.PaperWriterWidget) window.PaperWriterWidget.close();
    if (window.ProductAuditWidget) window.ProductAuditWidget.close();
    setStatus('已唤醒 · ' + (names[key] || '智能体'), 6000);
    if (key === 'go') {
      if (window.GoWidget) window.GoWidget.toggle();
      return;
    }
    if (key === 'video_extract') {
      var openVe = function () { if (window.VideoExtractWidget) window.VideoExtractWidget.toggle(); };
      if (window.VideoExtractWidget) { openVe(); return; }
      var vs = document.createElement('script');
      vs.src = '/video_extract.js';
      vs.onload = openVe;
      document.head.appendChild(vs);
      return;
    }
    if (key === 'stock') {
      var openSa = function () { if (window.StockWidget) window.StockWidget.toggle(); };
      if (window.StockWidget) { openSa(); return; }
      var ss = document.createElement('script');
      ss.src = '/stock_agent.js';
      ss.onload = openSa;
      document.head.appendChild(ss);
      return;
    }
    if (key === 'product_guide') {
      var openPg = function () { if (window.ProductGuideWidget) window.ProductGuideWidget.toggle(); };
      if (window.ProductGuideWidget) { openPg(); return; }
      var ps = document.createElement('script');
      ps.src = '/product_guide.js?v=20261229a';
      ps.onload = openPg;
      document.head.appendChild(ps);
      return;
    }
    if (key === 'paper_writer') {
      var openPw = function () { if (window.PaperWriterWidget) window.PaperWriterWidget.open(); };
      if (window.PaperWriterWidget) { openPw(); return; }
      var pws = document.createElement('script');
      pws.src = '/paper_writer.js?v=20261229k';
      pws.onload = openPw;
      document.head.appendChild(pws);
      return;
    }
    if (key === 'product_audit') {
      var openPa = function () { if (window.ProductAuditWidget) window.ProductAuditWidget.toggle(); };
      if (window.ProductAuditWidget) { openPa(); return; }
      var pas = document.createElement('script');
      pas.src = '/product_audit.js';
      pas.onload = openPa;
      document.head.appendChild(pas);
    }
  }

  var ICON_PATHS = {
    copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1"/>',
    like: '<path d="M7 10v10H4V10z"/><path d="M7 10l4-6c1.4 0 2 1 2 2l-1 4h6c1.2 0 1.9 1 1.7 2l-1.6 7c-.2 1-1 1.6-2 1.6H7"/>',
    dislike: '<path d="M7 4v10H4V4z"/><path d="M7 14l4 6c1.4 0 2-1 2-2l-1-4h6c1.2 0 1.9-1 1.7-2l-1.6-7C17.9 4 17.1 3.4 16 3.4H7"/>',
    retry: '<path d="M20 11a8 8 0 1 0-2.3 6.3"/><path d="M20 4v7h-7"/>',
    flow: '<rect x="2" y="3" width="7" height="5" rx="1"/><rect x="15" y="3" width="7" height="5" rx="1"/><rect x="15" y="16" width="7" height="5" rx="1"/><path d="M5.5 8v7a4 4 0 0 0 4 4H15M9 3h6"/>',
    result: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 9h10M7 13h6"/>',
    binding: '<path d="M9 12H5a4 4 0 0 1 0-8h4M15 20h4a4 4 0 0 0 0-8h-4M8 16h8"/>'
  };

  function icon(name) {
    var ns = 'http://www.w3.org/2000/svg';
    var svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.innerHTML = ICON_PATHS[name] || '';
    return svg;
  }

  function renderProductCard(card) {
    var wrap = document.createElement('div');
    wrap.className = 'cw-card cw-prod';
    var ph = document.createElement('div');
    ph.className = 'cw-prod-img ph';
    ph.textContent = '▧';
    if (card.image) {
      var img = document.createElement('img');
      img.className = 'cw-prod-img';
      img.src = card.image;
      img.alt = card.title || '商品主图';
      img.onerror = function () { img.parentNode.replaceChild(ph, img); };
      wrap.appendChild(img);
    } else {
      wrap.appendChild(ph);
    }
    var main = document.createElement('div');
    main.className = 'cw-prod-main';
    var t = document.createElement('div');
    t.className = 'cw-prod-title';
    t.textContent = card.title || '未命名商品';
    main.appendChild(t);
    if (card.code) {
      var code = document.createElement('button');
      code.type = 'button';
      code.className = 'cw-prod-code';
      code.textContent = card.code;
      code.title = '点击复制编码';
      code.addEventListener('click', function () {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(card.code).then(function () {
            var old = code.textContent;
            code.textContent = '已复制';
            setTimeout(function () { code.textContent = old; }, 1200);
          }, function () {});
        }
      });
      main.appendChild(code);
    }
    var meta = [card.brand, card.category].filter(Boolean).join(' · ');
    if (meta) {
      var m = document.createElement('div');
      m.className = 'cw-prod-meta';
      m.textContent = meta;
      main.appendChild(m);
    }
    if (card.price != null && card.price !== '') {
      var p = document.createElement('div');
      p.className = 'cw-prod-price';
      p.textContent = '¥' + card.price;
      main.appendChild(p);
    }
    wrap.appendChild(main);
    return wrap;
  }

  function renderCard(card) {
    if (card.type === 'product') return renderProductCard(card);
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

  // ---------- 语音、附件与预览 ----------
  function fmtSize(n) {
    n = Number(n) || 0;
    if (n < 1024) return n + ' B';
    if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB';
    return (n / 1024 / 1024).toFixed(1) + ' MB';
  }

  function showTip(msg) {
    var tip = document.getElementById('cw-tip');
    if (!tip) return;
    tip.textContent = msg || '';
    tip.classList.toggle('show', !!msg);
  }

  function saveDraft() {
    try {
      var v = document.getElementById('cw-input').value;
      if (v) localStorage.setItem(DRAFT_KEY, v);
      else localStorage.removeItem(DRAFT_KEY);
    } catch (e) {}
  }

  function loadDraft() {
    try {
      var v = localStorage.getItem(DRAFT_KEY) || '';
      var el = document.getElementById('cw-input');
      if (el) el.value = v;
    } catch (e) {}
  }

  function openLightbox(src, kind) {
    var box = document.getElementById('cw-lightbox');
    if (!box) return;
    box.textContent = '';
    var close = document.createElement('button');
    close.type = 'button';
    close.className = 'cw-lightbox-close';
    close.textContent = '×';
    close.setAttribute('aria-label', '关闭预览');
    var view = document.createElement(kind === 'pdf' ? 'iframe' : 'img');
    if (kind === 'pdf') view.src = src;
    else { view.src = src; view.alt = '附件预览'; }
    close.addEventListener('click', function () { box.classList.remove('show'); box.textContent = ''; });
    box.addEventListener('click', function (e) {
      if (e.target === box) { box.classList.remove('show'); box.textContent = ''; }
    });
    box.appendChild(close);
    box.appendChild(view);
    box.classList.add('show');
  }

  function fileCard(att) {
    var a = document.createElement('a');
    a.className = 'cw-att-file';
    a.href = att.url || '#';
    a.setAttribute('download', att.name || 'file');
    var ico = document.createElement('span');
    ico.className = 'cw-att-ico';
    ico.textContent = (att.name.split('.').pop() || 'FILE').slice(0, 4).toUpperCase();
    var meta = document.createElement('span');
    meta.className = 'cw-att-meta';
    var nm = document.createElement('div');
    nm.className = 'cw-att-name';
    nm.textContent = att.name || '未命名文件';
    var sz = document.createElement('div');
    sz.className = 'cw-att-size';
    sz.textContent = fmtSize(att.size);
    meta.appendChild(nm); meta.appendChild(sz);
    a.appendChild(ico); a.appendChild(meta);
    return a;
  }

  function renderAttachment(att) {
    var name = String(att.name || '').toLowerCase();
    var mime = String(att.mime || '').toLowerCase();
    var url = att.url || '';
    var kind = /\.png$|\.jpg$|\.jpeg$|\.gif$|\.webp$/.test(name) || mime.indexOf('image/') === 0
      ? 'image'
      : /\.mp4$|\.webm$/.test(name) || mime.indexOf('video/') === 0
        ? 'video'
        : /\.pdf$/.test(name) || mime === 'application/pdf' ? 'pdf' : 'file';
    if (kind === 'file' || !url) return fileCard(att);
    var wrap = document.createElement('div');
    wrap.className = 'cw-att-wrap';
    var view;
    if (kind === 'image') {
      view = document.createElement('img');
      view.className = 'cw-att-img';
      view.addEventListener('click', function () { openLightbox(url, 'image'); });
    } else if (kind === 'video') {
      view = document.createElement('video');
      view.className = 'cw-att-video';
      view.controls = true;
      view.preload = 'metadata';
    } else {
      view = document.createElement('iframe');
      view.className = 'cw-att-pdf';
      view.title = att.name || 'PDF 预览';
      var zoom = document.createElement('button');
      zoom.type = 'button';
      zoom.className = 'cw-att-zoom';
      zoom.textContent = '放大';
      zoom.addEventListener('click', function () { openLightbox(url, 'pdf'); });
      wrap.appendChild(zoom);
    }
    view.src = url;
    view.onerror = function () {
      if (wrap.parentNode) wrap.parentNode.replaceChild(fileCard(att), wrap);
    };
    wrap.insertBefore(view, wrap.firstChild);
    return wrap;
  }

  function appendAttachments(row, atts) {
    if (!atts || !atts.length) return;
    var box = document.createElement('div');
    box.className = 'cw-atts';
    atts.forEach(function (a) { box.appendChild(renderAttachment(a)); });
    row.appendChild(box);
    var msgs = document.getElementById('cw-msgs');
    if (msgs) msgs.scrollTop = msgs.scrollHeight;
  }

  var CHAT_EXT = ['.png', '.jpg', '.jpeg', '.gif', '.webp', '.mp4', '.webm', '.pdf', '.docx', '.xlsx'];

  function handleFiles(list) {
    if (!list || !list.length) return;
    Array.prototype.forEach.call(list, function (f) {
      var ext = ('.' + (f.name.split('.').pop() || '')).toLowerCase();
      if (CHAT_EXT.indexOf(ext) < 0 || f.size > 20 * 1024 * 1024) {
        showTip('不支持的文件或超过 20MB：' + f.name);
        return;
      }
      pendingFiles.push(f);
    });
    renderDraftAtts();
  }

  function renderDraftAtts() {
    var wrap = document.getElementById('cw-draft-atts');
    if (!wrap) return;
    wrap.textContent = '';
    pendingFiles.forEach(function (f, idx) {
      var chip = document.createElement('div');
      chip.className = 'cw-draft-att';
      var nm = document.createElement('span');
      nm.textContent = f.name;
      var sz = document.createElement('em');
      sz.textContent = fmtSize(f.size);
      var rm = document.createElement('b');
      rm.textContent = '×';
      rm.title = '移除';
      rm.addEventListener('click', function () { pendingFiles.splice(idx, 1); renderDraftAtts(); });
      chip.appendChild(nm); chip.appendChild(sz); chip.appendChild(rm);
      wrap.appendChild(chip);
    });
    wrap.classList.toggle('show', pendingFiles.length > 0);
  }

  function uploadAttachment(file) {
    var fd = new FormData();
    fd.append('file', file);
    return fetch('/api/chat/file/upload', { method: 'POST', body: fd })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
      .then(function (res) {
        if (!res.ok || res.data.error) throw new Error(res.data.error || '上传失败');
        return res.data;
      });
  }

  function renderVoiceBtn() {
    var btn = document.getElementById('cw-mic');
    if (!btn) return;
    btn.classList.toggle('rec', voiceMode);
    btn.title = voiceMode ? '关闭语音模式' : '开启语音模式（自动播报）';
    btn.setAttribute('aria-label', btn.title);
  }

  function stopSpeaking() {
    speakSeq++;
    speaking = false;
    if (window.speechSynthesis) {
      try { window.speechSynthesis.cancel(); } catch (e) {}
    }
  }

  function speak(text) {
    var synth = window.speechSynthesis;
    if (!synth || !voiceMode || !text || !text.trim()) return;
    stopSpeaking();
    var seq = speakSeq;
    speaking = true;
    var parts = String(text).replace(/([。！？!?\n])/g, '$1\u0001').split('\u0001').map(function (s) {
      return s.trim();
    }).filter(Boolean);
    if (!parts.length) parts = [String(text).trim()];
    var idx = 0;
    function next() {
      if (!speaking || seq !== speakSeq || idx >= parts.length) {
        if (seq === speakSeq) speaking = false;
        return;
      }
      var u = new SpeechSynthesisUtterance(parts[idx++]);
      u.lang = 'zh-CN';
      u.rate = 1.05;
      var voices = synth.getVoices() || [];
      var zh = voices.filter(function (v) { return /^zh[-_]CN/i.test(v.lang || ''); })[0]
            || voices.filter(function (v) { return /^zh/i.test(v.lang || ''); })[0];
      if (zh) u.voice = zh;
      u.onend = function () { if (seq === speakSeq) next(); };
      u.onerror = function () {
        if (seq === speakSeq) speaking = false;
      };
      try { synth.speak(u); } catch (e) { speaking = false; }
    }
    next();
  }

  function clearVoiceTimers() {
    if (voiceTimer) { clearTimeout(voiceTimer); voiceTimer = null; }
    if (voiceRestartTimer) { clearTimeout(voiceRestartTimer); voiceRestartTimer = null; }
  }

  function flushVoiceText() {
    voiceTimer = null;
    var text = voicePending.trim();
    if (!text) return;
    var input = document.getElementById('cw-input');
    if (busy) {
      voicePending = text;
      return;
    }
    voicePending = '';
    if (input) input.value = text;
    inputSource = 'voice';
    send();
    if (voiceMode) showTip('语音对话中 · 停顿后自动发送，再次点击麦克风关闭');
  }

  function scheduleVoiceFlush(delay) {
    if (voiceTimer) clearTimeout(voiceTimer);
    voiceTimer = setTimeout(flushVoiceText, delay || 700);
  }

  function startRecognition() {
    if (!recognition || voiceStarting || !voiceMode) return;
    voiceStarting = true;
    try { recognition.start(); } catch (e) {}
    voiceStarting = false;
  }

  function ensureMicPermission() {
    if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia) {
      return navigator.mediaDevices.getUserMedia({ audio: true }).then(function (stream) {
        stream.getTracks().forEach(function (t) { t.stop(); });
        return true;
      });
    }
    return Promise.reject(new Error('insecure'));
  }

  function showVoiceError(e) {
    var err = e && (e.error || e.name);
    if (err === 'no-speech' || err === 'aborted') return;
    var tip = '语音识别失败，请重试';
    if (err === 'not-allowed' || err === 'service-not-allowed' || err === 'NotAllowedError' || (e && e.message === 'insecure')) {
      tip = (!window.isSecureContext || !(navigator.mediaDevices && navigator.mediaDevices.getUserMedia))
        ? '当前 HTTP 地址无法使用麦克风，请改用 HTTPS 地址访问'
        : '麦克风权限被拒绝，请在浏览器地址栏允许麦克风后重试';
    } else if (err === 'network') {
      tip = '语音识别服务连接失败，请检查网络';
    }
    showTip(tip);
  }

  function enterVoiceMode() {
    if (voiceMode) return;
    if (!window.SpeechRecognition && !window.webkitSpeechRecognition) return;
    if (!window.isSecureContext || !(navigator.mediaDevices && navigator.mediaDevices.getUserMedia)) {
      showTip('当前 HTTP 地址无法使用麦克风，请改用 HTTPS 地址访问');
      return;
    }
    voiceMode = true;
    voicePending = '';
    stopSpeaking();
    renderVoiceBtn();
    showTip('正在请求麦克风权限…');
    ensureMicPermission().then(function () {
      if (!voiceMode) return;
      startRecognition();
      showTip('语音对话中 · 停顿后自动发送，再次点击麦克风关闭');
    }).catch(function (e) {
      if (!voiceMode) return;
      showVoiceError(e);
      exitVoiceMode();
      showTip('麦克风权限被拒绝，请在浏览器地址栏允许麦克风后重试');
    });
  }

  function exitVoiceMode() {
    voiceMode = false;
    voicePending = '';
    clearVoiceTimers();
    stopSpeaking();
    if (recognition) {
      try { recognition.stop(); } catch (e) {}
    }
    renderVoiceBtn();
    showTip('已关闭语音模式');
    var input = document.getElementById('cw-input');
    if (input && !input.value) input.focus();
  }

  function initVoice() {
    var btn = document.getElementById('cw-mic');
    var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) {
      btn.disabled = true;
      btn.title = '当前浏览器不支持语音输入';
      btn.setAttribute('aria-label', btn.title);
      return;
    }
    recognition = new SR();
    recognition.lang = 'zh-CN';
    recognition.interimResults = true;
    recognition.continuous = true;
    recognition.maxAlternatives = 1;
    recognition.onstart = function () {
      inputSource = 'voice';
      showTip('语音对话中 · 停顿后自动发送，再次点击麦克风关闭');
    };
    recognition.onspeechstart = function () {
      stopSpeaking();
      if (voiceTimer) { clearTimeout(voiceTimer); voiceTimer = null; }
    };
    recognition.onresult = function (e) {
      if (!voiceMode) return;
      var interim = '', gotFinal = false;
      var from = (typeof e.resultIndex === 'number') ? e.resultIndex : 0;
      for (var i = from; i < e.results.length; i++) {
        var res = e.results[i];
        var txt = res[0] ? res[0].transcript : '';
        if (res.isFinal) { voicePending += txt; gotFinal = true; }
        else interim += txt;
      }
      var input = document.getElementById('cw-input');
      if (input) input.value = (voicePending + interim).trim();
      if (gotFinal) scheduleVoiceFlush(700);
    };
    recognition.onerror = function (e) {
      if (!voiceMode) return;
      showVoiceError(e);
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed') exitVoiceMode();
    };
    recognition.onend = function () {
      if (!voiceMode) return;
      if (voicePending.trim()) flushVoiceText();
      if (voiceRestartTimer) clearTimeout(voiceRestartTimer);
      voiceRestartTimer = setTimeout(function () {
        if (voiceMode) startRecognition();
      }, 300);
    };
    btn.addEventListener('click', function () {
      if (voiceMode) exitVoiceMode(); else enterVoiceMode();
    });
    renderVoiceBtn();
  }

  // 剥离回复文本末尾的「选项：标签」行（逐项一行），选项改由按钮呈现
  function stripOptionLines(text) {
    var lines = String(text || '').split('\n');
    while (lines.length) {
      var t = lines[lines.length - 1].trim();
      if (/^选项\s*[:：]/.test(t)) lines.pop();
      else break;
    }
    return lines.join('\n').replace(/\n+$/, '');
  }

  // 结构化选项渲染为可点击按钮，点击即作为用户消息发送
  function appendOptions(row, options, slice) {
    if (!options.length) return;
    var wrap = document.createElement('div');
    wrap.className = 'cw-options';
    options.forEach(function (opt) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'cw-option';
      b.textContent = opt.label || opt.value || '';
      b.addEventListener('click', function () {
        if (busy || !b.textContent.trim()) return;
        Array.prototype.forEach.call(wrap.querySelectorAll('.cw-option'), function (x) { x.disabled = true; });
        b.classList.add('chosen');
        var text = b.textContent;
        addMsg('user', text);
        history.push({ role: 'user', content: text });
        runChat(history.slice());
      });
      wrap.appendChild(b);
    });
    row.appendChild(wrap);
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
      if (stopTyping) {
        clearInterval(timer);
        return;
      }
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

  function addMsg(role, text, trace, atts) {
    var msgs = document.getElementById('cw-msgs');
    var row = document.createElement('div');
    row.className = 'cw-row ' + (role === 'user' ? 'user' : 'bot');
    var b = document.createElement('div');
    b.className = 'cw-bubble';
    b.textContent = text;
    row.appendChild(b);
    if (atts && atts.length) appendAttachments(row, atts);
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

  function stopGeneration() {
    stopTyping = true;
    stopSpeaking();
    if (abortCtrl) { try { abortCtrl.abort(); } catch (e) {} }
    busy = false;
    var btn = document.getElementById('cw-send');
    if (btn) { btn.disabled = false; btn.textContent = '发送'; btn.classList.remove('stop'); }
    showTip('已停止生成');
  }

  function runChat(slice) {
    if (busy) return;
    busy = true;
    stopTyping = false;
    var btn = document.getElementById('cw-send');
    btn.disabled = true;
    btn.textContent = '停止';
    btn.classList.add('stop');
    var msgs = document.getElementById('cw-msgs');
    var pending = waitBubble(msgs);
    var source = inputSource;
    abortCtrl = (typeof AbortController !== 'undefined') ? new AbortController() : null;
    var opts = {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ messages: slice, input_source: source })
    };
    if (abortCtrl) opts.signal = abortCtrl.signal;
    fetch('/api/chat', opts).then(function (r) { return r.json(); }).then(function (data) {
      pending.remove();
      if (stopTyping) return;
      if (data.error) {
        msgs.appendChild(errorCard('出错了：' + data.error, slice));
        msgs.scrollTop = msgs.scrollHeight;
        return;
      }
      var reply = data.reply || '';
      // 选项由后端以结构化数据下发，回复文本末尾的「选项：xx」行只作兜底展示，这里剥离避免重复
      var options = (data.route && data.route.options) || [];
      var cleanReply = stripOptionLines(reply);
      var row = document.createElement('div');
      row.className = 'cw-row bot';
      var bub = document.createElement('div');
      bub.className = 'cw-bubble';
      row.appendChild(bub);
      msgs.appendChild(row);
      typeText(bub, cleanReply, function () {
        if (stopTyping) return;
        appendOptions(row, options, slice);
        appendActions(row, reply, slice);
        var tr = renderTrace(data.trace);
        if (tr) { row.classList.add('with-trace'); row.appendChild(tr); }
        (data.cards || []).forEach(function (c) { row.appendChild(renderCard(c)); });
        msgs.scrollTop = msgs.scrollHeight;
        speak(cleanReply);
      });
      history.push({ role: 'assistant', content: reply });
    }).catch(function (e) {
      if (stopTyping) return;
      pending.remove();
      msgs.appendChild(errorCard('连接失败：' + e.message, slice));
      msgs.scrollTop = msgs.scrollHeight;
    }).finally(function () {
      busy = false;
      abortCtrl = null;
      btn.disabled = false;
      btn.textContent = '发送';
      btn.classList.remove('stop');
      inputSource = voiceMode ? 'voice' : 'text';
      if (voiceMode && voicePending.trim()) {
        scheduleVoiceFlush(300);
      } else if (!stopTyping) {
        document.getElementById('cw-input').focus();
      }
    });
  }

  function send() {
    if (busy) return;
    var input = document.getElementById('cw-input');
    var text = input.value.trim();
    var files = pendingFiles.slice();
    if (!text && !files.length) return;
    var source = inputSource;
    stopSpeaking();
    input.value = '';
    saveDraft();
    pendingFiles = [];
    renderDraftAtts();
    showTip(voiceMode ? '语音对话中 · 停顿后自动发送，再次点击麦克风关闭' : '');
    function proceed(atts) {
      var msg = { role: 'user', content: text };
      if (atts && atts.length) msg.attachments = atts;
      addMsg('user', text, null, atts);
      history.push(msg);
      inputSource = source;
      runChat(history.slice());
    }
    if (!files.length) { proceed([]); return; }
    showTip('正在上传附件…');
    Promise.all(files.map(uploadAttachment)).then(function (items) {
      showTip('');
      proceed(items.map(function (x) {
        return { fileId: x.fileId, name: x.filename, size: x.size, mime: x.mime, url: x.url };
      }));
    }).catch(function (e) {
      showTip('附件上传失败：' + e.message);
      pendingFiles = files;
      renderDraftAtts();
    });
  }

  function close() {
    if (voiceMode) exitVoiceMode(); else stopSpeaking();
    var panel = document.getElementById('cw-panel');
    if (panel) panel.classList.add('hidden');
  }

  function toggle() {
    var panel = document.getElementById('cw-panel');
    var hidden = panel.classList.toggle('hidden');
    if (hidden) {
      if (voiceMode) exitVoiceMode(); else stopSpeaking();
    } else {
      anchorPanel(document.getElementById('cw-entry'), panel);
      clampPanelInView(panel);
      if (window.GoWidget) window.GoWidget.close();
      if (window.VideoExtractWidget) window.VideoExtractWidget.close();
      if (window.StockWidget) window.StockWidget.close();
      if (window.ProductGuideWidget) window.ProductGuideWidget.close();
      if (window.PaperWriterWidget) window.PaperWriterWidget.close();
      if (window.ProductAuditWidget) window.ProductAuditWidget.close();
      var badge = document.getElementById('cw-badge');
      if (badge) badge.classList.remove('show');
      document.getElementById('cw-input').focus();
    }
  }

  function applyEntries(entries) {
    if (!entries) return;
    var chatEntry = document.getElementById('cw-entry');
    var goEntry = document.getElementById('gw-entry');
    var veEntry = document.getElementById('ve-entry');
    var saEntry = document.getElementById('sa-entry');
    var pgEntry = document.getElementById('pg-entry');
    var paEntry = document.getElementById('pa-entry');
    if (chatEntry) chatEntry.classList.toggle('off', entries.chat === false);
    if (goEntry) goEntry.classList.toggle('off', entries.go === false);
    if (veEntry) veEntry.classList.toggle('off', entries.video_extract === false);
    if (saEntry) saEntry.classList.toggle('off', entries.stock === false);
    if (pgEntry) pgEntry.classList.toggle('off', entries.product_guide === false);
    if (paEntry) paEntry.classList.toggle('off', entries.product_audit === false);
    if (entries.chat === false) close();
    if (entries.go === false && window.GoWidget) window.GoWidget.close();
    if (entries.video_extract === false && window.VideoExtractWidget) window.VideoExtractWidget.close();
    if (entries.stock === false && window.StockWidget) window.StockWidget.close();
    if (entries.product_guide === false && window.ProductGuideWidget) window.ProductGuideWidget.close();
    if (entries.paper_writer === false && window.PaperWriterWidget) window.PaperWriterWidget.close();
    if (entries.product_audit === false && window.ProductAuditWidget) window.ProductAuditWidget.close();
    var launcher = document.getElementById('ai-launcher');
    if (launcher) {
      launcher.querySelectorAll('.ai-agent').forEach(function (b) {
        var k = b.getAttribute('data-agent');
        b.classList.toggle('off', entries[k] === false);
      });
      var anyOn = ['chat', 'go', 'video_extract', 'stock', 'product_guide', 'paper_writer', 'product_audit'].some(function (k) { return entries[k] !== false; });
      launcher.classList.toggle('off', !anyOn);
    }
    var saved = entries.pos || {};
    if (saved.launcher && typeof saved.launcher.x === 'number' && typeof saved.launcher.y === 'number') {
      launcherPos.x = saved.launcher.x;
      launcherPos.y = saved.launcher.y;
    }
    applyPos('launcher');
  }

  function loadConfig() {
    fetch('/api/config', { cache: 'no-store' }).then(function (r) { return r.json(); }).then(function (cfg) {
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
      applyEntries(cfg.entries);
      if (cfg.widget_skin) applySkin(cfg.widget_skin);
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
          '<div class="cw-draft-atts" id="cw-draft-atts"></div>' +
          '<div class="cw-tip" id="cw-tip"></div>' +
          '<div class="cw-tools">' +
            '<button class="cw-tool" id="cw-mic" type="button" title="开启语音模式（自动播报）" aria-label="开启语音模式（自动播报）">' +
              '<svg viewBox="0 0 24 24"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3M9 21h6"/></svg>' +
            '</button>' +
            '<button class="cw-tool" id="cw-attach" type="button" title="发送文件" aria-label="发送文件">' +
              '<svg viewBox="0 0 24 24"><path d="M21 11.5l-8.5 8.5a5 5 0 0 1-7-7l9-9a3.5 3.5 0 0 1 5 5l-9 9a2 2 0 0 1-3-3l8-8"/></svg>' +
            '</button>' +
          '</div>' +
          '<input class="cw-input" id="cw-input" placeholder="输入你的问题" aria-label="输入消息">' +
          '<button class="cw-send" id="cw-send">发送</button>' +
          '<input type="file" id="cw-file-input" multiple accept=".png,.jpg,.jpeg,.gif,.webp,.mp4,.webm,.pdf,.docx,.xlsx" style="display:none">' +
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
      '<div class="cw-entry" id="cw-entry" title="按住拖动移动客服入口">' +
        '<button class="cw-fab" id="cw-fab" title="按住拖动，点击联系客服" aria-label="按住拖动，点击联系客服">' +
          '<svg viewBox="0 0 24 24"><path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5 8 8 0 0 1-3.4-.8L4 20l1.6-4.6a7.5 7.5 0 1 1 14.4-3.9z"/><circle cx="9" cy="11.5" r=".7" fill="currentColor" stroke="none"/><circle cx="12.5" cy="11.5" r=".7" fill="currentColor" stroke="none"/><circle cx="16" cy="11.5" r=".7" fill="currentColor" stroke="none"/></svg>' +
          '<span class="cw-badge" id="cw-badge"></span>' +
        '</button>' +
      '</div>' +
      '<div class="cw-entry" id="gw-entry" title="按住拖动移动围棋入口">' +
        '<button class="cw-fab gw-fab" id="gw-fab" title="按住拖动，点击围棋对战" aria-label="按住拖动，点击围棋对战">' +
          '<svg viewBox="0 0 24 24"><path d="M4 4h16v16H4zM9 4v16M15 4v16M4 9h16M4 15h16"/><circle cx="9" cy="9" r="1.6" fill="currentColor" stroke="none"/><circle cx="15" cy="15" r="1.6" fill="#fff" stroke="currentColor"/></svg>' +
        '</button>' +
      '</div>' +
      '<div class="cw-entry" id="ve-entry" title="按住拖动移动视频提取入口">' +
        '<button class="cw-fab ve-fab" id="ve-fab" title="按住拖动，点击提取视频" aria-label="按住拖动，点击提取视频">' +
          '<svg viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="13" rx="2"/><path d="M10 6.5l5 3-5 3z" fill="currentColor" stroke="none"/><path d="M12 16v5m0 0-3-3m3 3 3-3"/></svg>' +
        '</button>' +
      '</div>' +
      '<div class="cw-entry" id="sa-entry" title="按住拖动移动股票智能体入口">' +
        '<button class="cw-fab sa-fab" id="sa-fab" title="按住拖动，点击查看股票行情" aria-label="按住拖动，点击查看股票行情">' +
          '<svg viewBox="0 0 24 24"><path d="M3 17l5-5 4 3 8-8"/><path d="M15 7h5v5"/><path d="M3 21h18"/></svg>' +
        '</button>' +
      '</div>' +
      '<div class="cw-entry" id="pg-entry" title="按住拖动移动商品导购入口">' +
        '<button class="cw-fab pg-fab" id="pg-fab" title="按住拖动，点击商品导购" aria-label="按住拖动，点击商品导购">' +
          '<svg viewBox="0 0 24 24"><path d="M4 7h16l-1.2 12H5.2L4 7z"/><path d="M9 7V5a3 3 0 0 1 6 0v2"/><path d="M9 12h6"/></svg>' +
        '</button>' +
      '</div>' +
      '<div class="cw-entry" id="pa-entry" title="按住拖动移动商品审核入口">' +
        '<button class="cw-fab pa-fab" id="pa-fab" title="按住拖动，点击商品审核" aria-label="按住拖动，点击商品审核">' +
          '<svg viewBox="0 0 24 24"><path d="M9 3h6l1 3H8z"/><path d="M7 6h10l1 4v9a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2v-9z"/><path d="m9.5 13 1.8 1.8 3.4-3.6"/></svg>' +
        '</button>' +
      '</div>' +
      '<div class="ai-launcher" id="ai-launcher">' +
        '<span class="ai-pet-shadow" aria-hidden="true"></span>' +
        '<div class="ai-pet-bubble" id="ai-pet-bubble" aria-live="polite"></div>' +
        '<div class="ai-pet-fx" id="ai-pet-fx" aria-hidden="true"></div>' +
        '<div class="ai-status" id="ai-status"><i></i><span></span></div>' +
        '<span class="ai-radar"></span>' +
        '<button class="ai-agent" type="button" data-agent="chat" aria-label="打开客服">' +
          '<span class="ai-agent-ico"><svg viewBox="0 0 24 24"><path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5 8 8 0 0 1-3.4-.8L4 20l1.6-4.6a7.5 7.5 0 1 1 14.4-3.9z"/><circle cx="9" cy="11.5" r=".7" fill="currentColor" stroke="none"/><circle cx="12.5" cy="11.5" r=".7" fill="currentColor" stroke="none"/><circle cx="16" cy="11.5" r=".7" fill="currentColor" stroke="none"/></svg></span>' +
          '<span class="ai-agent-txt">客服</span>' +
        '</button>' +
        '<button class="ai-agent" type="button" data-agent="go" aria-label="打开围棋对战">' +
          '<span class="ai-agent-ico"><svg viewBox="0 0 24 24"><path d="M4 4h16v16H4zM9 4v16M15 4v16M4 9h16M4 15h16"/><circle cx="9" cy="9" r="1.6" fill="currentColor" stroke="none"/><circle cx="15" cy="15" r="1.6" fill="#fff" stroke="currentColor"/></svg></span>' +
          '<span class="ai-agent-txt">围棋</span>' +
        '</button>' +
        '<button class="ai-agent" type="button" data-agent="video_extract" aria-label="打开视频提取">' +
          '<span class="ai-agent-ico"><svg viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="13" rx="2"/><path d="M10 6.5l5 3-5 3z" fill="currentColor" stroke="none"/><path d="M12 16v5m0 0-3-3m3 3 3-3"/></svg></span>' +
          '<span class="ai-agent-txt">视频提取</span>' +
        '</button>' +
        '<button class="ai-agent" type="button" data-agent="stock" aria-label="打开股票行情">' +
          '<span class="ai-agent-ico"><svg viewBox="0 0 24 24"><path d="M3 17l5-5 4 3 8-8"/><path d="M15 7h5v5"/><path d="M3 21h18"/></svg></span>' +
          '<span class="ai-agent-txt">股票</span>' +
        '</button>' +
        '<button class="ai-agent" type="button" data-agent="product_guide" aria-label="打开商品导购">' +
          '<span class="ai-agent-ico"><svg viewBox="0 0 24 24"><path d="M4 7h16l-1.2 12H5.2L4 7z"/><path d="M9 7V5a3 3 0 0 1 6 0v2"/><path d="M9 12h6"/></svg></span>' +
          '<span class="ai-agent-txt">商品导购</span>' +
        '</button>' +
        '<button class="ai-agent" type="button" data-agent="paper_writer" aria-label="打开论文助手">' +
          '<span class="ai-agent-ico"><svg viewBox="0 0 24 24"><path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4"/><path d="M9 12h7M9 16h7"/></svg></span>' +
          '<span class="ai-agent-txt">论文助手</span>' +
        '</button>' +
        '<button class="ai-agent" type="button" data-agent="product_audit" aria-label="打开商品审核">' +
          '<span class="ai-agent-ico"><svg viewBox="0 0 24 24"><path d="M9 3h6l1 3H8z"/><path d="M7 6h10l1 4v9a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2v-9z"/><path d="m9.5 13 1.8 1.8 3.4-3.6"/></svg></span>' +
          '<span class="ai-agent-txt">商品审核</span>' +
        '</button>' +
        '<button class="ai-core" id="ai-core" type="button" title="点击展开 · 拖动甩抛 · 右键动作 · 双击归位" aria-label="AI 智能中枢，点击展开智能体菜单">' +
          '<svg viewBox="0 0 24 24"><path d="M12 2l2.2 7.8L22 12l-7.8 2.2L12 22l-2.2-7.8L2 12l7.8-2.2z"/></svg>' +
          '<span class="ai-skin-wrap"><img class="ai-skin-img" id="ai-skin-img" alt="" draggable="false"><canvas class="ai-skin-img ai-pet-canvas" id="ai-pet-canvas" width="192" height="208" aria-hidden="true"></canvas></span>' +
        '</button>' +
        '<div class="ai-pet-menu" id="ai-pet-menu" role="menu" aria-label="桌宠动作">' +
          '<button type="button" data-pet-action="pet" role="menuitem">摸摸头</button>' +
          '<button type="button" data-pet-action="walk" role="menuitem">散散步</button>' +
          '<button type="button" data-pet-action="hop" role="menuitem">跳一跳</button>' +
          '<button type="button" data-pet-action="wave" role="menuitem">挥挥手</button>' +
          '<button type="button" data-pet-action="look" role="menuitem">东张西望</button>' +
          '<button type="button" data-pet-action="think" role="menuitem">发会儿呆</button>' +
          '<button type="button" data-pet-action="sulk" role="menuitem">闹小脾气</button>' +
          '<button type="button" data-pet-action="sleep" role="menuitem">打个盹</button>' +
          '<button type="button" data-pet-action="home" role="menuitem">归位</button>' +
        '</div>' +
      '</div>' +
      '<div class="cw-lightbox" id="cw-lightbox"></div>';
    document.body.appendChild(root);
    applyPos('chat');
    applyPos('go');
    applyPos('video_extract');
    applyPos('stock');
    applyPos('product_guide');
    applyPos('product_audit');

    var panel = document.getElementById('cw-panel');
    var saved = loadSize();
    if (saved) applySize(panel, saved.w, saved.h);
    var savedPanelPos = loadPanelPos();
    if (savedPanelPos) {
      panel.style.left = savedPanelPos.left + 'px';
      panel.style.top = savedPanelPos.top + 'px';
      panel.style.right = 'auto';
      panel.style.bottom = 'auto';
      panel.dataset.gwManualPos = '1';
    }
    var panelHead = panel.querySelector('.cw-head');
    if (panelHead) panelHead.addEventListener('pointerdown', startPanelDrag);
    panel.querySelectorAll('[data-rz]').forEach(function (h) {
      h.addEventListener('pointerdown', function (e) { startResize(e, h.getAttribute('data-rz')); });
    });
    window.addEventListener('resize', function () {
      var r = panel.getBoundingClientRect();
      applySize(panel, r.width, r.height);
      applyPos('chat');
      applyPos('go');
      applyPos('video_extract');
      applyPos('stock');
      applyPos('product_guide');
    applyPos('product_audit');
      applyPos('launcher');
    });

    var launcher = document.getElementById('ai-launcher');
    var core = document.getElementById('ai-core');
    if (launcher && core) {
      try {
        window.localStorage.removeItem('cw_skin_custom_v1');
        window.localStorage.removeItem('cw_skin_hint_v1');
      } catch (err) {}
      var skinImg = document.getElementById('ai-skin-img');
      if (skinImg) skinImg.addEventListener('error', function () {
        if (customSkin && skinImg.getAttribute('src') === customSkin.src && !petAtlasReady) launcher.classList.remove('has-skin');
      });
      core.addEventListener('pointerdown', function () {
        petHovered = false;
        if (petHoverTimer) { clearTimeout(petHoverTimer); petHoverTimer = null; }
        closePetMenu();
        cancelPetIdle();
        if (petActiveAction !== 'thrown') clearPetActionState();
      });
      core.addEventListener('pointerdown', startLauncherDrag);
      core.addEventListener('contextmenu', function (e) {
        if (!hasPetVisual()) return;
        e.preventDefault();
        petHovered = false;
        if (petHoverTimer) { clearTimeout(petHoverTimer); petHoverTimer = null; }
        openPetMenu();
      });
      var petMenuEl = document.getElementById('ai-pet-menu');
      if (petMenuEl) {
        petMenuEl.querySelectorAll('[data-pet-action]').forEach(function (btn) {
          btn.addEventListener('click', function (e) {
            e.preventDefault();
            e.stopPropagation();
            petPerform(btn.getAttribute('data-pet-action'));
          });
        });
      }
      core.addEventListener('pointerenter', function (e) {
        if (!hasPetVisual() || e.pointerType === 'touch') return;
        petHovered = true;
        if (petHoverTimer) clearTimeout(petHoverTimer);
        petHoverTimer = setTimeout(function () {
          petHoverTimer = null;
          if (!petHovered || !hasPetVisual() || launcher.classList.contains('cw-dragging') || launcherOpen) return;
          petPatted();
        }, 680);
      });
      core.addEventListener('pointerleave', function () {
        petHovered = false;
        if (petHoverTimer) { clearTimeout(petHoverTimer); petHoverTimer = null; }
      });
      document.addEventListener('pointermove', onPetPointerMove, { passive: true });
      document.addEventListener('mouseleave', resetPetLook);
      window.addEventListener('blur', resetPetLook);
      document.addEventListener('keydown', onUserTyping, true);
      document.addEventListener('input', onUserTyping, true);
      core.addEventListener('click', function () {
        if (suppressLauncherClick) return;
        if (launcherClickTimer) return;
        launcherClickTimer = setTimeout(function () {
          launcherClickTimer = null;
          toggleLauncher();
          playLauncherMood(launcherOpen ? 'bounce' : 'happy');
          if (launcherOpen) {
            emitPetFx('spark', 4);
          } else {
            emitPetFx('spark', 2);
            showPetBubble(pickPetLine('close'), 1000);
          }
        }, 210);
      });
      core.addEventListener('dblclick', function (e) {
        e.preventDefault();
        if (launcherClickTimer) { clearTimeout(launcherClickTimer); launcherClickTimer = null; }
        if (!hasPetVisual()) {
          closeLauncher();
          launcherPos.x = 0;
          launcherPos.y = 0;
          applyPos('launcher');
          savePos('launcher');
          playLauncherMood('bounce');
          emitPetFx('star', 4);
          showPetBubble(pickPetLine('reset'), 1100);
          setStatus('');
        } else {
          petResetHome();
        }
      });
      launcher.querySelectorAll('.ai-agent').forEach(function (btn) {
        btn.addEventListener('click', function (e) {
          e.stopPropagation();
          openAgent(btn.getAttribute('data-agent'));
        });
      });
      document.addEventListener('pointerdown', function (e) {
        var menuEl = document.getElementById('ai-pet-menu');
        if (menuEl && menuEl.classList.contains('show') && !menuEl.contains(e.target)) {
          closePetMenu();
          if (hasPetVisual()) schedulePetIdle(3200);
        }
        if (!launcherOpen) return;
        var l = document.getElementById('ai-launcher');
        if (l && !l.contains(e.target)) closeLauncher();
      });
      document.addEventListener('keydown', function (e) {
        if (e.key !== 'Escape') return;
        closePetMenu();
        if (launcherOpen) closeLauncher();
        if (hasPetVisual()) schedulePetIdle(3200);
      });
      initPetAtlas();
      schedulePetIdle(1900);
      setInterval(refreshWidgetSkin, 30000);
      document.addEventListener('visibilitychange', function () {
        if (document.hidden) {
          cancelPetIdle();
          clearPetActionState();
        } else {
          refreshWidgetSkin();
          if (hasPetVisual()) schedulePetIdle(1800);
        }
      });
    }
    ['cw-fab', 'gw-fab', 've-fab', 'sa-fab', 'pg-fab', 'pa-fab'].forEach(function (id, idx) {
      var keys = ['chat', 'go', 'video_extract', 'stock', 'product_guide', 'product_audit'];
      var fab = document.getElementById(id);
      if (fab) fab.addEventListener('click', function () {
        if (suppressClick[keys[idx]]) return;
        openAgent(keys[idx]);
      });
    });
    document.getElementById('cw-close').addEventListener('click', toggle);
    document.getElementById('cw-send').addEventListener('click', function () {
      if (busy) stopGeneration(); else send();
    });
    var input = document.getElementById('cw-input');
    input.addEventListener('input', saveDraft);
    input.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') send();
    });
    var fileInput = document.getElementById('cw-file-input');
    document.getElementById('cw-attach').addEventListener('click', function () { fileInput.click(); });
    fileInput.addEventListener('change', function () {
      handleFiles(fileInput.files);
      fileInput.value = '';
    });
    document.addEventListener('keydown', function (e) {
      if (e.key !== 'Escape') return;
      var box = document.getElementById('cw-lightbox');
      if (box && box.classList.contains('show')) { box.classList.remove('show'); box.textContent = ''; return; }
      var panel = document.getElementById('cw-panel');
      if (panel && !panel.classList.contains('hidden')) { panel.classList.add('hidden'); }
      if (voiceMode) exitVoiceMode(); else stopSpeaking();
    });
    initVoice();
    loadDraft();
    refreshWidgetSkin();
    loadConfig();
    if (!window.GoWidget) {
      var gs = document.createElement('script');
      gs.src = '/go.js';
      gs.onload = function () { if (window.GoWidget) window.GoWidget.mount(); };
      document.head.appendChild(gs);
    } else {
      window.GoWidget.mount();
    }
  }
})();

