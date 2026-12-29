<template>
  <section class="view active" id="view-connectors">
    <div class="view-scroll view-col">
      <ActionBar back back-label="返回工作台" back-view="overview" title="连接器"
        :actions="can('btn:connectors:save') ? [{ key: 'save', label: '保存配置', kind: 'primary', icon: '✓' }] : []"
        @action="onBarAction" />

      <div class="cn-stats">
        <div class="cn-stat"><span>已启用平台</span><b>{{ stats.enabled }} / {{ platformList.length }}</b></div>
        <div class="cn-stat"><span>今日入站消息</span><b>{{ stats.today_in }}</b></div>
        <div class="cn-stat"><span>今日出站消息</span><b>{{ stats.today_out }}</b></div>
        <div class="cn-stat"><span>失败消息</span><b>{{ stats.failed }}</b></div>
      </div>

      <div class="cn-workspace">
        <div class="cn-platforms">
          <div v-for="p in platformList" :key="p.key" class="cn-platform"
            :class="{ active: selected === p.key }" :data-platform="p.key" @click="selected = p.key">
            <div class="cn-pl-head">
              <span class="cn-pl-name">{{ p.label }}</span>
              <span class="ui-tag" :class="statusClass(p.status)">{{ p.status }}</span>
            </div>
            <div class="cn-pl-foot">
              <label class="ui-switch" @click.stop>
                <input type="checkbox" :checked="!!p.enabled" @change="e => toggleEnable(p.key, e)">启用
              </label>
            </div>
            <div v-if="p.last_test" class="cn-pl-test" :class="{ bad: !p.last_test.ok }">
              {{ p.last_test.ok ? '连通正常' : '凭证异常' }} · {{ p.last_test.elapsed_ms }}ms · {{ p.last_test.at }}
              <span v-if="p.last_test.error"> · {{ p.last_test.error }}</span>
            </div>
          </div>
        </div>

        <div v-if="current" class="ui-card cn-detail">
          <div class="cn-detail-head">
            <h4 class="ui-card-title">{{ currentLabel }}接入配置</h4>
            <div class="ui-row-actions">
              <code class="cn-detail-url" :title="callbackUrls[selected] || ''">{{ callbackUrls[selected] || '' }}</code>
              <button class="ui-btn ui-btn-other" @click="copyUrl(selected)">复制地址</button>
              <button v-perm="'btn:connectors:save'" class="ui-btn ui-btn-other"
                @click="testPlatform(selected)">测试连通性</button>
            </div>
          </div>

        <div class="cn-form-grid">
          <label v-for="f in credentialFields" :key="f.key" class="ui-field">{{ f.label }}
            <input class="ui-input" :type="f.secret ? 'password' : 'text'"
              :value="current[f.key] || ''" :placeholder="f.placeholder"
              @input="e => setField(f.key, e.target.value)">
          </label>
        </div>

        <div class="cn-form-grid cn-form-route">
          <label class="ui-field">默认智能体
            <select class="ui-select" :value="current.agent || 'customer_service'"
              @change="e => setField('agent', e.target.value)">
              <option v-for="a in agentOptions" :key="a" :value="a">{{ agentLabel[a] || a }}</option>
            </select>
          </label>
          <label class="ui-field">群机器人地址
            <input class="ui-input" type="text" :value="current.bot_webhook || ''"
              placeholder="用于事件订阅与群消息推送" @input="e => setField('bot_webhook', e.target.value)">
          </label>
        </div>

        <div class="cn-form-grid">
          <label class="ui-field">欢迎语
            <input class="ui-input" type="text" :value="current.welcome || ''"
              @input="e => setField('welcome', e.target.value)">
          </label>
          <label class="ui-field">兜底回复
            <input class="ui-input" type="text" :value="current.fallback || ''"
              @input="e => setField('fallback', e.target.value)">
          </label>
        </div>

        <div class="cn-events">
          <span class="cn-events-label">事件订阅</span>
          <label v-for="ev in events" :key="ev.key" class="ui-check">
            <input type="checkbox" :checked="!!((current.events || {})[ev.key])"
              @change="e => toggleEvent(ev.key, e.target.checked)">{{ ev.label }}
          </label>
        </div>
        </div>
      </div>

      <div class="cn-bottom">
        <div class="ui-card cn-push">
          <h4 class="ui-card-title">消息推送</h4>
          <div class="cn-push-form">
            <label class="ui-field">推送平台
              <select class="ui-select" v-model="push.platform">
                <option v-for="p in platformList" :key="p.key" :value="p.key">{{ p.label }}</option>
              </select>
            </label>
            <label class="ui-field">推送通道
              <select class="ui-select" v-model="push.use_bot">
                <option :value="true">群机器人地址</option>
                <option :value="false">自建应用</option>
              </select>
            </label>
            <label v-if="!push.use_bot" class="ui-field">目标用户
              <input class="ui-input" type="text" v-model="push.target" placeholder="用户 ID 或 open_id">
            </label>
            <label class="ui-field">消息内容
              <textarea class="ui-textarea" rows="3" v-model="push.content" placeholder="输入推送内容"></textarea>
            </label>
          </div>
          <div class="ui-row-actions">
            <button v-perm="'btn:connectors:push'" class="ui-btn ui-btn-other"
              @click="sendPush">发送推送</button>
            <span v-if="pushResult" class="ui-muted" :class="{ errText: !pushResult.ok }">{{ pushResult.detail }}</span>
          </div>

          <div class="cn-event-test">
            <span class="ui-muted">事件订阅验证</span>
            <select class="ui-select" v-model="eventTest.event">
              <option v-for="ev in events" :key="ev.key" :value="ev.key">{{ ev.label }}</option>
            </select>
            <button v-perm="'btn:connectors:push'" class="ui-btn ui-btn-other"
              @click="triggerEvent">触发推送</button>
            <span v-if="eventResult" class="ui-muted">{{ eventResult }}</span>
          </div>
        </div>

        <div class="ui-card cn-log">
          <div class="cn-log-head">
            <h4 class="ui-card-title">消息记录</h4>
            <div class="ui-row-actions">
              <select class="ui-select" v-model="logFilter.platform" @change="loadMessages">
                <option value="">全部平台</option>
                <option v-for="p in platformList" :key="p.key" :value="p.key">{{ p.label }}</option>
              </select>
              <select class="ui-select" v-model="logFilter.direction" @change="loadMessages">
                <option value="">全部方向</option>
                <option value="in">入站</option>
                <option value="out">出站</option>
              </select>
              <button class="ui-btn ui-btn-other" @click="loadMessages">刷新记录</button>
            </div>
          </div>
          <div class="cn-log-scroll">
            <table class="ui-table">
              <thead><tr><th>时间</th><th>平台</th><th>方向</th><th>对象</th><th>内容</th><th>状态</th><th>耗时</th></tr></thead>
              <tbody>
                <tr v-for="(m, i) in messages" :key="i">
                  <td class="mono">{{ m.time }}</td>
                  <td>{{ platformName[m.platform] || m.platform }}</td>
                  <td>{{ m.direction === 'in' ? '入站' : '出站' }}</td>
                  <td class="mono">{{ m.actor || '—' }}</td>
                  <td class="cn-log-content" :title="m.detail || m.content">{{ m.content }}</td>
                  <td><span class="ui-tag" :class="m.status === 'ok' ? 'ui-tag-green' : 'ui-tag-red'">{{ m.status === 'ok' ? '成功' : '失败' }}</span></td>
                  <td class="mono">{{ m.elapsed_ms || 0 }}ms</td>
                </tr>
                <tr v-if="!messages.length"><td colspan="7" class="ui-muted">暂无消息记录</td></tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { store, can, showToast } from '../../store'
