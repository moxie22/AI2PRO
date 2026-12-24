<template>
  <div v-if="visible" class="pim-mask" @click.self="close">
    <div class="pim-modal" role="dialog" aria-modal="true" aria-label="导入本体 Excel">
      <div class="pim-head">
        <div class="pim-head-title">
          <b>{{ recordsMode ? '本体导入记录' : '导入本体 Excel' }}</b>
          <span v-if="!recordsMode" class="pim-version">本体源表 A/B/C/D/E</span>
        </div>
        <div class="pim-head-actions">
          <button class="pim-link-btn" @click="toggleRecords">{{ recordsMode ? '返回导入' : '导入记录' }}</button>
          <button class="pim-close" aria-label="关闭" @click="close">×</button>
        </div>
      </div>

      <div v-if="!recordsMode" class="pim-steps">
        <div v-for="(name, idx) in steps" :key="name" class="pim-step"
          :class="{ active: step === idx + 1, done: step > idx + 1 }">
          <span class="pim-step-num">{{ idx + 1 }}</span>
          <span>{{ name }}</span>
          <span v-if="idx < steps.length - 1" class="pim-step-arrow">→</span>
        </div>
      </div>

      <div class="pim-body">
        <!-- ===== 导入记录 ===== -->
        <template v-if="recordsMode">
          <div v-if="recError" class="pim-alert err">{{ recError }}</div>
          <div v-else-if="recLoading && !records.length" class="pim-empty">加载中…</div>
          <template v-else>
            <div class="pim-table-wrap">
              <table class="pim-table">
                <thead>
                  <tr>
                    <th>时间</th>
                    <th>文件名 / 批次</th>
                    <th>类目数 / 属性模板</th>
                    <th>新增 / 更新 / 删除</th>
                    <th>状态</th>
                    <th style="width:160px">操作</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="row in records" :key="row.batchNo">
                    <td class="pim-mono">{{ row.createdAt || '—' }}</td>
                    <td>
                      <div class="pim-cell-main">{{ row.filename || '—' }}</div>
                      <div class="pim-cell-sub">{{ row.batchNo }}</div>
                    </td>
                    <td><span class="pim-num">{{ row.categoryCount }}</span> / <span class="pim-num">{{ row.attrCount }}</span></td>
                    <td>
                      <span class="pim-num ok">{{ row.added }}</span> /
                      <span class="pim-num info">{{ row.updated }}</span> /
                      <span class="pim-num" :class="{ danger: row.removed > 0 }">{{ row.removed }}</span>
                    </td>
                    <td><span class="pim-pill" :class="statusClass(row.status)"><i></i>{{ row.status || '—' }}</span></td>
                    <td>
                      <button class="pim-link-btn" @click="openRecordDetail(row.batchNo)">详情</button>
                      <button v-if="row.fileId" class="pim-link-btn" @click="downloadFile(row.fileId)">原文件</button>
                      <button v-if="row.status === '已更新'" class="pim-link-btn danger" @click="rollbackBatch(row.batchNo)">回滚</button>
                    </td>
                  </tr>
                </tbody>
              </table>
              <div v-if="!records.length" class="pim-empty">暂无本体导入记录。</div>
            </div>
            <Pager :page="recPage" :pages="recPages" :total="recTotal" :size="recSize"
              @page="onRecPage" @size="onRecSize" />
          </template>
        </template>

        <!-- ===== 第一步 上传 ===== -->
        <template v-else-if="step === 1">
          <div class="pim-tip-card">
            <div class="pim-tip-title">填写说明</div>
            <ul>
              <li>上传更新后的本体源表，需包含 <code>A 类目池</code>、<code>B 属性池</code>、<code>C 单位池</code>、<code>D 品牌池</code>、<code>E 属性主数据</code>。</li>
              <li>仅支持 Excel 文件（.xlsx），单个文件不超过 30MB；只处理单元格值，不执行公式和宏。</li>
              <li>预检只读取和对比，不会修改线上本体；确认更新后整表替换类目与属性模板，并自动备份旧本体。</li>
            </ul>
          </div>

          <div class="pim-drop" :class="{ over: dragOver }"
            @click="pickFile" @dragover.prevent="dragOver = true"
            @dragleave.prevent="dragOver = false" @drop.prevent="onDrop">
            <input ref="fileInput" type="file" accept=".xlsx" style="display:none" @change="onFileChange" @click.stop />
            <template v-if="!selectedFile">
              <div class="pim-drop-icon">＋</div>
              <div class="pim-drop-main">点击选择本体 Excel 文件，或将文件拖拽到此处</div>
              <div class="pim-drop-sub">仅支持 .xlsx 文件</div>
            </template>
            <template v-else>
              <div class="pim-file-row">
                <div>
                  <div class="pim-file-name">{{ selectedFile.name }}</div>
                  <div class="pim-cell-sub">{{ formatSize(selectedFile.size) }} · 已选择</div>
                </div>
                <button class="pim-link-btn danger" @click.stop="clearFile">移除</button>
              </div>
            </template>
          </div>

          <div v-if="uploadError" class="pim-alert err">{{ uploadError }}</div>
          <div class="pim-note">先预检，确认差异后再更新线上本体。</div>
        </template>

        <!-- ===== 第二步 预检 ===== -->
        <template v-else-if="step === 2 && preview">
          <div v-if="!preview.canCommit" class="pim-alert err">
            预检发现阻断问题，不能更新。请修正 Excel 后重新上传。
          </div>

          <div class="pim-stats">
            <div class="pim-stat"><div class="lab">类目数</div><div class="val">{{ summary.categories || 0 }}</div></div>
            <div class="pim-stat"><div class="lab">属性模板</div><div class="val">{{ summary.attrs || 0 }}</div></div>
            <div class="pim-stat"><div class="lab">单位 / 品牌</div><div class="val">{{ summary.units || 0 }} / {{ summary.brands || 0 }}</div></div>
            <div class="pim-stat"><div class="lab">属性主数据</div><div class="val">{{ summary.masterAttrs || 0 }}</div></div>
          </div>

          <div class="pim-card">
            <div class="pim-card-head">
              <b>与当前线上本体对比</b>
              <span class="pim-pill muted"><i></i>线上 {{ diff.oldCategories || 0 }} 个类目</span>
              <span class="pim-cell-sub" style="margin-left:auto">{{ preview.filename }} · {{ formatSize(preview.size) }}</span>
            </div>
            <div class="pim-stats">
              <div class="pim-stat ok"><div class="lab">新增类目</div><div class="val">{{ diff.added || 0 }}</div></div>
              <div class="pim-stat info"><div class="lab">更新类目</div><div class="val">{{ diff.updated || 0 }}</div></div>
              <div class="pim-stat"><div class="lab">未变化</div><div class="val">{{ diff.unchanged || 0 }}</div></div>
              <div class="pim-stat" :class="{ danger: (diff.removed || 0) > 0 }"><div class="lab">删除类目</div><div class="val">{{ diff.removed || 0 }}</div></div>
            </div>
            <div class="pim-diff-note">
              属性模板：{{ diff.oldAttrs || 0 }} → {{ diff.newAttrs || 0 }}
              <span :class="{ 'pim-delta-up': (diff.attrCountDelta || 0) > 0, 'pim-delta-down': (diff.attrCountDelta || 0) < 0 }">
                （{{ (diff.attrCountDelta || 0) >= 0 ? '+' : '' }}{{ diff.attrCountDelta || 0 }}）
              </span>
            </div>
          </div>

          <div class="pim-card" v-if="impact.boundProducts || impact.productsTotal">
            <div class="pim-card-head">
              <b>对现有商品的影响</b>
              <span class="pim-pill" :class="(impact.boundToRemoved || 0) > 0 ? 'danger' : ((impact.boundToChanged || 0) > 0 ? 'warn' : 'ok')">
                <i></i>{{ (impact.boundToRemoved || 0) > 0 ? '有类目被删除' : ((impact.boundToChanged || 0) > 0 ? '部分模板变化' : '无直接影响') }}
              </span>
            </div>
            <div class="pim-stats">
              <div class="pim-stat"><div class="lab">商品总数</div><div class="val">{{ impact.productsTotal || 0 }}</div></div>
              <div class="pim-stat"><div class="lab">已挂类目商品</div><div class="val">{{ impact.boundProducts || 0 }}</div></div>
              <div class="pim-stat" :class="{ danger: (impact.boundToRemoved || 0) > 0 }"><div class="lab">挂载类目将被删除</div><div class="val">{{ impact.boundToRemoved || 0 }}</div></div>
              <div class="pim-stat" :class="{ info: (impact.boundToChanged || 0) > 0 }"><div class="lab">挂载类目/模板有变化</div><div class="val">{{ impact.boundToChanged || 0 }}</div></div>
            </div>
            <div class="pim-note" style="margin-top:8px">本体更新不会自动改动已治理商品；如删除或修改了商品正在使用的类目，后续治理或展示会按新本体生效。</div>
          </div>

          <div v-if="(diff.addedSamples || []).length || (diff.updatedSamples || []).length || (diff.removedSamples || []).length" class="pim-card">
            <div class="pim-card-head"><b>差异示例</b><span class="pim-cell-sub">每类最多展示 20 条</span></div>
            <div class="pim-diff-cols">
              <div v-if="(diff.addedSamples || []).length">
                <div class="pim-diff-title ok">新增类目</div>
                <div v-for="s in diff.addedSamples" :key="'a' + s.code" class="pim-diff-row">
                  <span class="pim-mono">{{ s.code }}</span><span>{{ s.name }}</span>
                </div>
              </div>
              <div v-if="(diff.updatedSamples || []).length">
                <div class="pim-diff-title info">更新类目</div>
                <div v-for="s in diff.updatedSamples" :key="'u' + s.code" class="pim-diff-row">
                  <span class="pim-mono">{{ s.code }}</span><span>{{ s.name }}</span>
                  <span class="pim-cell-sub">{{ (s.changes || []).join('、') }}</span>
                </div>
              </div>
              <div v-if="(diff.removedSamples || []).length">
                <div class="pim-diff-title danger">删除类目</div>
                <div v-for="s in diff.removedSamples" :key="'r' + s.code" class="pim-diff-row">
                  <span class="pim-mono">{{ s.code }}</span><span>{{ s.name }}</span>
                </div>
              </div>
            </div>
          </div>

          <div class="pim-card" v-if="preview.errorTotal">
            <div class="pim-card-head">
              <b>阻断错误</b>
              <span class="pim-pill danger"><i></i>共 {{ preview.errorTotal }} 条</span>
              <span v-if="preview.errorTotal > (preview.errors || []).length" class="pim-cell-sub" style="margin-left:auto">
                仅展示前 {{ (preview.errors || []).length }} 条
              </span>
            </div>
            <div class="pim-table-wrap">
              <table class="pim-table">
                <thead><tr><th style="width:120px">工作表</th><th style="width:70px">行号</th><th style="width:100px">字段</th><th>错误信息</th></tr></thead>
                <tbody>
                  <tr v-for="(e, i) in preview.errors || []" :key="i">
                    <td>{{ e.sheet || '—' }}</td>
                    <td class="pim-mono">{{ e.row || '—' }}</td>
                    <td>{{ e.field || '—' }}</td>
                    <td class="pim-err-text">{{ e.msg || '—' }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <div class="pim-card" v-if="preview.warningTotal">
            <div class="pim-card-head">
              <b>提示信息</b>
              <span class="pim-pill warn"><i></i>共 {{ preview.warningTotal }} 条</span>
              <span v-if="preview.warningTotal > (preview.warnings || []).length" class="pim-cell-sub" style="margin-left:auto">
                仅展示前 {{ (preview.warnings || []).length }} 条
              </span>
            </div>
            <div class="pim-table-wrap">
              <table class="pim-table">
                <thead><tr><th style="width:120px">工作表</th><th style="width:70px">行号</th><th>提示</th></tr></thead>
                <tbody>
                  <tr v-for="(w, i) in preview.warnings || []" :key="i">
                    <td>{{ w.sheet || '—' }}</td>
                    <td class="pim-mono">{{ w.row || '—' }}</td>
                    <td>{{ w.msg || '—' }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <div v-if="previewError" class="pim-alert err">{{ previewError }}</div>
          <div class="pim-note">确认更新会重新读取原文件并校验；成功后整表替换线上本体并清缓存，旧本体自动备份。</div>
        </template>

        <!-- ===== 第三步 结果 ===== -->
        <template v-else-if="step === 3 && result">
          <div class="pim-result-head">
            <span class="pim-pill ok"><i></i>已更新</span>
            <b>本体更新完成</b>
            <span class="pim-cell-sub">批次号 {{ result.batchNo }} · {{ result.filename }}</span>
          </div>
          <div class="pim-stats">
            <div class="pim-stat"><div class="lab">类目数</div><div class="val">{{ result.categoryCount }}</div></div>
            <div class="pim-stat"><div class="lab">属性模板</div><div class="val">{{ result.attrCount }}</div></div>
            <div class="pim-stat ok"><div class="lab">新增</div><div class="val">{{ result.added }}</div></div>
            <div class="pim-stat danger"><div class="lab">删除</div><div class="val">{{ result.removed }}</div></div>
          </div>
          <div class="pim-tip-card">
            <div class="pim-tip-title">已生效</div>
            <ul>
              <li>线上本体共写入 {{ result.categoryCount }} 个类目、{{ result.attrCount }} 条属性模板。</li>
              <li>旧本体已备份 {{ result.backupCount }} 条，可在导入记录中回滚到本次更新前。</li>
              <li>本体标准列表、商品治理类目候选和属性模板会自动读取新本体，无需重启服务。</li>
            </ul>
          </div>
        </template>

        <div v-else class="pim-empty">加载中…</div>
      </div>

      <div v-if="!recordsMode" class="pim-foot">
        <template v-if="step === 1">
          <button class="ui-btn ui-btn-default ui-btn-sm" @click="close">取消</button>
          <button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="!selectedFile || working" @click="startPreview">
            {{ working ? '预检中…' : '开始预检' }}
          </button>
        </template>
        <template v-else-if="step === 2">
          <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="working" @click="backToUpload">返回重选</button>
          <button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="working || !preview || !preview.canCommit" @click="confirmUpdate">
            {{ working ? '更新中…' : '确认更新' }}
          </button>
        </template>
        <template v-else-if="step === 3">
          <button class="ui-btn ui-btn-default ui-btn-sm" @click="resetImport">继续导入</button>
          <button class="ui-btn ui-btn-primary ui-btn-sm" @click="close">完成</button>
        </template>
      </div>

      <!-- 导入记录详情 -->
      <div v-if="recordsMode && recordDetail" class="pim-submask" @click.self="recordDetail = null">
        <div class="pim-submodal" role="dialog" aria-modal="true" aria-label="本体导入记录详情">
          <div class="pim-head">
            <div class="pim-head-title">
              <b>本体导入详情</b>
              <span class="pim-version">{{ recordDetail.batchNo }}</span>
            </div>
            <button class="pim-close" aria-label="关闭详情" @click="recordDetail = null">×</button>
          </div>
          <div class="pim-body">
            <div class="pim-result-head">
              <span class="pim-pill" :class="statusClass(recordDetail.status)"><i></i>{{ recordDetail.status || '—' }}</span>
              <b>{{ recordDetail.filename || '—' }}</b>
              <span class="pim-cell-sub">{{ recordDetail.createdAt }}</span>
              <button v-if="recordDetail.fileId" class="pim-link-btn" style="margin-left:auto"
                @click="downloadFile(recordDetail.fileId)">下载原文件</button>
            </div>
            <div class="pim-stats">
              <div class="pim-stat"><div class="lab">类目数</div><div class="val">{{ recordDetail.categoryCount }}</div></div>
              <div class="pim-stat"><div class="lab">属性模板</div><div class="val">{{ recordDetail.attrCount }}</div></div>
              <div class="pim-stat ok"><div class="lab">新增</div><div class="val">{{ recordDetail.added }}</div></div>
              <div class="pim-stat danger"><div class="lab">删除</div><div class="val">{{ recordDetail.removed }}</div></div>
            </div>
            <div class="pim-card">
              <div class="pim-card-head"><b>更新记录</b><span class="pim-pill muted"><i></i>备份 {{ recordDetail.backupCount }} 条</span></div>
              <div class="pim-note">更新类目 {{ recordDetail.updated }} 个；单位 {{ recordDetail.unitCount }} 个；品牌 {{ recordDetail.brandCount }} 个。</div>
              <div v-if="recordDetail.rolledBackAt" class="pim-note">回滚时间：{{ recordDetail.rolledBackAt }}</div>
            </div>
            <div class="pim-foot" style="padding:0;border:none" v-if="recordDetail.status === '已更新'">
              <button class="ui-btn ui-btn-danger-plain ui-btn-sm" @click="rollbackBatch(recordDetail.batchNo)">
                回滚到本次更新前
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { showToast } from '../store'
import { api } from '../api'
import Pager from './Pager.vue'

const props = defineProps({
  visible: { type: Boolean, default: false },
  initialRecords: { type: Boolean, default: false }
})
const emit = defineEmits(['update:visible', 'updated'])

const steps = ['上传文件', '核对预检', '更新结果']
const step = ref(1)
const working = ref(false)
const selectedFile = ref(null)
const dragOver = ref(false)
const fileInput = ref(null)
const uploadError = ref('')
const previewError = ref('')
const preview = ref(null)
const result = ref(null)

const recordsMode = ref(false)
const records = ref([])
const recLoading = ref(false)
const recError = ref('')
const recPage = ref(1)
const recPages = ref(1)
const recTotal = ref(0)
const recSize = ref(10)
const recordDetail = ref(null)

let opSeq = 0

const summary = computed(() => (preview.value && preview.value.summary) || {})
const diff = computed(() => (preview.value && preview.value.diff) || {})
const impact = computed(() => (preview.value && preview.value.impact) || {})

watch(() => props.visible, (v) => {
  if (!v) return
  resetAll()
  if (props.initialRecords) {
    recordsMode.value = true
    loadRecords(1, recSize.value)
  }
})

function close() {
  opSeq++
  emit('update:visible', false)
}

function resetAll() {
  opSeq++
  step.value = 1
  working.value = false
  selectedFile.value = null
  dragOver.value = false
  uploadError.value = ''
  previewError.value = ''
  preview.value = null
  result.value = null
  recordsMode.value = false
  recordDetail.value = null
  records.value = []
  recError.value = ''
  recPage.value = 1
  recPages.value = 1
  recTotal.value = 0
  recSize.value = 10
}

function resetImport() {
  opSeq++
  step.value = 1
  working.value = false
  selectedFile.value = null
  uploadError.value = ''
  previewError.value = ''
  preview.value = null
  result.value = null
}


function formatSize(n) {
  const v = Number(n || 0)
  if (v >= 1024 * 1024) return (v / 1024 / 1024).toFixed(2) + ' MB'
  if (v >= 1024) return (v / 1024).toFixed(1) + ' KB'
  return v + ' B'
}

function apiError(res, fallback = '请求失败') {
  if (res && res.status === 401) return '当前没有操作权限'
  const d = (res && res.data) || {}
  if (d.error === 'unauthorized') return '当前没有操作权限'
  let msg = d.error || fallback
  if (res && res.status === 503 && msg.indexOf('不可用') < 0) msg = '服务暂不可用：' + msg
  return msg
}

function setFile(file) {
  uploadError.value = ''
  if (!file) return
  if (!/\.xlsx$/i.test(file.name || '')) {
    uploadError.value = '仅支持 .xlsx 文件'
    return
  }
  if (!file.size) {
    uploadError.value = '文件为空'
    return
  }
  if (file.size > 30 * 1024 * 1024) {
    uploadError.value = '文件超过 30MB 上限'
    return
  }
  selectedFile.value = file
}

function pickFile() {
  if (fileInput.value) { fileInput.value.value = ''; fileInput.value.click() }
}
function onFileChange(e) {
  const f = e.target.files && e.target.files[0]
  setFile(f)
  e.target.value = ''
}
function onDrop(e) {
  dragOver.value = false
  const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]
  setFile(f)
}
function clearFile() { selectedFile.value = null; uploadError.value = '' }

function readBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => {
      const s = String(reader.result || '')
      resolve(s.includes(',') ? s.slice(s.indexOf(',') + 1) : s)
    }
    reader.onerror = () => reject(new Error('读取文件失败'))
    reader.readAsDataURL(file)
  })
}

