<template>
  <section class="view active" id="view-system-config">
    <div class="view-scroll view-col">
      <ActionBar back back-label="返回工作台" title="系统配置"
        :actions="canSave ? [{ key: 'save', label: saving ? '保存中...' : '保存配置', kind: 'primary', icon: '✓' }] : []"
        @action="onBarAction" />

      <div class="sc-tabs" role="tablist">
        <button v-for="t in tabs" :key="t.key" type="button" role="tab"
          class="sc-tab" :class="{ active: tab === t.key }" :data-tab="t.key"
          :aria-selected="tab === t.key" @click="tab = t.key">{{ t.label }}</button>
      </div>

      <div class="sc-pane" v-show="tab === 'brand'">
        <div class="ui-card">
          <h4 class="ui-card-title">站点品牌</h4>
          <div class="sc-fields">
            <label class="ui-field">首页名称
              <input class="ui-input" v-model.trim="form.site_name" maxlength="40" placeholder="wuhuanjun">
            </label>
            <label class="ui-field">备案号
              <input class="ui-input" v-model.trim="form.icp_no" maxlength="80">
            </label>
            <label class="ui-field">页脚文案
              <input class="ui-input" v-model.trim="form.footer_text" maxlength="80">
            </label>
          </div>
        </div>
      </div>

      <div class="sc-pane" v-show="tab === 'home'">
        <div class="ui-card">
          <h4 class="ui-card-title">首页呈现</h4>
          <div class="sc-switches">
            <label class="sc-switch"><span>自动播放</span>
              <input type="checkbox" v-model="form.hero_autoplay" :disabled="!canSave">
              <i></i>
            </label>
            <label class="sc-switch"><span>延迟加载视频</span>
              <input type="checkbox" v-model="form.hero_defer_load" :disabled="!canSave">
              <i></i>
            </label>
          </div>
          <div class="sc-seg" role="group" aria-label="工作台默认布局">
            <button type="button" class="ui-btn" :class="form.default_layout === 'classic' ? 'ui-btn-primary' : 'ui-btn-other'"
              :disabled="!canSave" @click="form.default_layout = 'classic'">经典布局</button>
            <button type="button" class="ui-btn" :class="form.default_layout === 'new' ? 'ui-btn-primary' : 'ui-btn-other'"
              :disabled="!canSave" @click="form.default_layout = 'new'">新版布局</button>
          </div>
        </div>
      </div>

      <div class="sc-pane" v-show="tab === 'video'">
        <div class="ui-card">
          <h4 class="ui-card-title">首页视频</h4>
          <div class="sc-video-wrap">
            <div class="sc-preview">
              <video v-if="previewVideo" :src="previewVideo" :poster="previewPoster"
                controls muted playsinline preload="metadata"></video>
              <div v-else class="sc-empty">暂无视频</div>
            </div>
            <div class="sc-video-side">
              <div class="sc-upload-row">
                <button v-perm="'btn:system-config:save'" class="ui-btn ui-btn-other" :disabled="saving || analyzing" @click="pickVideo">
                  {{ analyzing ? '解析首帧中...' : (pendingVideo ? '重新选择视频' : '选择首页视频') }}
                </button>
                <button v-if="pendingVideo" class="ui-btn ui-btn-other" :disabled="saving" @click="clearPending">取消选择</button>
                <input ref="fileRef" class="sc-file" type="file" accept="video/mp4,video/webm" @change="onVideo">
              </div>
              <div v-if="pendingVideo" class="sc-meta">
                <span>{{ pendingVideo.name }} · {{ fmtSize(pendingVideo.size) }}</span>
                <span class="ui-tag ui-tag-ok">封面已同步生成</span>
              </div>
              <div v-else class="sc-meta">
                <span>{{ current.video_name || '—' }}</span>
                <span>{{ fmtSize(current.video_size) }}</span>
                <span>{{ current.poster_size ? fmtSize(current.poster_size) : '—' }}</span>
              </div>
              <div class="sc-meta">
                <span>版本 {{ current.version || '—' }}</span>
                <span>{{ current.updated_at || '—' }}</span>
                <span>{{ current.updated_by || '—' }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div class="sc-pane" v-show="tab === 'runtime'">
        <div class="sc-grid">
          <div class="ui-card">
            <h4 class="ui-card-title">运行参数</h4>
            <div class="sc-fields">
              <label class="ui-field">登录限流（次/分）
                <input class="ui-input" type="number" min="10" max="120" v-model.number="form.login_rate_limit">
              </label>
              <label class="ui-field">审核限流（次/分）
                <input class="ui-input" type="number" min="2" max="60" v-model.number="form.audit_rate_limit">
              </label>
              <label class="ui-field">请求体上限（MB）
                <input class="ui-input" type="number" min="20" max="200" v-model.number="form.max_body_mb">
              </label>
              <label class="ui-field">缓存压缩阈值（KB）
                <input class="ui-input" type="number" min="64" max="1024" v-model.number="form.cache_compress_kb">
              </label>
            </div>
          </div>

          <div class="ui-card">
            <h4 class="ui-card-title">会话与解析</h4>
            <div class="sc-fields">
              <label class="ui-field">会话有效期（小时）
                <input class="ui-input" type="number" min="1" max="72" v-model.number="form.session_ttl_hours">
              </label>
              <label class="ui-field">表格预览行数
                <input class="ui-input" type="number" min="30" max="300" v-model.number="form.doc_preview_rows">
              </label>
              <label class="ui-field">单文档切片上限
                <input class="ui-input" type="number" min="200" max="5000" v-model.number="form.doc_chunk_limit">
              </label>
            </div>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import ActionBar from '../../components/dash/ActionBar.vue'
import { api } from '../../api'
import { can, showToast } from '../../store'

const canSave = computed(() => can('btn:system-config:save'))
const tabs = [
  { key: 'brand', label: '站点品牌' },
  { key: 'home', label: '首页呈现' },
  { key: 'video', label: '首页视频' },
  { key: 'runtime', label: '运行参数' }
]
const tab = ref('brand')
const current = ref({})
const form = reactive({
  site_name: 'wuhuanjun', icp_no: '粤ICP备2026218807号', footer_text: 'wuhuanjun',
  hero_autoplay: true, hero_defer_load: true, default_layout: 'classic',
  login_rate_limit: 30, audit_rate_limit: 10, max_body_mb: 80, cache_compress_kb: 256,
  session_ttl_hours: 6, doc_preview_rows: 120, doc_chunk_limit: 2000
})
const saving = ref(false)
const analyzing = ref(false)
const pendingVideo = ref(null)
const pendingPoster = ref(null)
const previewVideo = ref('')
const previewPoster = ref('')
const fileRef = ref(null)
const KEYS = Object.keys(form)

function fmtSize(n) {
  const v = Number(n || 0)
  if (!v) return '—'
  return v >= 1024 * 1024 ? (v / 1024 / 1024).toFixed(1) + ' MB' : Math.ceil(v / 1024) + ' KB'
}

function extractFirstFrame(file) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file)
    const v = document.createElement('video')
    v.muted = true
    v.playsInline = true
    v.preload = 'auto'
    v.onloadeddata = () => {
      try {
        const canvas = document.createElement('canvas')
        canvas.width = v.videoWidth || 1920
        canvas.height = v.videoHeight || 1080
        canvas.getContext('2d').drawImage(v, 0, 0, canvas.width, canvas.height)
        canvas.toBlob(blob => {
          URL.revokeObjectURL(url)
          if (blob) resolve(blob)
          else reject(new Error('封面生成失败'))
        }, 'image/jpeg', 0.86)
      } catch (e) {
        URL.revokeObjectURL(url)
        reject(e)
      }
    }
    v.onerror = () => { URL.revokeObjectURL(url); reject(new Error('视频无法解析')) }
    v.src = url
  })
}

