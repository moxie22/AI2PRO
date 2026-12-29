<template>
  <section class="view active" id="view-users">
    <div class="view-scroll view-col">
      <ActionBar back back-label="返回工作台" back-view="overview" title="用户管理"
        :actions="barActions" @action="onBarAction" />

      <FilterCard title="筛选条件">
        <input type="text" class="ui-input grow" v-model.trim="keyword" placeholder="搜索账户名 / 显示名称 / 角色">
        <select class="ui-select" v-model="statusFilter">
          <option value="">全部状态</option>
          <option value="1">启用</option>
          <option value="0">停用</option>
        </select>
        <button class="ui-btn ui-btn-other" @click="resetFilter">重置</button>
      </FilterCard>

      <div class="ui-card user-card ui-card-table">
        <div class="ui-card-title"><span>系统用户列表</span><span class="ui-card-count">共 {{ filtered.length }} 个账号</span></div>
        <div class="ui-table-wrap">
          <DataTable>
            <thead>
              <tr>
                <th>账户名</th><th>显示名称</th><th>角色</th><th>状态</th>
                <th>权限数</th><th>创建时间</th><th>最近登录</th><th>操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in filtered" :key="row.id">
                <td><span class="ui-table-main">{{ row.username }}</span>
                  <span v-if="row.is_init" class="ui-tag ui-tag-blue">初始化</span></td>
                <td>{{ row.display_name }}</td>
                <td>
                  <div v-if="(row.roles || []).length" class="u-roles">
                    <span v-for="r in row.roles" :key="r.id" class="ui-tag ui-tag-pill"
                      :class="r.is_builtin ? 'ui-tag-blue' : 'ui-tag-green'">{{ r.name }}</span>
                  </div>
                  <span v-else class="ui-tag ui-tag-pill ui-tag-gray">未分配</span>
                </td>
                <td><span class="ui-tag ui-tag-pill" :class="row.status ? 'ui-tag-green' : 'ui-tag-gray'">{{ row.status ? '启用' : '停用' }}</span></td>
                <td><span class="ui-table-num">{{ (row.permissions || []).length }}</span></td>
                <td class="ui-table-sub">{{ row.created_at || '—' }}</td>
                <td class="ui-table-sub">{{ row.last_login_at || '从未登录' }}</td>
                <td>
                  <div class="u-ops">
                    <button v-perm="'btn:users:edit'" class="ui-btn ui-btn-other" @click="openEdit(row)">编辑</button>
                    <button v-perm="'btn:users:reset_password'" class="ui-btn ui-btn-other" @click="openPwd(row)">重置密码</button>
                    <button v-perm="'btn:users:edit'" class="ui-btn ui-btn-other"
                      :disabled="row.is_init" @click="toggleStatus(row)">{{ row.status ? '停用' : '启用' }}</button>
                    <button v-perm="'btn:users:edit'" class="ui-btn ui-btn-danger-plain"
                      :disabled="row.is_init" @click="removeUser(row)">删除</button>
                    <button v-perm="'btn:permissions:view'" class="ui-btn ui-btn-secondary"
                      @click="gotoPermissions(row.username)">分配权限</button>
                  </div>
                </td>
              </tr>
              <tr v-if="!filtered.length"><td colspan="8" class="ui-table-empty">没有符合条件的用户</td></tr>
            </tbody>
          </DataTable>
        </div>
      </div>
    </div>

    <ModalDialog :model-value="!!modal"
      :title="modal === 'create' ? '创建系统用户' : modal === 'pwd' ? '重置登录密码' : modal === 'roles' ? ('分配角色 · ' + form.username) : '编辑系统用户'"
      :width="modal === 'roles' ? 'default' : 'narrow'" @update:model-value="v => { if (!v) modal = '' }">
      <div class="ui-form c1">
        <template v-if="modal === 'create'">
          <label class="ui-field">
            <span>账户名 <em>*</em></span>
            <input class="ui-input" v-model.trim="form.username" placeholder="用于登录的账户名，如 ops01">
          </label>
          <label class="ui-field">
            <span>显示名称</span>
            <input class="ui-input" v-model.trim="form.display_name" placeholder="留空则与账户名一致">
          </label>
          <label class="ui-field">
            <span>初始密码 <em>*</em></span>
            <input class="ui-input" v-model="form.password" type="text" placeholder="10–64 位，需同时包含字母和数字">
          </label>
          <label class="ui-field">
            <span>账号状态</span>
            <select class="ui-select" v-model.number="form.status">
              <option :value="1">启用</option>
              <option :value="0">停用</option>
            </select>
          </label>
          <div class="ui-field">
            <span>角色</span>
            <div v-if="roles.length" class="u-role-picker">
              <label v-for="r in roles" :key="r.id" class="u-role-item">
                <input type="checkbox" :value="r.id" v-model="form.role_ids">
                <span class="u-role-name">{{ r.name }}</span>
                <span v-if="r.is_builtin" class="ui-tag ui-tag-blue">内置</span>
                <span class="u-role-desc">{{ r.description }}</span>
              </label>
            </div>
            <div v-else class="ui-alert ui-alert-info">暂无可分配角色，可先创建账号后在「角色管理」中新增角色。</div>
          </div>
          <div class="ui-alert ui-alert-info">未分配角色时，新建账号默认没有任何菜单与按钮权限。</div>
        </template>
        <template v-else-if="modal === 'edit'">
          <label class="ui-field">
            <span>显示名称</span>
            <input class="ui-input" v-model.trim="form.display_name" placeholder="留空则与账户名一致">
          </label>
          <label class="ui-field">
            <span>账号状态</span>
            <select class="ui-select" v-model.number="form.status">
              <option :value="1">启用</option>
              <option :value="0">停用</option>
            </select>
          </label>
        </template>
        <template v-else-if="modal === 'pwd'">
          <label class="ui-field">
            <span>新密码 <em>*</em></span>
            <input class="ui-input" v-model="form.password" type="text" placeholder="10–64 位，需同时包含字母和数字">
          </label>
        </template>
        <template v-else-if="modal === 'roles'">
          <div v-if="roles.length" class="u-role-picker">
            <label v-for="r in roles" :key="r.id" class="u-role-item">
              <input type="checkbox" :value="r.id" v-model="form.role_ids">
              <span class="u-role-name">{{ r.name }}</span>
              <span v-if="r.is_builtin" class="ui-tag ui-tag-blue">内置</span>
              <span class="u-role-desc">{{ r.description }}</span>
            </label>
          </div>
          <div v-else class="ui-empty">暂无角色，请先到「角色管理」创建角色。</div>
          <div class="ui-alert ui-alert-info">可同时分配多个角色，权限取各角色并集；保存后该用户需重新登录生效。</div>
        </template>
      </div>
      <template #footer>
        <button class="ui-btn ui-btn-other" @click="modal = ''">取消</button>
        <button class="ui-btn ui-btn-primary" :disabled="saving" @click="submitForm">{{ saving ? '保存中…' : '确认保存' }}</button>
      </template>
    </ModalDialog>

    <ModalDialog :model-value="!!pendingDelete" title="删除用户" width="narrow"
      @update:model-value="v => { if (!v) pendingDelete = null }">
      <p class="u-confirm">确认删除账号「{{ pendingDelete && pendingDelete.username }}」？</p>
      <p class="u-confirm-sub">该账号的会话、角色绑定与权限将一并清除。</p>
      <template #footer>
        <button class="ui-btn ui-btn-other ui-btn-sm" @click="pendingDelete = null">取消</button>
        <button class="ui-btn ui-btn-danger ui-btn-sm" :disabled="saving" @click="confirmDelete">{{ saving ? '删除中…' : '确认删除' }}</button>
      </template>
    </ModalDialog>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import DataTable from '../../components/DataTable.vue'
