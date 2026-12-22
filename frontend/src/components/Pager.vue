<template>
  <div class="ui-pager" v-if="total > 0">
    <span class="ui-pager-total">共 {{ total.toLocaleString() }} 条</span>
    <button class="ui-pager-item" :disabled="page <= 1" aria-label="上一页" @click="go('prev')">‹</button>
    <template v-if="from > 1">
      <button class="ui-pager-item" @click="go(1)">1</button>
      <span class="ui-pager-ellipsis" v-if="from > 2">…</span>
    </template>
    <button v-for="i in pageList" :key="i" class="ui-pager-item"
      :class="{ cur: i === page }" :aria-current="i === page ? 'page' : null" @click="go(i)">{{ i }}</button>
    <template v-if="to < pages">
      <span class="ui-pager-ellipsis" v-if="to < pages - 1">…</span>
      <button class="ui-pager-item" @click="go(pages)">{{ pages }}</button>
    </template>
    <button class="ui-pager-item" :disabled="page >= pages" aria-label="下一页" @click="go('next')">›</button>
    <select class="ui-pager-size" aria-label="每页条数" :value="size" @change="onSize($event)">
      <option v-for="s in normalizedSizes" :key="s" :value="s">{{ s }} 条/页</option>
    </select>
    <span class="ui-pager-jump">跳至 <input class="ui-pager-jump-input" type="number" min="1" :max="pages"
      aria-label="跳转页码" v-model="jumpVal" @keydown.enter="doJump"> 页
      <button class="ui-pager-jump-go" @click="doJump">确定</button></span>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'

const props = defineProps({
  page: { type: Number, required: true },
  pages: { type: Number, required: true },
  total: { type: Number, required: true },
  size: { type: Number, required: true },
  sizes: { type: Array, default: () => [5, 8, 10, 20, 50] }
})
const emit = defineEmits(['page', 'size'])

const normalizedSizes = computed(() => props.sizes.includes(props.size) ? props.sizes : [...props.sizes, props.size].sort((a, b) => a - b))
const win = 2
const from = computed(() => Math.max(1, props.page - win))
const to = computed(() => Math.min(props.pages, props.page + win))
const pageList = computed(() => {
  const arr = []
  for (let i = from.value; i <= to.value; i++) arr.push(i)
  return arr
})
const jumpVal = ref('')

function go(v) {
  let p = v === 'prev' ? props.page - 1 : v === 'next' ? props.page + 1 : Number(v)
  if (p >= 1 && p <= props.pages) emit('page', p)
}
function onSize(e) { emit('size', Number(e.target.value)) }
function doJump() {
  const p = Number(jumpVal.value)
  if (p >= 1 && p <= props.pages) emit('page', p)
  else jumpVal.value = ''
}
</script>
