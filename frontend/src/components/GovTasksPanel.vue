<template>
  <div class="gt-panel">
    <!-- 概览 + 新建 -->
    <div class="gt-card">
      <div class="gt-head">
        <div>
          <h3 class="gt-title">商品治理任务</h3>
          <div class="gt-sub">按批次组织类目 / 属性 / 标题治理：新建批次 → 执行生成候选 → 抽样验收 → 落库或回退。同一时间仅允许一个批次处于待验收或执行中，其余批次自动排除未完成批次内的商品。</div>
        </div>
        <div class="gt-actions">
          <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="loading" @click="load">刷新</button>
          <button class="ui-btn ui-btn-primary ui-btn-sm" @click="openNew">新建商品治理</button>
        </div>
      </div>

      <div class="gt-stats">
        <button class="gt-stat clickable" :class="{ active: status === 'all' }" @click="setStatus('all')">
          <span class="gt-stat-label"><i class="gt-stat-dot primary"></i>全部批次</span>
          <div class="gt-stat-num">{{ stats.total }}</div><div class="gt-stat-sub">累计治理批次</div>
        </button>
        <button class="gt-stat clickable" :class="{ active: status === '待执行' }" @click="setStatus('待执行')">
          <span class="gt-stat-label"><i class="gt-stat-dot"></i>待执行</span>
          <div class="gt-stat-num">{{ stats.pending }}</div><div class="gt-stat-sub">等待开始执行</div>
        </button>
        <button class="gt-stat clickable" :class="{ active: status === '待验收' }" @click="setStatus('待验收')">
          <span class="gt-stat-label"><i class="gt-stat-dot warn"></i>待验收</span>
          <div class="gt-stat-num">{{ stats.accepting }}</div><div class="gt-stat-sub">抽样合格率≥95%可落库</div>
        </button>
        <button class="gt-stat clickable" :class="{ active: status === '已落库' }" @click="setStatus('已落库')">
          <span class="gt-stat-label"><i class="gt-stat-dot ok"></i>已落库</span>
          <div class="gt-stat-num">{{ stats.done }}</div><div class="gt-stat-sub">验收通过并写入商品</div>
        </button>
        <button class="gt-stat clickable" :class="{ active: status === '已回退' }" @click="setStatus('已回退')">
          <span class="gt-stat-label"><i class="gt-stat-dot danger"></i>已回退</span>
          <div class="gt-stat-num">{{ stats.rolledBack }}</div><div class="gt-stat-sub">整批回退可重新治理</div>
        </button>
        <button class="gt-stat clickable" :class="{ active: status === '已终止' }" @click="setStatus('已终止')">
          <span class="gt-stat-label"><i class="gt-stat-dot"></i>已终止</span>
          <div class="gt-stat-num">{{ stats.terminated }}</div><div class="gt-stat-sub">人工终止的批次</div>
        </button>
      </div>

      <div class="gt-filter">
        <input class="gt-input wide" v-model="q" placeholder="搜索批次号 / 批次名称 / 商品范围 / 规则版本" @keydown.enter="doSearch">
        <button class="ui-btn ui-btn-default ui-btn-sm" @click="doSearch">搜索</button>
        <span class="gt-sub">单批次上限 50,000 件 · 默认执行窗口 22:00-06:00 · 规则模板默认 TPL-R41</span>
      </div>

      <div class="gt-table-wrap">
        <table class="gt-table">
          <thead>
            <tr>
              <th>批次号</th>
              <th>批次名称</th>
              <th>商品范围</th>
              <th>治理维度</th>
              <th>纳入 / 已处理</th>
              <th>规则版本</th>
              <th>执行窗口</th>
              <th>状态</th>
              <th style="width:190px">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="t in items" :key="t.id">
              <td class="gt-code">{{ t.id }}</td>
              <td>
                <div class="gt-cell-main">{{ t.name }}</div>
                <div class="gt-cell-sub">{{ t.priority }} · 抽样 {{ t.sampleRate }}% · {{ t.createdAt }}</div>
              </td>
              <td>{{ t.scopeLabel }}</td>
              <td>
                <span v-for="d in t.dimensionLabels" :key="d" class="gt-pill info" style="margin:0 4px 2px 0">{{ d }}</span>
              </td>
              <td>
                <div>{{ t.total.toLocaleString() }} / {{ t.processed.toLocaleString() }}</div>
                <div class="gt-cell-sub">断点 {{ t.progress }}%</div>
              </td>
              <td class="gt-code">{{ t.ruleVersion }}</td>
              <td>{{ t.window }}</td>
              <td><span class="gt-pill" :class="statusClass(t.status)"><i></i>{{ t.status }}</span></td>
              <td>
                <div class="gt-actions">
                  <button v-if="t.status === '待执行'" class="gt-link-btn" :disabled="busyId === t.id" @click="runTask(t)">{{ busyId === t.id ? '执行中…' : '开始执行' }}</button>
                  <button v-if="t.status === '待验收'" class="gt-link-btn" @click="openSample(t.id)">抽样验收</button>
                  <button class="gt-link-btn" @click="openDetail(t.id)">结果</button>
                  <button v-if="t.status === '待执行'" class="gt-link-btn danger" :disabled="busyId === t.id" @click="terminateTask(t)">终止</button>
                  <button v-if="t.status === '待验收'" class="gt-link-btn danger" @click="openSample(t.id)">整批回退</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
        <div v-if="!loading && !items.length" class="gt-empty">
          {{ error || '暂无治理批次。点击右上角「新建商品治理」创建第一个批次。' }}
        </div>
      </div>

      <div v-if="pageMeta.pages > 1" class="gt-pager">
        <span>共 {{ pageMeta.total }} 个批次</span>
        <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="page <= 1" @click="goPage(page - 1)">上一页</button>
        <span>{{ page }} / {{ pageMeta.pages }}</span>
        <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="page >= pageMeta.pages" @click="goPage(page + 1)">下一页</button>
      </div>
    </div>

    <!-- 新建批次弹窗 -->
    <div v-if="showNew" class="gt-modal-mask" @click.self="showNew = false">
      <div class="gt-modal">
        <div class="gt-modal-head">
          <div><b>新建商品治理</b><span class="gt-sub"> · 创建治理批次，创建后需点击「开始执行」生成候选</span></div>
          <button class="ui-btn ui-btn-default ui-btn-sm" @click="showNew = false">关闭</button>
        </div>
        <div class="gt-modal-body">
          <div class="gt-form-row">
            <label>批次名称</label>
            <div class="gt-field"><input class="gt-input wide" v-model="form.name" placeholder="例如：12月手机类目属性补全批次"></div>
          </div>
          <div class="gt-form-row">
            <label>执行时间窗</label>
            <div class="gt-field">
              <input class="gt-input" v-model="form.window" placeholder="22:00-06:00" style="width:170px">
              <span class="gt-sub">避开业务高峰，默认 22:00-06:00</span>
            </div>
          </div>
          <div class="gt-form-row">
            <label>商品范围</label>
            <div class="gt-field">
              <select class="gt-select" v-model="form.scopeType">
                <option value="all">全部商品库</option>
                <option value="category">按原类目筛选</option>
                <option value="ids">指定商品编码</option>
              </select>
              <input v-if="form.scopeType === 'category'" class="gt-input" v-model="form.categoryFilter" placeholder="输入类目关键词，如：手机通讯">
              <textarea v-if="form.scopeType === 'ids'" class="gt-input" v-model="form.idsText" rows="2"
                style="height:auto;width:100%;padding:6px 10px" placeholder="商品编码，用逗号或换行分隔"></textarea>
              <span class="gt-sub">预计纳入：{{ estimateTotal }} 件（实际以创建时排除未完成批次后的数量为准）</span>
            </div>
          </div>
          <div class="gt-form-row">
            <label>标准类目</label>
            <div class="gt-field"><span class="gt-sub">属性与类目推荐依据本体标准库；当前本体品类数：{{ ontologyCount }}（可在单品治理中查看类目推荐）</span></div>
          </div>
          <div class="gt-form-row">
            <label>规则模板版本</label>
            <div class="gt-field">
              <input class="gt-input" v-model="form.ruleVersion" style="width:140px">
              <select class="gt-select" v-model="form.priority" style="width:100px">
                <option value="P1">P1 高优</option><option value="P2">P2 普通</option><option value="P3">P3 低优</option>
              </select>
            </div>
          </div>
          <div class="gt-form-row">
            <label>抽样比例</label>
            <div class="gt-field">
              <input class="gt-input num" type="number" min="1" max="100" v-model.number="form.sampleRate">
              <span class="gt-sub">%（从产生候选的商品中抽样，初始判定为合格，可逐条改为不合格）</span>
            </div>
          </div>
          <div class="gt-form-row">
            <label>治理维度</label>
            <div class="gt-field">
              <label class="gt-check"><input type="checkbox" value="category" v-model="form.dimensions">类目重挂</label>
              <label class="gt-check"><input type="checkbox" value="attribute" v-model="form.dimensions">属性提取回填</label>
              <label class="gt-check"><input type="checkbox" value="title" v-model="form.dimensions">标题治理</label>
            </div>
          </div>
          <div v-if="newErr" class="gt-error">{{ newErr }}</div>
        </div>
        <div class="gt-modal-foot">
          <button class="ui-btn ui-btn-default ui-btn-sm" @click="showNew = false">取消</button>
          <button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="creating" @click="submitNew">{{ creating ? '创建中…' : '创建批次' }}</button>
        </div>
      </div>
    </div>

    <!-- 抽样验收弹窗 -->
    <div v-if="sampling" class="gt-modal-mask" @click.self="sampling = null">
      <div class="gt-modal">
        <div class="gt-modal-head">
          <div>
            <b>抽样验收 · {{ sampling.id }}</b>
            <span class="gt-sub"> · {{ sampling.name }} · 样本 {{ sampleRateInfo.total }} 件</span>
          </div>
          <button class="ui-btn ui-btn-default ui-btn-sm" @click="sampling = null">关闭</button>
        </div>
        <div class="gt-modal-body">
          <div class="gt-note" style="margin-bottom:10px">
            <b>验收规则：</b>抽样合格率 ≥ 95% 才可「验收通过并落库」；低于 95% 需继续判定，或整批回退。候选默认不自动生效，类目/标题落库时保留原始值，回退可整批恢复快照。
          </div>
          <div class="gt-stats" style="margin-top:0">
            <div class="gt-stat"><span class="gt-stat-label">样本总数</span><div class="gt-stat-num">{{ sampleRateInfo.total }}</div></div>
            <div class="gt-stat"><span class="gt-stat-label"><i class="gt-stat-dot ok"></i>合格</span><div class="gt-stat-num">{{ sampleRateInfo.qualified }}</div></div>
            <div class="gt-stat"><span class="gt-stat-label"><i class="gt-stat-dot danger"></i>不合格</span><div class="gt-stat-num">{{ sampleRateInfo.unqualified }}</div></div>
            <div class="gt-stat"><span class="gt-stat-label"><i class="gt-stat-dot" :class="sampleRateInfo.passable ? 'ok' : 'warn'"></i>当前合格率</span>
              <div class="gt-stat-num">{{ (sampleRateInfo.passRate * 100).toFixed(1) }}%</div>
              <div class="gt-stat-sub">达标线 95% · {{ sampleRateInfo.passable ? '可落库' : '未达标' }}</div>
            </div>
          </div>

          <div v-if="!sampling.sample.length" class="gt-empty">
            本批次范围内没有产生需要验收的候选变更（可能本体标准库为空或商品均已符合标准）。仍可直接验收落库（0 条变更）。
          </div>
          <div v-else class="gt-table-wrap" style="max-height:44vh">
            <table class="gt-table">
              <thead>
                <tr><th>商品</th><th>标准类目</th><th>涉及维度</th><th>系统结论</th><th>人工判定</th><th>说明</th></tr>
              </thead>
              <tbody>
                <tr v-for="s in sampling.sample" :key="s.id">
                  <td><div class="gt-cell-main">{{ s.name || s.id }}</div><div class="gt-code">{{ s.id }}</div></td>
                  <td class="gt-cell-muted">{{ s.category || '—' }}</td>
                  <td><span v-for="d in (s.dimensions || [])" :key="d" class="gt-pill info" style="margin-right:4px">{{ d }}</span></td>
                  <td><span class="gt-pill ok"><i></i>{{ s.system || '通过' }}</span></td>
                  <td>
                    <div class="gt-actions">
                      <button class="ui-btn ui-btn-sm" :class="s.conclusion === '合格' ? 'ui-btn-primary' : 'ui-btn-default'" :disabled="judgingKey === s.id" @click="judge(s, '合格')">合格</button>
                      <button class="ui-btn ui-btn-sm" :class="s.conclusion === '不合格' ? 'ui-btn-primary' : 'ui-btn-default'" :disabled="judgingKey === s.id" @click="judge(s, '不合格')">不合格</button>
                    </div>
                  </td>
                  <td><input class="gt-input" style="width:130px" v-model="s.note" placeholder="判定说明" @change="saveNote(s)"></td>
                </tr>
              </tbody>
            </table>
          </div>

          <div style="margin-top:12px" class="gt-form-row">
            <label>回退原因</label>
            <div class="gt-field"><input class="gt-input wide" v-model="rollbackReason" placeholder="整批回退原因（可选）"></div>
          </div>
          <div v-if="sampleErr" class="gt-error">{{ sampleErr }}</div>
        </div>
        <div class="gt-modal-foot">
          <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="acting" @click="terminateFromSample">终止批次</button>
          <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="acting" @click="rollbackFromSample">整批回退</button>
          <button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="acting || !sampleRateInfo.passable" @click="acceptFromSample">{{ acting ? '处理中…' : '验收通过并落库' }}</button>
        </div>
      </div>
    </div>

    <!-- 批次结果详情 -->
    <div v-if="detail" class="gt-modal-mask" @click.self="detail = null">
      <div class="gt-modal">
        <div class="gt-modal-head">
          <div><b>{{ detail.id }} · {{ detail.name }}</b><span class="gt-sub"> · {{ detail.status }}</span></div>
          <button class="ui-btn ui-btn-default ui-btn-sm" @click="detail = null">关闭</button>
        </div>
        <div class="gt-modal-body">
          <div class="gt-note" style="margin-bottom:10px">
            商品范围：<b>{{ detail.scopeLabel }}</b> · 纳入 <b>{{ detail.total }}</b> 件 · 已处理 <b>{{ detail.processed }}</b> 件 · 规则模板 <b>{{ detail.ruleVersion }}</b> · 执行窗口 <b>{{ detail.window }}</b>
            <template v-if="detail.executedAt"><br>执行时间：{{ detail.executedAt }}</template>
            <template v-if="detail.acceptedAt"> · 落库时间：{{ detail.acceptedAt }}</template>
            <template v-if="detail.rollbackReason"><br>回退原因：{{ detail.rollbackReason }}</template>
            <template v-if="detail.terminationReason"><br>终止原因：{{ detail.terminationReason }}</template>
          </div>

          <div v-if="detail.resultSummary" class="gt-note" style="margin-bottom:10px">
            <b>落库结果：</b>更新商品 {{ detail.resultSummary.updatedProducts }} 件（类目 {{ detail.resultSummary.categoryUpdated }}、属性 {{ detail.resultSummary.attributesFilled }}、标题 {{ detail.resultSummary.titlesUpdated }}），抽样合格率 {{ (detail.resultSummary.samplePassRate * 100).toFixed(1) }}%。
          </div>

          <template v-if="detail.results">
            <div class="gt-stats" style="margin-top:0">
              <div class="gt-stat"><span class="gt-stat-label"><i class="gt-stat-dot ok"></i>类目 · 自动采纳</span><div class="gt-stat-num">{{ detail.proposalCounts.categoryAuto }}</div></div>
              <div class="gt-stat"><span class="gt-stat-label"><i class="gt-stat-dot warn"></i>类目 · 待确认</span><div class="gt-stat-num">{{ detail.proposalCounts.categoryPending }}</div></div>
              <div class="gt-stat"><span class="gt-stat-label"><i class="gt-stat-dot primary"></i>属性候选</span><div class="gt-stat-num">{{ detail.proposalCounts.attribute }}</div></div>
              <div class="gt-stat"><span class="gt-stat-label"><i class="gt-stat-dot primary"></i>标题候选</span><div class="gt-stat-num">{{ detail.proposalCounts.title }}</div></div>
            </div>
            <div class="gt-filter" style="margin-top:8px">
              <button class="ui-btn ui-btn-sm" :class="resultTab === 'category' ? 'ui-btn-primary' : 'ui-btn-default'" @click="resultTab = 'category'">类目候选</button>
              <button class="ui-btn ui-btn-sm" :class="resultTab === 'attribute' ? 'ui-btn-primary' : 'ui-btn-default'" @click="resultTab = 'attribute'">属性候选</button>
              <button class="ui-btn ui-btn-sm" :class="resultTab === 'title' ? 'ui-btn-primary' : 'ui-btn-default'" @click="resultTab = 'title'">标题候选</button>
              <span class="gt-sub">列表仅展示前 20 条，落库时按全部候选执行</span>
            </div>

            <div v-if="resultTab === 'category'" class="gt-table-wrap">
              <table v-if="detail.results.category.auto.length || detail.results.category.pending.length" class="gt-table">
                <thead><tr><th>商品</th><th>原类目</th><th>目标类目</th><th>置信度</th><th>处理方式</th><th>依据</th></tr></thead>
                <tbody>
                  <tr v-for="r in catPreview" :key="r.id + r.toCode">
                    <td><div class="gt-cell-main">{{ r.name }}</div><div class="gt-code">{{ r.id }}</div></td>
                    <td class="gt-cell-muted">{{ r.fromPath || r.fromCategory }}</td>
                    <td>{{ r.toPath }}</td>
                    <td class="gt-code">{{ Math.round((r.confidence || 0) * 100) }}%</td>
                    <td><span class="gt-pill" :class="r.bucket === 'auto' ? 'ok' : 'warn'"><i></i>{{ r.decision }}</span></td>
                    <td class="gt-cell-muted">{{ r.reason }}</td>
                  </tr>
                </tbody>
              </table>
              <div v-else class="gt-empty">本批次没有类目候选（可先在「类目专项治理」或单品治理中处理）。</div>
            </div>
            <div v-else-if="resultTab === 'attribute'" class="gt-table-wrap">
              <table v-if="detail.results.attribute.items.length" class="gt-table">
                <thead><tr><th>商品</th><th>属性名</th><th>原始值</th><th>标准值</th><th>处理路数</th><th>来源</th><th>置信度</th></tr></thead>
                <tbody>
                  <tr v-for="(r, i) in detail.results.attribute.items.slice(0, 20)" :key="r.id + r.attrName + i">
                    <td><div class="gt-cell-main">{{ r.name }}</div><div class="gt-code">{{ r.id }}</div></td>
                    <td>{{ r.attrName }}</td><td class="gt-cell-muted">{{ r.rawValue }}</td>
                    <td>{{ r.standardValue }}</td><td>{{ r.route }}</td><td>{{ r.source }}</td>
                    <td class="gt-code">{{ Math.round((r.confidence || 0) * 100) }}%</td>
                  </tr>
                </tbody>
              </table>
              <div v-else class="gt-empty">本批次没有属性补全候选（需商品先挂载本体类目后再按属性标准提取）。</div>
            </div>
            <div v-else class="gt-table-wrap">
              <table v-if="detail.results.title.items.length" class="gt-table">
                <thead><tr><th>商品</th><th>原始标题</th><th>候选标题</th><th>自检</th><th>依据</th></tr></thead>
                <tbody>
                  <tr v-for="r in detail.results.title.items.slice(0, 20)" :key="r.id">
                    <td><div class="gt-cell-main">{{ r.name }}</div><div class="gt-code">{{ r.id }}</div></td>
                    <td class="gt-cell-muted">{{ r.originalTitle }}</td><td>{{ r.candidate }}</td>
                    <td><span class="gt-pill ok"><i></i>{{ r.selfCheck }}</span></td>
                    <td class="gt-cell-sub">{{ r.reason }}</td>
                  </tr>
                </tbody>
              </table>
              <div v-else class="gt-empty">本批次没有标题候选。</div>
            </div>
          </template>
          <div v-else class="gt-empty">该批次尚未执行，暂无结果。</div>

          <div v-if="detail.logs && detail.logs.length" style="margin-top:12px">
            <div class="gt-title" style="font-size:var(--font-size-sm);margin-bottom:4px">执行日志</div>
            <div class="gt-log">
              <div v-for="(l, i) in detail.logs" :key="i">· {{ l.at }}　{{ l.text }}</div>
            </div>
          </div>

          <div v-if="detail.status === '已落库'" class="gt-form-row" style="margin-top:12px">
            <label>回退原因</label>
            <div class="gt-field">
              <input class="gt-input wide" v-model="detailRollbackReason" placeholder="人工回退原因（可选）">
              <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="busyId === detail.id" @click="rollbackFromDetail">整批回退</button>
            </div>
          </div>
          <div v-if="detailErr" class="gt-error">{{ detailErr }}</div>
        </div>
        <div class="gt-modal-foot">
          <button class="ui-btn ui-btn-default ui-btn-sm" @click="detail = null">关闭</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { store, showToast } from '../store'
