<template>
  <section class="view active" id="view-governance">
    <div class="view-scroll view-col">
      <ActionBar use-emit-back back-label="返回商品库" title="商品治理" @back="goProducts" />
      <!-- 统一治理工作台头部：概览 + 一键治理 + 专项入口 -->
      <div class="gov-hero">

        <div class="gov-hero-main">
          <div>
            <h2 class="gov-hero-title">商品治理工作台</h2>
            <p class="gov-hero-desc">不用来回切页：一键生成治理批次并抽样验收落库；需要人工复核的类目、属性、异常和标题，直接点下方入口在当前页处理。</p>
          </div>
          <div class="gt-actions">
            <button class="ui-btn ui-btn-primary" :disabled="quickBusy" @click="oneClickGovern">
              {{ quickBusy ? '正在生成治理批次…' : '一键治理' }}
            </button>
            <button class="ui-btn ui-btn-default" @click="tasksRef?.openNew()">新建治理任务</button>
          </div>
        </div>

        <div class="gov-kpis">
          <div class="gov-kpi"><span class="gov-kpi-label"><i class="gt-stat-dot primary"></i>全部商品</span><b>{{ overview.total.toLocaleString() }}</b><em>当前商品库</em></div>
          <div class="gov-kpi warn"><span class="gov-kpi-label"><i class="gt-stat-dot warn"></i>待挂类目</span><b>{{ overview.unbound.toLocaleString() }}</b><em>尚未挂到本体类目</em></div>
          <div class="gov-kpi danger"><span class="gov-kpi-label"><i class="gt-stat-dot danger"></i>待补属性</span><b>{{ overview.partial.toLocaleString() }}</b><em>必填标准属性未齐</em></div>
          <div class="gov-kpi ok"><span class="gov-kpi-label"><i class="gt-stat-dot ok"></i>已治理</span><b>{{ overview.done.toLocaleString() }}</b><em>类目与必填属性完整</em></div>
          <div class="gov-kpi warn"><span class="gov-kpi-label"><i class="gt-stat-dot warn"></i>待验收批次</span><b>{{ overview.accepting }}</b><em>合格率≥95%可落库</em></div>
          <div class="gov-kpi"><span class="gov-kpi-label"><i class="gt-stat-dot primary"></i>标题候选</span><b>{{ overview.titleCandidate.toLocaleString() }}</b><em>待采纳生效</em></div>
          <div class="gov-kpi danger"><span class="gov-kpi-label"><i class="gt-stat-dot danger"></i>异常待处理</span><b>{{ overview.anomalyPending }}</b><em>值范围/格式/单位/类目</em></div>
        </div>

        <div class="gov-tools">
          <button class="gov-tool" @click="openTool('category')">
            <div class="gov-tool-top"><span class="gov-tool-name"><i class="gt-stat-dot warn"></i>类目专项治理</span><span class="gov-tool-go">处理 ›</span></div>
            <div class="gov-tool-desc">自动采纳高置信度候选；疑似错挂人工复核、改判并批量提交</div>
            <div class="gov-tool-meta"><span>候选 {{ toolStats.categoryTotal }}</span><span>未审核 {{ toolStats.categoryUnreviewed }}</span><span>待提交 {{ toolStats.categoryPendingCommit }}</span></div>
          </button>
          <button class="gov-tool" @click="openTool('attrs')">
            <div class="gov-tool-top"><span class="gov-tool-name"><i class="gt-stat-dot primary"></i>属性专项治理</span><span class="gov-tool-go">处理 ›</span></div>
            <div class="gov-tool-desc">按本体标准补全属性：直采、归一、AI 兜底，支持人工补录与批量采纳</div>
            <div class="gov-tool-meta"><span>已挂类目 {{ toolStats.attrBound }}</span><span>未补缺 {{ toolStats.attrMissing }}</span><span>属性记录 {{ toolStats.attrRecords }}</span></div>
          </button>
          <button class="gov-tool" @click="openTool('anomalies')">
            <div class="gov-tool-top"><span class="gov-tool-name"><i class="gt-stat-dot danger"></i>属性合理性检测</span><span class="gov-tool-go">处理 ›</span></div>
            <div class="gov-tool-desc">检测值范围、格式、单位、类目错配；支持采纳建议、修正或标误报留痕</div>
            <div class="gov-tool-meta"><span>待处理 {{ toolStats.anomalyPending }}</span><span>今日已修正 {{ toolStats.anomalyTodayFixed }}</span><span>误报率 {{ Math.round((toolStats.anomalyFalsePositiveRate || 0) * 100) }}%</span></div>
          </button>
          <button class="gov-tool" @click="openTool('titles')">
            <div class="gov-tool-top"><span class="gov-tool-name"><i class="gt-stat-dot ok"></i>商品标题治理</span><span class="gov-tool-go">处理 ›</span></div>
            <div class="gov-tool-desc">原始标题只读对照，简洁/详细候选自检；支持编辑、采纳生效与版本回退</div>
            <div class="gov-tool-meta"><span>候选待生效 {{ toolStats.titleCandidate }}</span><span>生效中 {{ toolStats.titleActive }}</span><span>自检拦截 {{ toolStats.titleBlocked }}</span></div>
          </button>
        </div>
      </div>

      <!-- 治理任务批次：始终在主页可直接看到与操作 -->
      <GovTasksPanel ref="tasksRef" @updated="loadOverview" />

      <!-- 单品治理：商品清单 + 单品治理工作台（打开类目/属性两步处理弹窗） -->
      <div class="gov-section-head">
        <div>
          <h3>单品治理 · 商品清单与治理工作台</h3>
          <span>按状态筛选商品，点「去治理」在同一个弹窗里完成选类目 → 提取属性 → 确认回填；也可勾选商品批量治理。</span>
        </div>
      </div>
      <GovManualPanel />

      <!-- 专项治理抽屉：在当前页处理，无需跳转 -->
      <div v-if="toolKey" class="gov-drawer-mask" @click.self="closeTool">
        <div class="gov-drawer" role="dialog" :aria-label="toolMeta.title">
          <div class="gov-drawer-head">
            <div>
              <b>{{ toolMeta.title }}</b>
              <span class="gt-sub">{{ toolMeta.desc }}</span>
            </div>
            <button class="ui-btn ui-btn-default ui-btn-sm" @click="closeTool">关闭</button>
          </div>
          <div class="gov-drawer-body">
            <component :is="toolMeta.comp" />
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, onUnmounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { store, showToast } from '../../store'
import { api } from '../../api'
import GovManualPanel from '../../components/GovManualPanel.vue'
import GovTasksPanel from '../../components/GovTasksPanel.vue'
import GovCategoryPanel from '../../components/GovCategoryPanel.vue'
import GovAttrsPanel from '../../components/GovAttrsPanel.vue'
import GovAnomalyPanel from '../../components/GovAnomalyPanel.vue'
import GovTitlesPanel from '../../components/GovTitlesPanel.vue'
import ActionBar from '../../components/dash/ActionBar.vue'

