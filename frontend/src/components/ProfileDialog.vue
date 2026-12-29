<template>
  <ModalDialog :model-value="modelValue" title="个人中心" subtitle="管理个人资料与账号安全" width="default"
    @update:model-value="v => emit('update:modelValue', v)">
    <div class="pd">
      <aside class="pd-side">
        <div class="pd-card">
          <span class="pd-avatar">
            <img v-if="avatarUrl" :src="avatarUrl" alt="头像">
            <template v-else>{{ initial }}</template>
          </span>
          <div class="pd-name">{{ user.display_name || user.username || '—' }}</div>
          <div class="pd-account">@{{ user.username || '—' }}</div>
          <div class="pd-roles">
            <span v-for="r in (user.roles || [])" :key="r.id" class="ui-tag ui-tag-pill"
              :class="r.is_builtin ? 'ui-tag-blue' : 'ui-tag-green'">{{ r.name }}</span>
            <span v-if="!(user.roles || []).length" class="ui-tag ui-tag-pill ui-tag-gray">未分配角色</span>
          </div>
        </div>
        <nav class="pd-nav">
          <button type="button" class="pd-nav-item" :class="{ active: tab === 'profile' }" @click="tab = 'profile'">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="4"/><path d="M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2"/></svg>
            基本资料
          </button>
          <button type="button" class="pd-nav-item" :class="{ active: tab === 'security' }" @click="openSecurity">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="10" width="16" height="10" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></svg>
            账号安全
          </button>
        </nav>
        <dl class="pd-meta">
          <div><dt>创建时间</dt><dd>{{ user.created_at || '—' }}</dd></div>
          <div><dt>最近登录</dt><dd>{{ user.last_login_at || '尚未登录' }}</dd></div>
        </dl>
      </aside>

      <section class="pd-main">
        <!-- 基本资料 -->
        <div v-if="tab === 'profile'" class="pd-panel">
          <div class="pd-panel-head">
            <h4>基本资料</h4>
            <p>修改后将同步显示在顶栏与系统内。</p>
          </div>

          <div class="pd-box">
            <div class="pd-setting">
              <div class="pd-setting-label">头像</div>
              <div class="pd-avatar-line">
                <span class="pd-avatar-sm">
                  <img v-if="avatarUrl" :src="avatarUrl" alt="头像">
                  <template v-else>{{ initial }}</template>
                </span>
                <div class="pd-avatar-ops">
                  <button type="button" class="ui-btn ui-btn-default" :disabled="uploading" @click="pickFile">
                    {{ uploading ? '上传中…' : (user.avatar_file_id ? '更换头像' : '上传头像') }}
                  </button>
                  <button v-if="user.avatar_file_id" type="button" class="ui-link-btn danger" :disabled="savingAvatar" @click="restoreAvatar">
                    {{ savingAvatar ? '处理中…' : '恢复默认头像' }}
                  </button>
                </div>
                <input ref="fileInput" type="file" class="pd-file" accept="image/jpeg,image/png,image/webp" @change="onFileChange">
              </div>
            </div>

            <div class="pd-divider"></div>

            <div class="pd-setting">
              <label class="pd-setting-label" for="pd-display-name">显示名称</label>
              <div class="pd-inline">
                <input id="pd-display-name" class="ui-input" v-model="displayName" maxlength="32" placeholder="请输入显示名称">
                <button type="button" class="ui-btn ui-btn-primary" :disabled="savingName" @click="saveName">
                  {{ savingName ? '保存中…' : '保存' }}
                </button>
              </div>
            </div>

            <div class="pd-divider"></div>

            <div class="pd-setting">
              <label class="pd-setting-label" for="pd-login-account">登录账号</label>
              <div class="pd-account-line">
                <input id="pd-login-account" class="ui-input" :value="user.username || ''" disabled>
                <span class="ui-tag ui-tag-gray pd-readonly-tag">不可修改</span>
              </div>
            </div>
          </div>
        </div>

        <!-- 账号安全：安全项列表 -->
        <div v-else class="pd-panel">
          <template v-if="securityView === 'list'">
            <div class="pd-panel-head">
              <h4>账号安全</h4>
              <p>管理账号密码与登录安全。</p>
            </div>

            <div class="pd-sec-list">
              <div class="pd-sec-card">
                <span class="pd-sec-icon">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="10" width="16" height="10" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></svg>
                </span>
                <div class="pd-sec-body">
                  <div class="pd-sec-title-row">
                    <span class="pd-sec-title">登录密码</span>
                    <span class="ui-tag ui-tag-pill ui-tag-green">已设置</span>
                  </div>
                  <div class="pd-sec-desc">定期更换登录密码，可提升账号安全性。</div>
                </div>
                <button type="button" class="ui-btn ui-btn-default" @click="openPasswordForm">修改密码</button>
              </div>

              <div class="pd-sec-card">
                <span class="pd-sec-icon">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="4"/><path d="M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2"/></svg>
                </span>
                <div class="pd-sec-body">
                  <div class="pd-sec-title-row">
                    <span class="pd-sec-title">登录账号</span>
                    <span class="ui-tag ui-tag-pill ui-tag-green">正常</span>
                  </div>
                  <div class="pd-sec-desc">当前账号 @{{ user.username || '—' }}，登录账号不可修改。</div>
                </div>
              </div>

              <div class="pd-sec-card">
                <span class="pd-sec-icon">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>
                </span>
                <div class="pd-sec-body">
                  <div class="pd-sec-title-row">
                    <span class="pd-sec-title">最近登录</span>
                  </div>
                  <div class="pd-sec-desc">{{ user.last_login_at || '暂无登录记录' }}</div>
                </div>
              </div>
            </div>
          </template>

          <!-- 修改密码 -->
          <template v-else>
            <button type="button" class="pd-back" @click="backSecurity">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M15 18l-6-6 6-6"/></svg>
              返回账号安全
            </button>

            <div class="pd-panel-head">
              <h4>修改密码</h4>
              <p>修改成功后，当前账号在所有设备上需重新登录。</p>
            </div>

            <div class="pd-pwd-form">
              <div class="pd-form-item">
                <label for="pd-old-pwd">原密码</label>
                <div class="pd-pwd-wrap">
                  <input id="pd-old-pwd" class="ui-input" :type="showOld ? 'text' : 'password'" v-model="pwd.old"
                    autocomplete="current-password" placeholder="请输入当前登录密码">
                  <button type="button" class="pd-eye" :title="showOld ? '隐藏密码' : '显示密码'"
                    :aria-label="showOld ? '隐藏密码' : '显示密码'" @click="showOld = !showOld">
                    <svg v-if="!showOld" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6z"/><circle cx="12" cy="12" r="2.5"/></svg>
                    <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3l18 18"/><path d="M10.6 6.2A10.7 10.7 0 0 1 12 6c6.5 0 10 6 10 6a17.6 17.6 0 0 1-3.1 3.8"/><path d="M6.2 6.6A17 17 0 0 0 2 12s3.5 6 10 6c1.5 0 2.8-.3 4-.8"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/></svg>
                  </button>
                </div>
              </div>

              <div class="pd-form-item">
                <label for="pd-new-pwd">新密码</label>
                <div class="pd-pwd-wrap">
                  <input id="pd-new-pwd" class="ui-input" :type="showNext ? 'text' : 'password'" v-model="pwd.next"
                    autocomplete="new-password" placeholder="请输入 10–64 位新密码（需包含字母和数字）">
                  <button type="button" class="pd-eye" :title="showNext ? '隐藏密码' : '显示密码'"
                    :aria-label="showNext ? '隐藏密码' : '显示密码'" @click="showNext = !showNext">
                    <svg v-if="!showNext" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6z"/><circle cx="12" cy="12" r="2.5"/></svg>
                    <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3l18 18"/><path d="M10.6 6.2A10.7 10.7 0 0 1 12 6c6.5 0 10 6 10 6a17.6 17.6 0 0 1-3.1 3.8"/><path d="M6.2 6.6A17 17 0 0 0 2 12s3.5 6 10 6c1.5 0 2.8-.3 4-.8"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/></svg>
                  </button>
                </div>
              </div>

              <div class="pd-form-item">
                <label for="pd-confirm-pwd">确认新密码</label>
                <div class="pd-pwd-wrap">
                  <input id="pd-confirm-pwd" class="ui-input" :type="showConfirm ? 'text' : 'password'" v-model="pwd.confirm"
                    autocomplete="new-password" placeholder="请再次输入新密码">
                  <button type="button" class="pd-eye" :title="showConfirm ? '隐藏密码' : '显示密码'"
                    :aria-label="showConfirm ? '隐藏密码' : '显示密码'" @click="showConfirm = !showConfirm">
                    <svg v-if="!showConfirm" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6z"/><circle cx="12" cy="12" r="2.5"/></svg>
                    <svg v-else viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3l18 18"/><path d="M10.6 6.2A10.7 10.7 0 0 1 12 6c6.5 0 10 6 10 6a17.6 17.6 0 0 1-3.1 3.8"/><path d="M6.2 6.6A17 17 0 0 0 2 12s3.5 6 10 6c1.5 0 2.8-.3 4-.8"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/></svg>
                  </button>
                </div>
              </div>

              <div class="pd-pwd-actions">
                <button type="button" class="ui-btn ui-btn-default" :disabled="changingPwd" @click="backSecurity">取消</button>
                <button type="button" class="ui-btn ui-btn-primary" :disabled="changingPwd" @click="changePwd">
                  {{ changingPwd ? '提交中…' : '确认修改' }}
                </button>
              </div>
            </div>
          </template>
        </div>
      </section>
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
const tab = ref('profile')
const securityView = ref('list')
const displayName = ref('')
const fileInput = ref(null)
const uploading = ref(false)
const savingAvatar = ref(false)
const savingName = ref(false)
const changingPwd = ref(false)
const showOld = ref(false)
const showNext = ref(false)
const showConfirm = ref(false)
const pwd = reactive({ old: '', next: '', confirm: '' })