import { api } from '../api'

const emit = defineEmits(['updated'])

const items = ref([])
const stats = ref({ total: 0, pending: 0, running: 0, accepting: 0, done: 0, terminated: 0, rolledBack: 0 })
const pageMeta = ref({ page: 1, pages: 1, total: 0 })
const page = ref(1)
const q = ref('')
const status = ref('all')
const loading = ref(false)
const error = ref('')
const busyId = ref('')

function statusClass(s) {
  if (s === '已落库') return 'ok'
  if (s === '待验收') return 'warn'
  if (s === '已回退') return 'danger'
  return 'muted'
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const d = await api.govTasks({ status: status.value, q: q.value.trim(), page: page.value, size: 10 })
    items.value = d.items || []
    stats.value = d.stats || stats.value
    pageMeta.value = d.page || pageMeta.value
    emit('updated')
  } catch (e) {
    items.value = []
    error.value = '治理任务加载失败：' + e.message
  } finally {
    loading.value = false
  }
}
function setStatus(s) { status.value = s; page.value = 1; load() }
function doSearch() { page.value = 1; load() }
function goPage(p) { page.value = p; load() }

// ---- 新建批次 ----
const showNew = ref(false)
const creating = ref(false)
const newErr = ref('')
const estimateTotal = ref(0)
const ontologyCount = ref(0)
const form = reactive({
  name: '', window: '22:00-06:00', scopeType: 'all', categoryFilter: '', idsText: '',
  ruleVersion: 'TPL-R41', priority: 'P2', sampleRate: 5,
  dimensions: ['category', 'attribute', 'title']
})
async function openNew() {
  newErr.value = ''
  form.name = ''
  form.window = '22:00-06:00'
  form.scopeType = 'all'
  form.categoryFilter = ''
  form.idsText = ''
  form.ruleVersion = 'TPL-R41'
  form.priority = 'P2'
  form.sampleRate = 5
  form.dimensions = ['category', 'attribute', 'title']
  showNew.value = true
  try {
    const s = await api.governanceStats('')
    estimateTotal.value = s.total || 0
  } catch (e) { estimateTotal.value = 0 }
  try {
    const c = await api.productCategories('', 1)
    ontologyCount.value = c.total || 0
  } catch (e) { ontologyCount.value = 0 }
}
function requireToken() {
  if (!store.token.trim()) {
    showToast('请先在右上角填写管理口令', 'err')
    return ''
  }
  return store.token.trim()
}
async function submitNew() {
  const token = requireToken()
  if (!token) return
  newErr.value = ''
  if (!form.dimensions.length) { newErr.value = '至少选择一个治理维度'; return }
  const payload = {
    name: form.name.trim(), window: form.window.trim(), scopeType: form.scopeType,
    categoryFilter: form.categoryFilter.trim(), ruleVersion: form.ruleVersion.trim(),
    priority: form.priority, sampleRate: Number(form.sampleRate) || 5,
    dimensions: [...form.dimensions]
  }
  if (form.scopeType === 'ids') {
    payload.ids = form.idsText.split(/[\s,，\n]+/).map(s => s.trim()).filter(Boolean)
    if (!payload.ids.length) { newErr.value = '请输入至少一个商品编码'; return }
  }
  creating.value = true
  try {
    const res = await api.govTaskCreate(payload, token)
    if (!res.ok) {
      if (res.status === 401) { showToast('管理口令不正确，请重新填写右上角口令', 'err'); return }
      newErr.value = res.data.error || ('创建失败（HTTP ' + res.status + '）')
      return
    }
    showToast('已创建批次 ' + res.data.task.id + '，纳入 ' + res.data.task.total + ' 件商品', 'ok')
    showNew.value = false
    page.value = 1
    await load()
  } catch (e) {
    newErr.value = '创建失败：' + e.message
  } finally {
    creating.value = false
  }
}