async function loadCurrent() {
  try {
    const cfg = await api.siteConfig()
    current.value = cfg || {}
    KEYS.forEach(k => { if (cfg && cfg[k] !== undefined) form[k] = cfg[k] })
    if (!pendingVideo.value) {
      previewVideo.value = (cfg && cfg.hero_video) || ''
      previewPoster.value = (cfg && cfg.hero_poster) || ''
    }
  } catch (e) {
    showToast('读取系统配置失败：' + e.message, 'err')
  }
}

function pickVideo() { if (fileRef.value) fileRef.value.click() }

async function onVideo(e) {
  const file = e.target.files && e.target.files[0]
  e.target.value = ''
  if (!file) return
  if (!/\.(mp4|webm)$/i.test(file.name)) { showToast('仅支持 MP4 / WebM 视频', 'err'); return }
  if (file.size > 80 * 1024 * 1024) { showToast('视频不能超过 80MB', 'err'); return }
  analyzing.value = true
  try {
    const poster = await extractFirstFrame(file)
    pendingVideo.value = file
    pendingPoster.value = poster
    previewVideo.value = URL.createObjectURL(file)
    previewPoster.value = URL.createObjectURL(poster)
  } catch (err) {
    showToast('读取视频首帧失败：' + err.message, 'err')
  } finally {
    analyzing.value = false
  }
}

