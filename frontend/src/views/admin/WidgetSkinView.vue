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
            <span class="ui-tag" :class="statusLabel === '已发布' ? 'ui-tag-ok' : ''">{{ statusLabel }}</span>
          </div>
          <div class="ws-stage" @pointermove="onPreviewMove" @pointerleave="resetPreviewLook">
            <div class="ws-fan">
              <span v-for="i in 3" :key="i" class="ws-agent-dot"></span>
            </div>
            <div class="ws-pet" :style="previewStyle">
              <div v-if="petSay" class="ws-pet-say">{{ petSay }}</div>
              <div class="ws-ball" :class="{ custom: !!previewImage, pet: petting }" @click="petPreview">
                <img v-if="previewImage" :src="previewImage" alt="悬浮球形象" draggable="false">
                <svg v-else viewBox="0 0 24 24"><path d="M12 2l2.2 7.8L22 12l-7.8 2.2L12 22l-2.2-7.8L2 12l7.8-2.2z"/></svg>
              </div>
              <span v-for="fx in petFx" :key="fx.id" class="ws-pet-fx" :class="'fx-' + fx.kind" :style="fx.style">{{ fx.char }}</span>
            </div>
          </div>
          <div class="ws-preview-meta">
            <b>{{ displayName }}</b>
          </div>
        </div>

        <div class="ui-card ws-config-card">
          <div class="ws-card-head">
            <h4 class="ui-card-title">形象图片</h4>
          </div>
          <div class="ws-upload-row">
            <button v-perm="'btn:widget-skin:save'" class="ui-btn ui-btn-other" :disabled="saving" @click="pickFile">{{ pendingImage ? '重新选择' : '选择图片' }}</button>
            <button v-if="pendingImage" class="ui-btn ui-btn-other" :disabled="saving" @click="clearPending">取消选择</button>
            <input ref="fileRef" class="ws-file" type="file" accept="image/png,image/jpeg,image/webp,image/gif" @change="onFile">
          </div>
          <div class="ws-actions">
            <button v-perm="'btn:widget-skin:save'" class="ui-btn ui-btn-other" :disabled="!current.enabled || saving" @click="reset">恢复默认形象</button>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import ActionBar from '../../components/dash/ActionBar.vue'
import { api } from '../../api'
import { can, showToast } from '../../store'

const fileRef = ref(null)
const current = ref({ enabled: false, url: '', version: '', name: '', updated_at: '', updated_by: '' })
const pendingImage = ref('')
const pendingName = ref('')
const saving = ref(false)
const petting = ref(false)
const petSay = ref('')
const petFx = ref([])
const previewOffset = ref({ x: 0, y: 0 })
const previewStyle = computed(() => ({ transform: `translate(${previewOffset.value.x}px, ${previewOffset.value.y}px)` }))
let petMoodTimer = null
let petSayTimer = null
let fxSeq = 0
const canSave = computed(() => can('btn:widget-skin:save'))
const previewImage = computed(() => pendingImage.value || (current.value.enabled ? current.value.url : ''))
const displayName = computed(() => pendingName.value || current.value.name || '默认能量球')
const statusLabel = computed(() => {
  if (pendingImage.value) return '待发布'
  return current.value.enabled ? '已发布' : '默认形象'
})

async function load() {
  const res = await api.widgetSkin()
  if (res && typeof res.enabled === 'boolean') current.value = res
}

function onBarAction(key) {
  if (key === 'save') save()
}

function onPreviewMove(e) {
  const r = e.currentTarget.getBoundingClientRect()
  if (!r.width) return
  const nx = Math.max(-1, Math.min(1, (e.clientX - (r.left + r.width / 2)) / (r.width / 2)))
  const ny = Math.max(-1, Math.min(1, (e.clientY - (r.top + r.height / 2)) / (r.height / 2)))
  previewOffset.value = { x: +(nx * 4).toFixed(1), y: +(ny * 3).toFixed(1) }
}

function resetPreviewLook() {
  previewOffset.value = { x: 0, y: 0 }
}

function petPreview() {
  const lines = ['你好呀～', '摸到啦～', '再来一下', '嘿嘿～']
  petting.value = false
  void document.body.offsetWidth
  petting.value = true
  if (petMoodTimer) clearTimeout(petMoodTimer)
  petMoodTimer = setTimeout(() => { petting.value = false }, 780)
  petSay.value = lines[Math.floor(Math.random() * lines.length)]
  if (petSayTimer) clearTimeout(petSayTimer)
  petSayTimer = setTimeout(() => { petSay.value = '' }, 1500)
  for (let i = 0; i < 5; i++) {
    const id = ++fxSeq
    const kind = i === 2 ? 'star' : 'heart'
    petFx.value.push({
      id,
      kind,
      char: kind === 'star' ? '✦' : '♥',
      style: {
        '--fx-dx': ((Math.random() * 2 - 1) * 38).toFixed(0) + 'px',
        '--fx-dy': -(28 + Math.random() * 28).toFixed(0) + 'px',
        '--fx-rot': ((Math.random() * 2 - 1) * 36).toFixed(0) + 'deg',
        '--fx-sc': (0.85 + Math.random() * 0.45).toFixed(2),
        'animation-delay': i * 45 + 'ms'
      }
    })
    const fxId = id
    setTimeout(() => { petFx.value = petFx.value.filter(x => x.id !== fxId) }, 1250)
  }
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
        const scale = Math.min(size / iw, size / ih)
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
    showToast('已发布', 'ok')
  } catch (e) {
    showToast('发布失败：' + e.message, 'err')
  } finally {
    saving.value = false
  }
}