const router = useRouter()
const tasksRef = ref(null)
const quickBusy = ref(false)

const overview = reactive({
  total: 0, unbound: 0, partial: 0, done: 0,
  accepting: 0, titleCandidate: 0, anomalyPending: 0
})
const toolStats = reactive({
  categoryTotal: 0, categoryUnreviewed: 0, categoryPendingCommit: 0,
  attrBound: 0, attrMissing: 0, attrRecords: 0,
  anomalyPending: 0, anomalyTodayFixed: 0, anomalyFalsePositiveRate: 0,
  titleCandidate: 0, titleActive: 0, titleBlocked: 0
})

async function loadOverview() {
  const results = await Promise.allSettled([
    api.governanceStats(''),
    api.govTasks({ page: 1, size: 1 }),
    api.govCategory({ page: 1, size: 1 }),
    api.govAttrs({ page: 1, size: 1 }),
    api.govAnomalies({ page: 1, size: 1 }),
    api.govTitles({ page: 1, size: 1 })
  ])
  const val = (i) => results[i].status === 'fulfilled' && results[i].value ? results[i].value : {}
  const gs = val(0)
  overview.total = gs.total || 0
  overview.unbound = gs.unbound || 0
  overview.partial = gs.partial || 0
  overview.done = gs.done || 0

  const ts = val(1)
  overview.accepting = (ts.stats && ts.stats.accepting) || 0

  const cas = val(2)
  const cs = cas.stats || {}
  toolStats.categoryTotal = cs.total || 0
  toolStats.categoryUnreviewed = cs.unreviewed || 0
  toolStats.categoryPendingCommit = Math.max(0, (cs.accepted || 0) - (cs.committed || 0))

  const ats = val(3)
  const at = ats.stats || {}
  toolStats.attrBound = at.boundProducts || 0
  toolStats.attrMissing = at.missing || 0
  toolStats.attrRecords = at.records || 0

  const ans = val(4)
  const an = ans.stats || {}
  overview.anomalyPending = an.pending || 0
  toolStats.anomalyPending = an.pending || 0
  toolStats.anomalyTodayFixed = an.todayFixed || 0
  toolStats.anomalyFalsePositiveRate = an.falsePositiveRate || 0

  const tis = val(5)
  const ti = tis.stats || {}
  overview.titleCandidate = ti.candidate || 0
  toolStats.titleCandidate = ti.candidate || 0
  toolStats.titleActive = ti.active || 0
  toolStats.titleBlocked = ti.blocked || 0
}

