<template>
  <div class="gct-wrap">
    <table class="gct-table">
      <thead>
        <tr>
          <th style="width:27%">商品</th>
          <th>治理前</th>
          <th>治理后</th>
          <th style="width:128px">变化项</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row.id">
          <td>
            <div class="gct-product">
              <div class="gct-thumb">
                <img v-if="row.image" :src="row.image" alt="" @error="hideRowImg">
                <span v-else>无图</span>
              </div>
              <div class="gct-prod-text">
                <div class="gct-name" :title="row.name || ''">{{ row.name || '—' }}</div>
                <div class="gct-sku">{{ row.id }}</div>
              </div>
            </div>
          </td>
          <td>
            <div v-if="!hasChanges(row)" class="gct-muted">—</div>
            <template v-else>
              <div v-if="row.category" class="gct-line"><span class="gct-label">类目</span><span>{{ row.category.before || '—' }}</span></div>
              <div v-for="(a, idx) in (row.attrs || []).slice(0, 3)" :key="'b' + idx" class="gct-line">
                <span class="gct-label">属性</span><span>{{ a.name }}：{{ a.before || '—' }}</span>
              </div>
              <div v-if="(row.attrs || []).length > 3" class="gct-more">另 {{ row.attrs.length - 3 }} 项属性变化</div>
              <div v-if="row.title" class="gct-line"><span class="gct-label">标题</span><span>{{ row.title.before || '—' }}</span></div>
            </template>
          </td>
          <td>
            <div v-if="!hasChanges(row)" class="gct-muted">—</div>
            <template v-else>
              <div v-if="row.category" class="gct-line after"><span class="gct-label">类目</span><span>{{ row.category.after || '—' }}</span></div>
              <div v-for="(a, idx) in (row.attrs || []).slice(0, 3)" :key="'a' + idx" class="gct-line after">
                <span class="gct-label">属性</span><span>{{ a.name }}：{{ a.after || '—' }}</span>
              </div>
              <div v-if="(row.attrs || []).length > 3" class="gct-more">另 {{ row.attrs.length - 3 }} 项属性变化</div>
              <div v-if="row.title" class="gct-line after"><span class="gct-label">标题</span><span>{{ row.title.after || '—' }}</span></div>
            </template>
          </td>
          <td>
            <span v-for="c in row.changes" :key="c" class="gct-tag">{{ changeLabel(c) }}</span>
            <div v-for="(r, idx) in row.review || []" :key="'r' + idx" class="gct-review">{{ r }}</div>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td colspan="4" class="gct-empty">{{ emptyText }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<script setup>
defineProps({
  rows: { type: Array, default: () => [] },
  emptyText: { type: String, default: '暂无变化商品' }
})

const LABELS = { category: '类目', attribute: '属性', title: '标题' }
function changeLabel(key) { return LABELS[key] || key }
function hasChanges(row) { return !!(row.category || row.title || (row.attrs && row.attrs.length)) }
function hideRowImg(e) { e.target.style.display = 'none' }
</script>

<style scoped>
.gct-wrap { overflow-x: auto; border: 1px solid var(--color-border-light); border-radius: var(--radius-lg); background: var(--color-bg); }
.gct-table { width: 100%; border-collapse: collapse; font-size: var(--font-size-sm); }
.gct-table th { background: var(--color-bg-layout); color: var(--color-text-secondary); font-weight: 500; text-align: left; padding: 9px 12px; white-space: nowrap; border-bottom: 1px solid var(--color-border-light); }
.gct-table td { padding: 11px 12px; border-bottom: 1px solid var(--color-border-light); vertical-align: top; color: var(--color-text); }
.gct-table tr:last-child td { border-bottom: none; }
.gct-product { display: flex; align-items: center; gap: 9px; min-width: 0; }
.gct-thumb { width: 38px; height: 38px; flex: none; border-radius: var(--radius); overflow: hidden; background: var(--color-bg-layout); display: flex; align-items: center; justify-content: center; color: var(--color-text-tertiary); font-size: 10px; }
.gct-thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
.gct-prod-text { min-width: 0; }
.gct-name { font-weight: 500; line-height: 1.45; overflow: hidden; text-overflow: ellipsis; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
.gct-sku { font-family: var(--font-mono); font-size: var(--font-size-aux); color: var(--color-text-tertiary); margin-top: 2px; }
.gct-line { display: flex; align-items: flex-start; gap: 6px; line-height: 1.55; margin-bottom: 3px; }
.gct-line:last-child { margin-bottom: 0; }
.gct-line.after { color: var(--color-text); }
.gct-label { flex: none; font-size: 11px; color: var(--color-text-tertiary); background: var(--color-bg-layout); padding: 1px 5px; border-radius: 3px; margin-top: 1px; }
.gct-line.after .gct-label { background: var(--color-primary-bg); color: var(--color-primary); }
.gct-more { font-size: var(--font-size-aux); color: var(--color-text-tertiary); margin: 2px 0 3px 40px; }
.gct-muted { color: var(--color-text-disabled); }
.gct-tag { display: inline-block; margin: 0 4px 4px 0; padding: 1px 7px; border-radius: var(--radius-pill); font-size: 11px; line-height: 19px; background: var(--color-primary-bg); color: var(--color-primary); white-space: nowrap; }
.gct-review { font-size: 11px; color: var(--color-warning); line-height: 1.45; margin-top: 2px; }
.gct-empty { text-align: center; color: var(--color-text-tertiary); padding: 28px 12px !important; }
</style>