async function startPreview() {
  if (!selectedFile.value) { uploadError.value = '请先选择 .xlsx 文件'; return }
  const seq = ++opSeq
  working.value = true
  uploadError.value = ''
  previewError.value = ''
  try {
    const b64 = await readBase64(selectedFile.value)
    const up = await api.uploadFile({
      biz_type: 'ontology_import',
      original_name: selectedFile.value.name,
      data: b64
    })
    if (seq !== opSeq) return
    if (!up.ok || !up.data || !up.data.ok) {
      uploadError.value = apiError(up, '文件上传失败')
      return
    }
    const fileId = up.data.fileId || (up.data.file && up.data.file.id)
    if (!fileId) { uploadError.value = '文件服务未返回 fileId'; return }
    const pv = await api.ontologyImportPreview(fileId)
    if (seq !== opSeq) return
    if (!pv.ok || !pv.data || !pv.data.ok) {
      previewError.value = apiError(pv, '本体预检失败')
      uploadError.value = previewError.value
      return
    }
    preview.value = pv.data
    step.value = 2
  } catch (e) {
    if (seq !== opSeq) return
    uploadError.value = '预检失败：' + (e.message || e)
  } finally {
    if (seq === opSeq) working.value = false
  }
}

function backToUpload() {
  opSeq++
  step.value = 1
  preview.value = null
  previewError.value = ''
  working.value = false
}

