<template>
  <section class="view active" id="view-widget-skin">
    <div class="view-scroll view-col">
      <ActionBar back back-label="返回工作台" back-view="overview" title="悬浮球形象"
        :actions="canSave ? [{ key: 'save', label: saving ? '发布中...' : '保存并发布', kind: 'primary', icon: '✓' }] : []"
        @action="onBarAction" />

      <div class="ws-grid">
        <div class="ui-card ws-preview-card">
          <div class="ws-card-head">
            <h4 class="ui-card-title">线上效果预览</h4>
            <span class="ui-tag" :class="current.enabled ? 'ui-tag-ok' : ''">{{ current.enabled ? '已发布' : '默认形象' }}</span>
          </div>
          <div class="ws-stage">
            <div class="ws-fan">
              <span v-for="i in 3" :key="i" class="ws-agent-dot"></span>
            </div>
            <div class="ws-ball" :class="{ custom: !!previewImage, hop: hopping }" @mouseenter="hopping = true" @animationend="hopping = false">
              <img v-if="previewImage" :src="previewImage" alt="悬浮球形象" draggable="false">
              <svg v-else viewBox="0 0 24 24"><path d="M12 2l2.2 7.8L22 12l-7.8 2.2L12 22l-2.2-7.8L2 12l7.8-2.2z"/></svg>
            </div>
          </div>
          <div class="ws-preview-meta">
            <b>{{ displayName }}</b>
            <span>{{ statusText }}</span>
          </div>
          <p class="ws-tip">保存后全站用户与游客页面统一展示该形象，访客无法自行替换。</p>
        </div>

        <div class="ui-card ws-config-card">
          <div class="ws-card-head">
            <h4 class="ui-card-title">形象图片</h4>
          </div>
          <div class="ws-upload-row">
            <button v-perm="'btn:widget-skin:save'" class="ui-btn ui-btn-other" :disabled="saving" @click="pickFile">选择图片</button>
            <button v-if="pendingImage" class="ui-btn ui-btn-other" :disabled="saving" @click="clearPending">取消选择</button>
            <input ref="fileRef" class="ws-file" type="file" accept="image/png,image/jpeg,image/webp,image/gif" @change="onFile">
          </div>
          <div class="ws-formats">
            <div><span>支持格式</span><b>PNG / JPG / WebP / GIF</b></div>
            <div><span>静态图片</span><b>自动居中裁成圆形，适配主球尺寸</b></div>
            <div><span>GIF 动图</span><b>保留原动画，2MB 以内</b></div>
          </div>
          <div v-if="pendingName" class="ws-pending">已选择：{{ pendingName }}，点击右上角“保存并发布”后全站生效</div>
          <div class="ws-actions">
            <button v-perm="'btn:widget-skin:save'" class="ui-btn ui-btn-other" :disabled="!current.enabled || saving" @click="reset">恢复默认形象</button>
          </div>
          <p v-if="!canSave" class="ws-tip">当前账号只能查看。需要修改时，请在角色权限中勾选「悬浮球形象」和「保存与发布悬浮球形象」。</p>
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

const fileRef = ref(null)
const current = ref({ enabled: false, url: '', version: '', name: '', updated_at: '', updated_by: '' })
const pendingImage = ref('')
const pendingName = ref('')
const saving = ref(false)
const hopping = ref(false)
const canSave = computed(() => can('btn:widget-skin:save'))
const previewImage = computed(() => pendingImage.value || (current.value.enabled ? current.value.url : ''))
const displayName = computed(() => pendingName.value || current.value.name || '默认能量球')
const statusText = computed(() => {
  if (pendingName.value) return '待发布 · 点击右上角保存并发布'
  if (!current.value.enabled) return '当前全站展示默认能量球'
  const who = current.value.updated_by ? ' · ' + current.value.updated_by : ''
  return '更新于 ' + (current.value.updated_at || '—') + who
})

async function load() {
  const res = await api.widgetSkin()
  if (res && typeof res.enabled === 'boolean') current.value = res
}

function onBarAction(key) {
  if (key === 'save') save()
}

function pickFile() {
  if (fileRef.value) {
    fileRef.value.value = ''
    fileRef.value.click()
  }
}

function clearPending() {
  pendingImage.value = ''
  pendingName.value = ''
}

function onFile(e) {
  const file = e.target.files && e.target.files[0]
  e.target.value = ''
  if (!file) return
  if (!/^image\/(png|jpeg|webp|gif)$/.test(file.type || '')) {
    showToast('仅支持 PNG / JPG / WebP / GIF 图片', 'err')
    return
  }
  if (file.size > 8 * 1024 * 1024) {
    showToast('图片不能超过 8MB', 'err')
    return
  }
  const reader = new FileReader()
  reader.onerror = () => showToast('图片读取失败', 'err')
  reader.onload = () => {
    const dataUrl = String(reader.result || '')
    if (!dataUrl) return
    if (file.type === 'image/gif') {
      if (file.size > 2 * 1024 * 1024) {
        showToast('GIF 请控制在 2MB 内', 'err')
        return
      }
      pendingImage.value = dataUrl
      pendingName.value = file.name || '自定义形象'
      return
    }
    const img = new Image()
    img.onerror = () => showToast('图片读取失败', 'err')
    img.onload = () => {
      try {
        const size = 320
        const canvas = document.createElement('canvas')
        canvas.width = size
        canvas.height = size
        const ctx = canvas.getContext('2d')
        const iw = img.naturalWidth || img.width || size
        const ih = img.naturalHeight || img.height || size
        const scale = Math.max(size / iw, size / ih)
        const dw = Math.round(iw * scale)
        const dh = Math.round(ih * scale)
        ctx.clearRect(0, 0, size, size)
        ctx.drawImage(img, Math.round((size - dw) / 2), Math.round((size - dh) / 2), dw, dh)
        pendingImage.value = canvas.toDataURL('image/png')
        pendingName.value = file.name || '自定义形象'
      } catch (err) {
        showToast('图片处理失败', 'err')
      }
    }
    img.src = dataUrl
  }
  reader.readAsDataURL(file)
}

