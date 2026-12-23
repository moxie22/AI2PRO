<template>
  <section class="view" id="view-conversations">
    <div class="cv-wrap">
      <ActionBar back back-label="返回客服配置" back-view="service" title="对话管理" />

      <div class="cv-card cv-filter-card">
        <div class="cv-card-head"><h4 class="cv-card-title">筛选条件</h4></div>
        <div class="cv-filter">
          <input v-model="f.start" type="date" title="开始日期">
          <input v-model="f.end" type="date" title="结束日期">
          <input v-model="f.visitor_id" placeholder="访客 ID">
          <input v-model="f.session_id" placeholder="会话 ID">
          <select v-model="f.scene"><option value="">全部场景</option><option value="chitchat">闲聊</option><option value="query">业务查询</option><option value="clarify">澄清</option></select>
          <select v-model="f.intent"><option value="">全部意图</option><option value="chitchat">闲聊</option><option value="product_query">商品查询</option><option value="knowledge_query">知识查询</option><option value="clarify">澄清</option></select>
          <input v-model="f.q" placeholder="关键词">
          <button class="ui-btn ui-btn-secondary ui-btn-sm" :disabled="loading" @click="load(1)">查询</button>
          <button class="ui-btn ui-btn-other ui-btn-sm" :disabled="loading" @click="reset">重置</button>
        </div>
      </div>

      <div v-if="data.available === false" class="cv-unavailable">MySQL 不可用，无法读取对话记录。请检查数据库服务。</div>

      <div class="cv-card cv-table-card">
        <div class="cv-card-head"><h4 class="cv-card-title">对话记录</h4></div>
        <div class="cv-table-scroll">
      <table class="ui-table cv-table">
        <thead><tr><th>提问时间</th><th>访客 ID</th><th>会话 ID</th><th>场景</th><th>意图</th><th>用户输入</th><th>回复摘要</th><th>置信度</th><th>耗时</th><th></th></tr></thead>
        <tbody>
          <template v-for="row in data.items" :key="row.id">
            <tr class="cv-row" @click="toggle(row.id)">
              <td class="mono">{{ fmtTime(row.created_at) }}</td>
              <td class="mono">{{ short(row.visitor_id) }}</td>
              <td class="mono">{{ short(row.session_id) }}</td>
              <td><span class="tag">{{ sceneName(row.route_scene) }}</span></td>
              <td>{{ row.intent || '—' }}</td>
              <td class="ellip">{{ row.raw_input || '—' }}</td>
              <td class="ellip">{{ row.reply || '—' }}</td>
              <td class="mono">{{ row.intent_confidence != null ? Number(row.intent_confidence).toFixed(2) : '—' }}</td>
              <td class="mono">{{ row.total_ms }}ms</td>
              <td><button class="mini">{{ openId === row.id ? '收起' : '详情' }}</button></td>
            </tr>
            <tr v-if="openId === row.id" class="cv-detail-row"><td colspan="10">
              <div v-if="detail.loading" class="cv-loading">加载中…</div>
              <div v-else-if="detail.trace" class="chain-flow">
                <div class="chain-step">
                  <div class="step-rail"><span class="step-dot">1</span></div>
                  <div class="step-body">
                    <b>用户输入</b>
                    <div class="kv"><span>输入方式</span><em>{{ sourceName(detail.trace.input.source) }}</em></div>
                    <div class="quote">{{ detail.trace.input.raw }}</div>
                    <div v-if="detail.trace.input.normalized && detail.trace.input.normalized !== detail.trace.input.raw" class="kv"><span>归一化后</span><em>{{ detail.trace.input.normalized }}</em></div>
                  </div>
                </div>
                <div class="chain-step">
                  <div class="step-rail"><span class="step-dot">2</span></div>
                  <div class="step-body">
                    <b>预处理</b>
                    <template v-if="(detail.trace.preprocess || []).length">
                      <div v-for="(r,i) in detail.trace.preprocess" :key="'p'+i" class="kv"><span>{{ ruleName(r.type) }}</span><em>{{ r.from || r.rule }} → {{ r.to || r.replacement }}</em></div>
                    </template>
                    <div v-else class="muted">无纠错命中，原文直接进入识别</div>
                  </div>
                </div>
                <div class="chain-step">
                  <div class="step-rail"><span class="step-dot">3</span></div>
                  <div class="step-body">
                    <b>意图识别</b>
                    <div class="kv"><span>命中意图</span><em class="hl">{{ intentName(detail.trace.recognize.intent) }}</em></div>
                    <div class="kv"><span>置信度</span><em>{{ conf(detail.trace.recognize.confidence) }}</em></div>
                    <div class="bar"><i :style="{ width: confPct(detail.trace.recognize.confidence) }"></i></div>
                  </div>
                </div>
                <div class="chain-step">
                  <div class="step-rail"><span class="step-dot">4</span></div>
                  <div class="step-body">
                    <b>识别信息点</b>
                    <div class="sub-title">业务实体</div>
                    <div v-if="(detail.trace.recognize.entities || []).length" class="tags">
                      <span v-for="(e,i) in detail.trace.recognize.entities" :key="'e'+i" class="tag">{{ e.type }}: {{ e.value }}</span>
                    </div>
                    <div v-else class="muted">未识别到业务实体</div>
                    <div class="sub-title">通用命名实体（NER）</div>
                    <div v-if="(detail.trace.recognize.ner || []).length" class="tags">
                      <span v-for="(n,i) in detail.trace.recognize.ner" :key="'n'+i" class="tag tag-alt">{{ n.type }}: {{ n.value }}</span>
                    </div>
                    <div v-else class="muted">未识别到命名实体</div>
                  </div>
                </div>
                <div class="chain-step">
                  <div class="step-rail"><span class="step-dot">5</span></div>
                  <div class="step-body">
                    <b>路由</b>
                    <div class="kv"><span>路由场景</span><em class="hl">{{ sceneName(detail.trace.route.scene) }}</em></div>
                    <div class="kv"><span>判定理由</span><em>{{ detail.trace.route.reason || '—' }}</em></div>
                  </div>
                </div>
                <div class="chain-step">
                  <div class="step-rail"><span class="step-dot">6</span></div>
                  <div class="step-body">
                    <b>场景执行</b>
                    <div class="sub-title">场景参数</div>
                    <div v-for="(v,k) in (detail.trace.execution.scene_params || {})" :key="k" class="kv"><span>{{ k }}</span><em>{{ v }}</em></div>
                    <div class="sub-title">RAG / 知识命中</div>
                    <div v-if="(detail.trace.execution.rag_hits || []).length">
                      <div v-for="(h,i) in detail.trace.execution.rag_hits" :key="'r'+i" class="hit">{{ h.title || h.question || h.content }} <small>{{ h.source || '' }}</small></div>
                    </div>
                    <div v-else class="muted">本轮未检索知识库</div>
                    <div class="sub-title">工具调用</div>
                    <div v-if="(detail.trace.execution.tool_calls || []).length">
                      <div v-for="(t,i) in detail.trace.execution.tool_calls" :key="'t'+i" class="hit">{{ t.name || t.tool }} <small>{{ pretty(t.args || t.arguments || '') }}</small></div>
                    </div>
                    <div v-else class="muted">无工具调用</div>
                  </div>
                </div>
                <div class="chain-step">
                  <div class="step-rail"><span class="step-dot">7</span></div>
                  <div class="step-body">
                    <b>回复输出</b>
                    <div class="quote">{{ detail.trace.reply.text }}</div>
                    <div v-if="(detail.trace.reply.options || []).length" class="tags">
                      <span v-for="(o,i) in detail.trace.reply.options" :key="'o'+i" class="tag">{{ o.label }}</span>
                    </div>
                    <div class="kv"><span>选中项</span><em>{{ detail.trace.reply.selected_option || '—' }}</em></div>
                    <div class="kv"><span>耗时</span><em>{{ detail.trace.reply.total_ms }}ms</em></div>
                    <details class="chain-trace"><summary>模型调用明细</summary><pre>{{ pretty(detail.trace.reply.trace) }}</pre></details>
                  </div>
                </div>
              </div>
            </td></tr>
          </template>
          <tr v-if="loading"><td colspan="10" class="cv-empty">加载中…</td></tr>
          <tr v-else-if="!data.items.length"><td colspan="10" class="cv-empty">暂无对话记录</td></tr>
        </tbody>
      </table>
        </div>
      </div>
      <Pager :page="data.page" :pages="Math.max(1, data.pages)" :total="data.total" :size="data.size"
        @page="load" @size="onSize" />
    </div>
  </section>
