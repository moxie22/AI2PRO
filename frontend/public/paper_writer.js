/* 论文全流程写作助手工作台（原生单文件，无依赖；经网关 /api/paper/* 读写） */
(function () {
  'use strict';
  if (window.PaperWriterWidget) return;
  window.PaperWriterWidget = { mount: mount, open: open, close: close, toggle: toggle };

  var PANEL_ID = 'pw-panel';
  var STYLE_ID = 'pw-style';
  var LAST_PROJECT_KEY = 'pw_last_project';
  var LAST_STAGE_KEY = 'pw_last_stage';
  var STAGES = [
    { key: 'task_book', name: '任务书', short: '任务书', tips: ['上传或粘贴任务书', '提取任务要求、交付物和时间节点', '后续开题报告和检查会引用这里的内容'] },
    { key: 'opening', name: '开题报告', short: '开题报告', tips: ['读取任务书与论文题目', '整理研究背景、内容、方法、创新点和进度', '参考文献只整理你提供的资料，不编造文献'] },
    { key: 'guidance', name: '指导记录', short: '指导记录', tips: ['粘贴或上传指导记录', '整理为指导纪要、问题清单和修改待办', '写作记录会参考这里的修改意见'] },
    { key: 'writing', name: '写作记录', short: '写作记录', tips: ['按章节管理大纲和进度', '选中正文后使用右侧 AI 改写', '每次应用改写都会生成版本记录'] },
    { key: 'translation', name: '外文译文', short: '外文译文', tips: ['上传外文文献 Word/PDF/TXT', '整理译文和术语表', '保留原文数据、公式和引用标记'] },
    { key: 'initial_check', name: '初期检查', short: '初期检查', tips: ['对照任务书检查材料是否齐全', '记录已完成项、缺失项和风险', '可导出初期检查报告'] },
    { key: 'midterm', name: '中期检查', short: '中期检查', tips: ['汇总写作进度和指导待办', '记录已完成成果、存在问题和下一步计划', '可导出中期检查报告'] },
    { key: 'team', name: '团队课题文档', short: '团队文档', tips: ['记录成员分工与共享文档', '统一术语、标题层级和格式要求', '可导出团队课题文档说明'] }
  ];
  var ACTION_LABELS = {
    polish: '学术润色', paraphrase: '降重式改写', concise: '精简压缩',
    expand: '扩写论证', restructure: '逻辑重组', translate: '中英互译'
  };
  var STAGE_STATUS = { not_started: '未开始', in_progress: '进行中', completed: '已完成' };

  var state = {
    projects: [], project: null, stage: 'task_book', stageData: null,
    stageStates: {}, chapters: [], chapterId: 0, terms: [], logs: [], versions: [],
    dirty: false, saving: false, saveTimer: null,
    attachments: [], loadingStage: false,
    ai: { action: 'polish', strength: 'medium', tone: '学术严谨', target_words: '', discipline: '', custom: '', lock_terms: true, whole: false, range: null, result: null, loading: false, timer: null, startedAt: 0 }
  };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c];
    });
  }
  function fmtSize(n) {
    n = Number(n || 0);
    if (n < 1024) return n + ' B';
    if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB';
    return (n / 1024 / 1024).toFixed(2) + ' MB';
  }
  function wordCount(text) {
    var s = String(text || '');
    var cjk = (s.match(/[\u4e00-\u9fff]/g) || []).length;
    var words = (s.match(/[A-Za-z0-9]+(?:[._-][A-Za-z0-9]+)*/g) || []).length;
    return cjk + words;
  }
  function getToken() {
    try { return window.localStorage.getItem('cs_auth_token') || ''; } catch (e) { return ''; }
  }
  function headers(json) {
    var h = {};
    if (json) h['Content-Type'] = 'application/json';
    var t = getToken();
    if (t) h['Authorization'] = 'Bearer ' + t;
    return h;
  }
  function api(path, method, payload) {
    var opts = { method: method || 'GET', headers: headers(!!payload) };
    if (payload) opts.body = JSON.stringify(payload);
    return fetch(path, opts).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (d) {
        return { ok: r.ok, status: r.status, data: d };
      });
    }).catch(function (e) {
      return { ok: false, status: 0, data: { error: '网络异常：' + (e && e.message ? e.message : '请稍后重试') } };
    });
  }
  function apiBlob(path, payload) {
    return fetch(path, { method: 'POST', headers: headers(true), body: JSON.stringify(payload) }).then(function (r) {
      if (!r.ok) {
        return r.json().catch(function () { return {}; }).then(function (d) {
          return { ok: false, status: r.status, data: d };
        });
      }
      var cd = r.headers.get('Content-Disposition') || '';
      var m = cd.match(/filename\*=UTF-8''([^;]+)/i);
      var filename = m ? decodeURIComponent(m[1]) : '论文导出.docx';
      return r.blob().then(function (b) { return { ok: true, blob: b, filename: filename }; });
    }).catch(function (e) { return { ok: false, data: { error: '导出失败：' + (e && e.message ? e.message : '网络异常') } }; });
  }
  function downloadBlob(blob, filename) {
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url; a.download = filename || 'download';
    document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(url); a.remove(); }, 800);
  }
  function toast(text, kind) {
    var box = document.getElementById('pw-toast');
    if (!box) return;
    box.textContent = text || '';
    box.className = 'pw-toast show' + (kind ? ' ' + kind : '');
    clearTimeout(box._timer);
    box._timer = setTimeout(function () { box.className = 'pw-toast'; }, 2600);
  }
  function $(id) { return document.getElementById(id); }
  function currentStage() { return STAGES.filter(function (s) { return s.key === state.stage; })[0] || STAGES[0]; }
  function currentChapter() {
    for (var i = 0; i < state.chapters.length; i++) {
      if (Number(state.chapters[i].id) === Number(state.chapterId)) return state.chapters[i];
    }
    return null;
  }

  function css() {
    return [
      '#pw-panel{position:fixed;inset:0;z-index:1200;background:rgba(15,23,42,.48);backdrop-filter:blur(4px);display:none;align-items:center;justify-content:center;padding:16px;font-family:var(--ant-font,-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",Arial,sans-serif);color:#1f2329}',
      '#pw-panel.show{display:flex}',
      '.pw-modal{width:min(1320px,calc(100vw - 32px));height:min(840px,calc(100vh - 32px));background:#fff;border-radius:14px;box-shadow:0 24px 70px rgba(15,23,42,.28);display:flex;flex-direction:column;overflow:hidden;border:1px solid #e5e9f0}',
      '.pw-top{display:flex;align-items:center;gap:12px;padding:12px 16px;border-bottom:1px solid #eef1f5;background:linear-gradient(180deg,#fbfdff,#f7f9fc);flex:0 0 auto;flex-wrap:wrap}',
      '.pw-brand{display:flex;align-items:center;gap:8px;font-size:15px;font-weight:700;color:#12263f;white-space:nowrap}',
      '.pw-brand-ico{width:28px;height:28px;border-radius:8px;background:linear-gradient(145deg,#e0f2fe,#bfdbfe);display:flex;align-items:center;justify-content:center;color:#1d4ed8;font-size:15px}',
      '.pw-badge{font-size:10.5px;font-weight:600;color:#1d4ed8;background:#eaf3ff;border:1px solid #cfe3ff;border-radius:10px;padding:2px 8px}',
      '.pw-project-box{display:flex;align-items:center;gap:6px;margin-left:8px;min-width:0;flex:1}',
      '.pw-select{border:1px solid #d9e1ec;border-radius:8px;padding:7px 10px;font-size:13px;background:#fff;color:#1f2329;max-width:320px;min-width:160px;outline:none;font-family:inherit}',
      '.pw-select:focus{border-color:#3b82f6;box-shadow:0 0 0 2px rgba(59,130,246,.12)}',
      '.pw-btn{border:1px solid #d9e1ec;background:#fff;color:#344054;border-radius:8px;padding:7px 11px;font-size:12.5px;cursor:pointer;white-space:nowrap;font-family:inherit;transition:all .15s}',
      '.pw-btn:hover{background:#f5f8fc;border-color:#b8c8dc;color:#12263f}',
      '.pw-btn:disabled{opacity:.5;cursor:not-allowed}',
      '.pw-btn.primary{background:#2563eb;border-color:#2563eb;color:#fff}',
      '.pw-btn.primary:hover{background:#1d4ed8;border-color:#1d4ed8;color:#fff}',
      '.pw-btn.danger{color:#b42318;border-color:#fecaca;background:#fff}',
      '.pw-btn.danger:hover{background:#fff5f5;border-color:#fca5a5;color:#991b1b}',
      '.pw-btn.sm{padding:5px 9px;font-size:12px;border-radius:6px}',
      '.pw-top-actions{display:flex;align-items:center;gap:6px;margin-left:auto;flex-wrap:wrap}',
      '.pw-save-state{font-size:11.5px;color:#64748b;margin-right:4px;white-space:nowrap}',
      '.pw-save-state.dirty{color:#b45309}.pw-save-state.saving{color:#2563eb}.pw-save-state.err{color:#b42318}',
      '.pw-x{border:0;background:transparent;font-size:22px;line-height:1;color:#64748b;cursor:pointer;padding:2px 7px;border-radius:6px}',
      '.pw-x:hover{background:#eef2f7;color:#1f2329}',
      '.pw-body{flex:1;min-height:0;display:flex;background:#f6f8fb}',
      '.pw-stages{width:196px;flex:0 0 196px;background:#fff;border-right:1px solid #eef1f5;display:flex;flex-direction:column;padding:10px 8px;gap:4px;overflow-y:auto}',
      '.pw-stage-item{display:flex;align-items:center;gap:8px;width:100%;border:1px solid transparent;background:transparent;border-radius:9px;padding:9px 10px;cursor:pointer;text-align:left;font-size:12.5px;color:#475467;font-family:inherit;transition:all .15s}',
      '.pw-stage-item:hover{background:#f5f8fc;color:#12263f}',
      '.pw-stage-item.active{background:#eef5ff;border-color:#cfe0ff;color:#1d4ed8;font-weight:600}',
      '.pw-stage-idx{width:20px;height:20px;border-radius:6px;background:#f1f5f9;color:#64748b;font-size:10.5px;font-weight:700;display:flex;align-items:center;justify-content:center;flex:0 0 auto}',
      '.pw-stage-item.active .pw-stage-idx{background:#dbeafe;color:#1d4ed8}',
      '.pw-stage-name{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}',
      '.pw-dot{width:7px;height:7px;border-radius:50%;background:#cbd5e1;flex:0 0 auto}',
      '.pw-dot.in_progress{background:#3b82f6}.pw-dot.completed{background:#16a34a}',
      '.pw-main{flex:1;min-width:0;min-height:0;display:flex;flex-direction:column}',
      '.pw-stage-head{display:flex;align-items:center;gap:10px;padding:11px 16px;background:#fff;border-bottom:1px solid #eef1f5;flex:0 0 auto;flex-wrap:wrap}',
      '.pw-stage-head h3{margin:0;font-size:14.5px;color:#12263f}',
      '.pw-stage-sub{font-size:11.5px;color:#94a3b8}',
      '.pw-stage-tools{margin-left:auto;display:flex;align-items:center;gap:7px}',
      '.pw-workspace{flex:1;min-height:0;display:flex;overflow:hidden}',
      '.pw-editor-col{flex:1;min-width:0;display:flex;flex-direction:column;padding:12px 14px 10px;gap:8px;overflow:hidden}',
      '.pw-chapters{width:186px;flex:0 0 186px;border-right:1px solid #eef1f5;background:#fff;display:flex;flex-direction:column;padding:10px 8px;gap:6px;overflow:hidden}',
      '.pw-chapters-head{display:flex;align-items:center;justify-content:space-between;font-size:12.5px;font-weight:600;color:#475467;padding:2px 4px 4px}',
      '.pw-chapter-list{flex:1;overflow-y:auto;display:flex;flex-direction:column;gap:4px}',
      '.pw-chapter-item{position:relative;border:1px solid transparent;border-radius:8px;padding:8px 9px;cursor:pointer;background:transparent;text-align:left;font-family:inherit;width:100%}',
      '.pw-chapter-item:hover{background:#f5f8fc}',
      '.pw-chapter-item.active{background:#eef5ff;border-color:#cfe0ff}',
      '.pw-chapter-title{font-size:12px;font-weight:600;color:#25324a;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
      '.pw-chapter-meta{font-size:10.5px;color:#94a3b8;margin-top:3px}',
      '.pw-toolbar{display:flex;align-items:center;gap:8px;flex-wrap:wrap}',
      '.pw-toolbar .pw-ch-title{flex:1;min-width:120px;border:1px solid #e2e8f0;border-radius:7px;padding:7px 9px;font-size:13px;font-weight:600;color:#12263f;font-family:inherit;outline:none}',
      '.pw-toolbar .pw-ch-title:focus,.pw-mini-input:focus{border-color:#3b82f6;box-shadow:0 0 0 2px rgba(59,130,246,.1)}',
      '.pw-mini-input{border:1px solid #e2e8f0;border-radius:7px;padding:6px 8px;font-size:12px;color:#25324a;font-family:inherit;outline:none;background:#fff}',
      '.pw-count{font-size:11.5px;color:#64748b;white-space:nowrap}',
      '.pw-textarea{flex:1;min-height:160px;width:100%;resize:none;border:1px solid #e2e8f0;border-radius:10px;padding:12px 14px;font-size:13.5px;line-height:1.8;color:#1f2937;background:#fff;outline:none;font-family:inherit;box-sizing:border-box}',
      '.pw-textarea:focus{border-color:#3b82f6;box-shadow:0 0 0 3px rgba(59,130,246,.08)}',
      '.pw-write-text{min-height:120px}',
      '.pw-doc-toolbar{display:flex;align-items:center;justify-content:space-between;font-size:12px;color:#64748b}',
      '.pw-attach-box{flex:0 0 auto;border-top:1px solid #eef1f5;padding-top:8px;display:flex;flex-direction:column;gap:6px;max-height:130px;overflow:auto}',
      '.pw-attach-list{display:flex;flex-wrap:wrap;gap:6px}',
      '.pw-att{display:inline-flex;align-items:center;gap:6px;background:#fff;border:1px solid #e2e8f0;border-radius:7px;padding:5px 7px;font-size:11.5px;color:#475467;max-width:100%}',
      '.pw-att-name{max-width:150px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}',
      '.pw-att-size{color:#94a3b8;font-size:10.5px}',
      '.pw-link{border:0;background:transparent;color:#2563eb;font-size:11.5px;cursor:pointer;padding:1px 3px;font-family:inherit}',
      '.pw-link:hover{text-decoration:underline}.pw-link.danger{color:#b42318}',
      '.pw-ai-col{width:360px;flex:0 0 360px;border-left:1px solid #eef1f5;background:#fff;display:flex;flex-direction:column;overflow-y:auto;padding:12px 13px;gap:10px}',
      '.pw-ai-col.tips{width:300px;flex:0 0 300px;padding:16px;color:#64748b;font-size:12.5px;line-height:1.8;background:#fbfdff}',
      '.pw-ai-head{display:flex;align-items:center;justify-content:space-between;font-size:13.5px;font-weight:700;color:#12263f}',
      '.pw-ai-tag{font-size:10.5px;color:#1d4ed8;background:#eef5ff;border:1px solid #cfe0ff;border-radius:10px;padding:2px 7px}',
      '.pw-ai-hint{font-size:11.5px;color:#64748b;background:#f8fafc;border:1px solid #eef1f5;border-radius:8px;padding:7px 9px;line-height:1.55}',
      '.pw-actions{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px}',
      '.pw-action{border:1px solid #dbe5f3;background:#fff;border-radius:8px;padding:7px 6px;font-size:12px;color:#334155;cursor:pointer;font-family:inherit;transition:all .15s}',
      '.pw-action:hover{border-color:#93c5fd;background:#f4f9ff}',
      '.pw-action.active{border-color:#2563eb;background:#eff6ff;color:#1d4ed8;font-weight:600}',
      '.pw-field{display:flex;flex-direction:column;gap:4px;font-size:11.5px;color:#64748b}',
      '.pw-field select,.pw-field input,.pw-field textarea{border:1px solid #e2e8f0;border-radius:7px;padding:6px 8px;font-size:12px;color:#25324a;font-family:inherit;outline:none;background:#fff;box-sizing:border-box}',
      '.pw-field textarea{resize:vertical;min-height:46px}',
      '.pw-field-row{display:flex;gap:7px}.pw-field-row .pw-field{flex:1;min-width:0}',
      '.pw-check{display:flex;align-items:center;gap:6px;font-size:12px;color:#475467;cursor:pointer;user-select:none}',
      '.pw-run{width:100%;border:0;border-radius:9px;padding:10px;background:linear-gradient(135deg,#2563eb,#1d4ed8);color:#fff;font-size:13px;font-weight:600;cursor:pointer;font-family:inherit}',
      '.pw-run:disabled{opacity:.55;cursor:not-allowed}',
      '.pw-result{display:flex;flex-direction:column;gap:8px}',
      '.pw-think{border:1px solid #e6edf7;border-radius:8px;background:#f8fbff;overflow:hidden}',
      '.pw-think summary{cursor:pointer;padding:6px 9px;font-size:11.5px;color:#64748b;list-style:none}',
      '.pw-think summary::-webkit-details-marker{display:none}',
      '.pw-think pre{margin:0;padding:8px 9px;border-top:1px solid #e6edf7;font-size:11.5px;line-height:1.65;color:#64748b;white-space:pre-wrap;word-break:break-word;max-height:180px;overflow:auto;font-family:inherit}',
      '.pw-result-stats{font-size:11.5px;color:#64748b;display:flex;gap:8px;flex-wrap:wrap}',
      '.pw-warn{font-size:11.5px;color:#b45309;background:#fff8eb;border:1px solid #fde7bf;border-radius:7px;padding:6px 8px;line-height:1.55}',
      '.pw-note{font-size:11px;color:#94a3b8;line-height:1.55}',
      '.pw-preview{width:100%;box-sizing:border-box;border:1px solid #e2e8f0;border-radius:8px;padding:9px 10px;font-size:12.5px;line-height:1.75;color:#1f2937;background:#fbfdff;white-space:pre-wrap;word-break:break-word;max-height:220px;overflow:auto;font-family:inherit;resize:vertical}',
      '.pw-apply-row{display:flex;flex-wrap:wrap;gap:6px}',
      '.pw-timeline{flex:0 0 auto;border:1px solid #eef1f5;border-radius:9px;background:#fff;padding:7px 10px;font-size:12px;color:#475467}',
      '.pw-timeline summary{cursor:pointer;font-weight:600;color:#475467}',
      '.pw-timeline-list{max-height:110px;overflow:auto;margin-top:6px;display:flex;flex-direction:column;gap:5px}',
      '.pw-log-row{font-size:11.5px;color:#64748b;line-height:1.5;border-top:1px dashed #eef1f5;padding-top:5px}',
      '.pw-empty{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;color:#94a3b8;font-size:13px;padding:30px;text-align:center}',
      '.pw-mask{position:fixed;inset:0;z-index:1300;background:rgba(15,23,42,.38);display:none;align-items:center;justify-content:center;padding:18px}',
      '.pw-mask.show{display:flex}',
      '.pw-dialog{width:min(520px,calc(100vw - 32px));max-height:calc(100vh - 60px);background:#fff;border-radius:13px;box-shadow:0 18px 50px rgba(15,23,42,.25);display:flex;flex-direction:column;overflow:hidden}',
      '.pw-dialog.wide{width:min(760px,calc(100vw - 32px))}',
      '.pw-dialog-head{display:flex;align-items:center;justify-content:space-between;padding:12px 15px;border-bottom:1px solid #eef1f5;font-size:14px;font-weight:700;color:#12263f}',
      '.pw-dialog-body{padding:13px 15px;overflow:auto;display:flex;flex-direction:column;gap:10px}',
      '.pw-dialog-foot{display:flex;justify-content:flex-end;gap:8px;padding:11px 15px;border-top:1px solid #eef1f5;background:#fbfdff}',
      '.pw-form-grid{display:flex;flex-direction:column;gap:9px}',
      '.pw-form-grid label{display:flex;flex-direction:column;gap:4px;font-size:12px;color:#475467}',
      '.pw-form-grid input,.pw-form-grid textarea{border:1px solid #e2e8f0;border-radius:8px;padding:8px 10px;font-size:13px;font-family:inherit;outline:none}',
      '.pw-form-grid textarea{min-height:60px;resize:vertical}',
      '.pw-ver-item{border:1px solid #eef1f5;border-radius:9px;padding:9px 10px;display:flex;flex-direction:column;gap:6px}',
      '.pw-ver-head{display:flex;align-items:center;gap:8px;font-size:12px;color:#475467;flex-wrap:wrap}',
      '.pw-ver-no{font-weight:700;color:#1d4ed8}',
      '.pw-ver-content{font-size:12px;line-height:1.65;color:#475467;background:#f8fafc;border:1px solid #eef1f5;border-radius:7px;padding:8px;white-space:pre-wrap;max-height:150px;overflow:auto}',
      '.pw-term-row{display:flex;gap:6px;align-items:center}',
      '.pw-term-row input{flex:1;min-width:0}',
      '.pw-toast{position:absolute;left:50%;bottom:18px;transform:translateX(-50%);background:rgba(15,23,42,.88);color:#fff;border-radius:7px;padding:7px 13px;font-size:12px;z-index:1400;opacity:0;pointer-events:none;transition:opacity .18s;white-space:nowrap;max-width:80%}',
      '.pw-toast.show{opacity:1}',
      '.pw-toast.err{background:#b42318}',
      '@media (max-width:980px){.pw-stages{width:150px;flex-basis:150px}.pw-chapters{width:150px;flex-basis:150px}.pw-ai-col{width:300px;flex-basis:300px}}',
      '@media (max-width:760px){.pw-modal{width:calc(100vw - 12px);height:calc(100vh - 12px)}.pw-body{flex-direction:column}.pw-stages{width:100%;flex:0 0 auto;flex-direction:row;overflow-x:auto;overflow-y:hidden;border-right:0;border-bottom:1px solid #eef1f5;padding:6px}.pw-stage-item{width:auto;flex:0 0 auto;padding:6px 8px}.pw-stage-idx{display:none}.pw-workspace{flex-direction:column;overflow-y:auto}.pw-editor-col{flex:0 0 auto;min-height:300px;overflow:visible}.pw-ai-col{width:100%;flex:0 0 auto;border-left:0;border-top:1px solid #eef1f5;overflow:visible}.pw-ai-col.tips{width:100%;flex:0 0 auto}.pw-chapters{display:flex;width:100%;flex:0 0 auto;border-right:0;border-bottom:1px solid #eef1f5;max-height:150px}.pw-chapter-list{flex-direction:row;overflow-x:auto}.pw-chapter-item{min-width:126px}.pw-top{padding:9px 10px;gap:6px}.pw-project-box{order:3;flex:1 0 100%;margin-left:0}.pw-select{max-width:none;flex:1;min-width:0}.pw-top-actions{margin-left:0}.pw-brand{font-size:14px}.pw-stage-head{padding:9px 12px}.pw-editor-col{padding:10px}}'
    ].join('');
  }

  function mount() {
    if (document.getElementById(PANEL_ID)) return;
    if (!document.getElementById(STYLE_ID)) {
      var st = document.createElement('style');
      st.id = STYLE_ID; st.textContent = css(); document.head.appendChild(st);
    }
    var root = document.createElement('section');
    root.id = PANEL_ID;
    root.setAttribute('aria-label', '论文全流程写作助手');
    root.innerHTML = [
      '<div class="pw-modal">',
      '  <header class="pw-top">',
      '    <div class="pw-brand"><span class="pw-brand-ico">✎</span>论文助手<span class="pw-badge">全流程写作</span></div>',
      '    <div class="pw-project-box">',
      '      <select id="pw-project-select" class="pw-select" title="切换论文项目"></select>',
      '      <button class="pw-btn sm" id="pw-new-project">+ 新建项目</button>',
      '      <button class="pw-btn sm" id="pw-edit-project">项目设置</button>',
      '    </div>',
      '    <div class="pw-top-actions">',
      '      <span id="pw-save-state" class="pw-save-state">已保存</span>',
      '      <button class="pw-btn sm" id="pw-terms-btn">术语表</button>',
      '      <button class="pw-btn sm" id="pw-versions-btn">版本记录</button>',
      '      <button class="pw-btn sm" id="pw-export-btn">导出 Word</button>',
      '      <button class="pw-x" id="pw-close-btn" title="关闭">&times;</button>',
      '    </div>',
      '  </header>',
      '  <div class="pw-body">',
      '    <aside class="pw-stages" id="pw-stages"></aside>',
      '    <main class="pw-main" id="pw-main"></main>',
      '  </div>',
      '  <div class="pw-toast" id="pw-toast"></div>',
      '  <div class="pw-mask" id="pw-form-mask"><div class="pw-dialog"><div class="pw-dialog-head"><span id="pw-form-title"></span><button class="pw-x" id="pw-form-x">&times;</button></div><div class="pw-dialog-body"><div class="pw-form-grid" id="pw-form-fields"></div></div><div class="pw-dialog-foot"><button class="pw-btn" id="pw-form-cancel">取消</button><button class="pw-btn primary" id="pw-form-ok">确定</button></div></div></div>',
      '  <div class="pw-mask" id="pw-versions-mask"><div class="pw-dialog wide"><div class="pw-dialog-head"><span>版本记录</span><button class="pw-x" id="pw-versions-x">&times;</button></div><div class="pw-dialog-body" id="pw-versions-body"></div></div></div>',
      '  <div class="pw-mask" id="pw-terms-mask"><div class="pw-dialog wide"><div class="pw-dialog-head"><span>项目术语表</span><button class="pw-x" id="pw-terms-x">&times;</button></div><div class="pw-dialog-body"><div class="pw-note">术语会在 AI 改写和翻译时作为锁定项；指定译法/写法留空时按原术语保留。</div><div id="pw-terms-list"></div><div class="pw-term-row"><input class="pw-mini-input" id="pw-term-new" placeholder="术语原文"><input class="pw-mini-input" id="pw-term-repl" placeholder="指定译法/写法（选填）"><input class="pw-mini-input" id="pw-term-note" placeholder="备注（选填）"><button class="pw-btn primary sm" id="pw-term-add">添加</button></div></div></div></div>',
      '</div>'
    ].join('');
    document.body.appendChild(root);
    bindStaticEvents();
    renderStages();
  }

  function bindStaticEvents() {
    $('pw-close-btn').addEventListener('click', close);
    $('pw-new-project').addEventListener('click', function () { openProjectForm(null); });
    $('pw-edit-project').addEventListener('click', function () {
      if (!state.project) { toast('请先创建或选择论文项目'); return; }
      openProjectForm(state.project);
    });
    $('pw-project-select').addEventListener('change', function (e) {
      var pid = parseInt(e.target.value, 10);
      if (pid) switchProject(pid);
    });
    $('pw-terms-btn').addEventListener('click', openTerms);
    $('pw-versions-btn').addEventListener('click', openVersions);
    $('pw-export-btn').addEventListener('click', doExport);
    $('pw-form-x').addEventListener('click', closeForm);
    $('pw-form-cancel').addEventListener('click', closeForm);
    $('pw-form-ok').addEventListener('click', submitForm);
    $('pw-versions-x').addEventListener('click', function () { $('pw-versions-mask').classList.remove('show'); });
    $('pw-terms-x').addEventListener('click', function () { $('pw-terms-mask').classList.remove('show'); });
    $('pw-term-add').addEventListener('click', addTerm);
    $('pw-panel').addEventListener('click', function (e) {
      if (e.target === $('pw-panel')) close();
      if (e.target.classList && e.target.classList.contains('pw-mask')) e.target.classList.remove('show');
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && $('pw-panel') && $('pw-panel').classList.contains('show')) {
        var openMask = document.querySelector('.pw-mask.show');
        if (openMask) openMask.classList.remove('show'); else close();
      }
    });
  }

  var formSubmit = null;
  function openForm(title, fields, onSubmit) {
    $('pw-form-title').textContent = title;
    $('pw-form-fields').innerHTML = fields.map(function (f) {
      var val = esc(f.value == null ? '' : f.value);
      if (f.type === 'textarea') {
        return '<label>' + esc(f.label) + '<textarea data-key="' + esc(f.key) + '" placeholder="' + esc(f.placeholder || '') + '">' + val + '</textarea></label>';
      }
      return '<label>' + esc(f.label) + '<input data-key="' + esc(f.key) + '" type="' + esc(f.type || 'text') + '" value="' + val + '" placeholder="' + esc(f.placeholder || '') + '"></label>';
    }).join('');
    formSubmit = onSubmit;
    $('pw-form-mask').classList.add('show');
    var first = $('pw-form-fields').querySelector('input,textarea');
    if (first) setTimeout(function () { first.focus(); }, 30);
  }
  function closeForm() { $('pw-form-mask').classList.remove('show'); formSubmit = null; }
  function submitForm() {
    if (!formSubmit) return;
    var values = {};
    $('pw-form-fields').querySelectorAll('[data-key]').forEach(function (el) {
      values[el.getAttribute('data-key')] = el.value;
    });
    var cb = formSubmit;
    cb(values);
  }

  function loadProjects() {
    return api('/api/paper/projects').then(function (res) {
      if (!res.ok) {
        toast(res.data.error || '加载论文项目失败', 'err');
        renderEmpty('请先登录后台再使用论文助手');
        return;
      }
      state.projects = res.data.projects || [];
      renderProjectSelect();
      if (!state.projects.length) {
        state.project = null;
        renderEmpty('还没有论文项目');
        openProjectForm(null, true);
        return;
      }
      var saved = 0;
      try { saved = parseInt(window.localStorage.getItem(LAST_PROJECT_KEY) || '0', 10); } catch (e) {}
      var pick = state.projects.filter(function (p) { return Number(p.id) === saved; })[0] || state.projects[0];
      return loadProject(pick.id);
    });
  }

  function renderProjectSelect() {
    var sel = $('pw-project-select');
    if (!sel) return;
    sel.innerHTML = state.projects.map(function (p) {
      return '<option value="' + p.id + '">' + esc(p.title) + '</option>';
    }).join('') || '<option value="">暂无项目</option>';
    if (state.project) sel.value = String(state.project.id);
  }

  function renderEmpty(text) {
    $('pw-stages').innerHTML = '';
    $('pw-main').innerHTML = '<div class="pw-empty"><div style="font-size:28px">📄</div><div>' + esc(text || '请选择论文项目') + '</div></div>';
  }

  function openProjectForm(project, required) {
    var p = project || {};
    openForm(project ? '项目设置' : '新建论文项目', [
      { key: 'title', label: '论文题目 *', value: p.title || '', placeholder: '例如：基于深度学习的商品推荐系统设计与实现' },
      { key: 'major', label: '专业/学院', value: p.major || '', placeholder: '例如：智能科学与技术' },
      { key: 'advisor', label: '指导教师', value: p.advisor || '', placeholder: '选填' },
      { key: 'start_date', label: '开始时间', value: p.start_date || '', type: 'date' },
      { key: 'end_date', label: '结束时间', value: p.end_date || '', type: 'date' },
      { key: 'description', label: '项目说明', value: p.description || '', type: 'textarea', placeholder: '选填：研究方向、学校要求等' }
    ], function (values) {
      if (!String(values.title || '').trim()) { toast('请填写论文题目', 'err'); return; }
      var method = project ? 'PUT' : 'POST';
      if (project) values.id = project.id;
      api('/api/paper/projects', method, values).then(function (res) {
        if (!res.ok) { toast(res.data.error || '保存失败', 'err'); return; }
        closeForm();
        toast(project ? '项目信息已更新' : '论文项目已创建');
        loadProjects().then(function () {
          if (project && state.project) loadProject(project.id);
          else if (res.data.project) loadProject(res.data.project.id);
        });
      });
    });
  }

  function switchProject(pid) {
    if (state.project && Number(state.project.id) === Number(pid)) return;
    flushSave().then(function () { loadProject(pid); });
  }

  function loadProject(pid) {
    return flushSave().then(function () {
      return api('/api/paper/projects').then(function (res) {
        state.projects = (res.data && res.data.projects) || state.projects;
        state.project = state.projects.filter(function (p) { return Number(p.id) === Number(pid); })[0] || null;
        if (!state.project) { renderEmpty('论文项目不存在'); return; }
        try { window.localStorage.setItem(LAST_PROJECT_KEY, String(pid)); } catch (e) {}
        renderProjectSelect();
        state.chapters = []; state.chapterId = 0; state.stageData = null; state.ai.result = null;
        return loadStageStates().then(function () {
          var savedStage = '';
          try { savedStage = window.localStorage.getItem(LAST_STAGE_KEY) || ''; } catch (e) {}
          var valid = STAGES.some(function (s) { return s.key === savedStage; });
          return selectStage(valid ? savedStage : 'task_book', true);
        }).then(function () { return loadTerms(); });
      });
    });
  }

  function loadStageStates() {
    if (!state.project) return Promise.resolve();
    var pid = state.project.id;
    return Promise.all(STAGES.map(function (s) {
      return api('/api/paper/stage?project_id=' + pid + '&stage=' + s.key).then(function (res) {
        if (res.ok && res.data.stage) state.stageStates[s.key] = res.data.stage.status || 'not_started';
      }).catch(function () {});
    })).then(renderStages);
  }

  function renderStages() {
    var box = $('pw-stages');
    if (!box) return;
    box.innerHTML = STAGES.map(function (s, i) {
      var status = state.stageStates[s.key] || 'not_started';
      return '<button type="button" class="pw-stage-item' + (s.key === state.stage ? ' active' : '') + '" data-stage="' + s.key + '">' +
        '<span class="pw-stage-idx">' + (i + 1) + '</span><span class="pw-stage-name">' + esc(s.name) + '</span>' +
        '<span class="pw-dot ' + status + '" title="' + (STAGE_STATUS[status] || '未开始') + '"></span></button>';
    }).join('');
    box.querySelectorAll('.pw-stage-item').forEach(function (btn) {
      btn.addEventListener('click', function () { selectStage(btn.getAttribute('data-stage')); });
    });
  }

  function selectStage(stage, force) {
    if (!force && stage === state.stage) return;
    return flushSave().then(function () {
      state.stage = stage;
      state.ai.result = null; state.ai.range = null;
      try { window.localStorage.setItem(LAST_STAGE_KEY, stage); } catch (e) {}
      renderStages();
      return loadStage(stage);
    });
  }

  function loadStage(stage) {
    if (!state.project) return;
    state.loadingStage = true;
    var pid = state.project.id;
    return api('/api/paper/stage?project_id=' + pid + '&stage=' + stage).then(function (res) {
      state.loadingStage = false;
      if (!res.ok) { toast(res.data.error || '加载阶段失败', 'err'); return; }
      state.stageData = res.data.stage;
      state.attachments = state.stageData.attachments || [];
      state.stageStates[stage] = state.stageData.status || 'not_started';
      renderStages();
      if (stage === 'writing') {
        return api('/api/paper/chapters?project_id=' + pid).then(function (r2) {
          state.chapters = (r2.ok && r2.data.chapters) || [];
          if (!state.chapters.some(function (c) { return Number(c.id) === Number(state.chapterId); })) {
            state.chapterId = state.chapters.length ? state.chapters[0].id : 0;
          }
          renderMain();
          return loadLogs();
        });
      }
      renderMain();
    });
  }

  function renderStageHeader() {
    var st = currentStage();
    var status = (state.stageData && state.stageData.status) || 'not_started';
    var completed = state.stageData && state.stageData.completed;
    var hint = '';
    if (state.stage === 'writing') {
      var total = state.chapters.reduce(function (n, c) { return n + (c.word_count || wordCount(c.content)); }, 0);
      hint = '章节 ' + state.chapters.length + ' 个 · 共 ' + total + ' 字';
    } else {
      hint = '保存后自动生成版本记录';
    }
    return '<div class="pw-stage-head"><h3>' + esc(st.name) + '</h3><span class="pw-stage-sub">' + esc(hint) + '</span>' +
      '<div class="pw-stage-tools"><span class="pw-dot ' + status + '" style="margin-right:2px"></span><span style="font-size:11.5px;color:#64748b">' + (STAGE_STATUS[status] || '未开始') + '</span>' +
      '<button class="pw-btn sm" id="pw-complete-btn">' + (completed ? '取消完成' : '标记完成') + '</button></div></div>';
  }

  function renderMain() {
    var main = $('pw-main');
    if (!main) return;
    if (!state.project) { renderEmpty('请选择或新建论文项目'); return; }
    if (state.stage === 'writing') renderWritingMain();
    else renderStageMain();
  }

  function renderStageMain() {
    var stage = currentStage();
    var content = (state.stageData && state.stageData.content) || '';
    var tips = stage.tips.map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('');
    $('pw-main').innerHTML =
      renderStageHeader() +
      '<div class="pw-workspace">' +
        '<div class="pw-editor-col">' +
          '<div class="pw-doc-toolbar"><span>文档内容</span><span id="pw-word-count">' + wordCount(content) + ' 字</span></div>' +
          '<textarea class="pw-textarea" id="pw-stage-text" placeholder="在这里编写或粘贴' + esc(stage.name) + '内容，也可以上传附件后导入正文…">' + esc(content) + '</textarea>' +
          '<div class="pw-attach-box"><div class="pw-toolbar"><button class="pw-btn sm" id="pw-upload-btn">上传 Word/PDF/TXT</button><input type="file" id="pw-file-input" accept=".docx,.pdf,.txt" style="display:none"><span class="pw-count">上传后自动解析文本，可导入正文</span></div><div class="pw-attach-list" id="pw-attach-list"></div></div>' +
        '</div>' +
        '<aside class="pw-ai-col tips">' +
          '<div class="pw-ai-head">本阶段说明 <span class="pw-ai-tag">' + esc(stage.name) + '</span></div>' +
          '<ul style="margin:8px 0 0 18px;padding:0;line-height:1.9">' + tips + '</ul>' +
          '<div class="pw-note" style="margin-top:10px">内容会归属当前论文项目，保存后自动生成版本；关闭页面或切换阶段前会自动保存。</div>' +
        '</aside>' +
      '</div>';
    bindStageEditor();
  }

  function renderWritingMain() {
    var ch = currentChapter();
    var chaptersHtml = state.chapters.length ? state.chapters.map(function (c) {
      var active = Number(c.id) === Number(state.chapterId);
      return '<button type="button" class="pw-chapter-item' + (active ? ' active' : '') + '" data-cid="' + c.id + '">' +
        '<div class="pw-chapter-title">' + esc(c.title || '未命名章节') + '</div>' +
        '<div class="pw-chapter-meta">' + (c.word_count || wordCount(c.content)) + ' 字' + (c.target_words ? ' / ' + c.target_words : '') + '</div></button>';
    }).join('') : '<div class="pw-note" style="padding:8px 4px">还没有章节，点击右上角「+ 新章节」开始写作。</div>';

    var editorHtml = ch ? (
      '<div class="pw-toolbar">' +
        '<input class="pw-ch-title" id="pw-ch-title" value="' + esc(ch.title) + '" placeholder="章节标题">' +
        '<label class="pw-count">目标字数 <input class="pw-mini-input" id="pw-ch-target" type="number" min="0" style="width:72px" value="' + (ch.target_words || '') + '"></label>' +
        '<span class="pw-count" id="pw-ch-count">' + wordCount(ch.content) + ' 字</span>' +
        '<button class="pw-btn sm danger" id="pw-del-chapter">删除章节</button>' +
      '</div>' +
      '<textarea class="pw-textarea pw-write-text" id="pw-ch-content" placeholder="在这里输入正文，或上传 Word/PDF/TXT 导入正文；选中一段后使用右侧 AI 改写…">' + esc(ch.content || '') + '</textarea>' +
      '<div class="pw-attach-box"><div class="pw-toolbar"><button class="pw-btn sm" id="pw-upload-btn">上传文档导入正文</button><input type="file" id="pw-file-input" accept=".docx,.pdf,.txt" style="display:none"><span class="pw-count">支持 Word/PDF/TXT，上传后可在附件列表点击「导入正文」</span></div><div class="pw-attach-list" id="pw-attach-list"></div></div>'
    ) : '<div class="pw-empty"><div style="font-size:28px">✍️</div><div>先创建一个章节开始写作</div><button class="pw-btn primary" id="pw-empty-add">+ 新建章节</button></div>';

    var timelineHtml = '<details class="pw-timeline"><summary>写作记录时间线（' + state.logs.length + '）</summary><div class="pw-timeline-list" id="pw-timeline-list">' + renderLogsHtml() + '</div></details>';

    $('pw-main').innerHTML =
      renderStageHeader() +
      '<div class="pw-workspace">' +
        '<div class="pw-chapters">' +
          '<div class="pw-chapters-head"><span>章节大纲</span><button class="pw-btn sm" id="pw-add-chapter">+ 新章节</button></div>' +
          '<div class="pw-chapter-list" id="pw-chapter-list">' + chaptersHtml + '</div>' +
        '</div>' +
        '<div class="pw-editor-col">' + editorHtml + timelineHtml + '</div>' +
        '<aside class="pw-ai-col" id="pw-ai-col">' + renderAiPanelHtml() + '</aside>' +
      '</div>';
    bindWritingEvents();
  }

  function renderLogsHtml() {
    if (!state.logs.length) return '<div class="pw-note">暂无写作记录</div>';
    return state.logs.slice(0, 80).map(function (l) {
      var delta = Number(l.delta_words || 0);
      var sign = delta > 0 ? '+' : '';
      return '<div class="pw-log-row">' + esc(l.created_at) + ' · ' + esc(l.chapter_title || '未命名章节') + ' · ' +
        esc(ACTION_LABELS[l.action] || l.action || '保存') + (delta ? ' · ' + sign + delta + ' 字' : '') + ' · 共 ' + esc(l.word_count) + ' 字</div>';
    }).join('');
  }

  function renderAiPanelHtml() {
    var actionsHtml = Object.keys(ACTION_LABELS).map(function (key) {
      return '<button type="button" class="pw-action' + (state.ai.action === key ? ' active' : '') + '" data-action="' + key + '">' + ACTION_LABELS[key] + '</button>';
    }).join('');
    var res = state.ai.result;
    return '<div class="pw-ai-head">AI 改写 <span class="pw-ai-tag">选中文本后使用</span></div>' +
      '<div class="pw-ai-hint" id="pw-sel-hint">请先在正文中选中要改写的片段；如需处理当前章节全文，勾选下方「整章处理」。</div>' +
      '<div class="pw-actions" id="pw-ai-actions">' + actionsHtml + '</div>' +
      '<div class="pw-field-row"><label class="pw-field">改写强度<select id="pw-ai-strength"><option value="light">轻</option><option value="medium">中</option><option value="deep">深</option></select></label>' +
      '<label class="pw-field">语气风格<select id="pw-ai-tone"><option>学术严谨</option><option>简洁明了</option><option>答辩陈述风</option></select></label></div>' +
      '<div class="pw-field-row"><label class="pw-field">目标字数<input id="pw-ai-target" type="number" min="0" value="' + esc(state.ai.target_words) + '" placeholder="选填"></label>' +
      '<label class="pw-field">学科/专业<input id="pw-ai-discipline" value="' + esc(state.ai.discipline) + '" placeholder="选填"></label></div>' +
      '<label class="pw-field">补充要求<input id="pw-ai-custom" value="' + esc(state.ai.custom) + '" placeholder="例如：保留第一人称、不要口语化"></label>' +
      '<label class="pw-check"><input type="checkbox" id="pw-ai-whole"' + (state.ai.whole ? ' checked' : '') + '> 整章处理（未选中时处理当前章节全文）</label>' +
      '<label class="pw-check"><input type="checkbox" id="pw-ai-lock"' + (state.ai.lock_terms ? ' checked' : '') + '> 锁定术语、数字与引用标记</label>' +
      '<button class="pw-run" id="pw-ai-run">开始改写</button>' +
      '<div class="pw-result" id="pw-ai-result">' + renderAiResultHtml() + '</div>';
  }

  function renderAiResultHtml() {
    if (state.ai.loading) {
      return '<div class="pw-note" id="pw-ai-loading">正在深度思考并改写，请稍候… <span id="pw-ai-timer">0s</span></div>';
    }
    var d = state.ai.result;
    if (!d) return '<div class="pw-note">改写结果会显示在这里，确认后才会应用到正文。</div>';
    var out = [];
    if (d.thinking) {
      out.push('<details class="pw-think"><summary>已深度思考（用时 ' + Math.max(1, Math.round((d.thinking_ms || 0) / 1000)) + ' 秒）</summary><pre>' + esc(d.thinking) + '</pre></details>');
    }
    out.push('<div class="pw-result-stats"><span>字数 ' + d.word_before + ' → ' + d.word_after + '</span>' + (d.segments > 1 ? '<span>分段 ' + d.segments + ' 段</span>' : '') + (d.model_name ? '<span>' + esc(d.model_name) + '</span>' : '') + '</div>');
    if (d.context_notes && d.context_notes.length) {
      out.push('<div class="pw-note">上下文提示：' + esc(d.context_notes.join('；')) + '</div>');
    }
    var warnings = (d.checks && d.checks.warnings) || [];
    if (warnings.length) {
      out.push('<div class="pw-warn">校验提示：' + warnings.map(esc).join('；') + '</div>');
    }
    out.push('<div class="pw-field">原文预览<div class="pw-preview" style="max-height:90px">' + esc(d._original || '') + '</div></div>');
    out.push('<div class="pw-field">改写结果<textarea class="pw-preview" id="pw-ai-result-text" readonly>' + esc(d.result || '') + '</textarea></div>');
    out.push('<div class="pw-apply-row">' +
      '<button class="pw-btn primary sm" id="pw-apply-replace">替换选中</button>' +
      '<button class="pw-btn sm" id="pw-apply-insert">插入光标</button>' +
      '<button class="pw-btn sm" id="pw-apply-snapshot">另存为新版本</button>' +
      '<button class="pw-btn sm" id="pw-apply-copy">复制结果</button>' +
      '<button class="pw-btn sm" id="pw-apply-discard">放弃</button></div>');
    return out.join('');
  }

  function bindStageEditor() {
    var completeBtn = $('pw-complete-btn');
    if (completeBtn) completeBtn.addEventListener('click', toggleComplete);
    var ta = $('pw-stage-text');
    if (ta) {
      ta.addEventListener('input', function () {
        state.stageData.content = ta.value;
        var c = $('pw-word-count'); if (c) c.textContent = wordCount(ta.value) + ' 字';
        markDirty();
      });
    }
    bindUpload();
    renderAttachments();
  }

  function bindWritingEvents() {
    var completeBtn = $('pw-complete-btn');
    if (completeBtn) completeBtn.addEventListener('click', toggleComplete);
    var addBtn = $('pw-add-chapter');
    if (addBtn) addBtn.addEventListener('click', function () { openChapterForm(); });
    var emptyAdd = $('pw-empty-add');
    if (emptyAdd) emptyAdd.addEventListener('click', function () { openChapterForm(); });
    var list = $('pw-chapter-list');
    if (list) {
      list.querySelectorAll('.pw-chapter-item').forEach(function (btn) {
        btn.addEventListener('click', function () {
          var cid = parseInt(btn.getAttribute('data-cid'), 10);
          if (cid === Number(state.chapterId)) return;
          flushSave().then(function () { state.chapterId = cid; state.ai.result = null; state.ai.range = null; renderMain(); });
        });
      });
    }
    var ch = currentChapter();
    if (ch) {
      var title = $('pw-ch-title');
      if (title) title.addEventListener('input', function () { ch.title = title.value; markDirty(); });
      var target = $('pw-ch-target');
      if (target) target.addEventListener('input', function () { ch.target_words = parseInt(target.value || '0', 10) || 0; markDirty(); });
      var ta = $('pw-ch-content');
      if (ta) {
        ta.addEventListener('input', function () {
          ch.content = ta.value;
          var c = $('pw-ch-count'); if (c) c.textContent = wordCount(ta.value) + ' 字';
          updateSelectionHint();
          markDirty();
        });
        ['select', 'keyup', 'mouseup', 'blur'].forEach(function (ev) {
          ta.addEventListener(ev, updateSelectionHint);
        });
      }
      var del = $('pw-del-chapter');
      if (del) del.addEventListener('click', deleteChapter);
    }
    bindUpload();
    bindAiPanel();
    renderAttachments();
    var tl = $('pw-timeline-list');
    if (tl) tl.innerHTML = renderLogsHtml();
  }

  function openChapterForm() {
    openForm('新建章节', [
      { key: 'title', label: '章节标题 *', placeholder: '例如：第一章 绪论' },
      { key: 'target_words', label: '目标字数', type: 'number', value: 0 }
    ], function (values) {
      if (!String(values.title || '').trim()) { toast('请填写章节标题', 'err'); return; }
      api('/api/paper/chapters', 'POST', {
        project_id: state.project.id, title: values.title, target_words: parseInt(values.target_words || '0', 10) || 0
      }).then(function (res) {
        if (!res.ok) { toast(res.data.error || '创建章节失败', 'err'); return; }
        closeForm();
        state.chapterId = res.data.chapter.id;
        state.stageData.status = 'in_progress';
        state.stageStates.writing = 'in_progress';
        loadStage('writing');
        toast('章节已创建');
      });
    });
  }

  function deleteChapter() {
    var ch = currentChapter();
    if (!ch) return;
    if (!window.confirm('确定删除章节「' + ch.title + '」吗？章节正文将被删除。')) return;
    api('/api/paper/chapters?project_id=' + state.project.id + '&id=' + ch.id, 'DELETE').then(function (res) {
      if (!res.ok) { toast(res.data.error || '删除失败', 'err'); return; }
      state.chapterId = 0; state.ai.result = null;
      loadStage('writing').then(function () { loadStageStates(); });
      toast('章节已删除');
    });
  }

  function toggleComplete() {
    if (!state.project) return;
    var next = !(state.stageData && state.stageData.completed);
    flushSave().then(function () {
      return api('/api/paper/stage', 'POST', { project_id: state.project.id, stage: state.stage, completed: next });
    }).then(function (res) {
      if (!res.ok) { toast(res.data.error || '操作失败', 'err'); return; }
      if (res.data.stage) {
        state.stageData.completed = res.data.stage.completed;
        state.stageData.status = res.data.stage.status;
        state.stageStates[state.stage] = res.data.stage.status;
      }
      renderMain(); renderStages();
      toast(next ? '已标记完成' : '已取消完成');
    });
  }

  function markDirty() {
    state.dirty = true;
    setSaveState('未保存', 'dirty');
    clearTimeout(state.saveTimer);
    state.saveTimer = setTimeout(function () { flushSave(); }, 12000);
  }
  function setSaveState(text, cls) {
    var el = $('pw-save-state');
    if (!el) return;
    el.textContent = text;
    el.className = 'pw-save-state' + (cls ? ' ' + cls : '');
  }

  function flushSave(opts) {
    opts = opts || {};
    clearTimeout(state.saveTimer);
    if (!state.project) return Promise.resolve();
    if (!state.dirty && !opts.force) return Promise.resolve();
    if (state.saving) return state._savePromise || Promise.resolve();
    state.saving = true;
    setSaveState('保存中…', 'saving');
    var pid = state.project.id;
    if (state.stage === 'writing') {
      var ch = currentChapter();
      if (!ch) { state.saving = false; state.dirty = false; setSaveState('已保存'); return Promise.resolve(); }
      var payload = {
        project_id: pid, id: ch.id, title: ch.title || '未命名章节',
        target_words: ch.target_words || 0, content: ch.content || '',
        action: opts.action || 'manual', source: opts.source || 'user', note: opts.note || ''
      };
      if (opts.status) payload.status = opts.status;
      state._savePromise = api('/api/paper/chapters', 'PUT', payload).then(function (res) {
        state.saving = false;
        if (!res.ok) { setSaveState('保存失败', 'err'); toast(res.data.error || '保存失败', 'err'); return; }
        state.dirty = false;
        if (res.data.chapter) {
          ch.word_count = res.data.chapter.word_count;
          ch.status = res.data.chapter.status;
          ch.updated_at = res.data.chapter.updated_at;
        }
        setSaveState('已保存');
        state.stageStates.writing = 'in_progress';
        if (opts.refreshLogs !== false) loadLogs();
      });
      return state._savePromise;
    }
    var stagePayload = {
      project_id: pid, stage: state.stage,
      content: (state.stageData && state.stageData.content) || '',
      completed: !!(state.stageData && state.stageData.completed),
      action: opts.action || 'manual', source: opts.source || 'user', note: opts.note || ''
    };
    state._savePromise = api('/api/paper/stage', 'POST', stagePayload).then(function (res) {
      state.saving = false;
      if (!res.ok) { setSaveState('保存失败', 'err'); toast(res.data.error || '保存失败', 'err'); return; }
      state.dirty = false;
      if (res.data.stage) {
        state.stageData.status = res.data.stage.status;
        state.stageData.updated_at = res.data.stage.updated_at;
        state.stageStates[state.stage] = res.data.stage.status;
      }
      setSaveState('已保存');
      renderStages();
    });
    return state._savePromise;
  }

  function loadTerms() {
    if (!state.project) return Promise.resolve();
    return api('/api/paper/terms?project_id=' + state.project.id).then(function (res) {
      if (res.ok) state.terms = res.data.terms || [];
    });
  }
  function loadLogs() {
    if (!state.project) return Promise.resolve();
    return api('/api/paper/writing-log?project_id=' + state.project.id).then(function (res) {
      if (res.ok) {
        state.logs = res.data.logs || [];
        var tl = $('pw-timeline-list');
        if (tl) tl.innerHTML = renderLogsHtml();
        var sum = document.querySelector('.pw-timeline summary');
        if (sum) sum.textContent = '写作记录时间线（' + state.logs.length + '）';
      }
    });
  }

  // ---------- 上传与附件 ----------
  function bindUpload() {
    var btn = $('pw-upload-btn');
    var input = $('pw-file-input');
    if (btn && input) {
      btn.addEventListener('click', function () { input.value = ''; input.click(); });
      input.addEventListener('change', function () {
        if (input.files && input.files[0]) uploadFile(input.files[0]);
      });
    }
  }
  function uploadFile(file) {
    if (!/\.(docx|pdf|txt)$/i.test(file.name)) { toast('仅支持 Word(.docx)、PDF(.pdf)、TXT 文件', 'err'); return; }
    if (file.size > 10 * 1024 * 1024) { toast('附件不能超过 10MB', 'err'); return; }
    var reader = new FileReader();
    reader.onload = function () {
      var b64 = String(reader.result || '').split(',')[1] || '';
      toast('正在上传并解析文档…');
      api('/api/paper/attachments', 'POST', {
        project_id: state.project.id, stage: state.stage,
        chapter_id: state.stage === 'writing' ? state.chapterId : 0,
        filename: file.name, data: b64
      }).then(function (res) {
        if (!res.ok) { toast(res.data.error || '上传失败', 'err'); return; }
        var att = res.data.attachment || {};
        state.attachments.unshift({ id: att.id, filename: att.filename, size: att.size, text_content: att.text_content || '', has_text: !!att.has_text });
        renderAttachments();
        if (att.parse_error) toast('文件已上传，但解析失败：' + att.parse_error, 'err');
        else toast(att.text_content ? '上传成功，已解析 ' + wordCount(att.text_content) + ' 字，可导入正文' : '文件已上传');
      });
    };
    reader.onerror = function () { toast('读取文件失败', 'err'); };
    reader.readAsDataURL(file);
  }
  function renderAttachments() {
    var box = $('pw-attach-list');
    if (!box) return;
    if (!state.attachments || !state.attachments.length) { box.innerHTML = '<span class="pw-note">暂无附件</span>'; return; }
    box.innerHTML = state.attachments.map(function (a) {
      return '<span class="pw-att">📄 <span class="pw-att-name" title="' + esc(a.filename) + '">' + esc(a.filename) + '</span>' +
        '<span class="pw-att-size">' + fmtSize(a.size) + '</span>' +
        (a.text_content ? '<button type="button" class="pw-link" data-import="' + a.id + '">导入正文</button>' : '') +
        '<button type="button" class="pw-link" data-download="' + a.id + '">下载</button>' +
        '<button type="button" class="pw-link danger" data-delatt="' + a.id + '">删除</button></span>';
    }).join('');
    box.querySelectorAll('[data-import]').forEach(function (b) {
      b.addEventListener('click', function () { importAttachment(b.getAttribute('data-import')); });
    });
    box.querySelectorAll('[data-download]').forEach(function (b) {
      b.addEventListener('click', function () { downloadAttachment(b.getAttribute('data-download')); });
    });
    box.querySelectorAll('[data-delatt]').forEach(function (b) {
      b.addEventListener('click', function () { deleteAttachment(b.getAttribute('data-delatt')); });
    });
  }
  function importAttachment(aid) {
    var att = null;
    for (var i = 0; i < state.attachments.length; i++) if (String(state.attachments[i].id) === String(aid)) att = state.attachments[i];
    if (!att || !att.text_content) { toast('该附件没有可导入的文本内容', 'err'); return; }
    var text = att.text_content;
    if (state.stage === 'writing') {
      var ch = currentChapter();
      if (!ch) { toast('请先创建并选择章节', 'err'); return; }
      if (!window.confirm('将把「' + att.filename + '」解析出的文本' + (String(ch.content || '').trim() ? '追加到当前章节正文末尾' : '填入当前章节正文') + '，是否继续？')) return;
      var ta = $('pw-ch-content');
      var cur = String(ch.content || '');
      ch.content = cur.trim() ? (cur.replace(/\s+$/, '') + '\n\n' + text) : text;
      if (ta) ta.value = ch.content;
      var c = $('pw-ch-count'); if (c) c.textContent = wordCount(ch.content) + ' 字';
      markDirty();
      toast('已导入正文');
    } else {
      if (!window.confirm('将把「' + att.filename + '」解析出的文本' + (String(state.stageData.content || '').trim() ? '追加到当前正文末尾' : '填入当前正文') + '，是否继续？')) return;
      var ta2 = $('pw-stage-text');
      var cur2 = String(state.stageData.content || '');
      state.stageData.content = cur2.trim() ? (cur2.replace(/\s+$/, '') + '\n\n' + text) : text;
      if (ta2) ta2.value = state.stageData.content;
      var wc = $('pw-word-count'); if (wc) wc.textContent = wordCount(state.stageData.content) + ' 字';
      markDirty();
      toast('已导入正文');
    }
  }
  function downloadAttachment(aid) {
    fetch('/api/paper/attachments/download?id=' + encodeURIComponent(aid) + '&project_id=' + state.project.id, { headers: headers(false) })
      .then(function (r) { if (!r.ok) throw new Error('下载失败'); return r.blob(); })
      .then(function (blob) {
        var att = state.attachments.filter(function (a) { return String(a.id) === String(aid); })[0];
        downloadBlob(blob, att ? att.filename : 'attachment');
      }).catch(function (e) { toast(e.message || '下载失败', 'err'); });
  }
  function deleteAttachment(aid) {
    if (!window.confirm('确定删除这个附件吗？')) return;
    api('/api/paper/attachments?project_id=' + state.project.id + '&id=' + encodeURIComponent(aid), 'DELETE').then(function (res) {
      if (!res.ok) { toast(res.data.error || '删除失败', 'err'); return; }
      state.attachments = state.attachments.filter(function (a) { return String(a.id) !== String(aid); });
      renderAttachments();
      toast('附件已删除');
    });
  }

  // ---------- AI 改写 ----------
  function bindAiPanel() {
    var actions = $('pw-ai-actions');
    if (actions) {
      actions.querySelectorAll('.pw-action').forEach(function (b) {
        b.addEventListener('click', function () {
          state.ai.action = b.getAttribute('data-action');
          actions.querySelectorAll('.pw-action').forEach(function (x) { x.classList.toggle('active', x === b); });
        });
      });
    }
    var strength = $('pw-ai-strength'); if (strength) { strength.value = state.ai.strength || 'medium'; strength.addEventListener('change', function () { state.ai.strength = strength.value; }); }
    var tone = $('pw-ai-tone'); if (tone) { tone.value = state.ai.tone || '学术严谨'; tone.addEventListener('change', function () { state.ai.tone = tone.value; }); }
    var target = $('pw-ai-target'); if (target) target.addEventListener('input', function () { state.ai.target_words = target.value; });
    var disc = $('pw-ai-discipline'); if (disc) disc.addEventListener('input', function () { state.ai.discipline = disc.value; });
    var custom = $('pw-ai-custom'); if (custom) custom.addEventListener('input', function () { state.ai.custom = custom.value; });
    var whole = $('pw-ai-whole'); if (whole) whole.addEventListener('change', function () { state.ai.whole = whole.checked; updateSelectionHint(); });
    var lock = $('pw-ai-lock'); if (lock) lock.addEventListener('change', function () { state.ai.lock_terms = lock.checked; });
    var run = $('pw-ai-run'); if (run) run.addEventListener('click', runRewrite);
    bindAiResult();
    updateSelectionHint();
  }
  function bindAiResult() {
    var replace = $('pw-apply-replace'); if (replace) replace.addEventListener('click', function () { applyRewrite('replace'); });
    var insert = $('pw-apply-insert'); if (insert) insert.addEventListener('click', function () { applyRewrite('insert'); });
    var snapshot = $('pw-apply-snapshot'); if (snapshot) snapshot.addEventListener('click', snapshotRewrite);
    var copy = $('pw-apply-copy'); if (copy) copy.addEventListener('click', copyRewrite);
    var discard = $('pw-apply-discard'); if (discard) discard.addEventListener('click', function () { state.ai.result = null; renderAiResultBox(); });
  }
  function updateSelectionHint() {
    var box = $('pw-sel-hint');
    if (!box) return;
    var ta = $('pw-ch-content');
    if (!ta) return;
    var len = Math.abs((ta.selectionEnd || 0) - (ta.selectionStart || 0));
    if (state.ai.whole) box.textContent = '已开启整章处理：将处理当前章节全文（约 ' + wordCount(ta.value) + ' 字，长文自动分段）。';
    else if (len > 0) box.textContent = '已选中 ' + len + ' 个字符，点击下方动作开始改写。';
    else box.textContent = '请先在正文中选中要改写的片段；如需处理当前章节全文，勾选「整章处理」。';
  }
  function renderAiResultBox() {
    var box = $('pw-ai-result');
    if (!box) return;
    box.innerHTML = renderAiResultHtml();
    bindAiResult();
  }
  function runRewrite() {
    if (state.ai.loading) return;
    if (!state.project) return;
    if (state.stage !== 'writing') { toast('AI 改写在「写作记录」中使用', 'err'); return; }
    var ch = currentChapter();
    if (!ch) { toast('请先创建并选择章节', 'err'); return; }
    var ta = $('pw-ch-content');
    if (!ta) return;
    var text = '', range = null;
    if (state.ai.whole) {
      text = String(ta.value || '');
      range = { start: 0, end: text.length, whole: true, chapterId: ch.id, text: text };
    } else {
      var s = ta.selectionStart || 0, e = ta.selectionEnd || 0;
      if (e <= s) { toast('请先在正文中选中需要改写的片段，或勾选「整章处理」', 'err'); return; }
      text = String(ta.value || '').slice(s, e);
      range = { start: s, end: e, whole: false, chapterId: ch.id, text: text };
    }
    state.ai.range = range;
    state.ai.result = null;
    state.ai.loading = true;
    state.ai.startedAt = Date.now();
    renderAiResultBox();
    var timer = setInterval(function () {
      var el = $('pw-ai-timer');
      if (el) el.textContent = Math.max(1, Math.round((Date.now() - state.ai.startedAt) / 1000)) + 's';
    }, 500);
    state.ai.timer = timer;
    api('/api/paper/ai/rewrite', 'POST', {
      project_id: state.project.id, chapter_id: ch.id, text: text,
      action: state.ai.action, strength: state.ai.strength, tone: state.ai.tone,
      target_words: state.ai.target_words ? parseInt(state.ai.target_words, 10) : 0,
      discipline: state.ai.discipline, custom_requirement: state.ai.custom,
      lock_terms: state.ai.lock_terms
    }).then(function (res) {
      clearInterval(timer);
      state.ai.loading = false;
      if (!res.ok) {
        state.ai.result = null;
        renderAiResultBox();
        toast(res.data.error || '改写失败，原文未修改，可重试', 'err');
        return;
      }
      res.data._original = text;
      state.ai.result = res.data;
      renderAiResultBox();
      if ((res.data.checks && res.data.checks.warnings || []).length) toast('改写完成，请查看校验提示');
      else toast('改写完成，确认后可应用到正文');
    }).catch(function () {
      clearInterval(timer);
      state.ai.loading = false;
      renderAiResultBox();
      toast('改写失败，原文未修改，可重试', 'err');
    });
  }
  function applyRewrite(mode) {
    var d = state.ai.result;
    if (!d || !d.result) { toast('没有可应用的改写结果', 'err'); return; }
    var ch = currentChapter();
    var ta = $('pw-ch-content');
    if (!ch || !ta) return;
    var range = state.ai.range || { start: 0, end: ta.value.length, chapterId: ch.id, whole: true };
    if (Number(range.chapterId) !== Number(ch.id)) { toast('请回到原章节应用改写结果', 'err'); return; }
    var cur = String(ta.value || '');
    var next = cur;
    if (mode === 'replace') {
      if (range.whole) next = d.result;
      else next = cur.slice(0, range.start) + d.result + cur.slice(range.end);
    } else {
      var pos = range.whole ? cur.length : range.start;
      next = cur.slice(0, pos) + d.result + cur.slice(pos);
    }
    ta.value = next;
    ch.content = next;
    var c = $('pw-ch-count'); if (c) c.textContent = wordCount(next) + ' 字';
    updateSelectionHint();
    state.ai.result = null;
    renderAiResultBox();
    var action = 'ai_' + state.ai.action;
    state.ai.range = null;
    flushSave({ force: true, action: action, source: 'ai', note: 'AI ' + (ACTION_LABELS[state.ai.action] || '') }).then(function () {
      toast(mode === 'replace' ? '改写结果已替换到正文并保存' : '改写结果已插入正文并保存');
      loadStageStates();
    });
  }
  function snapshotRewrite() {
    var d = state.ai.result;
    if (!d || !d.result) return;
    var ch = currentChapter();
    if (!ch) return;
    api('/api/paper/versions/snapshot', 'POST', {
      project_id: state.project.id, stage: 'writing', chapter_id: ch.id,
      content: d.result, source: 'ai', action: 'snapshot', note: 'AI ' + (ACTION_LABELS[state.ai.action] || '改写结果')
    }).then(function (res) {
      if (!res.ok) { toast(res.data.error || '另存失败', 'err'); return; }
      toast('已另存为版本记录，可在版本记录中查看/恢复');
    });
  }
  function copyRewrite() {
    var ta = $('pw-ai-result-text');
    if (!ta) return;
    var text = ta.value;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { toast('已复制改写结果'); }, function () { toast('复制失败', 'err'); });
    } else {
      ta.select(); document.execCommand('copy'); toast('已复制改写结果');
    }
  }

  // ---------- 版本 / 术语 / 导出 ----------
  function openVersions() {
    if (!state.project) { toast('请先选择论文项目', 'err'); return; }
    var pid = state.project.id;
    var stage = state.stage === 'writing' ? 'writing' : state.stage;
    var query = '/api/paper/versions?project_id=' + pid + '&stage=' + stage + (state.stage === 'writing' && state.chapterId ? '&chapter_id=' + state.chapterId : '');
    $('pw-versions-body').innerHTML = '<div class="pw-note">加载版本记录中…</div>';
    $('pw-versions-mask').classList.add('show');
    api(query).then(function (res) {
      if (!res.ok) { $('pw-versions-body').innerHTML = '<div class="pw-warn">' + esc(res.data.error || '加载失败') + '</div>'; return; }
      state.versions = res.data.versions || [];
      if (!state.versions.length) { $('pw-versions-body').innerHTML = '<div class="pw-note">暂无版本记录，保存正文或应用 AI 改写后会生成版本。</div>'; return; }
      $('pw-versions-body').innerHTML = state.versions.map(function (v) {
        return '<div class="pw-ver-item"><div class="pw-ver-head"><span class="pw-ver-no">v' + v.version_no + '</span>' +
          '<span>' + esc(v.created_at) + '</span><span>' + esc(ACTION_LABELS[v.action] || (v.action === 'save' ? '保存' : v.action)) + '</span>' +
          '<span style="color:#94a3b8">' + esc(v.source || '') + '</span>' +
          (v.note ? '<span style="color:#94a3b8">' + esc(v.note) + '</span>' : '') +
          '<span style="margin-left:auto"><button class="pw-btn sm" data-restore="' + v.id + '">恢复此版本</button></span></div>' +
          '<div class="pw-ver-content">' + esc(String(v.content || '').slice(0, 1200)) + (String(v.content || '').length > 1200 ? '\n…' : '') + '</div></div>';
      }).join('');
      $('pw-versions-body').querySelectorAll('[data-restore]').forEach(function (b) {
        b.addEventListener('click', function () { restoreVersion(b.getAttribute('data-restore')); });
      });
    });
  }
  function restoreVersion(vid) {
    if (!window.confirm('确定恢复该历史版本吗？恢复后会追加一条新版本记录，不会删除旧版本。')) return;
    api('/api/paper/versions/restore', 'POST', { project_id: state.project.id, version_id: parseInt(vid, 10) }).then(function (res) {
      if (!res.ok) { toast(res.data.error || '恢复失败', 'err'); return; }
      $('pw-versions-mask').classList.remove('show');
      toast('已恢复历史版本');
      loadStage(state.stage).then(function () { loadStageStates(); loadLogs(); });
    });
  }
  function openTerms() {
    if (!state.project) { toast('请先选择论文项目', 'err'); return; }
    $('pw-terms-mask').classList.add('show');
    loadTerms().then(renderTerms);
  }
  function renderTerms() {
    var box = $('pw-terms-list');
    if (!box) return;
    if (!state.terms.length) { box.innerHTML = '<div class="pw-note" style="padding:6px 0">暂无术语，可在下方添加。</div>'; return; }
    box.innerHTML = state.terms.map(function (t) {
      return '<div class="pw-ver-item" style="padding:7px 9px"><div class="pw-term-row" style="align-items:center">' +
        '<b style="min-width:120px;font-size:12.5px">' + esc(t.term) + '</b>' +
        '<span style="flex:1;font-size:12px;color:#475467">' + esc(t.replacement || '（保持原样）') + '</span>' +
        '<span style="font-size:11px;color:#94a3b8">' + esc(t.note || '') + '</span>' +
        '<button class="pw-btn sm danger" data-delterm="' + t.id + '">删除</button></div></div>';
    }).join('');
    box.querySelectorAll('[data-delterm]').forEach(function (b) {
      b.addEventListener('click', function () { deleteTerm(b.getAttribute('data-delterm')); });
    });
  }
  function addTerm() {
    var term = ($('pw-term-new').value || '').trim();
    if (!term) { toast('请填写术语', 'err'); return; }
    api('/api/paper/terms', 'POST', {
      project_id: state.project.id, term: term,
      replacement: $('pw-term-repl').value || '', note: $('pw-term-note').value || ''
    }).then(function (res) {
      if (!res.ok) { toast(res.data.error || '添加失败', 'err'); return; }
      $('pw-term-new').value = ''; $('pw-term-repl').value = ''; $('pw-term-note').value = '';
      loadTerms().then(renderTerms);
      toast('术语已添加');
    });
  }
  function deleteTerm(id) {
    api('/api/paper/terms?project_id=' + state.project.id + '&id=' + encodeURIComponent(id), 'DELETE').then(function (res) {
      if (!res.ok) { toast(res.data.error || '删除失败', 'err'); return; }
      loadTerms().then(renderTerms);
      toast('术语已删除');
    });
  }
  function doExport() {
    if (!state.project) { toast('请先选择论文项目', 'err'); return; }
    flushSave().then(function () {
      var payload = { project_id: state.project.id, stage: state.stage };
      if (state.stage === 'writing') {
        if (!state.chapterId) { toast('请先选择章节再导出', 'err'); return; }
        payload.chapter_id = state.chapterId;
      }
      toast('正在生成 Word 文件…');
      apiBlob('/api/paper/export', payload).then(function (res) {
        if (!res.ok) { toast((res.data && res.data.error) || '导出失败', 'err'); return; }
        downloadBlob(res.blob, res.filename);
        toast('已导出 Word');
      });
    });
  }

  function open() {
    mount();
    var panel = $(PANEL_ID);
    if (!panel) return;
    panel.classList.add('show');
    loadProjects();
  }
  function close() {
    var panel = $(PANEL_ID);
    if (!panel) return;
    flushSave().then(function () {
      panel.classList.remove('show');
      document.querySelectorAll('.pw-mask.show').forEach(function (m) { m.classList.remove('show'); });
    });
  }
  function toggle() {
    var panel = $(PANEL_ID);
    if (panel && panel.classList.contains('show')) close(); else open();
  }
})();