import ActionBar from '../../components/dash/ActionBar.vue'
import FilterCard from '../../components/FilterCard.vue'
import ModalDialog from '../../components/ModalDialog.vue'
import { api } from '../../api'
import { can, showToast, store } from '../../store'

const router = useRouter()
const rows = ref([])
const roles = ref([])
const keyword = ref('')
const statusFilter = ref('')
const modal = ref('')
const saving = ref(false)
const pendingDelete = ref(null)
const form = reactive({ id: null, username: '', display_name: '', password: '', status: 1, role_ids: [] })

const barActions = computed(() => can('btn:users:create')
  ? [{ key: 'create', label: '新建用户', kind: 'primary', icon: '＋' }] : [])

const filtered = computed(() => {
  const kw = keyword.value.toLowerCase()
  return rows.value.filter(r => {
    if (statusFilter.value !== '' && String(r.status) !== statusFilter.value) return false
    if (kw) {
      const roleText = (r.roles || []).map(x => x.name).join(' ')
      if (!(r.username + ' ' + (r.display_name || '') + ' ' + roleText).toLowerCase().includes(kw)) return false
    }
    return true
  })
})

async function load() {
  try {
    const [userRes, roleRes] = await Promise.all([api.users(), api.roles()])
    rows.value = (userRes && userRes.items) || []
    roles.value = (roleRes && roleRes.items) || []
  } catch (e) {
    showToast('加载用户失败：' + e.message, 'err')
  }
}
function resetFilter() { keyword.value = ''; statusFilter.value = '' }
function onBarAction(key) { if (key === 'create') openCreate() }
function openCreate() {
  Object.assign(form, { id: null, username: '', display_name: '', password: '', status: 1, role_ids: [] })
  modal.value = 'create'
}
function openEdit(row) {
  Object.assign(form, { id: row.id, username: row.username, display_name: row.display_name, password: '', status: row.status, role_ids: [] })
  modal.value = 'edit'
}
function openPwd(row) {
  Object.assign(form, { id: row.id, username: row.username, display_name: row.display_name, password: '', status: row.status, role_ids: [] })
  modal.value = 'pwd'
}
function openRoles(row) {
  Object.assign(form, {
    id: row.id, username: row.username, display_name: row.display_name, password: '', status: row.status,
    role_ids: (row.roles || []).map(r => r.id)
  })
  modal.value = 'roles'
}