</template>

<script setup>
import { reactive, ref, onMounted } from 'vue'
import { api } from '../../api'
import Pager from '../../components/Pager.vue'
import ActionBar from '../../components/dash/ActionBar.vue'

const f = reactive({ start: '', end: '', visitor_id: '', session_id: '', scene: '', intent: '', q: '', page: 1, size: 10 })
const data = reactive({ available: true, items: [], total: 0, page: 1, size: 10, pages: 0 })
const openId = ref(null)
const detail = reactive({ loading: false, trace: null })
const loading = ref(false)
let reqSeq = 0

async function load(page) {
  f.page = page || 1
  const seq = ++reqSeq
  loading.value = true
  try {
    const params = new URLSearchParams()
    Object.keys(f).forEach(k => { if (f[k] !== '' && f[k] != null) params.set(k, f[k]) })
    const res = await api.conversations(params.toString())
    if (seq !== reqSeq) return
    Object.assign(data, res)
  } catch (e) {
    if (seq === reqSeq) data.available = false
  } finally {
    if (seq === reqSeq) loading.value = false
  }
}
function onSize(sz) { f.size = sz; load(1) }
function reset() {
  Object.assign(f, { start: '', end: '', visitor_id: '', session_id: '', scene: '', intent: '', q: '', page: 1 })
  load(1)
}
async function toggle(id) {
  if (openId.value === id) { openId.value = null; return }
  openId.value = id
  detail.loading = true
  detail.trace = null
  try {
    const res = await api.conversationDetail(id)
    detail.trace = res.trace || null
  } finally {
    detail.loading = false
  }
}
function sceneName(s) { return ({ chitchat: '闲聊', query: '业务查询', clarify: '澄清' })[s] || s || '—' }
const INTENT_NAMES = { chitchat: '闲聊', product_query: '商品查询', knowledge_query: '知识查询', clarify: '澄清' }
function intentName(s) { return INTENT_NAMES[s] || s || '—' }
function sourceName(s) { return ({ text: '文本输入', voice: '语音输入' })[s] || s || '—' }
function ruleName(t) { return ({ correction: '纠错规则', alias: '别名映射', width: '全半角归一化', space: '空白归一化' })[t] || '预处理规则' }
function conf(v) { return v == null ? '—' : Number(v).toFixed(2) }
function confPct(v) { return Math.max(0, Math.min(100, Number(v || 0) * 100)) + '%' }
function short(v) { return v ? String(v).slice(0, 8) : '—' }
function fmtTime(v) { return v ? String(v).slice(0, 19) : '—' }
function pretty(v) { return typeof v === 'string' ? v : JSON.stringify(v, null, 1) }
onMounted(() => load(1))
</script>

