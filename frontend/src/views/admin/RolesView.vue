<template>
  <section class="view active" id="view-roles">
    <div class="view-scroll view-col">
      <ActionBar back back-label="返回工作台" back-view="overview" title="角色管理"
        :actions="barActions" @action="onBarAction" />

      <FilterCard title="筛选条件">
        <input type="text" class="ui-input grow" v-model.trim="keyword" placeholder="搜索角色名 / 说明">
        <button class="ui-btn ui-btn-other ui-btn-sm" @click="keyword = ''">重置</button>
      </FilterCard>

      <div class="ui-card role-card ui-card-table">
        <div class="ui-card-title"><span>角色列表</span><span class="ui-card-count">共 {{ filtered.length }} 个角色</span></div>
        <div class="ui-table-wrap">
          <DataTable>
            <thead>
              <tr>
                <th>角色名</th><th>说明</th><th>权限数</th><th>用户数</th>
                <th>创建时间</th><th>操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in filtered" :key="row.id">
                <td><span class="ui-table-main">{{ row.name }}</span>
                  <span v-if="row.is_builtin" class="ui-tag ui-tag-blue">内置</span></td>
                <td class="role-desc">{{ row.description || '—' }}</td>
                <td><span class="ui-table-num">{{ (row.permissions || []).length }}</span></td>
                <td><span class="ui-table-num">{{ row.user_count || 0 }}</span></td>
                <td class="ui-table-sub">{{ row.created_at || '—' }}</td>
                <td>
                  <div class="u-ops">
                    <button v-perm="'btn:roles:edit'" class="ui-btn ui-btn-other ui-btn-sm" @click="openEdit(row)">编辑</button>
                    <button v-if="can('menu:permissions')" class="ui-btn ui-btn-secondary ui-btn-sm"
                      @click="gotoPermissions(row)">配置权限</button>
                    <button v-perm="'btn:roles:delete'" class="ui-btn ui-btn-danger-plain ui-btn-sm"
                      :disabled="row.is_builtin" @click="askDelete(row)">删除</button>
                  </div>
                </td>
              </tr>
              <tr v-if="!filtered.length"><td colspan="6" class="ui-table-empty">没有符合条件的角色</td></tr>
            </tbody>
          </DataTable>
        </div>
      </div>
    </div>

    <ModalDialog :model-value="!!modal" :title="modalTitle" width="wide"
      @update:model-value="v => { if (!v) closeModal() }">
      <div class="ui-form c1">
        <label class="ui-field">
          <span>角色名 <em>*</em></span>
          <input class="ui-input" v-model.trim="form.name" :disabled="form.is_builtin"
            placeholder="如：商品运营">
        </label>
        <label class="ui-field">
          <span>角色说明</span>
          <input class="ui-input" v-model.trim="form.description" placeholder="一句话说明该角色的使用范围（选填）">
        </label>
        <div class="ui-field">
          <span>权限配置</span>
          <PermissionTree v-model="form.permissions" :modules="catalog.modules" />
        </div>
        <div v-if="form.is_builtin" class="ui-alert ui-alert-info">内置角色不可删除、不可改名，且至少需保留一项系统管理权限。</div>
      </div>
      <template #footer>
        <button class="ui-btn ui-btn-other ui-btn-sm" @click="closeModal">取消</button>
        <button class="ui-btn ui-btn-primary ui-btn-sm" :disabled="saving" @click="submitForm">{{ saving ? '保存中…' : '确认保存' }}</button>
      </template>
    </ModalDialog>

    <ModalDialog :model-value="!!pendingDelete" title="删除角色" width="narrow"
      @update:model-value="v => { if (!v) pendingDelete = null }">
      <p class="role-confirm">确认删除角色「{{ pendingDelete && pendingDelete.name }}」？</p>
      <p v-if="pendingDelete && pendingDelete.user_count" class="role-confirm-sub">
        该角色已分配给 {{ pendingDelete.user_count }} 个用户，删除后这些用户将失去对应权限并需重新登录。
      </p>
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
import PermissionTree from '../../components/PermissionTree.vue'
import { api } from '../../api'
import { can, showToast, store } from '../../store'

const router = useRouter()
const roles = ref([])
const keyword = ref('')
const modal = ref('')
const saving = ref(false)
const pendingDelete = ref(null)
const catalog = reactive({ modules: [] })
const form = reactive({ id: null, name: '', description: '', permissions: [], is_builtin: false })

const barActions = computed(() => can('btn:roles:create')
  ? [{ key: 'create', label: '新建角色', kind: 'primary', icon: '＋' }] : [])

const modalTitle = computed(() => modal.value === 'create' ? '新建角色' : '编辑角色')
const filtered = computed(() => {
  const kw = keyword.value.toLowerCase()
  if (!kw) return roles.value
  return roles.value.filter(r => (r.name + ' ' + (r.description || '')).toLowerCase().includes(kw))
})

async function load() {
  try {
    const [roleRes, cat] = await Promise.all([api.roles(), api.permissionCatalog()])
    roles.value = (roleRes && roleRes.items) || []
    catalog.modules = (cat && cat.modules) || []
  } catch (e) {
    showToast('加载角色失败：' + e.message, 'err')
  }
}

function onBarAction(key) { if (key === 'create') openCreate() }
function openCreate() {
  Object.assign(form, { id: null, name: '', description: '', permissions: [], is_builtin: false })
  modal.value = 'create'
}
function openEdit(row) {
  Object.assign(form, {
    id: row.id, name: row.name, description: row.description || '',
    permissions: [...(row.permissions || [])], is_builtin: !!row.is_builtin
  })
  modal.value = 'edit'
}
function closeModal() { modal.value = '' }

function handleAffected(affected) {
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
  if (!form.name) { showToast('请填写角色名', 'err'); return }
  saving.value = true
  let res
  try {
    if (modal.value === 'create') {
      res = await api.createRole({ name: form.name, description: form.description, permissions: form.permissions })
    } else {
      res = await api.updateRole({
        id: form.id, name: form.name, description: form.description, permissions: form.permissions
      })
    }
  } catch (e) {
    saving.value = false
    showToast('保存失败：' + e.message, 'err')
    return
  }
  saving.value = false
  if (res.ok) {
    modal.value = ''
    showToast('保存成功', 'ok')
    await load()
    handleAffected(res.data && res.data.affected_users)
  } else {
    showToast((res.data && res.data.error) || '保存失败', 'err')
  }
}

function askDelete(row) { pendingDelete.value = row }
async function confirmDelete() {
  if (saving.value || !pendingDelete.value) return
  saving.value = true
  let res
  try {
    res = await api.deleteRole(pendingDelete.value.id)
  } catch (e) {
    saving.value = false
    showToast('删除失败：' + e.message, 'err')
    return
  }
  saving.value = false
  if (res.ok) {
    pendingDelete.value = null
    showToast('角色已删除', 'ok')
    await load()
    handleAffected(res.data && res.data.affected_users)
  } else {
    showToast((res.data && res.data.error) || '删除失败', 'err')
  }
}

function gotoPermissions(row) {
  router.push('/admin/permissions?role=' + encodeURIComponent(row.id))
}

onMounted(load)
</script>

<style scoped>
.role-card{flex:1;min-height:0}
.u-ops{display:flex;flex-wrap:wrap;gap:5px}
.role-desc{max-width:340px;color:var(--color-text-secondary)}
.role-confirm{margin:0;font-size:var(--font-size-body);color:var(--color-text)}
.role-confirm-sub{margin:6px 0 0;font-size:var(--font-size-aux);color:var(--color-text-secondary);line-height:1.6}
</style>