<template>
  <section class="view active" id="view-users">
    <div class="view-scroll view-col">
      <ActionBar back back-label="返回工作台" back-view="overview" title="用户管理"
        :actions="barActions" @action="onBarAction" />

      <FilterCard title="筛选条件">
        <input type="text" class="grow" v-model.trim="keyword" placeholder="搜索账户名 / 显示名称">
        <select v-model="statusFilter">
          <option value="">全部状态</option>
          <option value="1">启用</option>
          <option value="0">停用</option>
        </select>
        <button class="ui-btn ui-btn-other ui-btn-sm" @click="resetFilter">重置</button>
      </FilterCard>

      <div class="ui-card user-card">
        <div class="ui-card-title"><span>系统用户列表</span><span class="u-count">共 {{ filtered.length }} 个账号</span></div>
        <div class="list-scroll">
          <table class="ui-table">
            <thead>
              <tr>
                <th>账户名</th><th>显示名称</th><th>状态</th><th>权限数</th>
                <th>创建时间</th><th>最近登录</th><th>操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in filtered" :key="row.id">
                <td><span class="ui-table-main">{{ row.username }}</span>
                  <span v-if="row.is_init" class="ui-tag ui-tag-blue">初始化</span></td>
                <td>{{ row.display_name }}</td>
                <td><span class="u-status" :class="row.status ? 'on' : 'off'">{{ row.status ? '启用' : '停用' }}</span></td>
                <td><span class="ui-table-num">{{ (row.permissions || []).length }}</span></td>
                <td class="ui-table-sub">{{ row.created_at || '—' }}</td>
                <td class="ui-table-sub">{{ row.last_login_at || '从未登录' }}</td>
                <td>
                  <div class="u-ops">
                    <button v-perm="'btn:users:edit'" class="ui-btn ui-btn-other ui-btn-sm" @click="openEdit(row)">编辑</button>
                    <button v-perm="'btn:users:reset_password'" class="ui-btn ui-btn-other ui-btn-sm" @click="openPwd(row)">重置密码</button>
                    <button v-perm="'btn:users:edit'" class="ui-btn ui-btn-other ui-btn-sm"
                      :disabled="row.is_init" @click="toggleStatus(row)">{{ row.status ? '停用' : '启用' }}</button>
                    <button v-perm="'btn:users:edit'" class="ui-btn ui-btn-danger-plain ui-btn-sm"
                      :disabled="row.is_init" @click="removeUser(row)">删除</button>
                    <button v-perm="'btn:permissions:view'" class="ui-btn ui-btn-secondary ui-btn-sm"
                      @click="gotoPermissions(row.username)">分配权限</button>
                  </div>
                </td>
              </tr>
              <tr v-if="!filtered.length"><td colspan="7" class="ui-table-empty">没有符合条件的用户</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <div v-if="modal" class="u-mask" @click.self="modal = ''">
      <div class="u-dialog">
        <div class="u-dialog-head">
          <h4>{{ modal === 'create' ? '创建系统用户' : modal === 'pwd' ? '重置登录密码' : '编辑系统用户' }}</h4>
          <button class="u-close" @click="modal = ''">×</button>
        </div>
        <div class="ui-form c1 u-form">
          <label v-if="modal === 'create'" class="u-field">
            <span>账户名 <em>*</em></span>
            <input class="ui-input" v-model.trim="form.username" placeholder="用于登录的账户名，如 ops01">
          </label>
          <label v-if="modal !== 'pwd'" class="u-field">
            <span>显示名称</span>
            <input class="ui-input" v-model.trim="form.display_name" placeholder="留空则与账户名一致">
          </label>
          <label v-if="modal !== 'edit'" class="u-field">
            <span>{{ modal === 'create' ? '初始密码' : '新密码' }} <em>*</em></span>
            <input class="ui-input" v-model="form.password" type="text" placeholder="不少于 6 位">
          </label>
          <label v-if="modal === 'create' || modal === 'edit'" class="u-field">
            <span>账号状态</span>
            <select class="ui-input" v-model.number="form.status">
              <option :value="1">启用</option>
              <option :value="0">停用</option>
            </select>
          </label>
          <div class="u-dialog-tip" v-if="modal === 'create'">新建账号默认无任何菜单与按钮权限，创建后请在「权限管理」中勾选配置。</div>
        </div>
        <div class="u-dialog-foot">
          <button class="ui-btn ui-btn-other ui-btn-sm" @click="modal = ''">取消</button>
          <button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="saving" @click="submitForm">{{ saving ? '保存中…' : '确认保存' }}</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../../api'
import { can, showToast } from '../../store'
import ActionBar from '../../components/dash/ActionBar.vue'
import FilterCard from '../../components/FilterCard.vue'