function resetPwd() {
  pwd.old = ''
  pwd.next = ''
  pwd.confirm = ''
  showOld.value = false
  showNext.value = false
  showConfirm.value = false
}

function openSecurity() {
  tab.value = 'security'
  securityView.value = 'list'
  resetPwd()
}

function openPasswordForm() {
  resetPwd()
  securityView.value = 'password'
}

function backSecurity() {
  if (changingPwd.value) return
  securityView.value = 'list'
  resetPwd()
}

watch(() => props.modelValue, (open) => {
  if (!open) return
  tab.value = 'profile'
  securityView.value = 'list'
  displayName.value = user.value.display_name || user.value.username || ''
  resetPwd()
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
.pd{display:flex;align-items:stretch;gap:22px;min-height:440px}
.pd-side{flex:0 0 190px;display:flex;flex-direction:column;gap:12px}
.pd-card{display:flex;flex-direction:column;align-items:center;text-align:center;gap:4px;padding:18px 12px 16px;background:var(--color-bg-layout);border-radius:8px}
.pd-avatar{width:72px;height:72px;border-radius:50%;overflow:hidden;background:var(--brand);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:28px;flex:none;box-shadow:0 0 0 3px #fff}
.pd-avatar img{width:100%;height:100%;object-fit:cover;display:block}
.pd-name{margin-top:8px;font-size:var(--font-size-body);font-weight:600;color:var(--txt);max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pd-account{font-size:var(--font-size-aux);color:var(--muted);max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pd-roles{display:flex;flex-wrap:wrap;justify-content:center;gap:4px;margin-top:6px}
.pd-nav{display:flex;flex-direction:column;gap:2px}
.pd-nav-item{display:flex;align-items:center;gap:8px;width:100%;padding:8px 10px;border:0;border-radius:6px;background:transparent;color:var(--txt);font-size:var(--font-size-sm);font-family:inherit;cursor:pointer;text-align:left;transition:background .15s,color .15s}
.pd-nav-item svg{width:16px;height:16px;flex:none;color:var(--muted)}
.pd-nav-item:hover{background:var(--color-bg-hover)}
.pd-nav-item.active{background:var(--color-primary-bg);color:var(--brand);font-weight:600}
.pd-nav-item.active svg{color:var(--brand)}
.pd-meta{margin:auto 0 0;padding:12px 4px 0;border-top:1px solid var(--line2);display:flex;flex-direction:column;gap:8px}
.pd-meta div{display:flex;flex-direction:column;gap:1px}
.pd-meta dt{font-size:var(--font-size-caption);color:var(--dim)}
.pd-meta dd{margin:0;font-size:var(--font-size-aux);color:var(--muted);word-break:break-all}
.pd-main{flex:1;min-width:0}
.pd-panel{display:flex;flex-direction:column;gap:16px;padding:2px 4px}
.pd-panel-head h4{margin:0;font-size:var(--font-size-section);font-weight:600;color:var(--txt)}
.pd-panel-head p{margin:5px 0 0;font-size:var(--font-size-aux);color:var(--muted);line-height:1.5}
.pd-box{border:1px solid var(--line2);border-radius:10px;padding:18px 18px 16px;background:var(--color-bg);display:flex;flex-direction:column;gap:16px}
.pd-setting{display:flex;align-items:center;gap:16px}
.pd-setting-label{flex:0 0 72px;font-size:var(--font-size-sm);color:var(--muted);text-align:right}
.pd-setting>.pd-avatar-line,.pd-setting>.pd-inline,.pd-setting>.pd-account-line{flex:1;min-width:0}
.pd-inline{display:flex;align-items:center;gap:10px}
.pd-inline .ui-input{flex:1;min-width:0}
.pd-account-line{display:flex;align-items:center;gap:10px}
.pd-account-line .ui-input{flex:1;min-width:0}
.pd-readonly-tag{flex:none}
.pd-avatar-line{display:flex;align-items:center;gap:16px}
.pd-avatar-sm{width:64px;height:64px;border-radius:50%;overflow:hidden;background:var(--brand);color:#fff;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:24px;flex:none}
.pd-avatar-sm img{width:100%;height:100%;object-fit:cover;display:block}
.pd-avatar-ops{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.pd-file{display:none}
.pd-divider{height:1px;background:var(--line2)}

/* 账号安全 */
.pd-sec-list{display:flex;flex-direction:column;gap:12px}
.pd-sec-card{display:flex;align-items:center;gap:14px;padding:16px 18px;border:1px solid var(--line2);border-radius:10px;background:var(--color-bg);transition:border-color .15s,box-shadow .15s}
.pd-sec-card:hover{border-color:var(--color-border);box-shadow:0 4px 14px rgba(31,35,41,.05)}
.pd-sec-icon{width:40px;height:40px;border-radius:10px;background:var(--color-primary-bg);color:var(--brand);display:flex;align-items:center;justify-content:center;flex:none}
.pd-sec-icon svg{width:20px;height:20px}
.pd-sec-body{flex:1;min-width:0}
.pd-sec-title-row{display:flex;align-items:center;gap:8px}
.pd-sec-title{font-size:var(--font-size-body);font-weight:600;color:var(--txt)}
.pd-sec-desc{margin-top:4px;font-size:var(--font-size-aux);color:var(--muted);line-height:1.5}

/* 修改密码 */
.pd-back{display:inline-flex;align-items:center;gap:4px;align-self:flex-start;border:0;background:transparent;padding:2px 0;color:var(--muted);font-size:var(--font-size-sm);font-family:inherit;cursor:pointer;transition:color .15s}
.pd-back:hover{color:var(--brand)}
.pd-back svg{width:16px;height:16px}
.pd-pwd-form{display:flex;flex-direction:column;gap:16px;max-width:420px;padding-top:2px}
.pd-form-item{display:flex;flex-direction:column;gap:7px}
.pd-form-item>label{font-size:var(--font-size-sm);color:var(--txt);font-weight:500}
.pd-pwd-wrap{position:relative;display:flex;align-items:center}
.pd-pwd-wrap .ui-input{width:100%;padding-right:40px;height:38px}
.pd-eye{position:absolute;right:6px;top:50%;transform:translateY(-50%);width:28px;height:28px;border:0;border-radius:6px;background:transparent;color:var(--dim);display:flex;align-items:center;justify-content:center;cursor:pointer}
.pd-eye:hover{background:var(--color-bg-hover);color:var(--txt)}
.pd-eye svg{width:17px;height:17px}
.pd-pwd-actions{display:flex;justify-content:flex-end;gap:10px;padding-top:4px}
@media (max-width:640px){
  .pd{flex-direction:column;gap:14px}
  .pd-side{flex:none}
  .pd-meta{display:none}
  .pd-setting{flex-direction:column;align-items:stretch;gap:8px}
  .pd-setting-label{flex:none;text-align:left}
  .pd-sec-card{flex-wrap:wrap}
}
</style>