// ---- 一键治理：按默认配置创建并执行批次（全部商品/三类维度/抽样5%） ----
async function quickGovern() {
  const token = requireToken()
  if (!token) return false
  const now = new Date()
  const name = '一键治理-' + (now.getMonth() + 1) + '月' + now.getDate() + '日'
  try {
    const created = await api.govTaskCreate({
      name, window: '22:00-06:00', scopeType: 'all', ruleVersion: 'TPL-R41',
      priority: 'P2', sampleRate: 5, dimensions: ['category', 'attribute', 'title']
    }, token)
    if (!created.ok) { showToast(created.data.error || '一键治理失败：创建批次失败', 'err'); return false }
    const tid = created.data.task.id
    const ran = await api.govTaskRun(tid, token)
    if (!ran.ok) { showToast(ran.data.error || '一键治理失败：执行批次失败', 'err'); await load(); return false }
    await load()
    sampling.value = ran.data.task
    rollbackReason.value = ''
    sampleErr.value = ''
    showToast('已创建并执行批次 ' + tid + '，请抽样验收后落库', 'ok')
    return true
  } catch (e) {
    showToast('一键治理失败：' + e.message, 'err')
    return false
  }
}

// ---- 执行 / 终止 ----
async function runTask(t) {
  const token = requireToken()
  if (!token) return
  busyId.value = t.id
  try {
    const res = await api.govTaskRun(t.id, token)
    if (!res.ok) { showToast(res.data.error || '执行失败', 'err'); return }
    showToast('批次 ' + t.id + ' 执行完成，进入待验收', 'ok')
    await load()
    sampling.value = res.data.task
    rollbackReason.value = ''
    sampleErr.value = ''
  } catch (e) {
    showToast('执行失败：' + e.message, 'err')
  } finally {
    busyId.value = ''
  }
}
async function terminateTask(t) {
  const token = requireToken()
  if (!token) return
  busyId.value = t.id
  try {
    const res = await api.govTaskTerminate(t.id, '人工终止', token)
    if (!res.ok) { showToast(res.data.error || '终止失败', 'err'); return }
    showToast('批次已终止', 'ok')
    await load()
  } finally { busyId.value = '' }
}

