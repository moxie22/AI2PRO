<template>
  <section class="view active" id="view-permissions">
    <div class="view-scroll view-col">
      <ActionBar back back-label="返回工作台" back-view="overview" title="权限管理" />

      <FilterCard title="权限对象">
        <select class="ui-select" v-model="selectedRole" @change="loadRolePerms">
          <option value="">选择角色</option>
          <option v-for="r in roles" :key="r.id" :value="r.id">{{ r.name }}{{ r.is_builtin ? '（内置）' : '' }} · {{ r.user_count || 0 }} 人</option>
        </select>
        <button class="ui-btn ui-btn-other" :disabled="!selectedUser" @click="selectAll">全选全部</button>
        <button class="ui-btn ui-btn-other" :disabled="!selectedUser" @click="clearAll">清空权限</button>
        <span class="p-spacer"></span>
        <span class="p-summary">已勾选 <b>{{ checked.size }}</b> / {{ catalog.all_permissions.length }} 项</span>
        <button v-if="can('btn:permissions:save')" class="ui-btn ui-btn-primary"
          :disabled="!selectedUser || saving" @click="save">{{ saving ? '保存中…' : '保存权限配置' }}</button>
      </FilterCard>

      <div v-if="!selectedRole" class="ui-empty-card">请选择角色，勾选该角色可访问的菜单与按钮权限。</div>

      <div v-else class="p-modules">
        <div v-for="mod in catalog.modules" :key="mod.key" class="ui-card p-mod">
          <div class="p-mod-head">
            <h4>{{ mod.label }}</h4>
            <button class="ui-btn ui-btn-other" @click="toggleModule(mod)">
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
import PermissionTree from '../../components/PermissionTree.vue'

const route = useRoute()
const router = useRouter()
const roles = ref([])
const selectedRole = ref('')
const saving = ref(false)
const checkedList = ref([])
const catalog = reactive({ modules: [], all_permissions: [], view_menu_perm: {} })

async function load() {
  try {
    const [cat, roleRes] = await Promise.all([api.permissionCatalog(), api.roles()])
    catalog.modules = (cat && cat.modules) || []
    catalog.all_permissions = (cat && cat.all_permissions) || []
    catalog.view_menu_perm = (cat && cat.view_menu_perm) || {}
    roles.value = (roleRes && roleRes.items) || []
    const q = typeof route.query.role === 'string' ? route.query.role : ''
    const hit = q ? roles.value.find(r => String(r.id) === q) : null
    if (hit) {
      selectedRole.value = hit.id
      loadRolePerms()
    }
  } catch (e) {
    showToast('加载权限目录失败：' + e.message, 'err')
  }
}

function currentRole() {
  return roles.value.find(r => r.id === selectedRole.value)
}

function loadRolePerms() {
  checkedList.value = []
  const role = currentRole()
  if (!role) return
  checkedList.value = [...(role.permissions || [])]
}

async function save() {
  if (saving.value || !selectedRole.value) return
  saving.value = true
  let res
  try {
    res = await api.saveRolePermissions(selectedRole.value, checkedList.value)
  } catch (e) {
    saving.value = false
    showToast('保存失败：' + e.message, 'err')
    return
  }
  saving.value = false
  if (res.ok) {
    const saved = res.data && res.data.role
    if (saved) {
      const idx = roles.value.findIndex(r => r.id === saved.id)
      if (idx >= 0) roles.value.splice(idx, 1, saved)
    }
    const affected = (res.data && res.data.affected_users) || []
    if (store.user && affected.includes(store.user.username)) {
      showToast('当前账号权限已更新，请重新登录', 'ok')
      setTimeout(() => router.replace('/login'), 1200)
    } else if (affected.length) {
      showToast('权限配置已保存，' + affected.join('、') + ' 需重新登录生效', 'ok')
    } else {
      showToast('权限配置已保存', 'ok')
    }
  } else {
    showToast((res.data && res.data.error) || '保存失败', 'err')
  }
}

onMounted(load)
</script>

<style scoped>
.p-spacer{flex:1}
</style>