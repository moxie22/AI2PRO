<template>
  <section class="view" id="view-kb">
    <div class="view-scroll view-col">
      <ActionBar back back-label="返回工作台" back-view="overview" title="知识库"
        :actions="can('btn:kb:save') ? [{ key: 'upload', label: '上传文档', kind: 'primary', icon: '＋' }] : []"
        @action="onBarAction" />

      <div class="wiki-shell">
        <aside class="wiki-side">
          <div class="wiki-search">
            <input id="kbWikiQuery" type="text" class="ui-input" v-model="query"
              placeholder="搜索知识库任意文档" @keydown.enter="doSearch">
            <button id="kbWikiSearchBtn" class="ui-btn ui-btn-primary" @click="doSearch">搜索</button>
          </div>
          <button id="kbWikiHome" class="wiki-home" :class="{ active: mode === 'home' }" @click="showHome">
            <span class="wiki-home-ico">⌂</span>主页
          </button>
          <div class="wiki-tree-head">
            <span>知识库</span>
            <button v-if="can('btn:kb:save')" id="kbWikiAddLib" class="ui-btn ui-btn-other"
              @click="openLibModal()">新增库</button>
          </div>
          <div class="wiki-tree">
            <div v-for="lib in libraries" :key="lib.id" class="wiki-lib">
              <div class="wiki-lib-row" :class="{ active: mode === 'library' && currentLibId === lib.id }">
                <button class="wiki-caret" :title="expanded[lib.id] ? '收起' : '展开'"
                  @click="toggleExpand(lib.id)">{{ expanded[lib.id] ? '▾' : '▸' }}</button>
                <button class="wiki-lib-name" @click="openLibrary(lib.id)">{{ lib.name }}</button>
                <span class="wiki-num">{{ lib.doc_count }}</span>
                <button v-if="can('btn:kb:save')" class="ui-btn ui-btn-link" title="编辑库"
                  @click="openLibModal(lib)">✎</button>
                <button v-if="can('btn:kb:delete')" class="ui-btn ui-btn-link danger" title="删除库"
                  @click="removeLibrary(lib)">×</button>
              </div>
              <div v-show="expanded[lib.id]" class="wiki-docs">
                <button v-for="d in docsByLib(lib.id)" :key="d.id" class="wiki-doc-item"
                  :class="{ active: mode === 'doc' && currentDocId === d.id }"
                  :title="d.title + ' · 调用 ' + d.call_count + ' 次'"
                  @click="openDoc(d.id)">
                  <span class="wiki-doc-mark">§</span>
                  <span class="wiki-doc-title">{{ d.title }}</span>
                  <span class="wiki-num">{{ d.call_count }}</span>
                </button>
                <div v-if="!docsByLib(lib.id).length" class="wiki-empty-sm">暂无文档</div>
              </div>
            </div>
            <div v-if="!libraries.length" class="ui-empty-sm wiki-side-empty">
              还没有知识库，点「新增库」开始。
            </div>
          </div>
        </aside>

        <main class="wiki-main">
          <div v-if="mode === 'search'" class="wiki-article">
            <h1 class="wiki-title">检索结果</h1>
            <p class="wiki-sub">关键词「{{ searchedQuery }}」· {{ searchHits.length }} 份文档命中</p>
            <div v-if="!searchHits.length" class="ui-empty-card">没有命中文档，换个关键词试试。</div>
            <div v-for="h in searchHits" :key="h.doc_id" class="wiki-hit" @click="openDoc(h.doc_id)">
              <div class="wiki-hit-title">{{ h.title }}</div>
              <div class="wiki-hit-snippet">{{ h.snippet }}</div>
            </div>
          </div>

          <div v-else-if="mode === 'home'" class="wiki-article">
            <h1 class="wiki-title">知识库主页</h1>
            <p class="wiki-intro">{{ overview.intro }}</p>
            <div class="ui-stats wiki-stats">
              <div class="ui-stat"><span class="ui-stat-label">知识库</span><b class="ui-stat-num">{{ overview.stats.libraries }}</b></div>
              <div class="ui-stat"><span class="ui-stat-label">文档</span><b class="ui-stat-num">{{ overview.stats.docs }}</b></div>
              <div class="ui-stat"><span class="ui-stat-label">留言</span><b class="ui-stat-num">{{ overview.stats.comments }}</b></div>
              <div class="ui-stat"><span class="ui-stat-label">调用次数</span><b class="ui-stat-num">{{ overview.stats.calls }}</b></div>
            </div>
            <h2 class="wiki-h2">最近上传</h2>
            <div v-if="!overview.recent_docs.length" class="ui-empty-sm">暂无文档</div>
            <div v-for="d in overview.recent_docs" :key="d.id" class="wiki-row" @click="openDoc(d.id)">
              <span class="wiki-doc-mark">§</span>
              <span class="wiki-row-main">{{ d.title }}</span>
              <span class="wiki-row-meta">{{ d.library_name }} · {{ d.uploaded_by }} · {{ d.uploaded_at }}</span>
              <span class="wiki-num">{{ d.call_count }} 次</span>
            </div>
            <h2 class="wiki-h2">高频调用</h2>
            <div v-if="!overview.top_docs.length" class="ui-empty-sm">暂无调用记录</div>
            <div v-for="d in overview.top_docs" :key="d.id" class="wiki-row" @click="openDoc(d.id)">
              <span class="wiki-doc-mark">§</span>
              <span class="wiki-row-main">{{ d.title }}</span>
              <span class="wiki-row-meta">{{ d.uploaded_by }} · {{ d.uploaded_at }}</span>
              <span class="wiki-num">{{ d.call_count }} 次</span>
            </div>
          </div>

          <div v-else-if="mode === 'library' && currentLibrary" class="wiki-article">
            <h1 class="wiki-title">{{ currentLibrary.name }}</h1>
            <p v-if="currentLibrary.description" class="wiki-intro">{{ currentLibrary.description }}</p>
            <p class="wiki-sub">创建者 {{ currentLibrary.created_by }} · 创建时间 {{ currentLibrary.created_at }} · 文档 {{ currentLibrary.doc_count }} 份</p>
            <div class="ui-table-wrap">
              <table class="ui-table">
                <thead><tr>
                  <th>文档标题</th><th>格式</th><th>上传者</th><th>上传时间</th><th>调用次数</th><th>操作</th>
                </tr></thead>
                <tbody>
                  <tr v-for="d in libraryDocs" :key="d.id">
                    <td class="ui-table-main"><a href="javascript:;" @click="openDoc(d.id)">{{ d.title }}</a></td>
                    <td><span class="ui-tag ui-tag-gray">{{ (d.ext || '').replace('.', '').toUpperCase() }}</span></td>
                    <td>{{ d.uploaded_by }}</td>
                    <td>{{ d.uploaded_at }}</td>
                    <td class="ui-table-num">{{ d.call_count }}</td>
                    <td>
                      <div class="ui-row-actions">
                        <button class="ui-btn ui-btn-other" @click="openDoc(d.id)">预览</button>
                        <button v-if="can('btn:kb:delete')" class="ui-btn ui-btn-danger-plain"
                          @click="removeDoc(d)">删除</button>
                      </div>
                    </td>
                  </tr>
                  <tr v-if="!libraryDocs.length"><td colspan="6" class="ui-table-empty">库内暂无文档</td></tr>
                </tbody>
              </table>
            </div>
          </div>

          <div v-else-if="mode === 'doc' && currentDoc" class="wiki-article">
            <h1 class="wiki-title">{{ currentDoc.title }}</h1>
            <div class="wiki-meta">
              <span>所属库 <b>{{ currentDoc.library_name }}</b></span>
              <span>上传者 <b>{{ currentDoc.uploaded_by }}</b></span>
              <span>上传时间 <b>{{ currentDoc.uploaded_at }}</b></span>
              <span>被调用 <b id="kbWikiDocCalls">{{ currentDoc.call_count }}</b> 次</span>
              <span>格式 <b>{{ (currentDoc.ext || '').replace('.', '').toUpperCase() }}</b></span>
              <span>大小 <b>{{ fmtSize(currentDoc.size) }}</b></span>
            </div>
            <div class="wiki-actions">
              <button id="kbWikiDownload" class="ui-btn ui-btn-other"
                @click="downloadFile(currentDoc.file_id, currentDoc.original_name || currentDoc.title)">下载原文件</button>
              <button v-if="can('btn:kb:save')" id="kbWikiUpdateDoc" class="ui-btn ui-btn-primary"
                @click="openUpload(currentDoc)">上传更新版本</button>
              <button v-if="can('btn:kb:delete')" class="ui-btn ui-btn-danger-plain"
                @click="removeDoc(currentDoc)">删除文档</button>
            </div>
            <div id="kbWikiPreview" class="wiki-preview">
              <div v-if="loadingPreview" class="ui-empty-sm">预览加载中…</div>
              <img v-else-if="preview.kind === 'image'" class="wiki-preview-img" :src="preview.blobUrl || preview.downloadUrl" :alt="currentDoc.title">
              <iframe v-else-if="preview.kind === 'pdf'" class="wiki-preview-pdf" :src="preview.blobUrl || preview.downloadUrl" title="文档预览"></iframe>
              <div v-else-if="preview.kind === 'html'" class="wiki-doc-html" v-html="preview.html"></div>
              <div v-else class="ui-empty-card">
                <p>{{ preview.message || '该格式暂不支持在线预览，请下载查看' }}</p>
                <button class="ui-btn ui-btn-primary"
                  @click="downloadFile(currentDoc.file_id, currentDoc.original_name || currentDoc.title)">下载查看</button>
              </div>
            </div>
          </div>

          <div v-else class="wiki-article">
            <div class="ui-empty-card">从左侧选择主页、知识库或文档开始浏览。</div>
          </div>
        </main>

        <aside v-if="mode === 'doc' && currentDoc" class="wiki-discuss" id="kbWikiDiscuss">
          <div class="wiki-discuss-head">讨论 <span class="wiki-num">{{ comments.length }}</span></div>
          <div class="wiki-comment-list">
            <div v-for="c in comments" :key="c.id" class="wiki-comment">
              <span class="wiki-avatar">{{ (c.author || '用').slice(0, 1).toUpperCase() }}</span>
              <div class="wiki-comment-body">
                <div class="wiki-comment-meta">
                  <b>{{ c.author }}</b>
                  <span>{{ c.created_at }}</span>
                  <button v-if="c.author === myName" class="ui-btn ui-btn-link danger" title="删除留言" @click="removeComment(c)">×</button>
                </div>
                <div class="wiki-comment-text">{{ c.content }}</div>
              </div>
            </div>
            <div v-if="!comments.length" class="wiki-empty-sm">还没有留言，发表第一条看法。</div>
          </div>
          <div class="wiki-comment-form">
            <textarea id="kbWikiComment" class="ui-textarea" rows="3" v-model="commentText"
              placeholder="发表你的看法，Ctrl + Enter 发布" @keydown.ctrl.enter="addComment"></textarea>
            <button id="kbWikiCommentSend" class="ui-btn ui-btn-primary" @click="addComment">发布</button>
          </div>
        </aside>
      </div>
    </div>

    <ModalDialog v-model="libModal" :title="libForm.id ? '编辑知识库' : '新增知识库'" width="narrow">
      <div class="ui-form">
        <div class="ui-form-field"><label>库名称</label>
          <input id="kbWikiLibName" type="text" class="ui-input" v-model="libForm.name" placeholder="例如：产品资料">
        </div>
        <div class="ui-form-field"><label>库说明</label>
          <textarea class="ui-textarea" rows="3" v-model="libForm.description" placeholder="这个库收录的资料范围"></textarea>
        </div>
      </div>
      <template #footer>
        <button class="ui-btn ui-btn-other" @click="libModal = false">取消</button>
        <button id="kbWikiLibSave" class="ui-btn ui-btn-primary" @click="saveLibrary">保存</button>
      </template>
    </ModalDialog>

    <ModalDialog v-model="uploadModal" title="上传知识库文档" width="narrow">
      <div class="ui-form">
        <div class="ui-form-field"><label>所属库</label>
          <select class="ui-select" v-model="uploadForm.libraryId" :disabled="!!uploadForm.replaceDocId">
            <option v-for="l in libraries" :key="l.id" :value="l.id">{{ l.name }}</option>
          </select>
        </div>
        <div class="ui-form-field"><label>文档标题</label>
          <input id="kbWikiDocTitle" type="text" class="ui-input" v-model="uploadForm.title" placeholder="留空则使用文件名">
        </div>
        <div class="ui-form-field"><label>选择文件</label>
          <input id="kbWikiDocFile" type="file" class="ui-input" :accept="ACCEPT" @change="onFileChange">
          <p class="wiki-sub">支持 jpg、png、pdf、Word、Excel、PPT、txt、md、csv，单文件不超过 30MB。</p>
          <p v-if="uploadForm.replaceDocId" class="wiki-sub">上传后将以新文档入库，旧版文档不会在原记录上修改。</p>
        </div>
      </div>
      <template #footer>
        <button class="ui-btn ui-btn-other" @click="uploadModal = false">取消</button>
        <button id="kbWikiDocUpload" class="ui-btn ui-btn-primary" :disabled="uploading"
          @click="submitUpload">{{ uploading ? '上传中…' : '上传入库' }}</button>
      </template>
    </ModalDialog>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { store, can, showToast } from '../../store'