// ---- 抽样验收 ----
const sampling = ref(null)
const sampleErr = ref('')
const rollbackReason = ref('')
const acting = ref(false)
const judgingKey = ref('')
const sampleRateInfo = computed(() => {
  const list = sampling.value ? (sampling.value.sample || []) : []
  const total = list.length
  const qualified = list.filter(s => s.conclusion === '合格').length
  const unjudged = list.filter(s => s.conclusion !== '合格' && s.conclusion !== '不合格').length
  const rate = total === 0 ? 1 : qualified / total
  return {
    total, qualified, unqualified: total - qualified - unjudged, unjudged,
    passRate: rate, passable: total === 0 || (unjudged === 0 && rate >= 0.95)
  }
})
async function openSample(id) {
  sampleErr.value = ''
  rollbackReason.value = ''
  try {
    const d = await api.govTask(id)
    if (!d.ok) { showToast(d.error || '加载失败', 'err'); return }
    sampling.value = d.task
  } catch (e) { showToast('加载失败：' + e.message, 'err') }
}
async function judge(s, conclusion) {
  const token = requireToken()
  if (!token) return
  judgingKey.value = s.id
  sampleErr.value = ''
  try {
    const res = await api.govTaskJudge(sampling.value.id, s.id, conclusion, s.note || '', token)
    if (!res.ok) { sampleErr.value = res.data.error || '判定失败'; return }
    sampling.value = res.data.task
  } catch (e) { sampleErr.value = '判定失败：' + e.message }
  finally { judgingKey.value = '' }
}
function saveNote(s) {
  if (s.conclusion !== '合格' && s.conclusion !== '不合格') return
  judge(s, s.conclusion)
}
async function acceptFromSample() {
  const token = requireToken()
  if (!token) return
  acting.value = true
  sampleErr.value = ''
  try {
    const res = await api.govTaskAccept(sampling.value.id, token)
    if (!res.ok) { sampleErr.value = res.data.error || '验收失败'; return }
    showToast('验收通过，已落库', 'ok')
    sampling.value = null
    await load()
  } catch (e) { sampleErr.value = '验收失败：' + e.message }
  finally { acting.value = false }
}
async function rollbackFromSample() {
  const token = requireToken()
  if (!token) return
  acting.value = true
  sampleErr.value = ''
  try {
    const res = await api.govTaskRollback(sampling.value.id, rollbackReason.value.trim() || '整批回退', token)
    if (!res.ok) { sampleErr.value = res.data.error || '回退失败'; return }
    showToast('批次已整批回退', 'ok')
    sampling.value = null
    await load()
  } catch (e) { sampleErr.value = '回退失败：' + e.message }
  finally { acting.value = false }
}
async function terminateFromSample() {
  const token = requireToken()
  if (!token) return
  acting.value = true
  sampleErr.value = ''
  try {
    const res = await api.govTaskTerminate(sampling.value.id, '抽样阶段人工终止', token)
    if (!res.ok) { sampleErr.value = res.data.error || '终止失败'; return }
    showToast('批次已终止', 'ok')
    sampling.value = null
    await load()
  } catch (e) { sampleErr.value = '终止失败：' + e.message }
  finally { acting.value = false }
}

