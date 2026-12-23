<template>
  <DrawerPanel :model-value="visible" @update:model-value="onVisibleChange"
    title="更新日志" width="560px" tip="数据来源 GitHub 提交记录">
    <div ref="rootRef" class="cl-wrap">
      <div v-if="loading && !days.length" class="cl-hint">加载中…</div>
      <div v-else-if="!loading && !days.length" class="cl-hint">暂无更新日志</div>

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

      <div v-if="loading && days.length" class="cl-hint">加载中…</div>
      <div v-else-if="hasMore" class="cl-hint cl-more" @click="loadMore">加载更多</div>
      <div v-else-if="days.length" class="cl-hint cl-end">已显示全部更新日志</div>
    </div>
  </DrawerPanel>
</template>

<script setup>
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'
import DrawerPanel from './DrawerPanel.vue'
import { api } from '../../api'

const props = defineProps({ modelValue: { type: Boolean, default: false } })
const emit = defineEmits(['update:modelValue'])

const visible = ref(props.modelValue)
const rootRef = ref(null)
const days = ref([])
const openMap = ref({})
const cursor = ref('')
const hasMore = ref(true)
const loading = ref(false)
let scrollEl = null

watch(() => props.modelValue, async (val) => {
  visible.value = val
  if (val) {
    days.value = []
    openMap.value = {}
    cursor.value = ''
    hasMore.value = true
    loading.value = false
    await nextTick()
    bindScroll()
    await loadMore()
  } else {
    unbindScroll()
  }
})

function onVisibleChange(val) {
  visible.value = val
  emit('update:modelValue', val)
}

function bindScroll() {
  unbindScroll()
  scrollEl = rootRef.value ? rootRef.value.closest('.dr-body') : null
  if (scrollEl) scrollEl.addEventListener('scroll', onScroll, { passive: true })
}
function unbindScroll() {
  if (scrollEl) scrollEl.removeEventListener('scroll', onScroll)
  scrollEl = null
}
function onScroll() {
  if (!scrollEl || loading.value || !hasMore.value) return
  if (scrollEl.scrollTop + scrollEl.clientHeight >= scrollEl.scrollHeight - 48) {
    loadMore()
  }
}

async function loadMore() {
  if (loading.value || !hasMore.value) return
  loading.value = true
  try {
    const res = await api.changelog(cursor.value, 2)
    const list = Array.isArray(res && res.days) ? res.days : []
    if (list.length) {
      if (!days.value.length) openMap.value[list[0].date] = true
      days.value = days.value.concat(list)
      cursor.value = res.next_cursor || list[list.length - 1].date
    }
    hasMore.value = !!res && !!res.has_more && list.length > 0
  } catch (e) {
    hasMore.value = false
  } finally {
    loading.value = false
  }
}

function toggle(date) {
  openMap.value[date] = !openMap.value[date]
}
onBeforeUnmount(unbindScroll)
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
.cl-hint{padding:12px 0;text-align:center;font-size:var(--font-size-caption);color:var(--color-text-tertiary)}
.cl-more{cursor:pointer}
.cl-more:hover{color:var(--color-primary)}
</style>