import { api } from '../../api'
import ActionBar from '../../components/dash/ActionBar.vue'
import ModalDialog from '../../components/ModalDialog.vue'

const ACCEPT = '.jpg,.jpeg,.png,.gif,.webp,.svg,.pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.txt,.md,.csv'
const mode = ref('home')
const libraries = ref([])
const docs = ref([])
const overview = ref({ intro: '', stats: { libraries: 0, docs: 0, comments: 0, calls: 0 }, recent_docs: [], top_docs: [] })
const expanded = reactive({})
const query = ref('')
const searchedQuery = ref('')
const searchHits = ref([])
const currentLibId = ref('')
const currentDocId = ref('')
const currentDoc = ref(null)
const preview = ref({ kind: '', html: '', message: '', downloadUrl: '' })
const loadingPreview = ref(false)
let previewBlobUrl = ''
const comments = ref([])
const commentText = ref('')
const libModal = ref(false)
const libForm = reactive({ id: '', name: '', description: '' })
const uploadModal = ref(false)
const uploading = ref(false)
const uploadForm = reactive({ libraryId: '', title: '', file: null, replaceDocId: '' })

const myName = computed(() => (store.user && (store.user.display_name || store.user.username)) || '')
const currentLibrary = computed(() => libraries.value.find(l => l.id === currentLibId.value) || null)
const libraryDocs = computed(() => docs.value.filter(d => d.library_id === currentLibId.value)
  .sort((a, b) => String(b.uploaded_at || '').localeCompare(String(a.uploaded_at || ''))))

