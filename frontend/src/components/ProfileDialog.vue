<template>
  <ModalDialog :model-value="modelValue" title="个人中心" width="default"
    @update:model-value="v => emit('update:modelValue', v)">
    <div class="pd-wrap">
      <div class="pd-head">
        <span class="pd-avatar">
          <img v-if="avatarUrl" :src="avatarUrl" alt="头像">
          <template v-else>{{ initial }}</template>
        </span>
        <div class="pd-head-main">
          <div class="pd-head-name">{{ user.display_name || user.username }}</div>
          <div class="pd-head-sub">账户名：{{ user.username }}</div>
          <div class="pd-avatar-ops">
            <button class="ui-btn ui-btn-secondary ui-btn-sm" :disabled="uploading" @click="pickFile">{{ uploading ? '上传中…' : (user.avatar_file_id ? '更换头像' : '上传头像') }}</button>
            <button v-if="user.avatar_file_id" class="ui-btn ui-btn-other ui-btn-sm" :disabled="savingAvatar" @click="restoreAvatar">{{ savingAvatar ? '处理中…' : '恢复默认头像' }}</button>
            <input ref="fileInput" type="file" class="pd-file" accept="image/jpeg,image/png,image/webp" @change="onFileChange">
          </div>
          <div class="pd-hint">支持 jpg / png / webp，单张不超过 2MB；不上传时使用姓名首字母头像。</div>
        </div>
      </div>

      <div class="pd-grid">
        <div class="pd-item"><span>账户名</span><b>{{ user.username || '—' }}</b></div>
        <div class="pd-item"><span>角色</span>
          <div class="pd-roles">
            <span v-for="r in (user.roles || [])" :key="r.id" class="ui-tag ui-tag-pill"
              :class="r.is_builtin ? 'ui-tag-blue' : 'ui-tag-green'">{{ r.name }}</span>
            <span v-if="!(user.roles || []).length" class="ui-tag ui-tag-pill ui-tag-gray">未分配</span>
          </div>
        </div>
        <div class="pd-item"><span>创建时间</span><b>{{ user.created_at || '—' }}</b></div>
        <div class="pd-item"><span>最近登录</span><b>{{ user.last_login_at || '尚未登录' }}</b></div>
      </div>

      <div class="pd-section">
        <h4>显示名称</h4>
        <div class="pd-row">
          <input class="ui-input" v-model="displayName" maxlength="32" placeholder="1–32 个字符">
          <button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="savingName" @click="saveName">{{ savingName ? '保存中…' : '保存' }}</button>
        </div>
      </div>

      <div class="pd-section">
        <h4>修改密码</h4>
        <div class="ui-form c1">
          <label class="ui-field"><span>原密码 <em>*</em></span>
            <input class="ui-input" type="password" v-model="pwd.old" autocomplete="current-password" placeholder="请输入当前登录密码">
          </label>
          <label class="ui-field"><span>新密码 <em>*</em></span>
            <input class="ui-input" type="password" v-model="pwd.next" autocomplete="new-password" placeholder="10–64 位，需同时包含字母和数字">
          </label>
          <label class="ui-field"><span>确认新密码 <em>*</em></span>
            <input class="ui-input" type="password" v-model="pwd.confirm" autocomplete="new-password" placeholder="再次输入新密码">
          </label>
        </div>
        <div class="pd-pwd-foot">
          <span class="pd-hint">修改成功后该账号需重新登录。</span>
          <button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="changingPwd" @click="changePwd">{{ changingPwd ? '提交中…' : '修改密码' }}</button>
        </div>
      </div>
    </div>
  </ModalDialog>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import ModalDialog from './ModalDialog.vue'
import { api, setToken } from '../api'
import { applyUser, showToast, store } from '../store'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  avatarUrl: { type: String, default: '' }
})
const emit = defineEmits(['update:modelValue'])
const router = useRouter()

const user = computed(() => store.user || {})
const initial = computed(() => String(user.value.display_name || user.value.username || '?').slice(0, 1).toUpperCase())
const displayName = ref('')
const fileInput = ref(null)
const uploading = ref(false)
const savingAvatar = ref(false)
const savingName = ref(false)
const changingPwd = ref(false)
const pwd = reactive({ old: '', next: '', confirm: '' })

watch(() => props.modelValue, (open) => {
  if (!open) return
  displayName.value = user.value.display_name || user.value.username || ''
  pwd.old = ''
  pwd.next = ''
  pwd.confirm = ''
}, { immediate: true })

const AVATAR_TYPES = ['image/jpeg', 'image/png', 'image/webp']
const AVATAR_MAX = 2 * 1024 * 1024

function pickFile() {
  if (fileInput.value) { fileInput.value.value = ''; fileInput.value.click() }
}
function readBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => {
      const s = String(reader.result || '')
      resolve(s.includes(',') ? s.slice(s.indexOf(',') + 1) : s)
    }
    reader.onerror = () => reject(new Error('读取图片失败'))
    reader.readAsDataURL(file)
  })
}