async function oneClickGovern() {
  if (!store.token.trim()) { showToast('请先在右上角填写管理口令，再使用一键治理', 'err'); return }
  quickBusy.value = true
  try {
    await tasksRef.value?.quickGovern()
    await loadOverview()
  } finally { quickBusy.value = false }
}

// ---- 专项治理抽屉 ----
const toolKey = ref('')
const TOOL_META = {
  category: { title: '类目专项治理', desc: '自动采纳高置信度候选，人工复核疑似错挂并批量提交落库', comp: GovCategoryPanel },
  attrs: { title: '属性专项治理', desc: '按本体标准检查属性，支持人工补录、批量采纳、AI 补缺与导出', comp: GovAttrsPanel },
  anomalies: { title: '属性合理性检测', desc: '检测异常属性值，支持采纳建议、修正、标记误报与导出清单', comp: GovAnomalyPanel },
  titles: { title: '商品标题治理', desc: '三列对照生成候选，自检营销词/幻觉词，支持编辑、采纳生效与版本回退', comp: GovTitlesPanel }
}
const toolMeta = computed(() => TOOL_META[toolKey.value] || {})
function openTool(key) { toolKey.value = key }
function closeTool() {
  toolKey.value = ''
  loadOverview()
}
function onKeydown(e) { if (e.key === 'Escape' && toolKey.value) closeTool() }

function goProducts() { router.push('/admin/products') }

onMounted(() => {
  loadOverview()
  window.addEventListener('keydown', onKeydown)
})
onUnmounted(() => window.removeEventListener('keydown', onKeydown))
</script>

<style>
/* ---- 治理工作台头部 ---- */
.gov-hero {
  flex: 0 0 auto; background: var(--color-bg); border: 1px solid var(--color-border-light);
  border-radius: var(--radius-lg); padding: 12px 16px 14px; box-shadow: var(--shadow-card);
  margin-bottom: 12px;
}
.gov-hero-main { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; flex-wrap: wrap; margin: 4px 0 12px; }
.gov-hero-title { font-size:var(--font-size-lead); font-weight: 650; color: var(--color-text); margin: 0 0 4px; }
.gov-hero-desc { font-size:var(--font-size-sm); color: var(--color-text-secondary); line-height: 1.6; margin: 0; max-width: 720px; }
.gov-kpis {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 8px; margin-bottom: 12px;
}
.gov-kpi {
  border: 1px solid var(--color-border-light); border-radius: var(--radius);
  background: var(--color-bg-layout); padding: 8px 10px; display: flex; flex-direction: column; gap: 1px;
}
.gov-kpi-label { display: flex; align-items: center; gap: 5px; font-size:var(--font-size-aux); color: var(--color-text-secondary); }
.gov-kpi b { font-size:var(--font-size-lead); font-weight: 650; color: var(--color-text); line-height: 1.35; }
.gov-kpi em { font-style: normal; font-size:var(--font-size-aux); color: var(--color-text-tertiary); }
.gov-kpi.warn b { color: var(--color-warning); }
.gov-kpi.danger b { color: var(--color-danger); }
.gov-kpi.ok b { color: var(--color-success); }
.gov-tools { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; }
.gov-tool {
  text-align: left; font-family: var(--font-family); cursor: pointer;
  border: 1px solid var(--color-border-light); background: var(--color-bg); border-radius: var(--radius-lg);
  padding: 10px 12px; transition: border-color .15s, box-shadow .15s, transform .15s;
  display: flex; flex-direction: column; gap: 5px;
}
.gov-tool:hover { border-color: var(--color-primary); box-shadow: 0 4px 14px -8px var(--color-primary); transform: translateY(-1px); }
.gov-tool-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.gov-tool-name { display: inline-flex; align-items: center; gap: 6px; font-size:var(--font-size-body); font-weight: 600; color: var(--color-text); }
.gov-tool-go { font-size:var(--font-size-aux); color: var(--color-primary); white-space: nowrap; }
.gov-tool-desc { font-size:var(--font-size-aux); color: var(--color-text-secondary); line-height: 1.55; flex: 1; }
.gov-tool-meta { display: flex; flex-wrap: wrap; gap: 4px 10px; font-size:var(--font-size-aux); color: var(--color-text-tertiary); padding-top: 4px; border-top: 1px dashed var(--color-border-light); }