function docsByLib(id) {
  return docs.value.filter(d => d.library_id === id)
    .sort((a, b) => String(b.uploaded_at || '').localeCompare(String(a.uploaded_at || '')))
}
function fmtSize(n) {
  const v = Number(n || 0)
  if (v < 1024) return v + ' B'
  if (v < 1024 * 1024) return (v / 1024).toFixed(1) + ' KB'
  return (v / 1024 / 1024).toFixed(1) + ' MB'
}
function toggleExpand(id) { expanded[id] = !expanded[id] }
function onBarAction(key) { if (key === 'upload') openUpload() }

async function reloadAll() {
  try {
    const [ov, libs, ds] = await Promise.all([api.wikiOverview(), api.wikiLibraries(), api.wikiDocs()])
    overview.value = ov || overview.value
    libraries.value = (libs && libs.items) || []
    docs.value = (ds && ds.items) || []
    libraries.value.forEach(l => { if (expanded[l.id] === undefined) expanded[l.id] = true })
  } catch (e) {
    showToast('知识库加载失败：' + e.message, 'err')
  }
}
function showHome() { mode.value = 'home'; currentDocId.value = ''; currentLibId.value = '' }
function openLibrary(id) {
  mode.value = 'library'
  currentLibId.value = id
  currentDocId.value = ''
  expanded[id] = true
}
async function downloadFile(fileId, name) {
  const blob = await api.getBlob('/api/file/download?id=' + encodeURIComponent(fileId))
  if (!blob) { showToast('下载失败，请重新登录后重试', 'err'); return }
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name || 'download'
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}
async function openDoc(id) {
  mode.value = 'doc'
  currentDocId.value = id
  currentDoc.value = null
  if (previewBlobUrl) { URL.revokeObjectURL(previewBlobUrl); previewBlobUrl = '' }
  preview.value = { kind: '', html: '', message: '', downloadUrl: '' }
  loadingPreview.value = true
  try {
    const detail = await api.wikiDocDetail(id)
    currentDoc.value = detail.doc
    currentLibId.value = detail.doc.library_id
    expanded[currentLibId.value] = true
    const fileUrl = '/api/file/download?id=' + detail.doc.file_id
    const p = await api.filePreview(detail.doc.file_id)
    const pv = p && p.ok ? p : { kind: 'unsupported', message: (p && p.message) || '预览生成失败', downloadUrl: fileUrl }
    if ((pv.kind === 'image' || pv.kind === 'pdf') && pv.downloadUrl) {
      const blob = await api.getBlob(pv.downloadUrl)
      if (blob) { previewBlobUrl = URL.createObjectURL(blob); pv.blobUrl = previewBlobUrl }
    }
    preview.value = pv
    const cs = await api.wikiComments(id)
    comments.value = (cs && cs.items) || []
    await reloadAll()
    currentDoc.value = docs.value.find(d => d.id === id) || detail.doc
    return true
  } catch (e) {
    showToast('文档打开失败：' + e.message, 'err')
    preview.value = { kind: 'unsupported', message: '文档打开失败', downloadUrl: '' }
    return false
  } finally {
    loadingPreview.value = false
  }
}
async function doSearch() {
  const q = query.value.trim()
  if (!q) { showToast('先输入搜索关键词', 'err'); return }
  searchedQuery.value = q
  searchHits.value = []
  try {
    const d = await api.wikiSearch(q)
    searchHits.value = (d && d.hits) || []
    mode.value = 'search'
    await reloadAll()
  } catch (e) {
    showToast('检索失败：' + e.message, 'err')
  }
}