<style scoped>
.cv-wrap{height:100%;display:flex;flex-direction:column;min-height:0;overflow:auto;padding:var(--page-pad-top) var(--page-pad-x) var(--page-pad-bottom)}
/* 卡片化：筛选区与表格区各自成卡，灰底留白划分区域（与客服配置卡片一致） */
.cv-card{background:var(--color-bg);border:1px solid var(--color-border);border-radius:var(--radius-lg);
  box-shadow:var(--shadow-card);margin-bottom:12px;display:flex;flex-direction:column;overflow:hidden}
.cv-card-head{flex:0 0 auto;display:flex;align-items:center;gap:8px;padding:9px 12px;border-bottom:1px solid var(--color-border-light)}
.cv-card-title{font-size:var(--font-size-aux);font-weight:600;color:var(--color-text);margin:0;line-height:1.4}
.cv-filter-card .cv-filter{margin:0;padding:12px}
.cv-table-scroll{overflow:auto;max-height:520px}
.cv-filter{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:8px 0}
.cv-filter input,.cv-filter select{height:30px;padding:0 8px;border:1px solid var(--color-border);border-radius:var(--radius);font-size:var(--font-size-aux);background:var(--color-bg);color:var(--color-text);flex:0 0 auto;white-space:nowrap}
.cv-filter input{width:130px}
.cv-filter input[type=date]{width:140px}
.cv-filter select{min-width:110px;max-width:140px}
.cv-unavailable{padding:12px;background:rgba(227,77,89,.08);color:var(--color-danger);border-radius:var(--radius);margin-bottom:8px}
.cv-table{width:100%;font-size:var(--font-size-aux)}
.cv-table td,.cv-table th{padding:7px 8px;text-align:left;white-space:nowrap}
.cv-row{cursor:pointer}
.cv-row:hover{background:var(--color-bg-hover)}
.mono{font-family:var(--font-mono);color:var(--color-text-secondary)}
.ellip{max-width:180px;overflow:hidden;text-overflow:ellipsis}
.tag{display:inline-block;padding:2px 7px;border-radius:var(--radius-pill);background:var(--color-primary-bg);color:var(--color-primary);white-space:nowrap}
.tag-alt{background:var(--color-bg-layout);color:var(--color-text-secondary)}
.mini{padding:2px 8px;border:1px solid var(--color-border);border-radius:var(--radius-sm);background:var(--color-bg);cursor:pointer;font-size:var(--font-size-aux);white-space:nowrap}
.cv-detail-row td{white-space:normal;background:var(--color-bg-layout)}
.chain-flow{padding:10px 14px 14px;max-width:860px}
.chain-step{display:flex;gap:12px}
.step-rail{position:relative;flex:0 0 22px;display:flex;justify-content:center}
.step-rail::after{content:"";position:absolute;top:24px;bottom:0;width:1px;background:var(--color-border)}
.chain-step:last-child .step-rail::after{display:none}
.step-dot{position:relative;z-index:1;flex:0 0 22px;height:22px;border-radius:50%;background:var(--color-primary);color:#fff;
  font-size:var(--font-size-caption);font-family:var(--font-mono);display:flex;align-items:center;justify-content:center}