async function confirmUpdate() {
  if (!preview.value || !preview.value.canCommit) return
  const seq = ++opSeq
  working.value = true
  previewError.value = ''
  try {
    const res = await api.ontologyImportCommit(preview.value.fileId)
    if (seq !== opSeq) return
    if (!res.ok || !res.data || !res.data.ok) {
      previewError.value = apiError(res, '本体更新失败')
      return
    }
    result.value = res.data
    step.value = 3
    emit('updated', res.data)
  } catch (e) {
    if (seq !== opSeq) return
    previewError.value = '更新失败：' + (e.message || e)
  } finally {
    if (seq === opSeq) working.value = false
  }
}

function statusClass(status) {
  if (status === '已更新') return 'ok'
  if (status === '已回滚') return 'warn'
  if (status === '失败') return 'danger'
  return 'muted'
}

function toggleRecords() {
  recordsMode.value = !recordsMode.value
  recordDetail.value = null
  if (recordsMode.value) loadRecords(1, recSize.value)
}

async function loadRecords(pg = 1, sz = 10) {
  recLoading.value = true
  recError.value = ''
  try {
    const d = await api.ontologyImportRecords(pg, sz)
    if (!d || d.ok === false) {
      recError.value = (d && d.error) || '导入记录加载失败'
      records.value = []
      return
    }
    records.value = d.items || []
    recPage.value = d.page || 1
    recPages.value = d.pages || 1
    recTotal.value = d.total || 0
    recSize.value = d.size || sz
  } catch (e) {
    recError.value = '导入记录加载失败：' + (e.message || e)
    records.value = []
  } finally {
    recLoading.value = false
  }
}
function onRecPage(pg) { loadRecords(pg, recSize.value) }
function onRecSize(sz) { loadRecords(1, sz) }