async function onFileChange(e) {
  const file = e.target.files && e.target.files[0]
  if (!file) return
  if (!AVATAR_TYPES.includes(file.type)) { showToast('头像仅支持 jpg / png / webp 图片', 'err'); return }
  if (file.size > AVATAR_MAX) { showToast('头像不能超过 2MB', 'err'); return }
  uploading.value = true
  try {
    const data = await readBase64(file)
    const res = await api.uploadAvatar({ original_name: file.name, data })
    if (res.ok && res.data && res.data.user) {
      applyUser(res.data.user)
      showToast('头像已更新', 'ok')
    } else {
      showToast((res.data && res.data.error) || '头像上传失败', 'err')
    }
  } catch (err) {
    showToast('头像上传失败：' + err.message, 'err')
  } finally {
    uploading.value = false
  }
}

async function restoreAvatar() {
  if (savingAvatar.value) return
  savingAvatar.value = true
  try {
    const res = await api.updateProfile({ avatar_file_id: null })
    if (res.ok && res.data && res.data.user) {
      applyUser(res.data.user)
      showToast('已恢复默认头像', 'ok')
    } else {
      showToast((res.data && res.data.error) || '操作失败', 'err')
    }
  } catch (err) {
    showToast('操作失败：' + err.message, 'err')
  } finally {
    savingAvatar.value = false
  }
}

async function saveName() {
  if (savingName.value) return
  const name = String(displayName.value || '').trim()
  if (!name) { showToast('显示名称不能为空', 'err'); return }
  if (name.length > 32) { showToast('显示名称不能超过 32 个字符', 'err'); return }
  savingName.value = true
  try {
    const res = await api.updateProfile({ display_name: name })
    if (res.ok && res.data && res.data.user) {
      applyUser(res.data.user)
      showToast('显示名称已更新', 'ok')
    } else {
      showToast((res.data && res.data.error) || '保存失败', 'err')
    }
  } catch (err) {
    showToast('保存失败：' + err.message, 'err')
  } finally {
    savingName.value = false
  }
}

async function changePwd() {
  if (changingPwd.value) return
  const old = pwd.old
  const next = pwd.next
  if (!old) { showToast('请输入原密码', 'err'); return }
  if (next.length < 10 || next.length > 64) { showToast('新密码长度需为 10–64 位', 'err'); return }
  if (!(/[A-Za-z]/.test(next) && /\d/.test(next))) { showToast('新密码需同时包含字母与数字', 'err'); return }
  if (next !== pwd.confirm) { showToast('两次输入的新密码不一致', 'err'); return }
  if (next === old) { showToast('新密码不能与原密码相同', 'err'); return }
  changingPwd.value = true
  try {
    const res = await api.changeOwnPassword({ old_password: old, new_password: next })
    if (res.ok) {
      showToast('密码已修改，请重新登录', 'ok')
      emit('update:modelValue', false)
      setToken('')
      store.user = null
      store.perms = []
      router.replace('/login')
    } else {
      showToast((res.data && res.data.error) || '修改失败', 'err')
    }
  } catch (err) {
    showToast('修改失败：' + err.message, 'err')
  } finally {
    changingPwd.value = false
  }
}
</script>

<style scoped>
.pd-wrap{display:flex;flex-direction:column;gap:16px}
.pd-head{display:flex;align-items:flex-start;gap:14px}
.pd-avatar{width:64px;height:64px;flex:none;border-radius:50%;overflow:hidden;background:var(--brand);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:24px}
.pd-avatar img{width:100%;height:100%;object-fit:cover;display:block}
.pd-head-main{flex:1;min-width:0;display:flex;flex-direction:column;gap:6px}
.pd-head-name{font-size:var(--font-size-body);font-weight:600;color:var(--txt)}
.pd-head-sub{font-size:var(--font-size-aux);color:var(--muted)}
.pd-avatar-ops{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.pd-file{display:none}
.pd-hint{font-size:var(--font-size-aux);color:var(--muted);line-height:1.6}
.pd-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px 18px;padding:12px 14px;background:var(--color-bg-layout);border-radius:8px}
.pd-item{display:flex;flex-direction:column;gap:4px;font-size:var(--font-size-aux);color:var(--muted)}
.pd-item b{font-weight:500;color:var(--txt);font-size:var(--font-size-sm)}
.pd-roles{display:flex;flex-wrap:wrap;gap:4px}
.pd-section{border-top:1px solid var(--line);padding-top:14px;display:flex;flex-direction:column;gap:10px}
.pd-section h4{margin:0;font-size:var(--font-size-body);font-weight:600;color:var(--txt)}
.pd-row{display:flex;align-items:center;gap:8px}
.pd-row .ui-input{flex:1}
.pd-pwd-foot{display:flex;align-items:center;justify-content:space-between;gap:10px}
</style>