function openLibModal(lib) {
  libForm.id = lib ? lib.id : ''
  libForm.name = lib ? lib.name : ''
  libForm.description = lib ? (lib.description || '') : ''
  libModal.value = true
}
async function saveLibrary() {
  if (!libForm.name.trim()) { showToast('请填写库名称', 'err'); return }
  try {
    const res = libForm.id ? await api.wikiUpdateLibrary({ ...libForm })
      : await api.wikiCreateLibrary({ name: libForm.name, description: libForm.description })
    if (!res.ok || !res.data.ok) { showToast('保存失败：' + (res.data.error || res.status), 'err'); return }
    const id = res.data.library.id
    libModal.value = false
    await reloadAll()
    openLibrary(id)
    showToast('知识库已保存', 'ok')
  } catch (e) { showToast('保存失败：' + e.message, 'err') }
}
async function removeLibrary(lib) {
  if (!confirm('删除库「' + lib.name + '」？库下 ' + lib.doc_count + ' 份文档及其留言会一并删除。')) return
  try {
    const res = await api.wikiDeleteLibrary(lib.id)
    if (!res.ok) { showToast('删除失败：' + (res.data.error || res.status), 'err'); return }
    if (currentLibId.value === lib.id) showHome()
    await reloadAll()
    showToast('知识库已删除', 'ok')
  } catch (e) { showToast('删除失败：' + e.message, 'err') }
}
async function removeDoc(d) {
  if (!confirm('删除文档「' + d.title + '」？其留言会一并删除。')) return
  try {
    const res = await api.wikiDeleteDoc(d.id)
    if (!res.ok) { showToast('删除失败：' + (res.data.error || res.status), 'err'); return }
    if (currentDocId.value === d.id) openLibrary(d.library_id)
    await reloadAll()
    showToast('文档已删除', 'ok')
  } catch (e) { showToast('删除失败：' + e.message, 'err') }
}