function clearPending() {
  if (previewVideo.value && pendingVideo.value) URL.revokeObjectURL(previewVideo.value)
  if (previewPoster.value && pendingPoster.value) URL.revokeObjectURL(previewPoster.value)
  pendingVideo.value = null
  pendingPoster.value = null
  previewVideo.value = current.value.hero_video || ''
  previewPoster.value = current.value.hero_poster || ''
}

async function save() {
  const name = (form.site_name || '').trim()
  if (!name) { showToast('请填写首页名称', 'err'); return }
  saving.value = true
  try {
    const options = Object.assign({}, form, { site_name: name })
    let res
    if (pendingVideo.value && pendingPoster.value) {
      const fd = new FormData()
      fd.append('site_name', name)
      fd.append('options', JSON.stringify(options))
      fd.append('video', pendingVideo.value, pendingVideo.value.name)
      fd.append('poster', pendingPoster.value, 'hero-poster.jpg')
      res = await api.saveSiteConfig(fd)
    } else {
      res = await api.saveSiteConfig(options)
    }
    if (!res.ok) { showToast('保存失败：' + (res.data.error || res.status), 'err'); return }
    clearPending()
    await loadCurrent()
    showToast('系统配置已保存并发布', 'ok')
  } catch (e) {
    showToast('保存失败：' + e.message, 'err')
  } finally {
    saving.value = false
  }
}

function onBarAction(e) { if (e.key === 'save') save() }
onMounted(loadCurrent)
</script>

<style scoped>
.sc-tabs { display: flex; gap: 4px; border-bottom: 1px solid var(--line); margin-bottom: 16px; flex: 0 0 auto; }
.sc-tab { position: relative; padding: 9px 18px; border: 0; background: transparent; color: var(--muted);
  font-size: var(--font-size-body); font-family: inherit; cursor: pointer; white-space: nowrap; }
.sc-tab:hover { color: var(--txt); }
.sc-tab.active { color: var(--brand); font-weight: 600; }
.sc-tab.active::after { content: ''; position: absolute; left: 10px; right: 10px; bottom: -1px; height: 2px; background: var(--brand); border-radius: 2px 2px 0 0; }
.sc-pane { flex: 0 0 auto; }
.sc-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
.sc-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px 14px; margin-top: 12px; }
.sc-switches { display: flex; gap: 24px; align-items: center; margin: 14px 0 12px; }
.sc-switch { display: inline-flex; align-items: center; gap: 8px; font-size: var(--font-size-body); cursor: pointer; }
.sc-switch input { position: absolute; opacity: 0; pointer-events: none; }
.sc-switch i { width: 34px; height: 19px; border-radius: 999px; background: var(--color-border); position: relative; transition: background .18s; }
.sc-switch i::after { content: ''; position: absolute; top: 2px; left: 2px; width: 15px; height: 15px; border-radius: 50%; background: #fff; transition: transform .18s; }
.sc-switch input:checked + i { background: var(--color-primary); }
.sc-switch input:checked + i::after { transform: translateX(15px); }
.sc-seg { display: inline-flex; gap: 6px; }
.sc-video-wrap { display: grid; grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr); gap: 16px; align-items: center; margin-top: 12px; }
.sc-preview { width: 100%; aspect-ratio: 16 / 9; background: #111; border-radius: 8px; overflow: hidden; }
.sc-preview video { width: 100%; height: 100%; object-fit: cover; display: block; }
.sc-empty { width: 100%; height: 100%; display: flex; align-items: center; justify-content: center; color: #999; }
.sc-upload-row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.sc-file { display: none; }
.sc-meta { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; margin-top: 12px; font-size: var(--font-size-aux); color: var(--muted); }
@media(max-width: 900px) {
  .sc-grid, .sc-video-wrap { grid-template-columns: 1fr; }
}
</style>