async function openRecordDetail(batchNo) {
  try {
    const d = await api.ontologyImportRecordDetail(batchNo)
    if (!d || !d.ok) {
      showToast((d && d.error) || '详情加载失败', 'err')
      return
    }
    recordDetail.value = d
  } catch (e) {
    showToast('详情加载失败：' + (e.message || e), 'err')
  }
}

function downloadFile(fileId) {
  if (!fileId) return
  window.open('/api/file/download?id=' + encodeURIComponent(fileId), '_blank', 'noopener')
}

async function rollbackBatch(batchNo) {
  if (!window.confirm('确认回滚到该批次更新前的本体？当前线上本体将被覆盖。')) return
  try {
    const res = await api.ontologyImportRollback(batchNo)
    if (!res.ok || !res.data || !res.data.ok) {
      showToast(apiError(res, '回滚失败'), 'err')
      return
    }
    showToast('已回滚：恢复 ' + (res.data.restored || 0) + ' 条本体', 'ok')
    recordDetail.value = null
    emit('updated', res.data)
    await loadRecords(recPage.value, recSize.value)
  } catch (e) {
    showToast('回滚失败：' + (e.message || e), 'err')
  }
}
</script>

<style scoped>
.pim-mask { position: fixed; inset: 0; background: rgba(0, 0, 0, .45); z-index: 220; display: flex; align-items: center; justify-content: center; padding: 20px; }
.pim-modal { position: relative; background: var(--color-bg); border-radius: 10px; width: min(820px, 94vw); max-height: 90vh; display: flex; flex-direction: column; box-shadow: var(--shadow-pop); overflow: hidden; }
.pim-head { padding: 14px 18px; border-bottom: 1px solid var(--color-border-light); display: flex; align-items: center; justify-content: space-between; gap: 10px; flex: none; }
.pim-head-title { display: flex; align-items: baseline; gap: 10px; min-width: 0; }
.pim-head-title b { font-size: var(--font-size-section); color: var(--color-text); }
.pim-version { font-size: var(--font-size-aux); color: var(--color-text-tertiary); font-family: var(--font-mono); }
.pim-head-actions { display: flex; align-items: center; gap: 8px; }
.pim-close { border: none; background: transparent; cursor: pointer; font-size: var(--font-size-lead); line-height: 1; color: var(--color-text-tertiary); padding: 2px 4px; }
.pim-close:hover { color: var(--color-text); }
.pim-steps { display: flex; align-items: center; gap: 6px; padding: 10px 18px; background: var(--color-bg-layout); border-bottom: 1px solid var(--color-border-light); flex: none; font-size: var(--font-size-sm); color: var(--color-text-tertiary); overflow-x: auto; }
.pim-step { display: inline-flex; align-items: center; gap: 6px; white-space: nowrap; }
.pim-step-num { width: 20px; height: 20px; border-radius: 50%; display: inline-flex; align-items: center; justify-content: center; font-size: var(--font-size-aux); background: var(--color-bg); border: 1px solid var(--color-border-light); }
.pim-step.active { color: var(--color-primary); font-weight: 600; }
.pim-step.active .pim-step-num { background: var(--color-primary); color: #fff; border-color: var(--color-primary); }
.pim-step.done { color: var(--color-success); }
.pim-step.done .pim-step-num { background: color-mix(in srgb, var(--color-success) 14%, transparent); color: var(--color-success); border-color: transparent; }
.pim-step-arrow { margin: 0 6px; color: var(--color-text-tertiary); }
.pim-body { padding: 14px 18px; overflow-y: auto; flex: 1; display: flex; flex-direction: column; gap: 12px; }
.pim-foot { padding: 12px 18px; border-top: 1px solid var(--color-border-light); display: flex; justify-content: flex-end; gap: 8px; flex: none; }
.pim-tip-card { background: var(--color-bg-layout); border: 1px solid var(--color-border-light); border-radius: 8px; padding: 12px 14px; font-size: var(--font-size-sm); color: var(--color-text-secondary); line-height: 1.8; }
.pim-tip-title { font-weight: 600; color: var(--color-text); margin-bottom: 4px; }
.pim-tip-card ul { margin: 0; padding-left: 18px; }
.pim-tip-card code { font-family: var(--font-mono); font-size: var(--font-size-aux); background: var(--color-bg); padding: 1px 5px; border-radius: 4px; }
.pim-drop { border: 1.5px dashed var(--color-border); border-radius: 10px; padding: 26px 18px; text-align: center; background: var(--color-bg); cursor: pointer; transition: all .15s; display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: 128px; }
.pim-drop:hover, .pim-drop.over { border-color: var(--color-primary); background: var(--color-primary-bg); }
.pim-drop-icon { font-size: var(--font-size-metric); color: var(--color-primary); line-height: 1; margin-bottom: 8px; }
.pim-drop-main { font-size: var(--font-size-sm); color: var(--color-text); }
.pim-drop-sub { margin-top: 4px; font-size: var(--font-size-aux); color: var(--color-text-tertiary); }
.pim-file-row { width: 100%; display: flex; align-items: center; justify-content: space-between; gap: 12px; text-align: left; }
.pim-file-name { font-size: var(--font-size-sm); font-weight: 600; color: var(--color-text); word-break: break-all; }
.pim-alert { padding: 9px 12px; border-radius: 6px; font-size: var(--font-size-sm); line-height: 1.6; }
.pim-alert.err { background: color-mix(in srgb, var(--color-danger) 10%, transparent); color: var(--color-danger); border: 1px solid color-mix(in srgb, var(--color-danger) 25%, transparent); }
.pim-note { font-size: var(--font-size-aux); color: var(--color-text-tertiary); line-height: 1.7; }
.pim-card { border: 1px solid var(--color-border-light); border-radius: 8px; padding: 10px 12px; background: var(--color-bg); }
.pim-card-head { display: flex; align-items: center; gap: 8px; font-size: var(--font-size-sm); margin-bottom: 8px; flex-wrap: wrap; }
.pim-stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
.pim-stat { border: 1px solid var(--color-border-light); border-radius: 8px; padding: 10px 12px; background: var(--color-bg-layout); }
.pim-stat .lab { font-size: var(--font-size-aux); color: var(--color-text-secondary); }
.pim-stat .val { font-size: var(--font-size-metric-sm); font-weight: 700; line-height: 1.3; margin-top: 2px; color: var(--color-text); }
.pim-stat.ok .val { color: var(--color-success); }
.pim-stat.info .val { color: var(--color-primary); }
.pim-stat.danger .val { color: var(--color-danger); }
.pim-table-wrap { overflow-x: auto; max-height: 240px; overflow-y: auto; }
.pim-table { width: 100%; border-collapse: collapse; font-size: var(--font-size-sm); }
.pim-table th { position: sticky; top: 0; background: var(--color-bg-layout); color: var(--color-text-secondary); font-weight: 500; text-align: left; padding: 7px 9px; white-space: nowrap; border-bottom: 1px solid var(--color-border-light); z-index: 1; }
.pim-table td { padding: 8px 9px; border-bottom: 1px solid var(--color-border-light); vertical-align: middle; color: var(--color-text); }
.pim-table tr:last-child td { border-bottom: none; }
.pim-cell-main { font-weight: 500; word-break: break-all; }
.pim-cell-sub { font-size: var(--font-size-aux); color: var(--color-text-tertiary); }
.pim-mono { font-family: var(--font-mono); font-size: var(--font-size-aux); color: var(--color-text-secondary); }
.pim-err-text { color: var(--color-danger); }
.pim-empty { text-align: center; padding: 30px 12px; color: var(--color-text-tertiary); font-size: var(--font-size-sm); }
.pim-pill { display: inline-flex; align-items: center; gap: 4px; padding: 1px 8px; border-radius: var(--radius-pill); font-size: var(--font-size-aux); line-height: 20px; white-space: nowrap; background: var(--color-bg-layout); color: var(--color-text-secondary); }
.pim-pill i { width: 5px; height: 5px; border-radius: 50%; background: currentColor; display: inline-block; }
.pim-pill.ok { background: color-mix(in srgb, var(--color-success) 12%, transparent); color: var(--color-success); }
.pim-pill.warn { background: color-mix(in srgb, var(--color-warning) 14%, transparent); color: var(--color-warning); }
.pim-pill.danger { background: color-mix(in srgb, var(--color-danger) 12%, transparent); color: var(--color-danger); }
.pim-pill.muted { background: var(--color-bg-layout); color: var(--color-text-tertiary); }
.pim-link-btn { border: none; background: transparent; color: var(--color-primary); cursor: pointer; font-size: var(--font-size-sm); padding: 2px 4px; font-family: var(--font-family); white-space: nowrap; }
.pim-link-btn:hover { text-decoration: underline; }
.pim-link-btn.danger { color: var(--color-danger); }
.pim-num { font-family: var(--font-mono); }
.pim-num.ok { color: var(--color-success); }
.pim-num.info { color: var(--color-primary); }
.pim-num.danger { color: var(--color-danger); }
.pim-result-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; font-size: var(--font-size-body); }
.pim-submask { position: absolute; inset: 0; background: rgba(0, 0, 0, .28); display: flex; align-items: center; justify-content: center; padding: 16px; z-index: 5; }
.pim-submodal { background: var(--color-bg); border-radius: 10px; width: min(680px, 96%); max-height: 88%; display: flex; flex-direction: column; box-shadow: var(--shadow-pop); overflow: hidden; }
.pim-diff-note { margin-top: 8px; font-size: var(--font-size-aux); color: var(--color-text-secondary); }
.pim-delta-up { color: var(--color-success); }
.pim-delta-down { color: var(--color-danger); }
.pim-diff-cols { display: flex; flex-direction: column; gap: 10px; max-height: 260px; overflow-y: auto; }
.pim-diff-title { font-size: var(--font-size-aux); font-weight: 600; margin-bottom: 4px; }
.pim-diff-title.ok { color: var(--color-success); }
.pim-diff-title.info { color: var(--color-primary); }
.pim-diff-title.danger { color: var(--color-danger); }
.pim-diff-row { display: flex; gap: 8px; align-items: baseline; font-size: var(--font-size-aux); padding: 3px 0; border-bottom: 1px dashed var(--color-border-light); }
.pim-diff-row .pim-mono { flex: 0 0 110px; }
.pim-diff-row .pim-cell-sub { margin-left: auto; }
@media (max-width: 640px) {
  .pim-stats { grid-template-columns: repeat(2, 1fr); }
  .pim-body { padding: 12px; }
  .pim-head { padding: 12px; }
}
</style>