<template>
  <DrawerPanel :model-value="visible" @update:model-value="onVisibleChange"
    title="更新日志" width="560px">
    <div class="cl-wrap">
      <div v-if="loading && !days.length" class="ui-alert">加载中…</div>
      <div v-else-if="!loading && !days.length" class="ui-alert">暂无更新日志</div>

      <section v-for="day in days" :key="day.date" class="cl-day">
        <button class="cl-day-head" type="button" @click="toggle(day.date)">
          <span class="cl-arrow">{{ openMap[day.date] ? '▾' : '▸' }}</span>
          <span class="cl-date">{{ day.date }}</span>
          <span class="cl-count">{{ day.count }} 条更新</span>
        </button>
        <ul v-if="openMap[day.date]" class="cl-items">
          <li v-for="item in day.items" :key="item.sha" class="cl-item">
            <span class="cl-author" :title="item.author">{{ item.author }}</span>
            <span class="cl-time">{{ item.time }}</span>
            <a class="cl-sha" :href="item.url" target="_blank" rel="noopener" :title="'查看提交 ' + item.sha">{{ item.sha }}</a>
            <span class="cl-msg">{{ item.message }}</span>
          </li>
        </ul>
      </section>

      <div v-if="days.length" class="ui-alert cl-end">已显示全部更新日志</div>
    </div>
  </DrawerPanel>
</template>

<script setup>
import { ref, watch } from 'vue'
import DrawerPanel from './DrawerPanel.vue'
import { api } from '../../api'

const props = defineProps({ modelValue: { type: Boolean, default: false } })
const emit = defineEmits(['update:modelValue'])

const visible = ref(props.modelValue)
const days = ref([])
const openMap = ref({})
const loading = ref(false)
let inFlight = false

watch(() => props.modelValue, async (val) => {
  visible.value = val
  if (val) await loadAll()
})

function onVisibleChange(val) {
  visible.value = val
  emit('update:modelValue', val)
}

async function loadAll() {
  if (inFlight) return
  inFlight = true
  loading.value = true
  days.value = []
  openMap.value = {}
  try {
    const res = await api.changelog()
    const list = Array.isArray(res && res.days) ? res.days : []
    days.value = list
    if (list.length) openMap.value[list[0].date] = true
  } catch (e) {
    days.value = []
  } finally {
    loading.value = false
    inFlight = false
  }
}

function toggle(date) {
  openMap.value[date] = !openMap.value[date]
}
</script>

<style scoped>
.cl-wrap{display:flex;flex-direction:column;gap:8px;min-height:100%}
.cl-day{border:1px solid var(--color-border-light);border-radius:var(--radius);background:var(--color-bg-card, var(--color-bg));overflow:hidden}
.cl-day-head{display:flex;align-items:center;gap:8px;width:100%;padding:9px 12px;border:0;background:transparent;
  color:var(--color-text);font-size:var(--font-size-aux);font-weight:600;line-height:1.4;cursor:pointer;text-align:left}
.cl-day-head:hover{background:var(--color-bg-hover)}
.cl-arrow{font-size:var(--font-size-caption);color:var(--color-text-tertiary);width:12px}
.cl-date{font-family:var(--font-mono)}
.cl-count{margin-left:auto;font-size:var(--font-size-caption);font-weight:400;color:var(--color-text-tertiary)}
.cl-items{list-style:none;margin:0;padding:0 12px 10px;border-top:1px solid var(--color-border-light)}
.cl-item{display:flex;align-items:baseline;gap:8px;padding:6px 0;font-size:var(--font-size-aux);color:var(--color-text-secondary);line-height:1.5}
.cl-author{flex:0 0 50px;min-width:0;font-family:var(--font-mono);font-size:var(--font-size-caption);color:var(--color-text-secondary);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cl-time{flex:0 0 34px;text-align:left;font-family:var(--font-mono);font-size:var(--font-size-caption);color:var(--color-text-tertiary)}
.cl-sha{flex:0 0 auto;font-family:var(--font-mono);font-size:var(--font-size-caption);color:var(--color-primary);
  text-decoration:none;border-bottom:1px dotted transparent}
.cl-sha:hover{border-bottom-color:var(--color-primary)}
.cl-msg{min-width:0;word-break:break-word}
</style>