import { api } from '../../api'
import ActionBar from '../../components/dash/ActionBar.vue'

const PLATFORM_META = [
  { key: 'wecom', label: '企业微信', fields: [
    { key: 'corp_id', label: 'CorpID', placeholder: '企业微信 CorpID' },
    { key: 'agent_id', label: '应用 AgentID', placeholder: '自建应用 AgentID' },
    { key: 'secret', label: '应用 Secret', secret: true, placeholder: '自建应用 Secret' },
    { key: 'token', label: '回调 Token', secret: true, placeholder: '回调验证 Token' },
    { key: 'encoding_aes_key', label: 'EncodingAESKey', secret: true, placeholder: '43 位消息加解密密钥' },
  ]},
  { key: 'dingtalk', label: '钉钉', fields: [
    { key: 'app_key', label: 'AppKey', placeholder: '钉钉应用 AppKey' },
    { key: 'agent_id', label: '应用 AgentID', placeholder: '企业内应用 AgentID' },
    { key: 'app_secret', label: 'AppSecret', secret: true, placeholder: '钉钉应用 AppSecret' },
    { key: 'token', label: '回调 Token', secret: true, placeholder: '事件回调 Token' },
    { key: 'sign_secret', label: '签名密钥', secret: true, placeholder: '群机器人加签密钥' },
  ]},
  { key: 'feishu', label: '飞书', fields: [
    { key: 'app_id', label: 'App ID', placeholder: '飞书应用 App ID' },
    { key: 'app_secret', label: 'App Secret', secret: true, placeholder: '飞书应用 App Secret' },
    { key: 'verification_token', label: 'Verification Token', secret: true, placeholder: '事件验证令牌' },
    { key: 'encrypt_key', label: 'Encrypt Key', secret: true, placeholder: '事件加密密钥' },
  ]},
]
const platformName = { wecom: '企业微信', dingtalk: '钉钉', feishu: '飞书' }
const agentLabel = {
  customer_service: '客服智能体', product_guide: '商品导购智能体',
  go: '围棋智能体', video_extract: '视频提取智能体', stock: '股票智能体'
}