.gov-section-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 10px; margin: 14px 0 8px; flex: 0 0 auto; }
.gov-section-head h3 { font-size:var(--font-size-section); font-weight: 600; color: var(--color-text); margin: 0 0 2px; }
.gov-section-head span { font-size:var(--font-size-aux); color: var(--color-text-tertiary); }

/* 单品治理嵌入统一页：隐藏重复面包屑，取消内部抢高与裁剪 */
.gov-manual-panel .flex-card { overflow: visible; flex: none; }
.gov-manual-panel .list-scroll { overflow: visible; }
.gov-manual-panel .gov-manual-crumb { display: none; }

/* ---- 专项治理右侧抽屉 ---- */
.gov-drawer-mask {
  position: fixed; inset: 0; background: rgba(0, 0, 0, .4); z-index: 140;
  display: flex; justify-content: flex-end;
}
.gov-drawer {
  width: min(1240px, 97vw); height: 100%; background: var(--color-bg-layout);
  display: flex; flex-direction: column; box-shadow: var(--shadow-pop);
}
.gov-drawer-head {
  flex: 0 0 auto; background: var(--color-bg); border-bottom: 1px solid var(--color-border-light);
  padding: 12px 18px; display: flex; align-items: center; justify-content: space-between; gap: 12px;
}
.gov-drawer-head b { font-size:var(--font-size-section); color: var(--color-text); display: block; }
.gov-drawer-body { flex: 1; min-height: 0; overflow-y: auto; padding: 14px 16px 20px; }