const router = useRouter()
const rows = ref([])
const keyword = ref('')
const statusFilter = ref('')
const modal = ref('')
const saving = ref(false)
const form = reactive({ id: null, username: '', display_name: '', password: '', status: 1 })

const barActions = computed(() => can('btn:users:create')
  ? [{ key: 'create', label: '新建用户', kind: 'primary', icon: '＋' }] : [])

const filtered = computed(() => {
  const kw = keyword.value.toLowerCase()
  return rows.value.filter(r => {
    if (statusFilter.value !== '' && String(r.status) !== statusFilter.value) return false
    if (kw && !(r.username + ' ' + (r.display_name || '')).toLowerCase().includes(kw)) return false
    return true
  })
})

async function load() {
  try {
    const res = await api.users()
    rows.value = (res && res.items) || []
  } catch (e) {
    showToast('加载用户失败：' + e.message, 'err')
  }
}
function resetFilter() { keyword.value = ''; statusFilter.value = '' }
function onBarAction(key) { if (key === 'create') openCreate() }
function openCreate() {
  Object.assign(form, { id: null, username: '', display_name: '', password: '', status: 1 })
  modal.value = 'create'
}
function openEdit(row) {
  Object.assign(form, { id: row.id, username: row.username, display_name: row.display_name, password: '', status: row.status })
  modal.value = 'edit'
}
function openPwd(row) {
  Object.assign(form, { id: row.id, username: row.username, display_name: row.display_name, password: '', status: row.status })
  modal.value = 'pwd'
}

async function submitForm() {
  if (saving.value) return
  let res
  if (modal.value === 'create') {
    res = await api.createUser({
      username: form.username, password: form.password,
      display_name: form.display_name, status: form.status
    })
  } else if (modal.value === 'edit') {
    res = await api.updateUser({
      id: form.id, display_name: form.display_name, status: form.status
    })
  } else {
    res = await api.resetPassword(form.id, form.password)
  }
  if (res.ok) {
    showToast('保存成功', 'ok')
    modal.value = ''
    await load()
  } else {
    showToast(res.data.error || '保存失败', 'err')
  }
}

async function toggleStatus(row) {
  const res = await api.updateUser({ id: row.id, status: row.status ? 0 : 1 })
  if (res.ok) { showToast('账号状态已更新', 'ok'); await load() }
  else showToast(res.data.error || '操作失败', 'err')
}
async function removeUser(row) {
  if (!window.confirm('确认删除账号「' + row.username + '」？该账号的会话与权限将一并清除。')) return
  const res = await api.deleteUser(row.id)
  if (res.ok) { showToast('账号已删除', 'ok'); await load() }
  else showToast(res.data.error || '删除失败', 'err')
}
function gotoPermissions(username) {
  router.push('/admin/permissions?username=' + encodeURIComponent(username))
}

onMounted(load)
</script>

<style scoped>
.user-card{flex:1;min-height:0;display:flex;flex-direction:column;overflow:hidden}
.user-card .ui-card-title{justify-content:space-between}
.u-count{font-size:var(--font-size-aux);color:var(--dim);font-weight:400}
.u-status{display:inline-block;padding:1px 8px;border-radius:10px;font-size:var(--font-size-aux);font-weight:600}
.u-status.on{background:rgba(40,200,100,.12);color:#1a9e50}
.u-status.off{background:rgba(150,160,175,.14);color:var(--dim)}
.u-ops{display:flex;flex-wrap:wrap;gap:5px}
.u-mask{position:fixed;inset:0;z-index:1200;background:rgba(8,16,28,.55);display:flex;align-items:center;justify-content:center}
.u-dialog{width:430px;max-width:92vw;background:var(--color-bg);border:1px solid var(--color-border);border-radius:var(--radius-lg);box-shadow:0 20px 60px rgba(0,0,0,.25);overflow:hidden}
.u-dialog-head{display:flex;align-items:center;justify-content:space-between;padding:14px 18px;border-bottom:1px solid var(--color-border)}
.u-dialog-head h4{font-size:var(--font-size-body);font-weight:650}
.u-close{border:0;background:none;font-size:20px;color:var(--dim);cursor:pointer;line-height:1}
.u-form{padding:18px}
.u-field{display:flex;flex-direction:column;gap:6px;font-size:var(--font-size-aux);color:var(--color-text-secondary)}
.u-field em{color:var(--color-danger);font-style:normal}
.u-dialog-tip{font-size:var(--font-size-aux);color:var(--dim);background:var(--color-bg-layout);border-radius:6px;padding:8px 10px}
.u-dialog-foot{display:flex;justify-content:flex-end;gap:8px;padding:12px 18px;border-top:1px solid var(--color-border)}
</style>
