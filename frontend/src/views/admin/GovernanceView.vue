<template>
  <section class="view" id="view-governance">
    <div class="view-scroll view-col">
      <div class="ui-crumb"><button class="ui-crumb-link" @click="goto('products')">商品中心</button></div>
      <div class="placeholder">
        <svg viewBox="0 0 24 24"><path d="M12 3l8 4v5c0 5-3.5 8-8 9-4.5-1-8-4-8-9V7l8-4z"/><path d="M9 12l2 2 4-4"/></svg>
        <b>商品治理</b>
        <span>尚未开放</span>
      </div>
    </div>
  </section>
</template>

<script setup>
function goto(view) { window.dispatchEvent(new CustomEvent('cs-goto', { detail: view })) }
</script>
