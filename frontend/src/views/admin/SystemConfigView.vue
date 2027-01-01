<template>
  <section class="view active" id="view-system-config">
    <div class="view-scroll view-col">
      <ActionBar back back-label="返回工作台" back-view="overview" title="系统配置"
        :actions="canSave ? [{ key: 'save', label: saving ? '保存中...' : '保存配置', kind: 'primary', icon: '✓' }] : []"
        @action="onBarAction" />

      <div class="sc-grid">
        <div class="ui-card">
          <h4 class="ui-card-title">站点名称</h4>
          <p class="ui-muted sc-tip">首页标题与登录页标识统一使用该名称，保存后立即生效。</p>
          <div class="ui-field">
            <label>首页名称</label>
            <input class="ui-input" v-model.trim="siteName" maxlength="40" placeholder="wuhuanjun">
          </div>
        </div>

        <div class="ui-card">
          <h4 class="ui-card-title">首页视频</h4>
          <p class="ui-muted sc-tip">上传后自动从该视频第一帧生成封面，首页加载时同步更新，不留旧画面。</p>
          <div class="sc-preview">
            <video v-if="previewVideo" :src="previewVideo" :poster="previewPoster"
              controls muted playsinline preload="metadata"></video>
            <div v-else class="sc-empty">暂无视频</div>
          </div>
          <div class="sc-upload-row">
            <button v-perm="'btn:system-config:save'" class="ui-btn ui-btn-other" :disabled="saving || analyzing" @click="pickVideo">
              {{ analyzing ? '解析首帧中...' : (pendingVideo ? '重新选择视频' : '选择首页视频') }}
            </button>
            <button v-if="pendingVideo" class="ui-btn ui-btn-other" :disabled="saving" @click="clearPending">取消选择</button>
            <input ref="fileRef" class="sc-file" type="file" accept="video/mp4,video/webm" @change="onVideo">
          </div>
          <div v-if="pendingVideo" class="sc-pending">
            <span>待发布：<b>{{ pendingVideo.name }}</b>（{{ fmtSize(pendingVideo.size) }}）</span>
            <span class="ui-tag ui-tag-ok">封面已同步生成</span>
          </div>
          <div v-else class="sc-meta">
            <span>当前视频：<b>{{ current.video_name || '—' }}</b></span>
            <span>大小：{{ fmtSize(current.video_size) }}</span>
            <span>版本：{{ current.version || '—' }}</span>
            <span>更新时间：{{ current.updated_at || '—' }}</span>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import ActionBar from '../../components/dash/ActionBar.vue'
import { api } from '../../api'
import { can, showToast } from '../../store'

const canSave = computed(() => can('btn:system-config:save'))
const current = ref({})
const siteName = ref('wuhuanjun')
const saving = ref(false)
const analyzing = ref(false)
const pendingVideo = ref(null)
const pendingPoster = ref(null)
const previewVideo = ref('')
const previewPoster = ref('')
const fileRef = ref(null)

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
    siteName.value = cfg && cfg.site_name ? cfg.site_name : 'wuhuanjun'
    if (!pendingVideo.value) {
      previewVideo.value = (cfg && cfg.hero_video) || ''
      previewPoster.value = (cfg && cfg.hero_poster) || ''
    }
  } catch (e) {
    showToast('读取系统配置失败：' + e.message, 'err')
  }
}

function pickVideo() {
  if (fileRef.value) fileRef.value.click()
}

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
  const name = (siteName.value || '').trim()
  if (!name) { showToast('请填写首页名称', 'err'); return }
  saving.value = true
  try {
    let res
    if (pendingVideo.value && pendingPoster.value) {
      const fd = new FormData()
      fd.append('site_name', name)
      fd.append('video', pendingVideo.value, pendingVideo.value.name)
      fd.append('poster', pendingPoster.value, 'hero-poster.jpg')
      res = await api.saveSiteConfig(fd)
    } else {
      const fd = new FormData()
      fd.append('site_name', name)
      res = await api.saveSiteConfig(fd)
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

function onBarAction(e) {
  if (e.key === 'save') save()
}

onMounted(loadCurrent)
</script>

<style scoped>
.sc-grid { display: grid; grid-template-columns: 1fr; gap: 16px; max-width: 960px; }
.sc-tip { margin: 4px 0 14px; font-size: var(--font-size-aux); }
.sc-preview { width: 100%; max-width: 640px; aspect-ratio: 16 / 9; background: #111; border-radius: 8px; overflow: hidden; margin-bottom: 12px; }
.sc-preview video { width: 100%; height: 100%; object-fit: cover; display: block; }
.sc-empty { width: 100%; height: 100%; display: flex; align-items: center; justify-content: center; color: #999; }
.sc-upload-row { display: flex; gap: 8px; align-items: center; }
.sc-file { display: none; }
.sc-pending, .sc-meta { display: flex; flex-wrap: wrap; gap: 14px; align-items: center; margin-top: 12px; font-size: var(--font-size-aux); color: var(--muted); }
.sc-pending b, .sc-meta b { color: var(--txt); }
</style>