function openUpload(doc) {
  if (!libraries.value.length) { showToast('请先新增知识库', 'err'); return }
  uploadForm.libraryId = doc ? doc.library_id : (currentLibId.value || (libraries.value[0] && libraries.value[0].id) || '')
  uploadForm.title = doc ? doc.title : ''
  uploadForm.file = null
  uploadForm.replaceDocId = doc ? doc.id : ''
  const fi = document.getElementById('kbWikiDocFile')
  if (fi) fi.value = ''
  uploadModal.value = true
}
function onFileChange(e) {
  uploadForm.file = e.target.files && e.target.files[0] ? e.target.files[0] : null
  if (uploadForm.file && !uploadForm.title) uploadForm.title = uploadForm.file.name.replace(/\.[^.]+$/, '')
}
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
async function submitUpload() {
  if (!uploadForm.libraryId) { showToast('请先选择所属库', 'err'); return }
  if (!uploadForm.file) { showToast('请选择要上传的文件', 'err'); return }
  if (uploadForm.file.size > 30 * 1024 * 1024) { showToast('文件超过 30MB', 'err'); return }
  uploading.value = true
  try {
    const data = await readBase64(uploadForm.file)
    const res = await api.wikiUpload({
      library_id: uploadForm.libraryId,
      original_name: uploadForm.file.name,
      title: uploadForm.title.trim() || uploadForm.file.name.replace(/\.[^.]+$/, ''),
      data,
      replace_doc_id: uploadForm.replaceDocId
    })
    if (!res.ok || !res.data || !res.data.ok) {
      const allowed = (res.data && res.data.allowed) ? '，支持：' + res.data.allowed.join('、') : ''
      showToast('上传失败：' + ((res.data && res.data.error) || res.status) + allowed, 'err')
      return
    }
    const doc = res.data.doc
    uploadModal.value = false
    await reloadAll()
    expanded[doc.library_id] = true
    currentLibId.value = doc.library_id
    const opened = await openDoc(doc.id)
    if (!opened) openLibrary(doc.library_id)
    showToast(uploadForm.replaceDocId ? '新版本已入库，旧文档已移除' : '文档已入库', 'ok')
  } catch (e) {
    showToast('上传失败：' + e.message, 'err')
  } finally {
    uploading.value = false
  }
}

