<template>
  <section class="view active" id="view-permissions">
    <div class="view-scroll view-col">
      <ActionBar back back-label="返回工作台" back-view="overview" title="权限管理" />

      <FilterCard title="权限对象">
        <select v-model="selectedUser" @change="loadUserPerms">
          <option value="">选择系统用户</option>
          <option v-for="u in users" :key="u.username" :value="u.username">{{ u.username }}（{{ u.display_name }}）</option>
        </select>
        <button class="ui-btn ui-btn-other ui-btn-sm" :disabled="!selectedUser" @click="selectAll">全选全部</button>
        <button class="ui-btn ui-btn-other ui-btn-sm" :disabled="!selectedUser" @click="clearAll">清空权限</button>
        <span class="p-spacer"></span>
        <span class="p-summary">已勾选 <b>{{ checked.size }}</b> / {{ catalog.all_permissions.length }} 项</span>
        <button v-if="can('btn:permissions:save')" class="ui-btn ui-btn-primary ui-btn-sm"
          :disabled="!selectedUser || saving" @click="save">{{ saving ? '保存中…' : '保存权限配置' }}</button>
      </FilterCard>

      <div v-if="!selectedUser" class="p-empty">请选择左侧用户，勾选其可访问的菜单与按钮权限。</div>

      <div v-else class="p-modules">
        <div v-for="mod in catalog.modules" :key="mod.key" class="ui-card p-mod">
          <div class="p-mod-head">
            <h4>{{ mod.label }}</h4>
            <button class="ui-btn ui-btn-other ui-btn-sm" @click="toggleModule(mod)">
              {{ moduleAll(mod) ? '取消本模块' : '全选本模块' }}
            </button>
          </div>
          <div class="p-menus">
            <div v-for="m in mod.menus" :key="m.code" class="p-menu">
              <label class="p-menu-row">
                <input type="checkbox" :checked="checked.has(m.code)" @change="toggle(m.code)">
                <span class="p-menu-name">{{ m.name }}</span>
                <span class="p-code">{{ m.code }}</span>
                <span class="p-kind">菜单</span>
              </label>
              <div class="p-buttons">
                <label v-for="b in m.buttons" :key="b.code" class="p-btn-item">
                  <input type="checkbox" :checked="checked.has(b.code)" @change="toggle(b.code)">
                  <span>{{ b.name }}</span>
                  <code>{{ b.code }}</code>
                </label>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../../api'
import { can, showToast, store } from '../../store'
import ActionBar from '../../components/dash/ActionBar.vue'
import FilterCard from '../../components/FilterCard.vue'

const route = useRoute()
const router = useRouter()
const users = ref([])
const selectedUser = ref('')
const saving = ref(false)
const checked = reactive(new Set())
const catalog = reactive({ modules: [], all_permissions: [], view_menu_perm: {} })

async function load() {
  try {
    const [cat, userRes] = await Promise.all([api.permissionCatalog(), api.users()])
    catalog.modules = cat.modules || []
    catalog.all_permissions = cat.all_permissions || []
    catalog.view_menu_perm = cat.view_menu_perm || {}
    users.value = (userRes && userRes.items) || []
    const q = typeof route.query.username === 'string' ? route.query.username : ''
    if (q && users.value.some(u => u.username === q)) {
      selectedUser.value = q
      await loadUserPerms()
    }
  } catch (e) {
    showToast('加载权限目录失败：' + e.message, 'err')
  }
}

async function loadUserPerms() {
  checked.clear()
  if (!selectedUser.value) return
  try {
    const res = await api.userPermissions(selectedUser.value)
    for (const c of (res.permissions || [])) checked.add(c)
  } catch (e) {
    showToast('加载用户权限失败：' + e.message, 'err')
  }
}

function toggle(code) {
  if (checked.has(code)) checked.delete(code)
  else checked.add(code)
}
function moduleCodes(mod) {
  return mod.menus.flatMap(m => [m.code, ...(m.buttons || []).map(b => b.code)])
}
function moduleAll(mod) {
  return moduleCodes(mod).every(c => checked.has(c))
}
function toggleModule(mod) {
  const codes = moduleCodes(mod)
  if (moduleAll(mod)) codes.forEach(c => checked.delete(c))
  else codes.forEach(c => checked.add(c))
}
function selectAll() {
  catalog.all_permissions.forEach(c => checked.add(c))
}
function clearAll() {
  checked.clear()
}
async function save() {
  if (saving.value || !selectedUser.value) return
  saving.value = true
  const res = await api.savePermissions(selectedUser.value, Array.from(checked))
  saving.value = false
  if (res.ok) {
    if (selectedUser.value === (store.user && store.user.username)) {
      showToast('当前账号权限已更新，请重新登录', 'ok')
      setTimeout(() => router.replace('/login'), 1200)
    } else {
      showToast('权限配置已保存，' + selectedUser.value + ' 需重新登录生效', 'ok')
    }
  } else {
    showToast(res.data.error || '保存失败', 'err')
  }
}

onMounted(load)
</script>

<style scoped>
.p-spacer{flex:1}
.p-summary{font-size:var(--font-size-aux);color:var(--muted)}
.p-summary b{color:var(--color-primary);font-family:var(--font-mono)}
.p-empty{margin:40px auto;color:var(--dim);font-size:var(--font-size-body)}
.p-modules{display:flex;flex-direction:column;gap:14px}
.p-mod{padding:14px 18px}
.p-mod-head{display:flex;align-items:center;justify-content:space-between;padding-bottom:10px;border-bottom:1px solid var(--color-border)}
.p-mod-head h4{font-size:var(--font-size-body);font-weight:650;margin:0}
.p-menus{margin-top:10px;display:flex;flex-direction:column;gap:12px}
.p-menu-row{display:flex;align-items:center;gap:9px;cursor:pointer;font-size:var(--font-size-body)}
.p-menu-row input,.p-btn-item input{width:auto;accent-color:var(--color-primary);cursor:pointer}
.p-menu-name{font-weight:600}
.p-code{font-family:var(--font-mono);font-size:11px;color:var(--dim)}
.p-kind{font-size:11px;color:var(--color-primary);background:var(--color-primary-bg);border-radius:4px;padding:1px 6px}
.p-buttons{margin:8px 0 0 24px;padding:10px 12px;background:var(--color-bg-layout);border-radius:8px;display:flex;flex-wrap:wrap;gap:8px 18px}
.p-btn-item{display:flex;align-items:center;gap:7px;font-size:var(--font-size-aux);color:var(--color-text-secondary);cursor:pointer}
.p-btn-item code{font-family:var(--font-mono);font-size:10px;color:var(--dim)}
</style>
