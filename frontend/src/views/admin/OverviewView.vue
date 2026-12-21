<template>
  <section class="view active" id="view-overview">
    <div class="dash">
      <div class="dash-head"><span class="live-clock" id="liveClock">{{ clock }}</span></div>
      <div class="grid kpis dash-kpis">
        <div class="card kpi" @click="goto('overview')">
          <div class="klab">服务状态</div>
          <div class="kv" :class="serviceOn ? 'ok' : 'err'" id="kpiService">{{ serviceOn ? '在线' : '待命' }}</div>
        </div>
        <div class="card kpi" @click="goto('tools')">
          <div class="klab">已启用工具</div>
          <div class="kv" id="kpiTools">{{ toolsText }}</div>
        </div>
        <div class="card kpi" @click="goto('service')">
          <div class="klab">配置完成度</div>
          <div class="kv" id="kpiConfig">{{ configText }}</div>
        </div>
        <div class="card kpi" @click="goto('overview')">
          <div class="klab">运行时长</div>
          <div class="kv" id="kpiUptime">{{ uptimeText }}</div>
        </div>
      </div>
      <div class="dash-body">
        <div class="card dash-card">
          <h4>配置检查清单 <span class="check-sum" id="checkSum">{{ checkSum }}</span></h4>
          <div class="dash-scroll" id="checkList">
            <div class="check-row" v-for="(v, k) in checks" :key="k">
              <span class="ci" :class="v ? 'ok' : 'warn'">{{ v ? '✓' : '!' }}</span>
              <span>{{ k }}</span>
              <span class="check-state" :class="v ? 'ok' : 'warn'">{{ v ? '已配置' : '待补充' }}</span>
            </div>
          </div>
        </div>
        <div class="card dash-card">
          <h4>工具分类分布 <span class="check-sum" id="catSum">{{ catSum }}</span></h4>
          <div class="dash-scroll" id="catBars">
            <div class="cat-row" v-for="(v, cat) in byCategory" :key="cat">
              <span class="cat-name">{{ cat }}</span>
              <div class="cat-track"><div class="cat-fill" :style="{ width: pctFill(v.total) + '%' }">
                <span class="cat-enfill" :style="{ width: pctEnabled(v) + '%' }"></span></div></div>
              <span class="cat-num">{{ v.enabled }}/{{ v.total }}</span>
              <span class="cat-pct">{{ pctEnabled(v) }}%</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { store, fmtUptime } from '../../store'

const s = computed(() => store.status || {})
const serviceOn = computed(() => !!(s.value.ok && s.value.key_ready))
const toolsText = computed(() => s.value.tools ? s.value.tools.enabled + '/' + s.value.tools.total : '—')
const configText = computed(() => s.value.config ? s.value.config.done + '/' + s.value.config.total : '—')
const checks = computed(() => (s.value.config && s.value.config.checks) || {})
const checkSum = computed(() => s.value.config ? s.value.config.done + ' / ' + s.value.config.total + ' 项就绪' : '—')
const byCategory = computed(() => (s.value.tools && s.value.tools.by_category) || {})
const catSum = computed(() => s.value.tools ? '启用 ' + s.value.tools.enabled + ' / ' + s.value.tools.total : '—')
const maxTotal = computed(() => Math.max(1, ...Object.values(byCategory.value).map(x => x.total)))

function pctFill(total) { return (total / maxTotal.value * 100) }
function pctEnabled(v) { return v.total ? Math.round(v.enabled / v.total * 100) : 0 }

const clock = ref('—')
const uptimeText = ref('—')
let uptimeBase = 0
let uptimeAt = 0
let timer = null

function tick() {
  clock.value = new Date().toLocaleTimeString('zh-CN', { hour12: false })
  if (s.value.ok) uptimeText.value = fmtUptime(uptimeBase + Math.floor((Date.now() - uptimeAt) / 1000))
}
function refreshUptime() {
  if (s.value.ok) {
    uptimeBase = s.value.uptime || 0
    uptimeAt = Date.now()
    uptimeText.value = fmtUptime(uptimeBase)
  }
}

function goto(view) { window.dispatchEvent(new CustomEvent('cs-goto', { detail: view })) }

onMounted(() => {
  refreshUptime()
  timer = setInterval(tick, 1000)
  tick()
})
onUnmounted(() => { clearInterval(timer) })
</script>