.step-body{flex:1;min-width:0;padding:0 0 14px;margin-bottom:0;border-bottom:1px solid var(--color-border-light);font-size:var(--font-size-aux)}
.chain-step:last-child .step-body{border-bottom:0;padding-bottom:0}
.step-body>b{display:block;color:var(--color-primary);margin-bottom:6px;font-size:var(--font-size-aux)}
.kv{display:flex;align-items:baseline;gap:8px;font-size:var(--font-size-aux);margin-top:4px;min-width:0}
.kv>span{flex:0 0 68px;color:var(--color-text-tertiary)}
.kv>em{font-style:normal;color:var(--color-text);word-break:break-word}
.kv em.hl{color:var(--color-primary);font-weight:600}
.quote{margin-top:5px;padding:7px 9px;background:var(--color-bg-layout);border-left:3px solid var(--color-primary);border-radius:0 var(--radius-sm) var(--radius-sm) 0;font-size:var(--font-size-aux);color:var(--color-text);white-space:pre-wrap;word-break:break-word}
.muted{font-size:var(--font-size-aux);color:var(--color-text-tertiary);margin-top:4px}
.sub-title{font-size:var(--font-size-caption);color:var(--color-text-tertiary);margin:7px 0 3px;padding-bottom:2px;border-bottom:1px dashed var(--color-border-light)}
.tags{display:flex;flex-wrap:wrap;gap:5px;margin-top:3px}
.bar{height:5px;border-radius:3px;background:var(--color-bg-layout);margin-top:6px;overflow:hidden}
.bar i{display:block;height:100%;background:var(--color-primary);border-radius:3px}
.hit{font-size:var(--font-size-aux);color:var(--color-text);padding:4px 0;border-bottom:1px solid var(--color-border-light);word-break:break-word}
.hit small{color:var(--color-text-tertiary);margin-left:6px}
.step-body pre{margin:4px 0 0;padding:6px;background:var(--color-bg-layout);border-radius:var(--radius-sm);font-size:var(--font-size-caption);white-space:pre-wrap;word-break:break-word;max-height:120px;overflow:auto;color:var(--color-text-secondary)}
.chain-trace{margin-top:6px}
.chain-trace summary{cursor:pointer;font-size:var(--font-size-aux);color:var(--color-text-tertiary)}
.cv-empty{text-align:center;color:var(--color-text-tertiary);padding:24px}
.cv-loading{margin-right:auto}
</style>