async function reset() {
  if (!window.confirm('确定恢复默认形象吗？')) return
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
onBeforeUnmount(() => {
  if (petMoodTimer) clearTimeout(petMoodTimer)
  if (petSayTimer) clearTimeout(petSayTimer)
})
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
.ws-ball{position:relative;z-index:1;width:86px;height:86px;border-radius:50%;display:flex;align-items:center;justify-content:center;background:radial-gradient(circle at 32% 28%,#7dd3fc 0%,#3b82f6 32%,#4f46e5 64%,#1e1b4b 100%);color:#fff;box-shadow:0 12px 26px -8px rgba(37,99,235,.55),0 0 0 2px rgba(255,255,255,.85);overflow:hidden;cursor:pointer;user-select:none}
.ws-ball.custom{width:104px;height:118px;border-radius:0;background:transparent;box-shadow:none;overflow:visible;animation:wsIdle 3.2s ease-in-out infinite}
.ws-ball.custom img{object-fit:contain;object-position:center bottom;filter:drop-shadow(0 5px 5px rgba(15,23,42,.16))}
.ws-ball.pet{animation:wsPet .72s cubic-bezier(.34,1.56,.64,1)}
.ws-ball img{width:100%;height:100%;object-fit:cover;display:block;pointer-events:none;user-select:none}
.ws-ball svg{width:36px;height:36px;fill:currentColor}
.ws-pet{position:relative;display:flex;align-items:center;justify-content:center;z-index:1;transition:transform .18s ease-out}
.ws-pet-say{position:absolute;left:50%;bottom:calc(100% + 10px);transform:translateX(-50%);padding:6px 10px;border-radius:12px;background:#fff;color:#1f2937;font-size:12px;line-height:1.35;font-weight:600;white-space:nowrap;border:1px solid rgba(148,163,184,.28);box-shadow:0 8px 22px rgba(15,23,42,.16);pointer-events:none;z-index:5;animation:wsSay .22s cubic-bezier(.34,1.56,.64,1)}
.ws-pet-say::after{content:"";position:absolute;left:50%;bottom:-4px;width:8px;height:8px;margin-left:-4px;background:#fff;border-right:1px solid rgba(148,163,184,.28);border-bottom:1px solid rgba(148,163,184,.28);transform:rotate(45deg)}
.ws-pet-fx{position:absolute;left:50%;top:50%;font-size:14px;font-weight:800;line-height:1;pointer-events:none;z-index:4;animation:wsPetFx .95s cubic-bezier(.22,.61,.36,1) forwards}
.ws-pet-fx.fx-heart{color:#ff5d8f}
.ws-pet-fx.fx-star{color:#f5b301}
.ws-preview-meta{display:flex;flex-direction:column;gap:3px;margin-top:12px}
.ws-preview-meta b{font-size:var(--font-size-sm);color:var(--color-text)}
.ws-upload-row{display:flex;align-items:center;gap:8px}
.ws-file{display:none}
.ws-actions{display:flex;gap:8px;margin-top:14px}
@keyframes wsIdle{0%,100%{transform:translateY(0) scale(1) rotate(-1deg)}50%{transform:translateY(-1.5px) scale(1.045) rotate(1.2deg)}}
@keyframes wsPet{0%,100%{transform:scale(1) rotate(0)}18%{transform:scale(1.1,.88) rotate(-4deg)}38%{transform:scale(.92,1.09) rotate(4deg)}58%{transform:scale(1.06,.94) rotate(-2deg)}78%{transform:scale(.98,1.02) rotate(2deg)}}
@keyframes wsSay{0%{opacity:0;transform:translate(-50%,6px) scale(.88)}100%{opacity:1;transform:translate(-50%,0) scale(1)}}
@keyframes wsPetFx{0%{opacity:0;transform:translate(0,0) scale(.4)}20%{opacity:1}100%{opacity:0;transform:translate(var(--fx-dx,0px),var(--fx-dy,-34px)) scale(var(--fx-sc,1)) rotate(var(--fx-rot,0deg))}}
@media (prefers-reduced-motion:reduce){.ws-ball.custom,.ws-ball.pet,.ws-pet-fx{animation:none!important}}
</style>