async function save() {
  if (!pendingImage.value) {
    showToast('请先选择图片', 'err')
    return
  }
  saving.value = true
  try {
    const res = await api.saveWidgetSkin({ image: pendingImage.value, name: pendingName.value })
    if (!res.ok) {
      showToast('发布失败：' + ((res.data && res.data.error) || res.status), 'err')
      return
    }
    current.value = res.data.widget_skin || current.value
    clearPending()
    showToast('已发布，全站用户与游客页面自动生效', 'ok')
  } catch (e) {
    showToast('发布失败：' + e.message, 'err')
  } finally {
    saving.value = false
  }
}

async function reset() {
  if (!window.confirm('确定恢复默认能量球吗？全站用户与游客页面都会恢复默认形象。')) return
  saving.value = true
  try {
    const res = await api.resetWidgetSkin()
    if (!res.ok) {
      showToast('恢复失败：' + ((res.data && res.data.error) || res.status), 'err')
      return
    }
    current.value = res.data.widget_skin || { enabled: false, url: '', version: '', name: '', updated_at: '', updated_by: '' }
    clearPending()
    showToast('已恢复默认形象', 'ok')
  } catch (e) {
    showToast('恢复失败：' + e.message, 'err')
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.ws-grid{display:grid;grid-template-columns:minmax(300px,420px) minmax(320px,1fr);gap:14px;align-items:start}
@media (max-width:900px){.ws-grid{grid-template-columns:1fr}}
.ws-card-head{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:12px}
.ws-card-head .ui-card-title{margin:0}
.ws-preview-card,.ws-config-card{padding:16px}
.ws-stage{position:relative;height:210px;border-radius:14px;background:radial-gradient(circle at 50% 30%,#eef4ff 0%,#f7f9fc 58%,#edf1f7 100%);border:1px solid var(--color-border-light);display:flex;align-items:center;justify-content:center;overflow:hidden}
.ws-fan{position:absolute;right:calc(50% - 96px);top:calc(50% - 68px);display:flex;flex-direction:column;gap:8px}
.ws-agent-dot{width:26px;height:26px;border-radius:50%;background:#1e293b;box-shadow:0 3px 8px rgba(15,23,42,.18);opacity:.86}
.ws-agent-dot:nth-child(1){transform:translateX(34px)}
.ws-agent-dot:nth-child(2){transform:translateX(12px);opacity:.94}
.ws-agent-dot:nth-child(3){transform:translateX(-8px)}
.ws-ball{position:relative;z-index:1;width:86px;height:86px;border-radius:50%;display:flex;align-items:center;justify-content:center;background:radial-gradient(circle at 32% 28%,#7dd3fc 0%,#3b82f6 32%,#4f46e5 64%,#1e1b4b 100%);color:#fff;box-shadow:0 12px 26px -8px rgba(37,99,235,.55),0 0 0 2px rgba(255,255,255,.85);overflow:hidden;cursor:pointer}
.ws-ball.custom{background:#f3f5f8;animation:wsIdle 3.2s ease-in-out infinite}
.ws-ball.custom.hop{animation:wsHop .62s cubic-bezier(.34,1.56,.64,1)}
.ws-ball img{width:100%;height:100%;object-fit:cover;display:block;pointer-events:none;user-select:none}
.ws-ball svg{width:36px;height:36px;fill:currentColor}
.ws-preview-meta{display:flex;flex-direction:column;gap:3px;margin-top:12px}
.ws-preview-meta b{font-size:var(--font-size-sm);color:var(--color-text)}
.ws-preview-meta span{font-size:var(--font-size-caption);color:var(--color-text-tertiary)}
.ws-tip{margin:10px 0 0;font-size:var(--font-size-caption);line-height:1.55;color:var(--color-text-tertiary)}
.ws-upload-row{display:flex;align-items:center;gap:8px}
.ws-file{display:none}
.ws-formats{display:grid;gap:8px;margin-top:14px;padding:12px;border:1px solid var(--color-border-light);border-radius:10px;background:var(--color-bg-layout)}
.ws-formats div{display:flex;align-items:baseline;justify-content:space-between;gap:12px}
.ws-formats span{font-size:var(--font-size-caption);color:var(--color-text-tertiary);flex:none}
.ws-formats b{font-size:var(--font-size-aux);font-weight:500;color:var(--color-text);text-align:right}
.ws-pending{margin-top:12px;padding:9px 10px;border-radius:8px;background:rgba(51,112,255,.08);color:#2b5bd7;font-size:var(--font-size-caption);line-height:1.5}
.ws-actions{display:flex;gap:8px;margin-top:14px}
@keyframes wsIdle{0%,100%{transform:translateY(0) scale(1) rotate(-1deg)}50%{transform:translateY(-1.5px) scale(1.045) rotate(1.2deg)}}
@keyframes wsHop{0%,100%{transform:translateY(0) scale(1)}30%{transform:translateY(-6px) scale(.96,1.05)}62%{transform:translateY(0) scale(1.06,.92)}100%{transform:translateY(0) scale(1)}}
@media (prefers-reduced-motion:reduce){.ws-ball.custom{animation:none!important}.ws-ball.custom.hop{animation:none!important}}
</style>