function handleSelfAffected(affected) {
  const names = Array.isArray(affected) ? affected : []
  if (store.user && names.includes(store.user.username)) {
    showToast('当前账号权限已更新，请重新登录', 'ok')
    setTimeout(() => router.replace('/login'), 1200)
    return true
  }
  return false
}

async function submitForm() {
  if (saving.value) return
  saving.value = true
  let res
  try {
    if (modal.value === 'create') {
      res = await api.createUser({
        username: form.username, password: form.password,
        display_name: form.display_name, status: form.status, role_ids: form.role_ids
      })
    } else if (modal.value === 'edit') {
      res = await api.updateUser({ id: form.id, display_name: form.display_name, status: form.status })
    } else if (modal.value === 'pwd') {
      res = await api.resetPassword(form.id, form.password)
    } else {
      res = await api.assignUserRoles(form.id, form.role_ids)
    }
  } catch (e) {
    saving.value = false
    showToast('保存失败：' + e.message, 'err')
    return
  }
  saving.value = false
  if (res.ok) {
    const wasRoles = modal.value === 'roles'
    modal.value = ''
    if (wasRoles) {
      const affected = (res.data && res.data.affected_users) || []
      if (!handleSelfAffected(affected)) {
        showToast(affected.length ? '角色已分配，' + affected.join('、') + ' 需重新登录生效' : '角色已分配', 'ok')
      }
    } else {
      showToast('保存成功', 'ok')
    }
    await load()
  } else {
    showToast((res.data && res.data.error) || '保存失败', 'err')
  }
}

async function toggleStatus(row) {
  const res = await api.updateUser({ id: row.id, status: row.status ? 0 : 1 })
  if (res.ok) { showToast('账号状态已更新', 'ok'); await load() }
  else showToast((res.data && res.data.error) || '操作失败', 'err')
}
function askDelete(row) { pendingDelete.value = row }
async function confirmDelete() {
  if (saving.value || !pendingDelete.value) return
  saving.value = true
  let res
  try {
    res = await api.deleteUser(pendingDelete.value.id)
  } catch (e) {
    saving.value = false
    showToast('删除失败：' + e.message, 'err')
    return
  }
  saving.value = false
  if (res.ok) {
    pendingDelete.value = null
    showToast('账号已删除', 'ok')
    await load()
  } else {
    showToast((res.data && res.data.error) || '删除失败', 'err')
  }
}

onMounted(load)
</script>

<style scoped>
.user-card{flex:1;min-height:0}
.u-ops{display:flex;flex-wrap:wrap;gap:5px}
.u-roles{display:flex;flex-wrap:wrap;gap:4px}
.u-role-picker{display:flex;flex-direction:column;gap:6px;padding:10px 12px;background:var(--color-bg-layout);border-radius:8px}
.u-role-item{display:flex;align-items:center;gap:8px;font-size:var(--font-size-aux);color:var(--color-text-secondary);cursor:pointer;flex-wrap:wrap}
.u-role-item input{width:auto;accent-color:var(--color-primary);cursor:pointer}
.u-role-name{font-weight:600;color:var(--color-text)}
.u-role-desc{color:var(--color-text-tertiary)}
.u-confirm{margin:0;font-size:var(--font-size-body);color:var(--color-text)}
.u-confirm-sub{margin:6px 0 0;font-size:var(--font-size-aux);color:var(--color-text-secondary);line-height:1.6}
</style>