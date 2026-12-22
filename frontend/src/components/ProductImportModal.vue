<template>
  <div v-if="visible" class="pim-mask" @click.self="close">
    <div class="pim-modal" role="dialog" aria-modal="true" aria-label="导入商品 Excel">
      <div class="pim-head">
        <div class="pim-head-title">
          <b>{{ recordsMode ? '导入记录' : '导入商品 Excel' }}</b>
          <span v-if="!recordsMode" class="pim-version">模板版本 PRODUCT_IMPORT_V1</span>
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
                    <th>文件名</th>
                    <th>总数 / 新增 / 更新 / 失败</th>
                    <th>状态</th>
                    <th style="width:130px">操作</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="row in records" :key="row.importId">
                    <td class="pim-mono">{{ row.createdAt || '—' }}</td>
                    <td>
                      <div class="pim-cell-main">{{ row.filename || '—' }}</div>
                      <div class="pim-cell-sub">{{ row.importId }}</div>
                    </td>
                    <td>
                      <span class="pim-num">{{ row.total }}</span>
                      <span class="pim-cell-sub"> / </span>
                      <span class="pim-num ok">{{ row.created }}</span>
                      <span class="pim-cell-sub"> / </span>
                      <span class="pim-num info">{{ row.updated }}</span>
                      <span class="pim-cell-sub"> / </span>
                      <span class="pim-num" :class="{ danger: row.failed > 0 }">{{ row.failed }}</span>
                    </td>
                    <td><span class="pim-pill" :class="statusClass(row.status)"><i></i>{{ statusLabel(row.status) }}</span></td>
                    <td>
                      <button class="pim-link-btn" @click="openRecordDetail(row.importId)">查看详情</button>
                      <button v-if="row.fileId" class="pim-link-btn" @click="downloadFile(row.fileId)">下载原文件</button>
                      <span v-else class="pim-disabled-text">原文件已删除</span>
                    </td>
                  </tr>
                </tbody>
              </table>
              <div v-if="!records.length" class="pim-empty">暂无导入记录。</div>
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
              <li>请使用系统提供的 Excel 模板填写，固定列的名称不要修改或删除。</li>
              <li>仅支持 Excel 文件（.xlsx），单个文件不超过 10MB，最多 5000 条商品。</li>
              <li>商品编码必填且不能重复；新增商品必须填写商品名称。</li>
            </ul>
            <div class="pim-tip-actions">
              <a class="ui-btn ui-btn-default ui-btn-sm" href="/api/products/template" download>下载标准 Excel 模板</a>
            </div>
          </div>

          <div class="pim-drop" :class="{ over: dragOver }"
            @click="pickFile" @dragover.prevent="dragOver = true"
            @dragleave.prevent="dragOver = false" @drop.prevent="onDrop">
            <input ref="fileInput" type="file" accept=".xlsx" style="display:none" @change="onFileChange" @click.stop />
            <template v-if="!selectedFile">
              <div class="pim-drop-icon">＋</div>
              <div class="pim-drop-main">点击选择 Excel 文件，或将文件拖拽到此处</div>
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
          <div class="pim-note">先预览，确认后再保存。</div>
        </template>

        <!-- ===== 第二步 预览 ===== -->
        <template v-else-if="step === 2 && preview">
          <div class="pim-card">
            <div class="pim-card-head">
              <b>表格检查</b>
              <span class="pim-pill ok"><i></i>{{ (preview.headers && preview.headers.matched ? preview.headers.matched.length : 0) }} 列</span>
              <span class="pim-cell-sub" style="margin-left:auto">{{ preview.filename }} · {{ formatSize(preview.size) }}</span>
            </div>
            <div class="pim-chips">
              <span v-for="h in (preview.headers && preview.headers.matched) || []" :key="h" class="pim-chip">{{ h }}</span>
            </div>
          </div>

          <div class="pim-stats">
            <div class="pim-stat"><div class="lab">总行数</div><div class="val">{{ preview.totalRows }}</div></div>
            <div class="pim-stat ok"><div class="lab">可新增</div><div class="val">{{ preview.creatable }}</div></div>
            <div class="pim-stat info"><div class="lab">可更新</div><div class="val">{{ preview.updatable }}</div></div>
            <div class="pim-stat" :class="{ danger: preview.invalidRows > 0 }">
              <div class="lab">异常行</div><div class="val">{{ preview.invalidRows }}</div>
            </div>
          </div>

          <div class="pim-card">
            <div class="pim-card-head">
              <b>异常明细</b>
              <span class="pim-pill" :class="preview.errorTotal ? 'danger' : 'ok'"><i></i>
                {{ preview.errorTotal ? `共 ${preview.errorTotal} 条错误` : '无异常' }}
              </span>
              <span v-if="preview.errorTotal > (preview.errors || []).length" class="pim-cell-sub" style="margin-left:auto">
                仅展示前 {{ (preview.errors || []).length }} 条
              </span>
            </div>
            <div v-if="(preview.errors || []).length" class="pim-table-wrap">
              <table class="pim-table">
                <thead><tr><th style="width:70px">行号</th><th style="width:110px">字段</th><th>错误信息</th></tr></thead>
                <tbody>
                  <tr v-for="(e, i) in preview.errors" :key="i">
                    <td class="pim-mono">{{ e.row || '—' }}</td>
                    <td>{{ e.field || '—' }}</td>
                    <td class="pim-err-text">{{ e.msg || e.message || '—' }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div v-else class="pim-empty small">所有行均通过校验，可直接确认导入。</div>
          </div>

          <div v-if="(preview.images || []).length" class="pim-card">
            <div class="pim-card-head">
              <b>图片匹配</b>
              <span class="pim-pill" :class="preview.imageBindingRequired ? 'warn' : 'ok'">{{ preview.images.length }} 张</span>
              <span v-if="preview.imageBindingRequired" class="pim-cell-sub" style="margin-left:auto">
                请为无法定位的图片选择归属商品；未选择则不入库
              </span>
            </div>
            <div class="pim-table-wrap">
              <table class="pim-table">
                <thead>
                  <tr>
                    <th style="width:46px">序号</th>
                    <th>图片文件名</th>
                    <th style="width:80px">锚点行</th>
                    <th>匹配商品</th>
                    <th style="width:96px">状态</th>
                    <th>说明</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="img in preview.images" :key="img.index">
                    <td class="pim-mono">{{ img.index + 1 }}</td>
                    <td>
                      <div class="pim-cell-main">{{ img.filename || '—' }}</div>
                      <div v-if="img.ignored" class="pim-cell-sub">已忽略</div>
                    </td>
                    <td>{{ img.anchorRow || '—' }}</td>
                    <td>
                      <template v-if="img.status === 'ambiguous'">
                        <select v-model="bindings[img.index]" class="pim-select" :disabled="working">
                          <option value="">不归属（不入库）</option>
                          <option v-for="p in (preview.productOptions || [])" :key="p.productId" :value="p.productId">
                            {{ p.productId }}{{ p.name ? ' · ' + p.name : '' }}
                          </option>
                        </select>
                      </template>
                      <span v-else-if="img.productId">{{ img.productId }}</span>
                      <span v-else class="pim-cell-sub">—</span>
                    </td>
                    <td><span class="pim-pill" :class="imgStatusClass(img)"><i></i>{{ imgStatusLabel(img) }}</span></td>
                    <td class="pim-cell-sub">{{ img.message || '—' }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <div v-if="previewError" class="pim-alert err">{{ previewError }}</div>
          <div class="pim-note">确认导入会重新读取原文件并校验；异常行会被跳过，其余有效行继续导入。</div>
        </template>

        <!-- ===== 第三步 结果 ===== -->
        <template v-else-if="step === 3 && result">
          <div class="pim-result-head">
            <span class="pim-pill" :class="statusClass(result.status)"><i></i>{{ statusLabel(result.status) }}</span>
            <b>导入完成</b>
            <span class="pim-cell-sub">批次号 {{ result.importId }} · {{ result.filename }}</span>
          </div>
          <div class="pim-stats">
            <div class="pim-stat"><div class="lab">总数</div><div class="val">{{ result.total }}</div></div>
            <div class="pim-stat ok"><div class="lab">新增</div><div class="val">{{ result.created }}</div></div>
            <div class="pim-stat info"><div class="lab">更新</div><div class="val">{{ result.updated }}</div></div>
            <div class="pim-stat" :class="{ danger: result.failed > 0 }"><div class="lab">失败</div><div class="val">{{ result.failed }}</div></div>
          </div>
          <div class="pim-card">
            <div class="pim-card-head">
              <b>失败明细</b>
              <span class="pim-pill" :class="result.errorTotal ? 'danger' : 'ok'"><i></i>{{ result.errorTotal || 0 }} 条</span>
              <button v-if="(result.errors || []).length" class="ui-btn ui-btn-default ui-btn-sm" style="margin-left:auto"
                @click="exportFailedCsv">导出失败明细 CSV</button>
            </div>
            <div v-if="(result.errors || []).length" class="pim-table-wrap">
              <table class="pim-table">
                <thead><tr><th style="width:70px">行号</th><th style="width:110px">字段</th><th>错误信息</th></tr></thead>
                <tbody>
                  <tr v-for="(e, i) in result.errors" :key="i">
                    <td class="pim-mono">{{ e.row || '—' }}</td>
                    <td>{{ e.field || '—' }}</td>
                    <td class="pim-err-text">{{ e.msg || e.message || '—' }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div v-else class="pim-empty small">本次导入没有失败记录。</div>
          </div>
          <div class="pim-note">原文件可在导入记录中下载。</div>
        </template>

        <div v-else class="pim-empty">加载中…</div>
      </div>

      <div v-if="!recordsMode" class="pim-foot">
        <template v-if="step === 1">
          <button class="ui-btn ui-btn-default ui-btn-sm" @click="close">取消</button>
          <button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="!selectedFile || working" @click="startValidate">
            {{ working ? '校验中…' : '开始校验' }}
          </button>
        </template>
        <template v-else-if="step === 2">
          <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="working" @click="backToUpload">返回重选</button>
          <button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="working" @click="confirmImport">
            {{ working ? '导入中…' : '确认导入' }}
          </button>
        </template>
        <template v-else-if="step === 3">
          <button class="ui-btn ui-btn-default ui-btn-sm" @click="resetImport">继续导入</button>
          <button class="ui-btn ui-btn-primary ui-btn-sm" @click="close">完成</button>
        </template>
      </div>

      <!-- 导入记录详情 -->
      <div v-if="recordsMode && recordDetail" class="pim-submask" @click.self="recordDetail = null">
        <div class="pim-submodal" role="dialog" aria-modal="true" aria-label="导入记录详情">
          <div class="pim-head">
            <div class="pim-head-title">
              <b>导入记录详情</b>
              <span class="pim-version">{{ recordDetail.batch.importId }}</span>
            </div>
            <button class="pim-close" aria-label="关闭详情" @click="recordDetail = null">×</button>
          </div>
          <div class="pim-body">
            <div class="pim-result-head">
              <span class="pim-pill" :class="statusClass(recordDetail.batch.status)"><i></i>{{ statusLabel(recordDetail.batch.status) }}</span>
              <b>{{ recordDetail.batch.filename || '—' }}</b>
              <span class="pim-cell-sub">{{ recordDetail.batch.createdAt }}</span>
              <button v-if="recordDetail.batch.fileId" class="pim-link-btn" style="margin-left:auto"
                @click="downloadFile(recordDetail.batch.fileId)">下载原文件</button>
              <span v-else class="pim-disabled-text" style="margin-left:auto">原文件已删除</span>
            </div>
            <div class="pim-stats">
              <div class="pim-stat"><div class="lab">总数</div><div class="val">{{ recordDetail.batch.total }}</div></div>
              <div class="pim-stat ok"><div class="lab">新增</div><div class="val">{{ recordDetail.batch.created }}</div></div>
              <div class="pim-stat info"><div class="lab">更新</div><div class="val">{{ recordDetail.batch.updated }}</div></div>
              <div class="pim-stat" :class="{ danger: recordDetail.batch.failed > 0 }">
                <div class="lab">失败</div><div class="val">{{ recordDetail.batch.failed }}</div>
              </div>
            </div>
            <div class="pim-card">
              <div class="pim-card-head">
                <b>错误明细</b>
                <span class="pim-pill" :class="recordDetail.batch.errorTotal ? 'danger' : 'ok'"><i></i>{{ recordDetail.batch.errorTotal || 0 }} 条</span>
                <span v-if="recordDetail.batch.errorTotal > (recordDetail.errors || []).length" class="pim-cell-sub" style="margin-left:auto">
                  仅展示前 {{ (recordDetail.errors || []).length }} 条
                </span>
              </div>
              <div v-if="(recordDetail.errors || []).length" class="pim-table-wrap">
                <table class="pim-table">
                  <thead><tr><th style="width:70px">行号</th><th style="width:110px">字段</th><th>错误信息</th></tr></thead>
                  <tbody>
                    <tr v-for="(e, i) in recordDetail.errors" :key="i">
                      <td class="pim-mono">{{ e.row || '—' }}</td>
                      <td>{{ e.field || '—' }}</td>
                      <td class="pim-err-text">{{ e.msg || '—' }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <div v-else class="pim-empty small">该批次没有错误明细。</div>
            </div>
            <div class="pim-card">
              <div class="pim-card-head">
                <b>行结果</b>
                <span class="pim-pill">{{ (recordDetail.items || []).length }} 条</span>
                <span v-if="(recordDetail.items || []).length > 200" class="pim-cell-sub" style="margin-left:auto">
                  仅展示前 200 条
                </span>
              </div>
              <div v-if="(recordDetail.items || []).length" class="pim-table-wrap">
                <table class="pim-table">
                  <thead><tr><th style="width:80px">行号</th><th>商品编码</th><th style="width:100px">结果</th></tr></thead>
                  <tbody>
                    <tr v-for="(it, i) in (recordDetail.items || []).slice(0, 200)" :key="i">
                      <td class="pim-mono">{{ it.rowNo }}</td>
                      <td>{{ it.productId || '—' }}</td>
                      <td><span class="pim-pill" :class="actionClass(it.action)"><i></i>{{ actionLabel(it.action) }}</span></td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <div v-else class="pim-empty small">暂无行结果记录。</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { reactive, ref, watch } from 'vue'
import { store, showToast } from '../store'
import { api } from '../api'
import Pager from './Pager.vue'

const props = defineProps({ visible: { type: Boolean, default: false } })
const emit = defineEmits(['update:visible', 'imported'])

const steps = ['上传文件', '核对预览', '完成导入']
const step = ref(1)
const working = ref(false)
const selectedFile = ref(null)
const dragOver = ref(false)
const fileInput = ref(null)
const uploadError = ref('')
const previewError = ref('')
const preview = ref(null)
const bindings = reactive({})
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

watch(() => props.visible, (v) => {
  if (v) resetAll()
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
  Object.keys(bindings).forEach(k => delete bindings[k])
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

function requireToken() {
  if (!store.token.trim()) {
    showToast('请先在右上角填写管理口令', 'err')
    return false
  }
  return true
}

function formatSize(n) {
  const v = Number(n || 0)
  if (v >= 1024 * 1024) return (v / 1024 / 1024).toFixed(2) + ' MB'
  if (v >= 1024) return (v / 1024).toFixed(1) + ' KB'
  return v + ' B'
}

function apiError(res, fallback = '请求失败') {
  if (res && res.status === 401) return '请先在右上角填写管理口令'
  const d = (res && res.data) || {}
  if (d.error === 'unauthorized') return '请先在右上角填写管理口令'
  let msg = d.error || fallback
  if (d.details) {
    if (Array.isArray(d.details) && d.details.length) msg += '：' + d.details.join('；')
    else if (typeof d.details === 'object') {
      const arr = []
      Object.keys(d.details).forEach(k => {
        const v = d.details[k]
        if (Array.isArray(v) && v.length) arr.push(k + ':' + v.join('/'))
      })
      if (arr.length) msg += '：' + arr.join('；')
    }
  }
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
  if (file.size > 10 * 1024 * 1024) {
    uploadError.value = '文件超过 10MB 上限'
    return
  }
  selectedFile.value = file
}

function pickFile() {
  if (!requireToken()) return
  if (fileInput.value) { fileInput.value.value = ''; fileInput.value.click() }
}
function onFileChange(e) {
  const f = e.target.files && e.target.files[0]
  setFile(f)
  e.target.value = ''
}
function onDrop(e) {
  if (!requireToken()) return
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

async function startValidate() {
  if (!requireToken()) return
  if (!selectedFile.value) { uploadError.value = '请先选择 .xlsx 文件'; return }
  const seq = ++opSeq
  working.value = true
  uploadError.value = ''
  previewError.value = ''
  try {
    const b64 = await readBase64(selectedFile.value)
    const up = await api.uploadFile({
      biz_type: 'product_import',
      original_name: selectedFile.value.name,
      data: b64
    }, store.token.trim())
    if (seq !== opSeq) return
    if (!up.ok || !up.data || !up.data.ok) {
      uploadError.value = apiError(up, '文件上传失败')
      return
    }
    const fileId = up.data.fileId || (up.data.file && up.data.file.id)
    if (!fileId) { uploadError.value = '文件服务未返回 fileId'; return }
    const pv = await api.importPreview(fileId, store.token.trim())
    if (seq !== opSeq) return
    if (!pv.ok || !pv.data || !pv.data.ok) {
      previewError.value = apiError(pv, '预检失败')
      uploadError.value = previewError.value
      return
    }
    preview.value = pv.data
    Object.keys(bindings).forEach(k => delete bindings[k])
    step.value = 2
  } catch (e) {
    if (seq !== opSeq) return
    uploadError.value = '校验失败：' + (e.message || e)
  } finally {
    if (seq === opSeq) working.value = false
  }
}

function backToUpload() {
  step.value = 1
  preview.value = null
  previewError.value = ''
  working.value = false
  Object.keys(bindings).forEach(k => delete bindings[k])
}

async function confirmImport() {
  if (!requireToken()) return
  if (!preview.value) return
  const seq = ++opSeq
  working.value = true
  previewError.value = ''
  try {
    const imageBindings = Object.keys(bindings)
      .filter(k => bindings[k])
      .map(k => ({ imageIndex: Number(k), productId: bindings[k] }))
    const res = await api.importProducts({
      fileId: preview.value.fileId,
      mode: 'upsert',
      imageBindings
    }, store.token.trim())
    if (seq !== opSeq) return
    if (!res.ok || !res.data || !res.data.ok) {
      previewError.value = apiError(res, '导入失败')
      return
    }
    result.value = res.data
    step.value = 3
    emit('imported', res.data)
    showToast('导入完成：新增 ' + res.data.created + '，更新 ' + res.data.updated + '，失败 ' + res.data.failed,
      res.data.failed ? 'err' : 'ok')
  } catch (e) {
    if (seq !== opSeq) return
    previewError.value = '导入失败：' + (e.message || e)
  } finally {
    if (seq === opSeq) working.value = false
  }
}

function resetImport() {
  opSeq++
  step.value = 1
  selectedFile.value = null
  uploadError.value = ''
  previewError.value = ''
  preview.value = null
  result.value = null
  working.value = false
  Object.keys(bindings).forEach(k => delete bindings[k])
}

function statusLabel(s) {
  if (s === 'success') return '成功'
  if (s === 'partial') return '部分成功'
  if (s === 'failed') return '失败'
  return s || '—'
}
function statusClass(s) {
  if (s === 'success') return 'ok'
  if (s === 'partial') return 'warn'
  if (s === 'failed') return 'danger'
  return 'muted'
}
function actionLabel(a) {
  if (a === 'create') return '新增'
  if (a === 'update') return '更新'
  if (a === 'failed') return '失败'
  return a || '—'
}
function actionClass(a) {
  if (a === 'create') return 'ok'
  if (a === 'update') return 'info'
  if (a === 'failed') return 'danger'
  return 'muted'
}
function imgStatusLabel(img) {
  if (img.ignored) return '已忽略'
  if (img.status === 'matched') return '已匹配'
  if (img.status === 'ambiguous') return '待选择'
  if (img.status === 'unmatched') return '未匹配'
  return img.status || '—'
}
function imgStatusClass(img) {
  if (img.ignored) return 'muted'
  if (img.status === 'matched') return 'ok'
  if (img.status === 'ambiguous') return 'warn'
  if (img.status === 'unmatched') return 'danger'
  return 'muted'
}

function exportFailedCsv() {
  const errs = (result.value && result.value.errors) || []
  if (!errs.length) return
  const esc = (v) => '"' + String(v === undefined || v === null ? '' : v).replace(/"/g, '""') + '"'
  const lines = [['行号', '字段', '错误信息'].map(esc).join(',')]
  errs.forEach(e => lines.push([e.row, e.field, e.msg || e.message].map(esc).join(',')))
  const blob = new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = '导入失败明细_' + ((result.value && result.value.importId) || '') + '.csv'
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  setTimeout(() => URL.revokeObjectURL(url), 1000)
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
    const d = await api.importRecords(pg, sz)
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

async function openRecordDetail(id) {
  try {
    const d = await api.importRecordDetail(id)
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
</script>

<style scoped>
.pim-mask {
  position: fixed; inset: 0; background: rgba(0, 0, 0, .45); z-index: 220;
  display: flex; align-items: center; justify-content: center; padding: 20px;
}
.pim-modal {
  position: relative; background: var(--color-bg); border-radius: 10px;
  width: min(760px, 94vw); max-height: 90vh; display: flex; flex-direction: column;
  box-shadow: var(--shadow-pop); overflow: hidden;
}
.pim-head {
  padding: 14px 18px; border-bottom: 1px solid var(--color-border-light);
  display: flex; align-items: center; justify-content: space-between; gap: 10px; flex: none;
}
.pim-head-title { display: flex; align-items: baseline; gap: 10px; min-width: 0; }
.pim-head-title b { font-size:var(--font-size-section); color: var(--color-text); }
.pim-version { font-size:var(--font-size-aux); color: var(--color-text-tertiary); font-family: var(--font-mono); }
.pim-head-actions { display: flex; align-items: center; gap: 8px; }
.pim-close {
  border: none; background: transparent; cursor: pointer; font-size:var(--font-size-lead); line-height: 1;
  color: var(--color-text-tertiary); padding: 2px 4px;
}
.pim-close:hover { color: var(--color-text); }
.pim-steps {
  display: flex; align-items: center; gap: 6px; padding: 10px 18px;
  background: var(--color-bg-layout); border-bottom: 1px solid var(--color-border-light); flex: none;
  font-size:var(--font-size-sm); color: var(--color-text-tertiary); overflow-x: auto;
}
.pim-step { display: inline-flex; align-items: center; gap: 6px; white-space: nowrap; }
.pim-step-num {
  width: 20px; height: 20px; border-radius: 50%; display: inline-flex; align-items: center;
  justify-content: center; font-size:var(--font-size-aux); background: var(--color-bg); border: 1px solid var(--color-border-light);
}
.pim-step.active { color: var(--color-primary); font-weight: 600; }
.pim-step.active .pim-step-num { background: var(--color-primary); color: #fff; border-color: var(--color-primary); }
.pim-step.done { color: var(--color-success); }
.pim-step.done .pim-step-num { background: color-mix(in srgb, var(--color-success) 14%, transparent); color: var(--color-success); border-color: transparent; }
.pim-step-arrow { margin: 0 6px; color: var(--color-text-tertiary); }
.pim-body { padding: 14px 18px; overflow-y: auto; flex: 1; display: flex; flex-direction: column; gap: 12px; }
.pim-foot {
  padding: 12px 18px; border-top: 1px solid var(--color-border-light);
  display: flex; justify-content: flex-end; gap: 8px; flex: none;
}
.pim-tip-card { background: var(--color-bg-layout); border: 1px solid var(--color-border-light); border-radius: 8px; padding: 12px 14px; font-size:var(--font-size-sm); color: var(--color-text-secondary); line-height: 1.8; }
.pim-tip-title { font-weight: 600; color: var(--color-text); margin-bottom: 4px; }
.pim-tip-card ul { margin: 0; padding-left: 18px; }
.pim-tip-card code { font-family: var(--font-mono); font-size:var(--font-size-aux); background: var(--color-bg); padding: 1px 5px; border-radius: 4px; }
.pim-tip-actions { margin-top: 8px; }
.pim-drop {
  border: 1.5px dashed var(--color-border); border-radius: 10px; padding: 26px 18px;
  text-align: center; background: var(--color-bg); cursor: pointer; transition: all .15s;
  display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: 128px;
}
.pim-drop:hover, .pim-drop.over { border-color: var(--color-primary); background: var(--color-primary-bg); }
.pim-drop-icon { font-size:var(--font-size-metric); color: var(--color-primary); line-height: 1; margin-bottom: 8px; }
.pim-drop-main { font-size:var(--font-size-sm); color: var(--color-text); }
.pim-drop-sub { margin-top: 4px; font-size:var(--font-size-aux); color: var(--color-text-tertiary); }
.pim-file-row { width: 100%; display: flex; align-items: center; justify-content: space-between; gap: 12px; text-align: left; }
.pim-file-name { font-size:var(--font-size-sm); font-weight: 600; color: var(--color-text); word-break: break-all; }
.pim-alert { padding: 9px 12px; border-radius: 6px; font-size:var(--font-size-sm); line-height: 1.6; }
.pim-alert.err { background: color-mix(in srgb, var(--color-danger) 10%, transparent); color: var(--color-danger); border: 1px solid color-mix(in srgb, var(--color-danger) 25%, transparent); }
.pim-note { font-size:var(--font-size-aux); color: var(--color-text-tertiary); line-height: 1.7; }
.pim-card { border: 1px solid var(--color-border-light); border-radius: 8px; padding: 10px 12px; background: var(--color-bg); }
.pim-card-head { display: flex; align-items: center; gap: 8px; font-size:var(--font-size-sm); margin-bottom: 8px; flex-wrap: wrap; }
.pim-chips { display: flex; gap: 6px; flex-wrap: wrap; }
.pim-chip { font-size:var(--font-size-aux); padding: 2px 8px; border-radius: 4px; background: var(--color-bg-layout); color: var(--color-text-secondary); }
.pim-stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
.pim-stat { border: 1px solid var(--color-border-light); border-radius: 8px; padding: 10px 12px; background: var(--color-bg-layout); }
.pim-stat .lab { font-size:var(--font-size-aux); color: var(--color-text-secondary); }
.pim-stat .val { font-size:var(--font-size-metric-sm); font-weight: 700; line-height: 1.3; margin-top: 2px; color: var(--color-text); }
.pim-stat.ok .val { color: var(--color-success); }
.pim-stat.info .val { color: var(--color-primary); }
.pim-stat.danger .val { color: var(--color-danger); }
.pim-table-wrap { overflow-x: auto; max-height: 240px; overflow-y: auto; }
.pim-table { width: 100%; border-collapse: collapse; font-size:var(--font-size-sm); }
.pim-table th { position: sticky; top: 0; background: var(--color-bg-layout); color: var(--color-text-secondary); font-weight: 500; text-align: left; padding: 7px 9px; white-space: nowrap; border-bottom: 1px solid var(--color-border-light); z-index: 1; }
.pim-table td { padding: 8px 9px; border-bottom: 1px solid var(--color-border-light); vertical-align: middle; color: var(--color-text); }
.pim-table tr:last-child td { border-bottom: none; }
.pim-cell-main { font-weight: 500; word-break: break-all; }
.pim-cell-sub { font-size:var(--font-size-aux); color: var(--color-text-tertiary); }
.pim-mono { font-family: var(--font-mono); font-size:var(--font-size-aux); color: var(--color-text-secondary); }
.pim-err-text { color: var(--color-danger); }
.pim-empty { text-align: center; padding: 30px 12px; color: var(--color-text-tertiary); font-size:var(--font-size-sm); }
.pim-empty.small { padding: 12px; }
.pim-pill { display: inline-flex; align-items: center; gap: 4px; padding: 1px 8px; border-radius: var(--radius-pill); font-size:var(--font-size-aux); line-height: 20px; white-space: nowrap; background: var(--color-bg-layout); color: var(--color-text-secondary); }
.pim-pill i { width: 5px; height: 5px; border-radius: 50%; background: currentColor; display: inline-block; }
.pim-pill.ok { background: color-mix(in srgb, var(--color-success) 12%, transparent); color: var(--color-success); }
.pim-pill.warn { background: color-mix(in srgb, var(--color-warning) 14%, transparent); color: var(--color-warning); }
.pim-pill.danger { background: color-mix(in srgb, var(--color-danger) 12%, transparent); color: var(--color-danger); }
.pim-pill.info { background: var(--color-primary-bg); color: var(--color-primary); }
.pim-pill.muted { background: var(--color-bg-layout); color: var(--color-text-tertiary); }
.pim-link-btn { border: none; background: transparent; color: var(--color-primary); cursor: pointer; font-size:var(--font-size-sm); padding: 2px 4px; font-family: var(--font-family); white-space: nowrap; }
.pim-link-btn:hover { text-decoration: underline; }
.pim-link-btn.danger { color: var(--color-danger); }
.pim-select { height: 30px; max-width: 230px; padding: 0 8px; border: 1px solid var(--color-border-light); border-radius: 6px; background: var(--color-bg); color: var(--color-text); font-size:var(--font-size-aux); }
.pim-num { font-family: var(--font-mono); }
.pim-num.ok { color: var(--color-success); }
.pim-num.info { color: var(--color-primary); }
.pim-num.danger { color: var(--color-danger); }
.pim-disabled-text { font-size:var(--font-size-aux); color: var(--color-text-tertiary); }
.pim-result-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; font-size:var(--font-size-body); }
.pim-submask { position: absolute; inset: 0; background: rgba(0, 0, 0, .28); display: flex; align-items: center; justify-content: center; padding: 16px; z-index: 5; }
.pim-submodal { background: var(--color-bg); border-radius: 10px; width: min(680px, 96%); max-height: 88%; display: flex; flex-direction: column; box-shadow: var(--shadow-pop); overflow: hidden; }
@media (max-width: 640px) {
  .pim-stats { grid-template-columns: repeat(2, 1fr); }
  .pim-body { padding: 12px; }
  .pim-head { padding: 12px; }
}
</style>