// ---- 结果详情 ----
const detail = ref(null)
const detailErr = ref('')
const resultTab = ref('title')
const detailRollbackReason = ref('')
const catPreview = computed(() => {
  if (!detail.value || !detail.value.results) return []
  const c = detail.value.results.category || { auto: [], pending: [] }
  return [...(c.auto || []), ...(c.pending || [])].slice(0, 20)
})
async function openDetail(id) {
  detailErr.value = ''
  detailRollbackReason.value = ''
  try {
    const d = await api.govTask(id)
    if (!d.ok) { showToast(d.error || '加载失败', 'err'); return }
    detail.value = d.task
    const res = d.task.results || {}
    const counts = d.task.proposalCounts || {}
    if ((counts.categoryAuto || 0) > 0) resultTab.value = 'category'
    else if ((counts.title || 0) >= (counts.attribute || 0) && (counts.title || 0) > 0) resultTab.value = 'title'
    else if ((counts.attribute || 0) > 0) resultTab.value = 'attribute'
    else if ((counts.categoryPending || 0) > 0) resultTab.value = 'category'
    else resultTab.value = 'title'
  } catch (e) { showToast('加载失败：' + e.message, 'err') }
}
async function rollbackFromDetail() {
  const token = requireToken()
  if (!token) return
  busyId.value = detail.value.id
  detailErr.value = ''
  try {
    const res = await api.govTaskRollback(detail.value.id, detailRollbackReason.value.trim() || '人工回退', token)
    if (!res.ok) { detailErr.value = res.data.error || '回退失败'; return }
    detail.value = res.data.task
    showToast('已整批回退，恢复 ' + res.data.restored + ' 件商品', 'ok')
    await load()
  } catch (e) { detailErr.value = '回退失败：' + e.message }
  finally { busyId.value = '' }
}

defineExpose({ load, quickGovern, openSample, openNew })
onMounted(load)
</script>