const selected = ref('wecom')
const platforms = reactive({})
const stats = reactive({ enabled: 0, today_in: 0, today_out: 0, failed: 0, total: 0 })
const messages = ref([])
const callbackUrls = ref({})
const events = ref([])
const agentOptions = ref(['customer_service'])
const pushResult = ref(null)
const eventResult = ref('')
const push = reactive({ platform: 'wecom', use_bot: true, target: '', content: '' })
const eventTest = reactive({ event: 'governance' })
const logFilter = reactive({ platform: '', direction: '' })

const platformList = computed(() => PLATFORM_META.map(m => Object.assign(
  { label: m.label }, platforms[m.key] || { key: m.key, status: '未配置', enabled: false }
)))
const current = computed(() => platforms[selected.value])
const currentLabel = computed(() => platformName[selected.value] || selected.value)
const credentialFields = computed(() => (PLATFORM_META.find(x => x.key === selected.value) || {}).fields || [])

function statusClass(s) {
  return s === '连通正常' ? 'ui-tag-green' : s === '凭证异常' ? 'ui-tag-red' : 'ui-tag-gray'
}
function setField(key, val) {
  if (!current.value) return
  current.value[key] = val
}
function toggleEvent(key, checked) {
  if (!current.value) return
  if (!current.value.events) current.value.events = {}
  current.value.events[key] = checked
}
function toggleEnable(key, e) {
  if (!platforms[key]) return
  platforms[key].enabled = e.target.checked
}
function copyUrl(key) {
  const url = callbackUrls.value[key] || ''
  if (navigator.clipboard && url) {
    navigator.clipboard.writeText(url).then(() => showToast('回调地址已复制', 'ok'))
  } else {
    showToast(url, 'ok')
  }
}
function onBarAction(key) {
  if (key === 'save') save()
}
async function save() {
  const res = await api.saveConnectors({ platforms })
  if (!res.ok) {
    showToast('保存失败：' + (res.data.error || res.status), 'err')
    return
  }
  Object.assign(platforms, res.data.platforms)
  showToast('连接器配置已保存', 'ok')
  await loadData()
}
async function testPlatform(key) {
  const res = await api.testConnector(key)
  if (!res.ok) {
    showToast('测试失败：' + (res.data.error || res.status), 'err')
    return
  }
  if (platforms[key]) platforms[key].last_test = res.data
  showToast((platformName[key] || key) + (res.data.ok ? '连通正常' : '凭证异常'), res.data.ok ? 'ok' : 'err')
}
async function sendPush() {
  pushResult.value = null
  const res = await api.sendConnectorMsg({
    platform: push.platform, use_bot: push.use_bot,
    target: push.target, content: push.content
  })
  if (!res.ok) {
    showToast('推送失败：' + (res.data.error || res.status), 'err')
    return
  }
  pushResult.value = { ok: res.data.ok, detail: res.data.detail }
  showToast(res.data.ok ? '消息已发送' : '消息发送失败', res.data.ok ? 'ok' : 'err')
  await loadData()
}
async function triggerEvent() {
  const res = await api.pushConnectorEvent({ event: eventTest.event, title: '连接器事件验证', detail: '手动触发测试' })
  if (!res.ok) {
    showToast('触发失败：' + (res.data.error || res.status), 'err')
    return
  }
  eventResult.value = '已推送 ' + (res.data.sent || 0) + ' 个平台'
  await loadData()
}
async function loadData() {
  const data = await api.connectors()
  Object.assign(platforms, data.platforms || {})
  Object.assign(stats, data.stats || {})
  callbackUrls.value = data.callback_urls || {}
  events.value = data.events || []
  agentOptions.value = data.agent_options || ['customer_service']
  await loadMessages()
}
async function loadMessages() {
  const data = await api.connectorMessages(logFilter)
  messages.value = data.items || []
}

onMounted(loadData)
</script>