async function addComment() {
  const text = commentText.value.trim()
  if (!text) { showToast('请输入留言内容', 'err'); return }
  try {
    const res = await api.wikiAddComment({ doc_id: currentDocId.value, content: text })
    if (!res.ok || !res.data.ok) { showToast('发布失败：' + (res.data.error || res.status), 'err'); return }
    commentText.value = ''
    const cs = await api.wikiComments(currentDocId.value)
    comments.value = (cs && cs.items) || []
    await reloadAll()
    if (currentDoc.value) currentDoc.value.comment_count = comments.value.length
  } catch (e) { showToast('发布失败：' + e.message, 'err') }
}
async function removeComment(c) {
  try {
    const res = await api.wikiDeleteComment(c.id)
    if (!res.ok) { showToast('删除失败：' + (res.data.error || res.status), 'err'); return }
    comments.value = comments.value.filter(x => x.id !== c.id)
    await reloadAll()
  } catch (e) { showToast('删除失败：' + e.message, 'err') }
}

onMounted(reloadAll)
</script>

<style scoped>
.wiki-shell{display:grid;grid-template-columns:250px minmax(0,1fr) 276px;min-height:calc(100vh - 172px);border:1px solid var(--line);border-radius:8px;background:var(--card);overflow:hidden}
.wiki-side{border-right:1px solid var(--line);background:var(--sidebar);display:flex;flex-direction:column;min-width:0;overflow:hidden}
.wiki-search{display:flex;gap:6px;padding:10px;border-bottom:1px solid var(--line2)}
.wiki-search .ui-input{min-width:0;font-size:12px;padding:5px 8px}
.wiki-home{display:flex;align-items:center;gap:7px;margin:8px 8px 0;padding:7px 10px;border:0;border-radius:6px;background:transparent;color:var(--txt);font-size:13px;font-weight:600;cursor:pointer;text-align:left}
.wiki-home:hover{background:var(--color-bg-hover)}
.wiki-home.active{background:var(--color-primary-bg);color:var(--brand)}
.wiki-home-ico{font-size:15px;line-height:1}
.wiki-tree-head{display:flex;align-items:center;justify-content:space-between;padding:12px 10px 6px;font-size:12px;font-weight:600;color:var(--muted)}
.wiki-tree{flex:1;overflow-y:auto;padding:0 6px 12px}
.wiki-lib{margin-bottom:2px}
.wiki-lib-row{display:flex;align-items:center;gap:2px;padding:5px 4px;border-radius:6px;min-width:0}
.wiki-lib-row:hover{background:var(--color-bg-hover)}
.wiki-lib-row.active{background:var(--color-primary-bg);color:var(--brand)}
.wiki-caret{border:0;background:transparent;color:var(--muted);cursor:pointer;padding:0 3px;font-size:10px}
.wiki-lib-name{flex:1;min-width:0;border:0;background:transparent;color:inherit;font-size:12.5px;font-weight:600;cursor:pointer;text-align:left;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.wiki-docs{padding:2px 0 4px 14px;margin-left:12px;border-left:1px solid var(--line2)}
.wiki-doc-item{display:flex;align-items:center;gap:6px;width:100%;border:0;border-left:2px solid transparent;background:transparent;color:var(--color-text-secondary);padding:5px 6px;font-size:12px;cursor:pointer;text-align:left;min-width:0}
.wiki-doc-item:hover{background:var(--color-bg-hover)}
.wiki-doc-item.active{background:var(--color-primary-bg);border-left-color:var(--brand);color:var(--brand)}
.wiki-doc-mark{font-family:Georgia,serif;color:var(--muted);flex:0 0 auto}
.wiki-doc-title{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.wiki-num{font-size:11px;color:var(--muted);flex:0 0 auto}


.wiki-empty-sm{font-size:12px;color:var(--muted);padding:8px 10px}
.wiki-side-empty{padding:12px 10px}
.wiki-main{min-width:0;overflow-y:auto;padding:26px 34px 40px;background:var(--card)}
.wiki-article{max-width:960px}
.wiki-title{font-size:20px;font-weight:700;margin:0 0 10px;color:var(--txt)}
.wiki-intro{font-size:13px;line-height:1.8;color:var(--color-text-secondary);margin:0 0 18px}
.wiki-sub{font-size:12px;color:var(--muted);margin:0 0 16px}
.wiki-h2{font-size:15px;font-weight:600;margin:24px 0 10px;padding-bottom:6px;border-bottom:1px solid var(--line)}
.wiki-stats{margin-bottom:24px}
.wiki-row{display:flex;align-items:center;gap:10px;padding:8px 4px;border-bottom:1px solid var(--line);font-size:12.5px;cursor:pointer}
.wiki-row:hover{background:var(--color-bg-hover)}
.wiki-row-main{flex:1;min-width:0;color:var(--brand);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.wiki-row-meta{color:var(--muted);font-size:11.5px}
.wiki-actions{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0 18px}
.wiki-meta{display:flex;flex-wrap:wrap;gap:8px 18px;padding:10px 12px;background:var(--card2);border:1px solid var(--line);border-radius:6px;font-size:12px;color:var(--muted)}
.wiki-meta b{color:var(--txt);font-weight:600}
.wiki-preview{border:1px solid var(--line);border-radius:8px;padding:18px;background:#fff;min-height:320px;overflow:auto}
.wiki-preview-img{max-width:100%;border-radius:6px;display:block;margin:0 auto}
.wiki-preview-pdf{width:100%;height:640px;border:0}
.wiki-discuss{border-left:1px solid var(--line);background:var(--card2);display:flex;flex-direction:column;min-width:0;overflow:hidden}
.wiki-discuss-head{padding:13px 14px;border-bottom:1px solid var(--line);font-size:13px;font-weight:600;display:flex;align-items:center;gap:6px}
.wiki-comment-list{flex:1;overflow-y:auto;padding:12px 14px}
.wiki-comment{display:flex;gap:9px;margin-bottom:14px}
.wiki-avatar{width:28px;height:28px;border-radius:50%;background:var(--brand);color:#fff;font-size:12px;font-weight:700;display:flex;align-items:center;justify-content:center;flex:0 0 auto}
.wiki-comment-body{flex:1;min-width:0}
.wiki-comment-meta{display:flex;align-items:center;gap:8px;font-size:11.5px;color:var(--muted);margin-bottom:3px}
.wiki-comment-meta b{color:var(--txt);font-size:12px}
.wiki-comment-meta .ui-btn-link{margin-left:auto}
.wiki-comment-text{font-size:12.5px;line-height:1.6;color:var(--color-text-secondary);white-space:pre-wrap;word-break:break-word}
.wiki-comment-form{padding:10px 12px 14px;border-top:1px solid var(--line);display:flex;flex-direction:column;gap:8px}
.wiki-comment-form .ui-textarea{font-size:12px;padding:7px 9px}
.wiki-comment-form .ui-btn{align-self:flex-end}
.wiki-hit{padding:12px 14px;border:1px solid var(--line);border-radius:7px;margin-bottom:10px;cursor:pointer;background:#fff}
.wiki-hit:hover{border-color:var(--brand)}
.wiki-hit-title{font-size:13.5px;font-weight:600;color:var(--brand);margin-bottom:5px}
.wiki-hit-snippet{font-size:12px;line-height:1.6;color:var(--color-text-secondary)}
.wiki-doc-html :deep(h2){font-size:17px;margin:18px 0 10px;padding-bottom:5px;border-bottom:1px solid var(--line)}
.wiki-doc-html :deep(h3){font-size:14.5px;margin:16px 0 8px}
.wiki-doc-html :deep(p){font-size:13px;line-height:1.85;margin:8px 0;color:var(--color-text-secondary);white-space:pre-wrap}
.wiki-doc-html :deep(table){width:100%;border-collapse:collapse;margin:10px 0;font-size:12px}
.wiki-doc-html :deep(th),.wiki-doc-html :deep(td){border:1px solid var(--line);padding:6px 9px;text-align:left;vertical-align:top}
.wiki-doc-html :deep(th){background:var(--card2);font-weight:600}
.wiki-doc-html :deep(.doc-slide){margin-bottom:22px;padding-bottom:12px;border-bottom:1px dashed var(--line)}
.wiki-doc-html :deep(.doc-text){font-size:12.5px;line-height:1.7;white-space:pre-wrap;word-break:break-word}
.wiki-doc-html :deep(.doc-muted){color:var(--muted)}
@media(max-width:1100px){.wiki-shell{grid-template-columns:210px minmax(0,1fr)}.wiki-discuss{grid-column:1 / -1;border-left:0;border-top:1px solid var(--line);max-height:320px}}
</style>