/* ---- 治理任务/专项共用样式 ---- */
.gt-panel { display: flex; flex-direction: column; gap: 12px; }
.gt-card {
  background: var(--color-bg); border: 1px solid var(--color-border-light);
  border-radius: var(--radius-lg); padding: 14px 16px; box-shadow: var(--shadow-card);
}
.gt-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
.gt-title { font-size:var(--font-size-section); font-weight: 600; color: var(--color-text); margin: 0; }
.gt-sub { font-size:var(--font-size-aux); color: var(--color-text-tertiary); }
.gt-note {
  font-size:var(--font-size-aux); color: var(--color-text-secondary); background: var(--color-bg-layout);
  border-radius: var(--radius); padding: 8px 10px; line-height: 1.6;
}
.gt-note b { color: var(--color-text); }
.gt-stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(138px, 1fr)); gap: 10px; margin: 12px 0 4px; }
.gt-stat {
  border: 1px solid var(--color-border-light); background: var(--color-bg-layout);
  border-radius: var(--radius-lg); padding: 10px 12px; text-align: left; font-family: var(--font-family);
}
.gt-stat.clickable { cursor: pointer; transition: border-color .15s, background .15s; }
.gt-stat.clickable:hover { border-color: var(--color-border); }
.gt-stat.active { border-color: var(--color-primary); background: var(--color-primary-bg); }
.gt-stat-label { display: flex; align-items: center; gap: 6px; font-size:var(--font-size-aux); color: var(--color-text-secondary); }
.gt-stat-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--color-text-tertiary); display: inline-block; flex: none; }
.gt-stat-dot.primary { background: var(--color-primary); }
.gt-stat-dot.warn { background: var(--color-warning); }
.gt-stat-dot.danger { background: var(--color-danger); }
.gt-stat-dot.ok { background: var(--color-success); }
.gt-stat-num { font-size:var(--font-size-metric-sm); font-weight: 600; color: var(--color-text); line-height: 1.3; margin-top: 2px; }
.gt-stat-sub { font-size:var(--font-size-aux); color: var(--color-text-tertiary); }
.gt-filter { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin: 10px 0; }
.gt-input, .gt-select {
  height: 32px; border: 1px solid var(--color-border); border-radius: var(--radius);
  padding: 0 10px; font-size:var(--font-size-sm); background: var(--color-bg); color: var(--color-text);
  font-family: var(--font-family); outline: none;
}
.gt-input:focus, .gt-select:focus { border-color: var(--color-primary); }
.gt-input.wide { min-width: 220px; flex: 1; max-width: 360px; }
.gt-input.num { width: 76px; }
.gt-actions { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
.gt-table-wrap { overflow-x: auto; margin-top: 6px; }
.gt-table { width: 100%; border-collapse: collapse; font-size:var(--font-size-sm); }
.gt-table th {
  background: var(--color-bg-layout); color: var(--color-text-secondary); font-weight: 500;
  text-align: left; padding: 8px 10px; white-space: nowrap; border-bottom: 1px solid var(--color-border-light);
}
.gt-table td { padding: 9px 10px; border-bottom: 1px solid var(--color-border-light); vertical-align: middle; color: var(--color-text); }
.gt-table tr:last-child td { border-bottom: none; }
.gt-cell-sub { font-size:var(--font-size-aux); color: var(--color-text-tertiary); margin-top: 2px; }
.gt-cell-main { font-weight: 500; }
.gt-cell-muted { color: var(--color-text-secondary); }
.gt-empty { text-align: center; padding: 34px 12px; color: var(--color-text-tertiary); font-size:var(--font-size-sm); line-height: 1.7; }
.gt-pill {
  display: inline-flex; align-items: center; gap: 4px; padding: 1px 8px; border-radius: var(--radius-pill);
  font-size:var(--font-size-aux); line-height: 20px; white-space: nowrap; background: var(--color-bg-layout); color: var(--color-text-secondary);
}
.gt-pill.ok { background: color-mix(in srgb, var(--color-success) 12%, transparent); color: var(--color-success); }
.gt-pill.warn { background: color-mix(in srgb, var(--color-warning) 14%, transparent); color: var(--color-warning); }
.gt-pill.danger { background: color-mix(in srgb, var(--color-danger) 12%, transparent); color: var(--color-danger); }
.gt-pill.info { background: var(--color-primary-bg); color: var(--color-primary); }
.gt-pill.muted { background: var(--color-bg-layout); color: var(--color-text-tertiary); }
.gt-pill i { width: 5px; height: 5px; border-radius: 50%; background: currentColor; display: inline-block; }
.gt-code { font-family: var(--font-mono); font-size:var(--font-size-aux); color: var(--color-text-secondary); }
.gt-link-btn {
  border: none; background: transparent; color: var(--color-primary); cursor: pointer; font-size:var(--font-size-sm);
  padding: 2px 4px; font-family: var(--font-family); white-space: nowrap;
}
.gt-link-btn:hover { text-decoration: underline; }
.gt-link-btn.danger { color: var(--color-danger); }
.gt-link-btn:disabled { color: var(--color-text-disabled); cursor: not-allowed; text-decoration: none; }
.gt-pager { display: flex; justify-content: flex-end; align-items: center; gap: 8px; padding-top: 10px; font-size:var(--font-size-sm); color: var(--color-text-secondary); }
.gt-modal-mask {
  position: fixed; inset: 0; background: rgba(0, 0, 0, .45); z-index: 160;
  display: flex; align-items: center; justify-content: center; padding: 20px;
}
.gt-modal {
  background: var(--color-bg); border-radius: 10px; width: min(760px, 94vw); max-height: 88vh;
  display: flex; flex-direction: column; box-shadow: var(--shadow-pop);
}
.gt-modal.narrow { width: min(560px, 94vw); }
.gt-modal-head { padding: 14px 18px; border-bottom: 1px solid var(--color-border-light); display: flex; justify-content: space-between; align-items: center; gap: 10px; }
.gt-modal-body { padding: 14px 18px; overflow: auto; }
.gt-modal-foot { padding: 12px 18px; border-top: 1px solid var(--color-border-light); display: flex; justify-content: flex-end; gap: 8px; flex-wrap: wrap; }
.gt-form-row { display: flex; align-items: flex-start; gap: 10px; margin-bottom: 10px; }
.gt-form-row > label { width: 108px; flex: none; font-size:var(--font-size-sm); color: var(--color-text-secondary); padding-top: 6px; }
.gt-form-row .gt-field { flex: 1; display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.gt-check { display: inline-flex; align-items: center; gap: 6px; font-size:var(--font-size-sm); color: var(--color-text); cursor: pointer; }
.gt-title-compare { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 10px; }
.gt-title-box {
  border: 1px solid var(--color-border-light); border-radius: var(--radius); padding: 8px 10px;
  font-size:var(--font-size-sm); line-height: 1.6; background: var(--color-bg-layout); color: var(--color-text); min-height: 54px;
  word-break: break-all;
}
.gt-title-box.b { background: var(--color-bg); border-color: var(--color-primary); }
.gt-error { color: var(--color-danger); font-size:var(--font-size-sm); }
.gt-log { font-size:var(--font-size-aux); color: var(--color-text-secondary); line-height: 1.8; }
@media (max-width: 760px) {
  .gt-title-compare { grid-template-columns: 1fr; }
  .gt-form-row { flex-direction: column; }
  .gt-form-row > label { width: auto; padding-top: 0; }
  .gov-hero-main { flex-direction: column; }
}
</style>
