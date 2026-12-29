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
    templates: [], templateDraft: null,
    check: { result: null, loading: false, ai: null, aiLoading: false },
    stageTemplate: null,
    stageAi: { action: 'task_parse', instruction: '', section_title: '', source_text: '', use_attachment_id: '', loading: false, startedAt: 0, timer: null, result: null, error: '', transl_style: 'academic', preserve_format: true, preserve_citations: true, preserve_numbers: true, lock_terms: true, direction: 'auto' },
    dirty: false, saving: false, saveTimer: null,
    attachments: [], loadingStage: false,
    ai: { action: 'polish', strength: 'medium', tone: '学术严谨', target_words: '', discipline: '', custom: '', lock_terms: true, whole: false, range: null, result: null, loading: false, timer: null, startedAt: 0 }
  };
  var STAGE_AI_ACTIONS = {
    task_book: [
      { key: 'task_parse', label: 'AI 解析任务书', desc: '从附件或正文提炼任务要求、交付物、时间节点和注意事项' },
      { key: 'task_outline', label: '生成任务要点', desc: '根据任务书/项目信息整理可执行的推进步骤' }
    ],
    opening: [
      { key: 'opening_generate', label: '生成开题报告', desc: '读取任务书与项目信息，按当前规范生成开题初稿' },
      { key: 'opening_section', label: '补全缺失章节', desc: '只生成指定章节，可填写章节名称' },
      { key: 'opening_diagnose', label: '诊断开题', desc: '检查完整性、与任务书一致性、逻辑问题和修改建议' }
    ],
    guidance: [
      { key: 'guidance_organize', label: '整理指导记录', desc: '把零散指导记录整理为指导纪要、问题清单、修改待办和下次指导建议' }
    ],
    translation: [
      { key: 'translate_en_zh', label: '英译中', runLabel: '开始翻译', desc: '将外文原文翻译为中文，保留段落、数字、引用标记与术语' },
      { key: 'translate_zh_en', label: '中译英', runLabel: '开始翻译', desc: '将中文译文翻译为英文，适合外文摘要或外文文献整理' },
      { key: 'translation_polish', label: '润色译文', runLabel: '开始处理', desc: '在保持原意、数据和引用不变的前提下，润色当前译文的学术表达' },
      { key: 'translation_term_check', label: '术语统一检查', runLabel: '开始处理', desc: '对照项目术语表检查译文术语使用，输出术语检查报告，不改写全文' },
      { key: 'translation_from_attachment', label: '从附件生成译文', runLabel: '开始翻译', desc: '读取外文译文阶段已解析的附件，自动判断英译中/中译英并生成译文预览' }
    ],
    initial_check: [
      { key: 'initial_check_generate', label: '生成初期检查报告', desc: '读取任务书、开题报告、指导记录和写作真实进度，生成初期检查报告初稿' }
    ],
    midterm: [
      { key: 'midterm_generate', label: '生成中期检查报告', desc: '汇总项目材料、写作章节/字数/时间线、指导记录和初期检查，生成中期检查报告初稿' }
    ],
    team: [
      { key: 'team_division', label: '生成分工表', runLabel: '开始生成', desc: '根据真实成员名单与项目章节大纲，生成团队分工表和协作机制；未提供姓名时使用占位符' },
      { key: 'team_minutes', label: '整理会议纪要', runLabel: '开始整理', desc: '只整理输入的会议记录原文，输出会议基本信息、议题结论和待办事项，不虚构结论' },
      { key: 'team_docs', label: '生成共享文档说明', runLabel: '开始生成', desc: '按项目真实阶段/章节与共享资料清单，生成目录、命名版本规范和提交更新要求' },
      { key: 'team_style', label: '统一文档规范', runLabel: '开始生成', desc: '结合项目术语表与当前论文规范，生成团队标题、术语、引用和图表公式统一规范' }
    ]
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
      '.pw-sai-box{border:1px solid #e6edf7;border-radius:9px;padding:8px 9px;background:#fbfdff;font-size:11.5px;color:#475467;line-height:1.65;display:flex;flex-direction:column;gap:5px;margin-bottom:8px}',
      '.pw-sai-req{display:flex;flex-direction:column;gap:3px;font-size:11px;color:#64748b}',
      '.pw-sai-check{display:flex;align-items:center;gap:6px;flex-wrap:wrap;font-size:11.5px;line-height:1.6;color:#475467;padding:3px 0;border-bottom:1px dashed #eef1f5}',
      '.pw-sai-check:last-child{border-bottom:0}',
      '.pw-sai-check b{color:#25324a;font-weight:600}',
      '.pw-sai-fold{border:1px solid #e6edf7;border-radius:9px;background:#fbfdff;margin-bottom:8px}',
      '.pw-sai-fold>summary{cursor:pointer;list-style:none;padding:7px 9px;font-size:11.5px;color:#475467;display:flex;align-items:center;gap:5px;flex-wrap:wrap;line-height:1.5}',
      '.pw-sai-fold>summary::-webkit-details-marker{display:none}',
      '.pw-sai-fold>summary::after{content:"展开";margin-left:auto;font-size:10.5px;color:#94a3b8;font-weight:400}',
      '.pw-sai-fold[open]>summary::after{content:"收起"}',
      '.pw-sai-fold-body{padding:8px 9px;border-top:1px solid #eef1f5;display:flex;flex-direction:column;gap:5px}',
      '.pw-ai-detail{border:1px solid #e6edf7;border-radius:9px;background:#fbfdff;overflow:hidden}',
      '.pw-ai-detail>summary{cursor:pointer;list-style:none;padding:8px 10px;font-size:11.5px;color:#475467;display:flex;align-items:center;gap:5px;flex-wrap:wrap;line-height:1.5}',
      '.pw-ai-detail>summary::-webkit-details-marker{display:none}',
      '.pw-ai-detail>summary::after{content:"展开";margin-left:auto;font-size:10.5px;color:#94a3b8;font-weight:400}',
      '.pw-ai-detail[open]>summary::after{content:"收起"}',
      '.pw-ai-detail-body{padding:8px 10px;border-top:1px solid #eef1f5;display:flex;flex-direction:column;gap:8px}',
      '.pw-ai-detail-body .pw-sai-box{margin-bottom:0;background:#fff}',
      '.pw-detail-line{font-size:11.5px;color:#64748b;line-height:1.6;word-break:break-word}',
      '.pw-detail-warn{font-size:11.5px;color:#b45309;background:#fff8eb;border:1px solid #fde7bf;border-radius:7px;padding:6px 8px;line-height:1.6}',
      '.pw-dialog.xwide{width:min(980px,calc(100vw - 32px))}',
      '.pw-tpl-card{border:1px solid #e6edf7;border-radius:10px;padding:10px 12px;background:#fff;display:flex;flex-direction:column;gap:7px}',
      '.pw-tpl-card.active{border-color:#93c5fd;background:#f7fbff}',
      '.pw-kv{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}',
      '.pw-kv-item{border:1px solid #eef1f5;border-radius:8px;padding:8px 9px;background:#fbfdff;font-size:11.5px;color:#334155;line-height:1.65;min-width:0}',
      '.pw-kv-item b{display:block;color:#64748b;font-size:10.5px;font-weight:600;margin-bottom:2px}',
      '.pw-tag{display:inline-block;font-size:10.5px;border:1px solid #dbeafe;background:#eff6ff;color:#1d4ed8;border-radius:10px;padding:1px 7px;margin-right:5px}',
      '.pw-tag.gray{border-color:#e2e8f0;background:#f8fafc;color:#64748b}',
      '.pw-tag.green{border-color:#bbf7d0;background:#f0fdf4;color:#15803d}',
      '.pw-tag.amber{border-color:#fde68a;background:#fffbeb;color:#b45309}',
      '.pw-file-row{display:flex;align-items:center;gap:7px;flex-wrap:wrap}',
      '.pw-json{width:100%;box-sizing:border-box;border:1px solid #e2e8f0;border-radius:8px;padding:8px 10px;font-size:11.5px;line-height:1.6;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:#334155;min-height:180px;resize:vertical}',
      '.pw-summary-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}',
      '.pw-score{font-size:26px;font-weight:800;color:#1d4ed8;line-height:1}',
      '.pw-issue{border:1px solid #eef1f5;border-left:4px solid #cbd5e1;border-radius:8px;padding:9px 11px;background:#fff;display:flex;flex-direction:column;gap:5px}',
      '.pw-issue.error{border-left-color:#dc2626;background:#fffafa}',
      '.pw-issue.warning{border-left-color:#f59e0b;background:#fffdf7}',
      '.pw-issue.info{border-left-color:#3b82f6;background:#fafcff}',
      '.pw-issue-title{font-size:12.5px;font-weight:700;color:#1f2937;line-height:1.5}',
      '.pw-issue-meta{font-size:11.5px;color:#64748b;line-height:1.6;word-break:break-word}',
      '.pw-issue-sug{font-size:12px;color:#334155;line-height:1.6}',
      '.pw-stage-bind{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;align-items:end}',
      '.pw-stage-bind label{display:flex;flex-direction:column;gap:4px;font-size:11.5px;color:#64748b}',
      '.pw-stage-bind select{border:1px solid #d9e1ec;border-radius:7px;padding:7px 8px;font-size:12px;background:#fff;color:#25324a;font-family:inherit;outline:none;min-width:0}',
      '.pw-check-row{display:flex;gap:7px;flex-wrap:wrap;align-items:center}',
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
      '      <button class="pw-btn sm" id="pw-template-btn">论文规范</button>',
      '      <button class="pw-btn sm" id="pw-check-btn">综合检查</button>',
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
      '  <div class="pw-mask" id="pw-template-mask"><div class="pw-dialog xwide"><div class="pw-dialog-head"><span>论文规范与学校模板</span><button class="pw-x" id="pw-template-x">&times;</button></div><div class="pw-dialog-body" id="pw-template-body"></div></div></div>',
      '  <div class="pw-mask" id="pw-check-mask"><div class="pw-dialog xwide"><div class="pw-dialog-head"><span>论文综合检查</span><button class="pw-x" id="pw-check-x">&times;</button></div><div class="pw-dialog-body" id="pw-check-body"></div></div></div>',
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
    $('pw-template-btn').addEventListener('click', openTemplates);
    $('pw-check-btn').addEventListener('click', openCheck);
    $('pw-terms-btn').addEventListener('click', openTerms);
    $('pw-versions-btn').addEventListener('click', openVersions);
    $('pw-export-btn').addEventListener('click', doExport);
    $('pw-template-x').addEventListener('click', function () { $('pw-template-mask').classList.remove('show'); refreshStageTemplate(); });
    $('pw-check-x').addEventListener('click', function () { $('pw-check-mask').classList.remove('show'); });
    $('pw-form-x').addEventListener('click', closeForm);
    $('pw-form-cancel').addEventListener('click', closeForm);
    $('pw-form-ok').addEventListener('click', submitForm);
    $('pw-versions-x').addEventListener('click', function () { $('pw-versions-mask').classList.remove('show'); });
    $('pw-terms-x').addEventListener('click', function () { $('pw-terms-mask').classList.remove('show'); });
    $('pw-term-add').addEventListener('click', addTerm);
    $('pw-panel').addEventListener('click', function (e) {
      if (e.target === $('pw-panel')) close();
      if (e.target.classList && e.target.classList.contains('pw-mask')) {
        var wasTemplate = e.target.id === 'pw-template-mask';
        e.target.classList.remove('show');
        if (wasTemplate) refreshStageTemplate();
      }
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
      { key: 'description', label: '项目说明', value: p.description || '', type: 'textarea', placeholder: '选填：研究方向、学校要求等' },
      { key: 'extra_requirements', label: '导师/项目补充要求', value: p.extra_requirements || '', type: 'textarea', placeholder: '选填：例如 参考文献不少于25篇、至少5篇外文、15000字起、页码30+、避免某些方法' }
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
        state.check = { result: null, loading: false, ai: null, aiLoading: false };
        state.templateDraft = null;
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
      resetStageAi(stage);
      try { window.localStorage.setItem(LAST_STAGE_KEY, stage); } catch (e) {}
      renderStages();
      return loadStage(stage);
    });
  }

  function resetStageAi(stage) {
    if (state.stageAi && state.stageAi.timer) { clearInterval(state.stageAi.timer); state.stageAi.timer = null; }
    var acts = STAGE_AI_ACTIONS[stage] || [];
    var valid = acts.some(function (a) { return a.key === state.stageAi.action; });
    state.stageAi.loading = false;
    state.stageAi.result = null;
    state.stageAi.error = '';
    state.stageAi.section_title = '';
    state.stageAi.source_text = '';
    state.stageAi.use_attachment_id = '';
    if (!valid) state.stageAi.action = acts.length ? acts[0].key : '';
  }

  function loadStage(stage) {
    if (!state.project) return;
    state.loadingStage = true;
    var pid = state.project.id;
    return api('/api/paper/stage?project_id=' + pid + '&stage=' + stage).then(function (res) {
      state.loadingStage = false;
      if (!res.ok) { toast(res.data.error || '加载阶段失败', 'err'); return; }
      state.stageData = res.data.stage;
      state.stageTemplate = res.data.template || null;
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
    var hasStageAi = !!STAGE_AI_ACTIONS[state.stage];
    var aside = hasStageAi ?
      '<aside class="pw-ai-col" id="pw-sai-panel">' + renderStageAiPanelHtml() + '</aside>' :
      '<aside class="pw-ai-col tips">' +
        '<div class="pw-ai-head">本阶段说明 <span class="pw-ai-tag">' + esc(stage.name) + '</span></div>' +
        '<ul style="margin:8px 0 0 18px;padding:0;line-height:1.9">' + tips + '</ul>' +
        '<div class="pw-note" style="margin-top:10px">内容会归属当前论文项目，保存后自动生成版本；关闭页面或切换阶段前会自动保存。</div>' +
      '</aside>';
    $('pw-main').innerHTML =
      renderStageHeader() +
      '<div class="pw-workspace">' +
        '<div class="pw-editor-col">' +
          '<div class="pw-doc-toolbar"><span>文档内容</span><span id="pw-word-count">' + wordCount(content) + ' 字</span></div>' +
          '<textarea class="pw-textarea" id="pw-stage-text" placeholder="在这里编写或粘贴' + esc(stage.name) + '内容，也可以上传附件后导入正文…">' + esc(content) + '</textarea>' +
          '<div class="pw-attach-box"><div class="pw-toolbar"><button class="pw-btn sm" id="pw-upload-btn">上传 Word/PDF/TXT</button><input type="file" id="pw-file-input" accept=".docx,.pdf,.txt" style="display:none"><span class="pw-count">上传后自动解析文本，可导入正文或作为 AI 来源</span></div><div class="pw-attach-list" id="pw-attach-list"></div></div>' +
        '</div>' +
        aside +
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
    out.push('<div class="pw-result-stats"><span>字数 ' + d.word_before + ' → ' + d.word_after + '</span>' + (d.segments > 1 ? '<span>分段 ' + d.segments + ' 段</span>' : '') + (d.model_name ? '<span style="margin-left:auto;color:#94a3b8">' + esc(d.model_name) + '</span>' : '') + '</div>');
    var ctxNotes = d.context_notes || [];
    var warnings = (d.checks && d.checks.warnings) || [];
    out.push('<div class="pw-field">原文预览<div class="pw-preview" style="max-height:90px">' + esc(d._original || '') + '</div></div>');
    out.push('<div class="pw-field">改写结果<textarea class="pw-preview" id="pw-ai-result-text" readonly>' + esc(d.result || '') + '</textarea></div>');
    out.push('<div class="pw-apply-row">' +
      '<button class="pw-btn primary sm" id="pw-apply-replace">替换选中</button>' +
      '<button class="pw-btn sm" id="pw-apply-insert">插入光标</button>' +
      '<button class="pw-btn sm" id="pw-apply-snapshot">另存为新版本</button>' +
      '<button class="pw-btn sm" id="pw-apply-copy">复制结果</button>' +
      '<button class="pw-btn sm" id="pw-apply-discard">放弃</button></div>');
    var detail = [];
    if (warnings.length) {
      detail.push('<div class="pw-detail-warn"><b>校验提示</b>' + warnings.map(function (w) { return '<div>· ' + esc(w) + '</div>'; }).join('') + '</div>');
    }
    if (ctxNotes.length) {
      detail.push('<div class="pw-sai-box" style="background:#fff"><div style="font-weight:700;color:#12263f">读取与上下文</div>' +
        ctxNotes.map(function (n) { return '<div class="pw-detail-line">· ' + esc(n) + '</div>'; }).join('') + '</div>');
    }
    if (detail.length) {
      var detailTags = [];
      if (warnings.length) detailTags.push('<span class="pw-tag amber">' + warnings.length + ' 项提示</span>');
      if (ctxNotes.length) detailTags.push('<span class="pw-tag gray">' + ctxNotes.length + ' 条读取说明</span>');
      out.push('<details class="pw-ai-detail"><summary><span>改写说明与核对</span>' + detailTags.join('') + '</summary><div class="pw-ai-detail-body">' + detail.join('') + '</div></details>');
    }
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
    if (STAGE_AI_ACTIONS[state.stage]) bindStageAiEvents();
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
        if (STAGE_AI_ACTIONS[state.stage]) renderStageMain();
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
      if (STAGE_AI_ACTIONS[state.stage]) renderStageMain();
      toast('附件已删除');
    });
  }

  // ---------- 任务书 / 开题报告阶段 AI ----------
  function refreshStageTemplate() {
    if (!state.project || !STAGE_AI_ACTIONS[state.stage]) return;
    flushSave().then(function () { loadStage(state.stage); });
  }
  function stageAiActs() { return STAGE_AI_ACTIONS[state.stage] || []; }
  function stageAiLabel(key) {
    var found = null;
    Object.keys(STAGE_AI_ACTIONS).forEach(function (k) {
      STAGE_AI_ACTIONS[k].forEach(function (a) { if (a.key === key) found = a.label; });
    });
    return found || key;
  }
  function renderStageTemplateBriefHtml() {
    var t = state.stageTemplate;
    if (!t) return '';
    var req = t.stage_requirements || {};
    var secs = req.sections || [];
    var meta = [t.school, t.template_year].filter(Boolean).join(' · ');
    var warnings = t.warnings || [];
    var out = ['<details class="pw-sai-fold"><summary><span>当前规范：<b style="color:#1d4ed8">' + esc(t.name || '通用规范') + '</b></span>' +
      (meta ? '<span class="pw-tag gray">' + esc(meta) + '</span>' : '') +
      (t.builtin ? '<span class="pw-tag amber">通用规范</span>' : '<span class="pw-tag green">已绑定模板</span>') +
      (warnings.length ? '<span class="pw-tag amber">' + warnings.length + ' 项提示</span>' : '') +
      '</summary><div class="pw-sai-fold-body">'];
    if (warnings.length) {
      out.push('<div class="pw-detail-warn">' + warnings.map(esc).join('；') + '</div>');
    }
    if (secs.length) {
      secs.forEach(function (s) {
        var extra = [];
        if (Number(s.min_words || 0) > 0) extra.push('≥' + s.min_words + '字');
        if (s.require_figure) extra.push('需结构图');
        out.push('<div class="pw-detail-line">· ' + esc(s.title || s.key || '') + (extra.length ? ' <span class="pw-tag ' + (s.require_figure ? 'amber' : 'gray') + '">' + esc(extra.join(' / ')) + '</span>' : '') + '</div>');
      });
    }
    if (state.stage === 'opening' && (req.refs_min || req.refs_foreign_min)) {
      out.push('<div class="pw-detail-line">参考文献：不少于 ' + esc(req.refs_min || 0) + ' 篇' + (req.refs_foreign_min ? '（外文≥' + esc(req.refs_foreign_min) + ' 篇）' : '') + '</div>');
    }
    out.push('</div></details>');
    return out.join('');
  }
  function renderStageAiResultHtml() {
    var box = state.stageAi;
    if (box.loading) {
      return '<div class="pw-note" id="pw-sai-loading">正在深度思考并生成，请稍候… <span id="pw-sai-timer">0s</span></div>';
    }
    if (box.error) {
      return '<div class="pw-warn">' + esc(box.error) + '</div>';
    }
    var d = box.result;
    if (!d) return '<div class="pw-note">生成结果会先显示在这里，确认后才会写入正文。</div>';
    var out = [];
    if (d.thinking) {
      out.push('<details class="pw-think"><summary>已深度思考（用时 ' + Math.max(1, Math.round((d.thinking_ms || 0) / 1000)) + ' 秒）</summary><pre>' + esc(d.thinking) + '</pre></details>');
    }
    var statText = '';
    if (d.action === 'opening_section') statText = '本节 ' + esc(d.word_after == null ? '—' : d.word_after) + ' 字';
    else if (d.action === 'opening_diagnose') statText = '现有正文 ' + esc(d.word_before == null ? '—' : d.word_before) + ' 字';
    else if (d.action === 'guidance_organize') statText = '原文 ' + esc(d.word_before == null ? '—' : d.word_before) + ' 字 → 纪要 ' + esc(d.word_after == null ? '—' : d.word_after) + ' 字';
    else if (d.action === 'initial_check_generate' || d.action === 'midterm_generate') statText = '报告 ' + esc(d.word_after == null ? '—' : d.word_after) + ' 字';
    else if (d.stage === 'translation' && d.action === 'translation_term_check') statText = '现有译文 ' + esc(d.word_before == null ? '—' : d.word_before) + ' 字';
    else if (d.stage === 'translation') statText = '原文 ' + esc(d.word_before == null ? '—' : d.word_before) + ' → 译文 ' + esc(d.word_after == null ? '—' : d.word_after) + (Number(d.segments || 1) > 1 ? ' · 分 ' + esc(d.segments) + ' 段翻译' : '');
    else if (d.stage === 'team') statText = (d.action === 'team_minutes' ? '会议记录 ' : '原正文 ') + esc(d.word_before == null ? '—' : d.word_before) + ' 字 → 生成 ' + esc(d.word_after == null ? '—' : d.word_after) + ' 字';
    else statText = '字数 ' + esc(d.word_before == null ? '—' : d.word_before) + ' → ' + esc(d.word_after == null ? '—' : d.word_after);
    out.push('<div class="pw-result-stats"><span>' + statText + '</span><span style="margin-left:auto;color:#94a3b8">' + esc(d.model_name || '') + '</span></div>');
    var checks = d.checks || {};
    var warnings = checks.warnings || [];
    var detail = [];
    if (warnings.length) {
      detail.push('<div class="pw-detail-warn"><b>' + (d.stage === 'translation' ? '译文校验提示' : (d.stage === 'team' ? '团队文档核对提示' : '规范校验提示')) + '</b>' +
        warnings.map(function (w) { return '<div>· ' + esc(w) + '</div>'; }).join('') + '</div>');
    }
    var ctxNotes = d.context_notes || [];
    if (ctxNotes.length) {
      detail.push('<div class="pw-sai-box" style="background:#fff"><div style="font-weight:700;color:#12263f">读取与上下文</div>' +
        ctxNotes.map(function (n) { return '<div class="pw-detail-line">· ' + esc(n) + '</div>'; }).join('') + '</div>');
    }
    var trCheck = checks.translation;
    if (trCheck) {
      var optTags = [];
      if (trCheck.style) optTags.push(trCheck.style);
      if (trCheck.preserve_format) optTags.push('保留段落');
      if (trCheck.preserve_citations) optTags.push('保留引用');
      if (trCheck.preserve_numbers) optTags.push('保留数字/公式');
      if (trCheck.lock_terms) optTags.push('术语锁定');
      var termsLine = Number(trCheck.terms_expected || 0) > 0 ?
        ('术语命中 <b>' + esc(trCheck.terms_matched || 0) + '</b> / ' + esc(trCheck.terms_expected) + ' 条') :
        ('术语表 ' + esc(trCheck.terms_total || 0) + ' 条' + (trCheck.lock_terms ? '，本段未命中术语表条目' : '，未启用术语锁定'));
      detail.push('<div class="pw-sai-box" style="background:#fff"><div style="font-weight:700;color:#12263f">翻译设置与核对</div>' +
        '<div class="pw-sai-check">分 <b>' + esc(trCheck.segments || d.segments || 1) + '</b> 段处理；' + esc(optTags.join(' / ') || '默认设置') + '；段落 ' + esc(trCheck.paragraphs_before == null ? '—' : trCheck.paragraphs_before) + ' → ' + esc(trCheck.paragraphs_after == null ? '—' : trCheck.paragraphs_after) + '</div>' +
        '<div class="pw-sai-check">' + termsLine + '</div></div>');
    }
    var tcCheck = checks.term_check;
    if (tcCheck) {
      var tcLines = '<div class="pw-sai-check">术语表共 <b>' + esc(tcCheck.terms_total || 0) + '</b> 条；已按指定译法使用 <b>' + esc(tcCheck.used_count || 0) + '</b> 条；需核对 <b>' + esc(tcCheck.missing_count || 0) + '</b> 条</div>';
      (tcCheck.missing || []).forEach(function (m) {
        tcLines += '<div class="pw-sai-check"><span class="pw-tag amber">待统一</span><b>' + esc(m.term || '') + '</b><span>建议「' + esc(m.expected || '') + '」' + (m.found ? '，当前写作「' + esc(m.found) + '」' : '') + '</span></div>';
      });
      detail.push('<div class="pw-sai-box" style="background:#fff"><div style="font-weight:700;color:#12263f">术语核对</div>' + tcLines + '</div>');
    }
    var tmCheck = checks.team;
    if (tmCheck) {
      var srcMap = { minutes: '会议记录原文', input: '本次输入', instruction: '补充要求中的团队信息', project: '项目真实阶段与章节', template: '占位模板' };
      var mp = tmCheck.placeholder_used ? '<span class="pw-tag amber">使用成员A/成员B占位，请补充真实姓名</span>' : '<span class="pw-tag green">已按输入/项目资料生成</span>';
      detail.push('<div class="pw-sai-box" style="background:#fff"><div style="font-weight:700;color:#12263f">团队文档核对</div>' +
        '<div class="pw-sai-check">' + mp + '<span>来源：' + esc(srcMap[tmCheck.source_type] || tmCheck.source_type || '') + ' · 输入 ' + esc(tmCheck.input_words || 0) + ' 字 · 项目章节 ' + esc(tmCheck.chapters_count || 0) + ' 个</span></div></div>');
    }
    var secs = checks.sections || [];
    if (secs.length) {
      var secLines = '<div class="pw-sai-box" style="background:#fff"><div style="font-weight:700;color:#12263f">按规范核对结果</div>';
      secs.forEach(function (s) {
        var badge = s.present ? (s.min_words && s.words < s.min_words ? '<span class="pw-tag amber">字数不足</span>' : '<span class="pw-tag green">已具备</span>') : '<span class="pw-tag amber">缺栏目</span>';
        if (s.present && s.require_figure) badge += '<span class="pw-tag gray">需核对结构图</span>';
        secLines += '<div class="pw-sai-check">' + badge + '<b>' + esc(s.title || s.key || '') + '</b><span>' + esc(s.words || 0) + ' 字' + (s.min_words ? ' / 要求 ≥ ' + esc(s.min_words) + ' 字' : '') + '</span></div>';
      });
      secLines += '</div>';
      detail.push(secLines);
    }
    var refs = checks.references;
    if (refs) {
      detail.push('<div class="pw-sai-box" style="background:#fff"><div style="font-weight:700;color:#12263f">参考文献核对</div>' +
        '<div class="pw-sai-check">总数 <b>' + esc(refs.count || 0) + '</b> 篇' + (refs.min_count ? ' / 要求 ≥ ' + esc(refs.min_count) + ' 篇' : '') +
        '；外文约 <b>' + esc(refs.foreign || 0) + '</b> 篇' + (refs.foreign_min ? ' / 要求 ≥ ' + esc(refs.foreign_min) + ' 篇' : '') + '</div></div>');
    }
    var prog = checks.progress;
    if (prog) {
      var progLine = Number(prog.chapter_count || 0) === 0 ?
        '尚未创建写作章节（0 章 · 0 字）' :
        ('章节 <b>' + esc(prog.chapter_count) + '</b> 个 · 共 <b>' + esc(prog.total_words || 0) + '</b> 字 · 已完成 ' + esc(prog.completed || 0) + ' / 进行中 ' + esc(prog.in_progress || 0) + ' / 未开始 ' + esc(prog.not_started || 0));
      detail.push('<div class="pw-sai-box" style="background:#fff"><div style="font-weight:700;color:#12263f">写作进度核对</div>' +
        '<div class="pw-sai-check">' + progLine + '</div>' +
        (Number(prog.writing_log_count || 0) > 0 ? '<div class="pw-detail-line">写作时间线 ' + esc(prog.writing_log_count) + ' 条记录</div>' : '<div class="pw-detail-line">暂无写作记录</div>') + '</div>');
    }
    var isReadonly = d.action === 'opening_diagnose' || d.action === 'translation_term_check';
    var resultFieldLabel = d.action === 'opening_diagnose' ? '诊断建议' : (d.action === 'translation_term_check' ? '术语检查报告' : '生成结果预览（可编辑）');
    out.push('<div class="pw-field">' + resultFieldLabel + '</div>');
    if (isReadonly) {
      out.push('<textarea class="pw-preview" id="pw-sai-result-text" readonly>' + esc(d.result || '') + '</textarea>');
      out.push('<div class="pw-apply-row"><button class="pw-btn primary sm" id="pw-sai-copy">' + (d.action === 'opening_diagnose' ? '复制建议' : '复制报告') + '</button><button class="pw-btn sm" id="pw-sai-discard">放弃</button></div>');
    } else {
      out.push('<textarea class="pw-preview" id="pw-sai-result-text" style="min-height:160px">' + esc(d.result || '') + '</textarea>');
      out.push('<div class="pw-apply-row">' +
        '<button class="pw-btn primary sm" id="pw-sai-replace">替换当前正文</button>' +
        '<button class="pw-btn sm" id="pw-sai-append">追加到正文</button>' +
        '<button class="pw-btn sm" id="pw-sai-snapshot">另存为新版本</button>' +
        '<button class="pw-btn sm" id="pw-sai-copy">复制结果</button>' +
        '<button class="pw-btn sm" id="pw-sai-discard">放弃</button></div>');
    }
    if (detail.length) {
      var detailTags = [];
      if (warnings.length) detailTags.push('<span class="pw-tag amber">' + warnings.length + ' 项提示</span>');
      if (ctxNotes.length) detailTags.push('<span class="pw-tag gray">' + ctxNotes.length + ' 条读取说明</span>');
      if (!detailTags.length) detailTags.push('<span class="pw-tag gray">核对明细</span>');
      out.push('<details class="pw-ai-detail"><summary><span>生成说明与核对</span>' + detailTags.join('') + '</summary><div class="pw-ai-detail-body">' + detail.join('') + '</div></details>');
    }
    return out.join('');
  }
  function renderStageAiPanelHtml() {
    var acts = stageAiActs();
    var active = state.stageAi.action;
    var cur = acts.filter(function (a) { return a.key === active; })[0] || acts[0] || {};
    var btns = acts.map(function (a) {
      return '<button type="button" class="pw-action' + (a.key === active ? ' active' : '') + '" data-sai-action="' + a.key + '">' + esc(a.label) + '</button>';
    }).join('');
    var stage = currentStage();
    var tips = stage.tips.map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('');
    var sourceHtml = '';
    if ((state.stage === 'task_book' || state.stage === 'guidance' || state.stage === 'translation') && state.attachments && state.attachments.length) {
      var autoLabel = state.stage === 'guidance' ? '自动（优先本次输入，其次附件/正文）' :
        (state.stage === 'translation' ? '自动（优先本次原文，其次左侧正文/已解析附件）' : '自动（优先解析附件，其次当前正文）');
      var fieldLabel = state.stage === 'guidance' ? '指导记录来源' :
        (state.stage === 'translation' ? (active === 'translation_from_attachment' ? '翻译来源附件' : '原文来源附件（选填）') : '任务书来源');
      var opts = '<option value="">' + autoLabel + '</option>' + state.attachments.map(function (a) {
        if (state.stage !== 'translation' && !a.text_content) return '';
        var suffix = a.text_content ? '（已解析）' : '（无法提取文本）';
        return '<option value="' + esc(a.id) + '"' + (String(state.stageAi.use_attachment_id) === String(a.id) ? ' selected' : '') + '>' + esc(a.filename) + suffix + '</option>';
      }).join('');
      sourceHtml = '<label class="pw-field">' + fieldLabel + '<select id="pw-sai-source">' + opts + '</select></label>';
    } else if (state.stage === 'translation') {
      sourceHtml = '<div class="pw-note">暂无附件：可在左侧上传 Word/PDF/TXT，或直接粘贴/选中原文。</div>';
    }
    var sourceTextHtml = '';
    if (state.stage === 'guidance') {
      sourceTextHtml = '<label class="pw-field">本次指导记录原文（选填）<textarea id="pw-sai-source-text" style="min-height:84px" placeholder="粘贴本次指导记录/批注/聊天记录原文；不填则读取左侧正文或附件">' + esc(state.stageAi.source_text || '') + '</textarea></label>';
    } else if (state.stage === 'translation') {
      var stTextLabel = (active === 'translation_polish' || active === 'translation_term_check') ? '本次待处理译文（选填）' : '本次翻译原文（选填）';
      var stTextPh = (active === 'translation_polish' || active === 'translation_term_check') ? '可粘贴需要润色/检查的译文；不填则读取左侧正文或附件' : '可粘贴需要翻译的原文，或点击下方按钮带入左侧选中的段落；不填则读取左侧正文或附件';
      sourceTextHtml = '<label class="pw-field">' + stTextLabel +
        '<textarea id="pw-sai-source-text" style="min-height:84px" placeholder="' + esc(stTextPh) + '">' + esc(state.stageAi.source_text || '') + '</textarea>' +
        '<button type="button" class="pw-btn sm" id="pw-sai-capture" style="margin-top:4px">取左侧选中段落</button></label>';
    } else if (state.stage === 'team') {
      var teamMeta = {
        team_division: ['成员名单 / 分工方向（选填）', '可填写成员姓名、人数、角色倾向或分工方向；不填则生成成员A/成员B角色模板并提示补充'],
        team_minutes: ['本次会议记录原文（必填）', '粘贴会议记录/讨论要点/聊天记录原文；只按原文整理，不虚构结论、负责人和日期'],
        team_docs: ['共享资料清单 / 目录（选填）', '可粘贴团队已有文件名称、目录或提交要求；不填则按项目真实阶段与章节生成模板'],
        team_style: ['术语 / 格式补充说明（选填）', '可粘贴团队术语约定、格式要求或学校规范要求；不填则按项目术语表与通用规范生成建议']
      }[active] || ['团队文档输入（选填）', '粘贴本次需要参考的团队材料'];
      sourceTextHtml = '<label class="pw-field">' + teamMeta[0] +
        '<textarea id="pw-sai-source-text" style="min-height:96px" placeholder="' + esc(teamMeta[1]) + '">' + esc(state.stageAi.source_text || '') + '</textarea></label>';
    }
    var autoContextHtml = '';
    if (state.stage === 'initial_check') {
      autoContextHtml = '<details class="pw-sai-fold"><summary><span>自动读取：项目信息、任务书、开题报告、指导记录与写作进度</span></summary><div class="pw-sai-fold-body">' +
        '<div class="pw-detail-line">· 项目信息、任务书、开题报告、指导记录</div>' +
        '<div class="pw-detail-line">· 写作章节数、总字数、章节状态（服务端真实数据）</div>' +
        '<div class="pw-detail-line">· 缺失的上游材料会在结果中明确标注</div></div></details>';
    } else if (state.stage === 'midterm') {
      autoContextHtml = '<details class="pw-sai-fold"><summary><span>自动读取：项目信息、指导记录、写作时间线与初期检查</span></summary><div class="pw-sai-fold-body">' +
        '<div class="pw-detail-line">· 项目信息、任务书、开题报告、指导记录</div>' +
        '<div class="pw-detail-line">· 写作章节数、总字数、状态与写作时间线</div>' +
        '<div class="pw-detail-line">· 初期检查报告与阶段材料缺口</div></div></details>';
    } else if (state.stage === 'translation') {
      var unparsed = (state.attachments || []).filter(function (a) { return !a.text_content; }).length;
      autoContextHtml = '<details class="pw-sai-fold"><summary><span>自动读取：项目信息、术语表、当前正文与译文附件</span>' +
        (unparsed ? '<span class="pw-tag amber">' + esc(unparsed) + ' 个附件无法解析</span>' : '') +
        '</summary><div class="pw-sai-fold-body">' +
        '<div class="pw-detail-line">· 项目信息与论文专业背景</div>' +
        '<div class="pw-detail-line">· 写作记录中的项目术语表（术语锁定默认开启）</div>' +
        '<div class="pw-detail-line">· 左侧当前正文、选中段落或外文译文阶段附件</div>' +
        (unparsed ? '<div class="pw-detail-warn">有 ' + esc(unparsed) + ' 个附件无法提取文本（可能是扫描件），请粘贴原文或上传可解析文件</div>' : '') +
        '</div></details>';
    } else if (state.stage === 'team') {
      var teamParsed = (state.attachments || []).filter(function (a) { return a.text_content; }).length;
      var teamUnparsed = (state.attachments || []).filter(function (a) { return !a.text_content; }).length;
      autoContextHtml = '<details class="pw-sai-fold"><summary><span>自动读取：项目信息、章节大纲、团队资料与术语表</span>' +
        (teamUnparsed ? '<span class="pw-tag amber">' + esc(teamUnparsed) + ' 个附件无法解析</span>' : '') +
        '</summary><div class="pw-sai-fold-body">' +
        '<div class="pw-detail-line">· 项目信息、任务书、真实章节大纲与写作进度</div>' +
        '<div class="pw-detail-line">· 已有阶段材料、现有团队文档与项目术语表</div>' +
        '<div class="pw-detail-line">· 会议纪要只整理输入/已解析附件，不编造结论；未给成员姓名时分工表使用成员A/成员B占位</div>' +
        (teamParsed ? '<div class="pw-detail-line">· 团队阶段已有 ' + esc(teamParsed) + ' 个可解析附件（会议纪要未填写正文时可自动读取）</div>' : '<div class="pw-detail-line">· 团队阶段暂无已解析附件（会议纪要请在下方粘贴原文）</div>') +
        (teamUnparsed ? '<div class="pw-detail-warn">有 ' + esc(teamUnparsed) + ' 个附件无法提取文本（可能是扫描件），请粘贴原文或上传可解析文件</div>' : '') +
        '</div></details>';
    }
    var translationOptionsHtml = '';
    if (state.stage === 'translation') {
      var tsa = state.stageAi;
      var styles = [['academic', '学术论文'], ['literal', '通顺直译'], ['concise', '精简']];
      var styleOpts = styles.map(function (x) { return '<option value="' + x[0] + '"' + (tsa.transl_style === x[0] ? ' selected' : '') + '>' + x[1] + '</option>'; }).join('');
      var dirHtml = '';
      if (active === 'translation_from_attachment') {
        dirHtml = '<label class="pw-field">翻译方向<select id="pw-sai-tr-direction">' +
          '<option value="auto"' + (tsa.direction === 'auto' ? ' selected' : '') + '>自动判断</option>' +
          '<option value="en_zh"' + (tsa.direction === 'en_zh' ? ' selected' : '') + '>英译中</option>' +
          '<option value="zh_en"' + (tsa.direction === 'zh_en' ? ' selected' : '') + '>中译英</option></select></label>';
      }
      translationOptionsHtml = '<div class="pw-field-row">' +
        (active === 'translation_term_check' ? '' : '<label class="pw-field">翻译风格<select id="pw-sai-tr-style">' + styleOpts + '</select></label>') +
        dirHtml + '</div>' +
        '<div style="display:flex;flex-wrap:wrap;gap:4px 10px;margin:2px 0 8px">' +
        '<label class="pw-check" style="margin:0"><input type="checkbox" id="pw-sai-preserve-format"' + (tsa.preserve_format ? ' checked' : '') + '> 保留段落换行</label>' +
        '<label class="pw-check" style="margin:0"><input type="checkbox" id="pw-sai-preserve-citations"' + (tsa.preserve_citations ? ' checked' : '') + '> 保留引用标记</label>' +
        '<label class="pw-check" style="margin:0"><input type="checkbox" id="pw-sai-preserve-numbers"' + (tsa.preserve_numbers ? ' checked' : '') + '> 保留数字/公式</label>' +
        '<label class="pw-check" style="margin:0"><input type="checkbox" id="pw-sai-lock-terms"' + (tsa.lock_terms ? ' checked' : '') + '> 术语锁定</label>' +
        '</div>';
    }
    var sectionHtml = '';
    if (active === 'opening_section') {
      var secOpts = ((state.stageTemplate || {}).stage_requirements || {}).sections || [];
      sectionHtml = '<label class="pw-field">章节标题 *<input id="pw-sai-section" list="pw-sai-section-list" value="' + esc(state.stageAi.section_title) + '" placeholder="例如：研究方法、步骤及措施">' +
        '<datalist id="pw-sai-section-list">' + secOpts.map(function (s) { return '<option value="' + esc(s.title || '') + '">'; }).join('') + '</datalist></label>';
    }
    var runText = state.stageAi.loading ? ((state.stage === 'translation' || state.stage === 'team') ? '正在处理…' : '正在生成…') : esc(cur.runLabel || cur.label || '开始生成');
    var insPlaceholder = state.stage === 'translation' ? '例如：侧重学术表达、保留英文缩写、术语按术语表统一…' : (state.stage === 'team' ? (active === 'team_minutes' ? '例如：会议主题、整理侧重待办事项、需要标注负责人…' : (active === 'team_division' ? '例如：团队共 3 人、按章节分工、每周同步进度…' : (active === 'team_docs' ? '例如：按阶段建共享文件夹、每周五更新进度文档…' : '例如：术语按项目术语表统一、标题最多三级、图表按章编号…'))) : '例如：偏工程实现、突出系统设计、按学校模板补全…');
    return '<div class="pw-ai-head">AI 助手 <span class="pw-ai-tag">' + esc(stage.name) + '</span></div>' +
      renderStageTemplateBriefHtml() +
      autoContextHtml +
      '<div class="pw-actions" id="pw-sai-actions">' + btns + '</div>' +
      '<div class="pw-note" style="margin:4px 0 8px">' + esc(cur.desc || '') + '</div>' +
      translationOptionsHtml +
      sectionHtml + sourceTextHtml + sourceHtml +
      '<label class="pw-field">补充要求（选填）<textarea id="pw-sai-instruction" style="min-height:52px" placeholder="' + esc(insPlaceholder) + '">' + esc(state.stageAi.instruction) + '</textarea></label>' +
      '<button class="pw-run" id="pw-sai-run"' + (state.stageAi.loading ? ' disabled' : '') + '>' + runText + '</button>' +
      '<div class="pw-result" id="pw-sai-result">' + renderStageAiResultHtml() + '</div>' +
      '<details style="margin-top:10px"><summary class="pw-note" style="cursor:pointer">本阶段说明</summary><ul style="margin:6px 0 0 18px;padding:0;line-height:1.8;font-size:11.5px;color:#64748b">' + tips + '</ul></details>';
  }
  function bindStageAiEvents() {
    var actions = $('pw-sai-actions');
    if (actions) {
      actions.querySelectorAll('[data-sai-action]').forEach(function (b) {
        b.addEventListener('click', function () {
          state.stageAi.action = b.getAttribute('data-sai-action');
          state.stageAi.result = null; state.stageAi.error = '';
          renderStageMain();
        });
      });
    }
    var ins = $('pw-sai-instruction');
    if (ins) ins.addEventListener('input', function () { state.stageAi.instruction = ins.value; });
    var sec = $('pw-sai-section');
    if (sec) sec.addEventListener('input', function () { state.stageAi.section_title = sec.value; });
    var srcText = $('pw-sai-source-text');
    if (srcText) srcText.addEventListener('input', function () { state.stageAi.source_text = srcText.value; });
    var src = $('pw-sai-source');
    if (src) src.addEventListener('change', function () { state.stageAi.use_attachment_id = src.value; });
    var trStyle = $('pw-sai-tr-style');
    if (trStyle) trStyle.addEventListener('change', function () { state.stageAi.transl_style = trStyle.value; });
    var trDir = $('pw-sai-tr-direction');
    if (trDir) trDir.addEventListener('change', function () { state.stageAi.direction = trDir.value; });
    [['preserve_format', 'pw-sai-preserve-format'], ['preserve_citations', 'pw-sai-preserve-citations'],
      ['preserve_numbers', 'pw-sai-preserve-numbers'], ['lock_terms', 'pw-sai-lock-terms']].forEach(function (pair) {
      var el = $(pair[1]);
      if (el) el.addEventListener('change', function () { state.stageAi[pair[0]] = !!el.checked; });
    });
    var cap = $('pw-sai-capture');
    if (cap) cap.addEventListener('click', captureStageSelection);
    var run = $('pw-sai-run');
    if (run) run.addEventListener('click', runStageAi);
    bindStageAiResultEvents();
  }
  function captureStageSelection() {
    var ta = $('pw-stage-text');
    if (!ta) return;
    var s = ta.selectionStart || 0, e = ta.selectionEnd || 0;
    if (e <= s) { toast('请先在左侧正文中选中一段原文', 'err'); return; }
    var text = String(ta.value || '').slice(s, e).trim();
    if (!text) { toast('选中的内容为空', 'err'); return; }
    state.stageAi.source_text = text;
    var box = $('pw-sai-source-text');
    if (box) box.value = text;
    toast('已带入左侧选中段落（' + wordCount(text) + ' 字）');
  }
  function bindStageAiResultEvents() {
    var copy = $('pw-sai-copy');
    if (copy) copy.addEventListener('click', function () { applyStageAi('copy'); });
    var discard = $('pw-sai-discard');
    if (discard) discard.addEventListener('click', function () { applyStageAi('discard'); });
    var rep = $('pw-sai-replace');
    if (rep) rep.addEventListener('click', function () { applyStageAi('replace'); });
    var app = $('pw-sai-append');
    if (app) app.addEventListener('click', function () { applyStageAi('append'); });
    var snap = $('pw-sai-snapshot');
    if (snap) snap.addEventListener('click', function () { applyStageAi('snapshot'); });
  }
  function runStageAi() {
    if (!state.project) { toast('请先选择论文项目', 'err'); return; }
    if (state.stageAi.loading) return;
    var action = state.stageAi.action;
    var instruction = ($('pw-sai-instruction') && $('pw-sai-instruction').value || state.stageAi.instruction || '').trim();
    var sectionTitle = ($('pw-sai-section') && $('pw-sai-section').value || state.stageAi.section_title || '').trim();
    var sourceId = ($('pw-sai-source') && $('pw-sai-source').value || state.stageAi.use_attachment_id || '');
    var sourceText = ($('pw-sai-source-text') && $('pw-sai-source-text').value || state.stageAi.source_text || '').trim();
    if (action === 'opening_section' && !sectionTitle) { toast('请填写要补全的章节标题', 'err'); return; }
    if (state.stage === 'team' && action === 'team_minutes' && !sourceText && !(state.attachments || []).some(function (a) { return a.text_content; })) {
      toast('请先粘贴会议记录原文（或上传可解析的会议记录附件）', 'err'); return;
    }
    if (state.stage === 'translation') {
      var taSel = $('pw-stage-text');
      if (!sourceText && !sourceId && action !== 'translation_from_attachment' && taSel) {
        var s0 = taSel.selectionStart || 0, e0 = taSel.selectionEnd || 0;
        if (e0 > s0) sourceText = String(taSel.value || '').slice(s0, e0).trim();
      }
      state.stageAi.transl_style = ($('pw-sai-tr-style') && $('pw-sai-tr-style').value) || state.stageAi.transl_style || 'academic';
      state.stageAi.direction = ($('pw-sai-tr-direction') && $('pw-sai-tr-direction').value) || state.stageAi.direction || 'auto';
      if ($('pw-sai-preserve-format')) state.stageAi.preserve_format = !!$('pw-sai-preserve-format').checked;
      if ($('pw-sai-preserve-citations')) state.stageAi.preserve_citations = !!$('pw-sai-preserve-citations').checked;
      if ($('pw-sai-preserve-numbers')) state.stageAi.preserve_numbers = !!$('pw-sai-preserve-numbers').checked;
      if ($('pw-sai-lock-terms')) state.stageAi.lock_terms = !!$('pw-sai-lock-terms').checked;
    }
    state.stageAi.instruction = instruction;
    state.stageAi.section_title = sectionTitle;
    state.stageAi.source_text = sourceText;
    state.stageAi.use_attachment_id = sourceId;
    state.stageAi.loading = true;
    state.stageAi.error = '';
    state.stageAi.result = null;
    state.stageAi.startedAt = Date.now();
    if (state.stageAi.timer) clearInterval(state.stageAi.timer);
    state.stageAi.timer = setInterval(function () {
      var el = $('pw-sai-timer');
      if (el) el.textContent = Math.max(0, Math.round((Date.now() - state.stageAi.startedAt) / 1000)) + 's';
    }, 1000);
    renderStageMain();
    var payload = {
      project_id: state.project.id, stage: state.stage, action: action,
      instruction: instruction, section_title: sectionTitle, use_attachment_id: sourceId,
      content: action === 'guidance_organize' ? sourceText : ''
    };
    if (state.stage === 'team') {
      payload.text = sourceText;
    } else if (state.stage === 'translation') {
      payload.text = sourceText;
      payload.translation_style = state.stageAi.transl_style;
      payload.preserve_format = !!state.stageAi.preserve_format;
      payload.preserve_citations = !!state.stageAi.preserve_citations;
      payload.preserve_numbers = !!state.stageAi.preserve_numbers;
      payload.lock_terms = !!state.stageAi.lock_terms;
      payload.direction = state.stageAi.direction;
    }
    var stageAtRun = state.stage;
    flushSave({ force: true, source: 'user' }).then(function () {
      return api('/api/paper/ai/stage', 'POST', payload);
    }).then(function (res) {
      if (state.stageAi.timer) { clearInterval(state.stageAi.timer); state.stageAi.timer = null; }
      state.stageAi.loading = false;
      if (!res.ok) {
        state.stageAi.error = res.data.error || '生成失败，请稍后重试';
        toast(state.stageAi.error, 'err');
        if (state.stage === stageAtRun) renderStageMain();
        return;
      }
      if (state.stage !== stageAtRun) return;
      state.stageAi.result = res.data;
      state.stageAi.error = '';
      toast(res.data.action === 'opening_diagnose' ? '开题诊断完成' : (res.data.action === 'translation_term_check' ? '术语检查完成' : (res.data.stage === 'translation' ? '译文已生成，请先预览确认' : (res.data.stage === 'team' ? (res.data.action === 'team_minutes' ? '会议纪要已整理，请先预览确认' : '团队文档已生成，请先预览确认') : '生成完成，请先预览确认'))));
      renderStageMain();
    }).catch(function () {
      if (state.stageAi.timer) { clearInterval(state.stageAi.timer); state.stageAi.timer = null; }
      state.stageAi.loading = false;
      state.stageAi.error = '请求失败，请检查网络后重试';
      toast(state.stageAi.error, 'err');
      if (state.stage === stageAtRun) renderStageMain();
    });
  }
  function applyStageAi(mode) {
    var d = state.stageAi.result;
    if (!d) return;
    var ta = $('pw-sai-result-text');
    var result = ta ? ta.value : String(d.result || '');
    if (mode === 'discard') { state.stageAi.result = null; state.stageAi.error = ''; renderStageMain(); return; }
    if (!result.trim()) { toast('结果内容为空', 'err'); return; }
    if (mode === 'copy') {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(result).then(function () { toast('已复制结果'); }, function () { toast('复制失败', 'err'); });
      } else { toast('当前浏览器不支持自动复制', 'err'); }
      return;
    }
    var label = stageAiLabel(d.action) || 'AI 生成';
    var versionAction = d.version_action || d.action || 'snapshot';
    if (!d.version_action) {
      if (d.action === 'translate_en_zh' || d.action === 'translate_zh_en' || d.action === 'translation_from_attachment') versionAction = 'translation_ai';
      else if (d.action === 'translation_polish') versionAction = 'translation_polish';
    }
    if (mode === 'snapshot') {
      api('/api/paper/versions/snapshot', 'POST', {
        project_id: state.project.id, stage: state.stage, content: result,
        source: 'ai', action: versionAction, note: label + ' 另存版本'
      }).then(function (res) {
        if (!res.ok) { toast(res.data.error || '另存失败', 'err'); return; }
        toast('已另存为新版本');
      });
      return;
    }
    var cur = String((state.stageData && state.stageData.content) || '');
    if (mode === 'replace' && cur.trim() && !window.confirm('将用 AI 生成结果替换当前' + currentStage().name + '正文，是否继续？')) return;
    var next = mode === 'replace' ? result : (cur.trim() ? cur.replace(/\s+$/, '') + '\n\n' + result : result);
    state.stageData.content = next;
    state.dirty = true;
    var ed = $('pw-stage-text'); if (ed) ed.value = next;
    var wc = $('pw-word-count'); if (wc) wc.textContent = wordCount(next) + ' 字';
    flushSave({ force: true, source: 'ai', action: versionAction, note: label + (mode === 'append' ? ' 追加' : ' 替换') }).then(function () {
      state.stageAi.result = null; state.stageAi.error = '';
      renderStageMain();
      loadStageStates();
      toast(mode === 'replace' ? '已替换为 AI 结果' : '已追加到正文');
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

  // ---------- 论文规范与学校模板 ----------
  function deepCopy(o) { return JSON.parse(JSON.stringify(o || {})); }
  function readFileB64(file, cb) {
    var reader = new FileReader();
    reader.onload = function () { cb(String(reader.result || '').split(',')[1] || ''); };
    reader.onerror = function () { toast('读取文件失败', 'err'); };
    reader.readAsDataURL(file);
  }
  function loadTemplates() {
    return api('/api/paper/templates').then(function (res) {
      if (!res.ok) { toast(res.data.error || '加载规范档案失败', 'err'); return []; }
      state.templates = res.data.templates || [];
      return state.templates;
    }).catch(function () { toast('加载规范档案失败', 'err'); return []; });
  }
  function findTemplate(id) {
    for (var i = 0; i < state.templates.length; i++) {
      if (Number(state.templates[i].id) === Number(id)) return state.templates[i];
    }
    return null;
  }
  function templateOptions(selected, includeFollow) {
    var html = includeFollow ? '<option value="0">跟随主规范 / 通用规范（不单独绑定）</option>' : '';
    html += state.templates.map(function (t) {
      if (includeFollow && Number(t.id) === 0) return '';
      return '<option value="' + t.id + '"' + (Number(t.id) === Number(selected) ? ' selected' : '') + '>' +
        esc(t.name || '未命名规范') + (t.builtin ? '（内置）' : '') + '</option>';
    }).join('');
    return html;
  }
  function templateSummaryHtml(t) {
    var rows = [];
    var pg = t.page || {};
    var m = pg.margins_cm || {};
    rows.push('<div class="pw-kv-item"><b>页面与页码</b>' + esc((pg.size || '未识别') + ' · 边距 上' + (m.top == null ? '?' : m.top) + ' / 下' + (m.bottom == null ? '?' : m.bottom) + ' / 左' + (m.left == null ? '?' : m.left) + ' / 右' + (m.right == null ? '?' : m.right) + ' cm') +
      '<br>页码：前置 ' + esc(((pg.page_number || {}).front || '未识别')) + '，正文 ' + esc(((pg.page_number || {}).body || '未识别')) + '</div>');
    var bd = t.body || {};
    rows.push('<div class="pw-kv-item"><b>正文样式</b>' + esc((bd.font_cn || '未识别') + ' · ' + (bd.size_pt ? bd.size_pt + ' pt' : '字号未识别') + (bd.line_spacing_pt ? ' · 行距 ' + bd.line_spacing_pt + ' 磅' : (bd.line_spacing_multiple ? ' · ' + bd.line_spacing_multiple + ' 倍行距' : '')) + (bd.first_line_indent_chars ? ' · 首行缩进 ' + bd.first_line_indent_chars + ' 字符' : '')) + '</div>');
    var levels = (t.headings || {}).levels || [];
    var hs = levels.map(function (h) { return 'L' + h.level + ' ' + (h.font_cn || '?') + (h.size_pt ? h.size_pt + 'pt' : ''); }).join('；');
    rows.push('<div class="pw-kv-item"><b>标题层级</b>' + esc(hs || '未识别') + '</div>');
    var parts = (t.required_parts || []).map(function (p) { return p.label || p.key; }).join('、');
    rows.push('<div class="pw-kv-item"><b>论文必需部分</b>' + esc(parts || '未定义（按通用规范/阶段模板）') + '</div>');
    var refs = t.references || {};
    rows.push('<div class="pw-kv-item"><b>参考文献</b>' + esc('最少 ' + (refs.min_count || 0) + ' 篇' + (refs.foreign_min ? '，外文至少 ' + refs.foreign_min + ' 篇' : '') + (refs.citation_superscript ? '，正文引用上标' : '')) + '</div>');
    var caps = t.captions || {};
    var fig = caps.figure || {}, tab = caps.table || {};
    rows.push('<div class="pw-kv-item"><b>图表题注</b>' + esc('图：' + (fig.pattern || '未识别') + '（' + (fig.position === 'above' ? '图上' : '图下') + '）；表：' + (tab.pattern || '未识别') + '（' + (tab.position === 'below' ? '表下' : '表上') + '）') + '</div>');
    var sr = t.stage_requirements || {};
    var op = sr.opening || {}, tb = sr.task_book || {};
    var os = (op.sections || []).map(function (s) { return (s.title || s.key) + (s.min_words ? '≥' + s.min_words + '字' : '') + (s.require_figure ? '（需结构图）' : '') + (s.min_words || s.require_figure ? '' : ''); }).join('；');
    var ts = (tb.sections || []).map(function (s) { return s.title || s.key; }).join('；');
    rows.push('<div class="pw-kv-item" style="grid-column:1/-1"><b>阶段模板要求</b>' + esc('开题：' + (os || '未定义') + (op.refs_min ? '，参考文献≥' + op.refs_min + '篇' : '') + (op.refs_foreign_min ? '（外文≥' + op.refs_foreign_min + '篇）' : '') + '；任务书：' + (ts || '未定义')) + '</div>');
    if ((t.extra_requirements || []).length) {
      rows.push('<div class="pw-kv-item" style="grid-column:1/-1"><b>额外提醒</b>' + esc((t.extra_requirements || []).join('；')) + '</div>');
    }
    if ((t.unparsed_fields || []).length) {
      rows.push('<div class="pw-kv-item" style="grid-column:1/-1;border-color:#fde68a;background:#fffdf5"><b>未识别 / 待确认</b>' + esc((t.unparsed_fields || []).join('、')) + '。可在下方高级编辑中补充，或保存后按通用规范回落。</div>');
    }
    return '<div class="pw-kv">' + rows.join('') + '</div>' +
      ((t.notes || []).length ? '<details style="font-size:11.5px;color:#64748b"><summary style="cursor:pointer">模板说明文字（' + (t.notes || []).length + ' 条）</summary><div style="white-space:pre-wrap;line-height:1.65;margin-top:5px;max-height:110px;overflow:auto">' + esc((t.notes || []).slice(0, 12).join('\n')) + '</div></details>' : '');
  }
  function renderTemplateEditor() {
    var box = $('pw-tpl-editor');
    if (!box) return;
    var d = state.templateDraft;
    if (!d) { box.innerHTML = ''; return; }
    var p = d.profile || {};
    var modeText = d.mode === 'parse' ? '解析结果预览' : (d.mode === 'edit' ? '编辑规范档案' : '自定义规范');
    box.innerHTML = '<div class="pw-tpl-card" style="border-color:#bfdbfe;background:#f8fbff">' +
      '<div style="display:flex;justify-content:space-between;gap:8px;align-items:center;flex-wrap:wrap"><b style="font-size:13px;color:#1d4ed8">' + modeText + '</b><span class="pw-tag gray">' + esc(d.filename || (p.source_file || '')) + '</span></div>' +
      '<div class="pw-stage-bind">' +
      '<label>档案名称<input class="pw-mini-input" id="pw-tpl-name" value="' + esc(p.name || '') + '" placeholder="例如：广西民族大学 2026 届论文模板"></label>' +
      '<label>学校<input class="pw-mini-input" id="pw-tpl-school" value="' + esc(p.school || '') + '" placeholder="例如：广西民族大学"></label>' +
      '<label>学院/专业<input class="pw-mini-input" id="pw-tpl-college" value="' + esc(p.college || '') + '" placeholder="选填"></label>' +
      '<label>届别/年份<input class="pw-mini-input" id="pw-tpl-year" value="' + esc(p.template_year || '') + '" placeholder="例如：2026届"></label>' +
      '<label>文档类型<select id="pw-tpl-doctype"><option value="论文正文"' + (p.doc_type === '论文正文' ? ' selected' : '') + '>论文正文</option><option value="开题报告"' + (p.doc_type === '开题报告' ? ' selected' : '') + '>开题报告</option><option value="任务书"' + (p.doc_type === '任务书' ? ' selected' : '') + '>任务书</option><option value="通用"' + (p.doc_type === '通用' ? ' selected' : '') + '>通用</option></select></label>' +
      '<label style="flex-direction:row;align-items:center;gap:6px;padding-bottom:7px"><input type="checkbox" id="pw-tpl-autobind" checked style="width:auto"> 保存后绑定到当前项目</label>' +
      '</div>' +
      '<div id="pw-tpl-preview">' + templateSummaryHtml(p) + '</div>' +
      '<details><summary style="cursor:pointer;font-size:11.5px;color:#64748b">高级编辑（可修改解析结果中的字体、页码、章节、字数等规则）</summary>' +
      '<textarea class="pw-json" id="pw-tpl-json">' + esc(JSON.stringify(p, null, 2)) + '</textarea></details>' +
      '<div class="pw-check-row"><button class="pw-btn primary sm" id="pw-tpl-save-draft">确认保存档案</button><button class="pw-btn sm" id="pw-tpl-cancel-draft">放弃</button></div>' +
      '</div>';
    $('pw-tpl-save-draft').addEventListener('click', saveTemplateDraft);
    $('pw-tpl-cancel-draft').addEventListener('click', function () { state.templateDraft = null; renderTemplateEditor(); });
  }
  function renderTemplateModal() {
    var box = $('pw-template-body');
    if (!box || !state.project) return;
    var p = state.project;
    var mainId = Number(p.template_profile_id || 0);
    var st = p.stage_template_ids || {};
    var cards = state.templates.map(function (t) {
      var isBound = Number(t.id) === mainId || Number(t.id) === Number(st.opening || 0) || Number(t.id) === Number(st.task_book || 0);
      var meta = [t.school, t.template_year, t.doc_type].filter(Boolean).join(' · ');
      return '<div class="pw-tpl-card' + (isBound ? ' active' : '') + '">' +
        '<div style="display:flex;justify-content:space-between;gap:8px;align-items:flex-start;flex-wrap:wrap">' +
        '<div><b style="font-size:13px;color:#12263f">' + esc(t.name || '未命名规范') + '</b> ' +
        '<span class="pw-tag ' + (t.builtin ? 'green' : '') + '">' + (t.builtin ? '内置通用' : (t.source_type === 'custom' ? '自定义' : '学校模板')) + '</span>' +
        (isBound ? '<span class="pw-tag amber">当前项目已用</span>' : '') +
        (meta ? '<div class="pw-note" style="margin-top:3px">' + esc(meta) + '</div>' : '') + '</div>' +
        '<div class="pw-check-row">' +
        (t.builtin ? '<button class="pw-btn sm" data-copy-tpl="' + t.id + '">复制为自定义</button>' :
          '<button class="pw-btn sm" data-edit-tpl="' + t.id + '">编辑</button><button class="pw-btn sm danger" data-del-tpl="' + t.id + '">删除</button>') +
        '</div></div>' +
        templateSummaryHtml(t) + '</div>';
    }).join('');
    box.innerHTML = [
      '<div class="pw-tpl-card">',
      '  <div style="font-size:13px;font-weight:700;color:#12263f">1. 当前项目使用哪些规范</div>',
      '  <div class="pw-note">优先级：通用规范 &lt; 学校模板 &lt; 学院/专业补充 &lt; 导师/项目补充。学校分别给论文正文、开题报告、任务书模板时，可在这里分别绑定。</div>',
      '  <div class="pw-stage-bind">',
      '    <label>论文正文 / 总规范<select id="pw-bind-main">' + templateOptions(mainId, false) + '</select></label>',
      '    <label>开题报告模板<select id="pw-bind-opening">' + templateOptions(st.opening || 0, true) + '</select></label>',
      '    <label>任务书模板<select id="pw-bind-taskbook">' + templateOptions(st.task_book || 0, true) + '</select></label>',
      '  </div>',
      '  <div class="pw-check-row"><button class="pw-btn primary sm" id="pw-bind-save">保存项目绑定</button><span class="pw-note">未绑定学校模板时按通用规范检查并明确提示。</span></div>',
      '</div>',
      '<div class="pw-tpl-card">',
      '  <div style="font-size:13px;font-weight:700;color:#12263f">2. 上传学校模板（Word .docx）</div>',
      '  <div class="pw-file-row"><input type="file" id="pw-tpl-file" accept=".docx" style="font-size:12px"><button class="pw-btn sm" id="pw-tpl-parse-btn">解析模板</button><span class="pw-note">旧版 .doc 请先另存为 .docx；解析后需确认保存，不会直接覆盖规范。</span></div>',
      '  <div id="pw-tpl-editor"></div>',
      '</div>',
      '<div class="pw-tpl-card">',
      '  <div style="font-size:13px;font-weight:700;color:#12263f">3. 规范档案库</div>',
      cards || '<div class="pw-note">暂无规范档案</div>',
      '</div>'
    ].join('');
    $('pw-bind-save').addEventListener('click', saveProjectBindings);
    $('pw-tpl-parse-btn').addEventListener('click', function () { $('pw-tpl-file').click(); });
    $('pw-tpl-file').addEventListener('change', function (e) {
      var f = e.target.files && e.target.files[0];
      if (f) parseTemplateFile(f);
    });
    box.querySelectorAll('[data-copy-tpl]').forEach(function (b) {
      b.addEventListener('click', function () { copyTemplate(Number(b.getAttribute('data-copy-tpl'))); });
    });
    box.querySelectorAll('[data-edit-tpl]').forEach(function (b) {
      b.addEventListener('click', function () { editTemplate(Number(b.getAttribute('data-edit-tpl'))); });
    });
    box.querySelectorAll('[data-del-tpl]').forEach(function (b) {
      b.addEventListener('click', function () { deleteTemplate(Number(b.getAttribute('data-del-tpl'))); });
    });
    renderTemplateEditor();
  }
  function openTemplates() {
    if (!state.project) { toast('请先创建或选择论文项目', 'err'); return; }
    $('pw-template-mask').classList.add('show');
    state.templateDraft = null;
    $('pw-template-body').innerHTML = '<div class="pw-note">正在加载规范档案…</div>';
    loadTemplates().then(renderTemplateModal);
  }
  function saveProjectBindings() {
    var pid = state.project.id;
    var main = parseInt($('pw-bind-main').value, 10) || 0;
    var opening = parseInt($('pw-bind-opening').value, 10) || 0;
    var taskbook = parseInt($('pw-bind-taskbook').value, 10) || 0;
    api('/api/paper/projects/' + pid + '/template', 'PUT', {
      project_id: pid, template_profile_id: main,
      stage_template_ids: { opening: opening, task_book: taskbook }
    }).then(function (res) {
      if (!res.ok) { toast(res.data.error || '绑定失败', 'err'); return; }
      state.project = res.data.project || state.project;
      state.projects = state.projects.map(function (x) { return Number(x.id) === Number(pid) ? state.project : x; });
      toast('项目规范绑定已保存');
      renderTemplateModal();
    });
  }
  function parseTemplateFile(file) {
    if (!/\.docx$/i.test(file.name)) {
      if (/\.doc$/i.test(file.name)) toast('旧版 .doc 请先在 Word 中另存为 .docx 再上传', 'err');
      else toast('学校模板仅支持 Word(.docx) 文件', 'err');
      return;
    }
    if (file.size > 10 * 1024 * 1024) { toast('模板文件不能超过 10MB', 'err'); return; }
    readFileB64(file, function (b64) {
      toast('正在解析学校模板…');
      api('/api/paper/templates/parse', 'POST', { filename: file.name, data: b64 }).then(function (res) {
        if (!res.ok) { toast(res.data.error || '模板解析失败', 'err'); return; }
        var prof = res.data.profile || {};
        state.templateDraft = { mode: 'parse', draft_id: res.data.draft_id, filename: res.data.filename || file.name, profile: prof };
        renderTemplateModal();
        toast('解析完成，请核对后确认保存');
      });
    });
  }
  function saveTemplateDraft() {
    var d = state.templateDraft;
    if (!d) return;
    var p = d.profile || {};
    var raw = $('pw-tpl-json').value;
    var edited;
    try { edited = JSON.parse(raw); } catch (e) { toast('高级编辑 JSON 格式有误：' + e.message, 'err'); return; }
    if (!edited || typeof edited !== 'object' || Array.isArray(edited)) { toast('规范内容格式不正确', 'err'); return; }
    edited.name = ($('pw-tpl-name').value || '').trim() || edited.name || '我的论文规范';
    edited.school = ($('pw-tpl-school').value || '').trim();
    edited.college = ($('pw-tpl-college').value || '').trim();
    edited.template_year = ($('pw-tpl-year').value || '').trim();
    edited.doc_type = $('pw-tpl-doctype').value || edited.doc_type || '论文正文';
    var bindAfter = !!$('pw-tpl-autobind').checked;
    var payload = { name: edited.name, school: edited.school, college: edited.college, template_year: edited.template_year, doc_type: edited.doc_type, profile: edited };
    if (d.mode === 'parse') { payload.draft_id = d.draft_id; payload.filename = d.filename; }
    if (d.mode === 'edit') { payload.id = d.id; }
    var method = d.mode === 'edit' ? 'PUT' : 'POST';
    api('/api/paper/templates', method, payload).then(function (res) {
      if (!res.ok) { toast(res.data.error || '保存失败', 'err'); return; }
      var saved = res.data.template;
      state.templateDraft = null;
      toast('规范档案已保存');
      loadTemplates().then(function () {
        if (!bindAfter || !saved) { renderTemplateModal(); return; }
        var pid = state.project.id;
        var body = { project_id: pid };
        if (saved.doc_type === '开题报告') body.stage = 'opening';
        else if (saved.doc_type === '任务书') body.stage = 'task_book';
        else body.template_profile_id = saved.id;
        body.template_id = saved.id;
        api('/api/paper/projects/' + pid + '/template', 'PUT', body).then(function (r2) {
          if (r2.ok && r2.data.project) {
            state.project = r2.data.project;
            state.projects = state.projects.map(function (x) { return Number(x.id) === Number(pid) ? state.project : x; });
            toast('已保存并绑定到当前项目');
          }
          renderTemplateModal();
        });
      });
    });
  }
  function copyTemplate(id) {
    var t = findTemplate(id);
    if (!t) return;
    var p = deepCopy(t);
    p.id = undefined; p.builtin = false; p.source_type = 'custom'; p.name = (t.name || '通用规范') + '（自定义）';
    state.templateDraft = { mode: 'copy', profile: p };
    renderTemplateModal();
    var box = $('pw-tpl-editor'); if (box) box.scrollIntoView({ block: 'nearest' });
  }
  function editTemplate(id) {
    var t = findTemplate(id);
    if (!t) return;
    var p = deepCopy(t);
    state.templateDraft = { mode: 'edit', id: t.id, filename: t.source_file || '', profile: p };
    renderTemplateModal();
    var box = $('pw-tpl-editor'); if (box) box.scrollIntoView({ block: 'nearest' });
  }
  function deleteTemplate(id) {
    if (!window.confirm('确定删除这个规范档案吗？已绑定到项目的会恢复为通用规范/未绑定。')) return;
    api('/api/paper/templates?project_id=' + state.project.id + '&id=' + encodeURIComponent(id), 'DELETE').then(function (res) {
      if (!res.ok) { toast(res.data.error || '删除失败', 'err'); return; }
      toast('规范档案已删除');
      loadTemplates().then(function () {
        return api('/api/paper/projects').then(function (r) {
          state.projects = (r.data && r.data.projects) || state.projects;
          state.project = state.projects.filter(function (x) { return Number(x.id) === Number(state.project.id); })[0] || state.project;
          renderTemplateModal();
        });
      });
    });
  }

// ---------- 综合检查 ----------
  function openCheck() {
    if (!state.project) { toast('请先创建或选择论文项目', 'err'); return; }
    $('pw-check-mask').classList.add('show');
    state.check.result = null; state.check.ai = null;
    $('pw-check-body').innerHTML = '<div class="pw-note">正在检查项目…</div>';
    flushSave().then(function () { runCheck({}); });
  }
  function runCheck(extra) {
    state.check.loading = true;
    var body = $('pw-check-body');
    if (body) body.innerHTML = '<div class="pw-note">正在检查项目，请稍候…</div>';
    var payload = Object.assign({ project_id: state.project.id }, extra || {});
    api('/api/paper/check/analyze', 'POST', payload).then(function (res) {
      state.check.loading = false;
      if (!res.ok) {
        $('pw-check-body').innerHTML = '<div class="pw-warn">' + esc(res.data.error || '检查失败') + '</div><div class="pw-check-row"><button class="pw-btn primary sm" id="pw-check-retry">重试</button></div>';
        var b = $('pw-check-retry'); if (b) b.addEventListener('click', function () { runCheck({}); });
        return;
      }
      state.check.result = res.data;
      if (!extra || !extra.file_data) state.check.ai = null;
      renderCheckModal();
    }).catch(function () {
      state.check.loading = false;
      $('pw-check-body').innerHTML = '<div class="pw-warn">检查请求失败，请稍后重试</div><div class="pw-check-row"><button class="pw-btn primary sm" id="pw-check-retry">重试</button></div>';
      var b = $('pw-check-retry'); if (b) b.addEventListener('click', function () { runCheck({}); });
    });
  }
  function diagnosisHtml(text) {
    var lines = String(text || '').split('\n');
    var out = [], buf = [];
    function flush() {
      if (buf.length) { out.push('<div style="margin:2px 0 6px">' + buf.map(esc).join('<br>') + '</div>'); buf = []; }
    }
    lines.forEach(function (line) {
      if (/^#{1,4}\s+/.test(line)) {
        flush();
        out.push('<div style="font-weight:700;color:#1e3a8a;margin-top:9px">' + esc(line.replace(/^#{1,4}\s+/, '')) + '</div>');
      } else if (/^\s*[-*]\s+/.test(line)) {
        flush();
        out.push('<div style="padding-left:10px">• ' + esc(line.replace(/^\s*[-*]\s+/, '')) + '</div>');
      } else if (!line.trim()) {
        flush();
      } else {
        buf.push(line);
      }
    });
    flush();
    return out.join('');
  }
  function renderCheckModal() {
    var box = $('pw-check-body');
    if (!box) return;
    var r = state.check.result;
    if (!r) return;
    var s = r.summary || {};
    var t = r.template || {};
    var st = t.stage_templates || {};
    var issues = r.issues || [];
    var levels = { error: '阻塞', warning: '建议', info: '提示' };
    var cards = issues.map(function (x) {
      var stageName = '';
      STAGES.forEach(function (stg) { if (stg.key === x.stage) stageName = stg.name; });
      return '<div class="pw-issue ' + esc(x.level || 'info') + '">' +
        '<div class="pw-issue-title"><span class="pw-tag ' + (x.level === 'error' ? '' : 'gray') + '">' + esc(levels[x.level] || x.level) + '</span>' + esc(x.message || '') + '</div>' +
        '<div class="pw-issue-meta">' + (stageName ? '环节：' + esc(stageName) + ' · ' : '') +
        '当前：<b>' + esc(x.current || '—') + '</b> → 要求：<b>' + esc(x.expected || '—') + '</b> · 规则来源：' + esc(x.rule_source || '—') +
        (x.status === 'unknown' ? ' · 待人工确认' : '') + '</div>' +
        (x.suggestion ? '<div class="pw-issue-sug">' + esc(x.suggestion) + '</div>' : '') + '</div>';
    }).join('');
    var ai = state.check.ai;
    box.innerHTML = [
      '<div class="pw-summary-row">',
      '  <div class="pw-score">' + esc(String(s.score == null ? '—' : s.score)) + '<span style="font-size:11px;font-weight:400;color:#64748b"> / 100</span></div>',
      '  <span class="pw-tag ' + (s.error_count ? 'amber' : 'green') + '">阻塞 ' + esc(s.error_count || 0) + '</span>',
      '  <span class="pw-tag amber">建议 ' + esc(s.warning_count || 0) + '</span>',
      '  <span class="pw-tag gray">提示 ' + esc(s.info_count || 0) + '</span>',
      '  <span class="pw-tag gray">阶段 ' + esc(s.stages_completed || 0) + '/' + esc(s.stages_total || 8) + '</span>',
      '  <span class="pw-tag gray">章节 ' + esc(s.chapters || 0) + ' · 总字数 ' + esc(s.total_words || 0) + '</span>',
      '</div>',
      '<div class="pw-note">生效规范：<b>' + esc(t.name || '通用规范') + '</b>' + (t.school ? '（' + esc(t.school) + (t.template_year ? ' ' + esc(t.template_year) : '') + '）' : '') +
      '；开题模板：' + esc((st.opening || {}).name || '跟随主规范 / 通用规范') + '；任务书模板：' + esc((st.task_book || {}).name || '跟随主规范 / 通用规范') +
      (s.checked_word_file ? '；已检查 Word 成稿：' + esc(s.checked_word_file) : '；未检查 Word 成稿（可上传 .docx 检查实际字体/页边距/页码）') + '</div>',
      ((t.unparsed_fields || []).length ? '<div class="pw-warn">模板中未识别项：' + esc((t.unparsed_fields || []).join('、')) + '。检查时已按通用规范回落，建议到「论文规范」补充确认。</div>' : ''),
      '<div class="pw-check-row">',
      '  <button class="pw-btn primary sm" id="pw-check-run">重新检查</button>',
      '  <button class="pw-btn sm" id="pw-check-file-btn">上传 Word 成稿检查</button>',
      '  <input type="file" id="pw-check-file" accept=".docx" style="display:none">',
      '  <button class="pw-btn sm" id="pw-check-ai-btn"' + (state.check.aiLoading ? ' disabled' : '') + '>' + (state.check.aiLoading ? 'AI 诊断中…' : 'AI 诊断') + '</button>',
      '  <button class="pw-btn sm" id="pw-check-export-btn">导出检查报告</button>',
      '</div>',
      (ai ? '<div class="pw-tpl-card" style="border-color:#bfdbfe;background:#f8fbff"><div style="font-size:12.5px;font-weight:700;color:#1d4ed8">AI 综合诊断' + (ai.model_name ? '（' + esc(ai.model_name) + '）' : '') + '</div>' +
        (ai.thinking ? '<details class="pw-think"><summary>查看思考过程</summary><pre>' + esc(ai.thinking) + '</pre></details>' : '') +
        '<div style="font-size:12.5px;line-height:1.75;color:#334155">' + diagnosisHtml(ai.diagnosis || '') + '</div></div>' : ''),
      '<div style="font-size:12.5px;font-weight:700;color:#12263f;margin-top:2px">问题清单（' + issues.length + '）</div>',
      cards || '<div class="pw-tpl-card"><span class="pw-note">未发现需要提示的问题。</span></div>',
      ((r.unsupported_checks || []).length ? '<details class="pw-note"><summary style="cursor:pointer">检查边界说明</summary>' + (r.unsupported_checks || []).map(function (x) { return '<div>· ' + esc(x) + '</div>'; }).join('') + '</details>' : '')
    ].join('');
    $('pw-check-run').addEventListener('click', function () { state.check.ai = null; runCheck({}); });
    $('pw-check-file-btn').addEventListener('click', function () { $('pw-check-file').click(); });
    $('pw-check-file').addEventListener('change', function (e) {
      var f = e.target.files && e.target.files[0];
      if (!f) return;
      if (!/\.docx$/i.test(f.name)) { toast('成稿格式检查仅支持 Word(.docx)', 'err'); return; }
      if (f.size > 10 * 1024 * 1024) { toast('文件不能超过 10MB', 'err'); return; }
      readFileB64(f, function (b64) {
        runCheck({ filename: f.name, file_data: b64 });
      });
    });
    $('pw-check-ai-btn').addEventListener('click', runCheckAi);
    $('pw-check-export-btn').addEventListener('click', exportCheckReport);
  }
  function runCheckAi() {
    if (!state.check.result) return;
    state.check.aiLoading = true;
    renderCheckModal();
    api('/api/paper/check/ai', 'POST', { project_id: state.project.id }).then(function (res) {
      state.check.aiLoading = false;
      if (!res.ok) { toast(res.data.error || 'AI 诊断失败', 'err'); renderCheckModal(); return; }
      state.check.ai = { diagnosis: res.data.diagnosis || '', thinking: res.data.thinking || '', model_name: res.data.model_name || '', thinking_ms: res.data.thinking_ms || 0 };
      toast('AI 诊断完成');
      renderCheckModal();
    }).catch(function () {
      state.check.aiLoading = false;
      toast('AI 诊断请求失败', 'err');
      renderCheckModal();
    });
  }
  function exportCheckReport() {
    if (!state.project) return;
    var payload = { project_id: state.project.id };
    if (state.check.ai && state.check.ai.diagnosis) payload.ai_summary = state.check.ai.diagnosis;
    toast('正在生成检查报告…');
    apiBlob('/api/paper/export/check-report', payload).then(function (res) {
      if (!res.ok) { toast((res.data && res.data.error) || '导出失败', 'err'); return; }
      downloadBlob(res.blob, res.filename);
      toast('检查报告已导出');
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
    panel.classList.remove('show');
    document.querySelectorAll('.pw-mask.show').forEach(function (m) { m.classList.remove('show'); });
    flushSave().catch(function () {});
  }
  function toggle() {
    var panel = $(PANEL_ID);
    if (panel && panel.classList.contains('show')) close(); else open();
  }
})();