<template>
  <div class="login-root">
    <canvas ref="matrix" class="cipher-bg"></canvas>
    <div class="grid-overlay"></div>

    <section ref="panel" class="auth-panel" :class="{ shaking: shake }" @click="focusInput">
      <div class="terminal-bar">
        <span class="dot red"></span><span class="dot amber"></span><span class="dot green"></span>
        <span class="term-title">AI2PRO</span>
        <span class="term-clock">{{ clock }}</span>
      </div>

      <div ref="scrollBox" class="term-scroll" @click="focusInput">
        <div v-for="(line, i) in lines" :key="i" class="term-line" :class="'k-' + line.kind">
          <span class="line-prompt" v-if="line.prompt">{{ line.prompt }}</span>
          <span class="line-text">{{ line.text }}</span>
        </div>

        <div class="term-input-line">
          <span class="line-prompt active">{{ promptLabel }}</span>
          <input
            ref="cmdInput"
            v-model="input"
            class="cmd-input"
            :type="phase === 'password' ? 'password' : 'text'"
            :disabled="phase === 'busy'"
            autocomplete="off"
            autocapitalize="off"
            spellcheck="false"
            @keydown="onKeydown"
            @keyup.enter="submitLine"
          />
        </div>
      </div>
    </section>
  </div>
</template>

<script setup>
import { ref, computed, watch, nextTick, onMounted, onUnmounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { api, setToken } from '../api'
import { loadMe, showToast } from '../store'

const router = useRouter()
const route = useRoute()
const matrix = ref(null)
const scrollBox = ref(null)
const cmdInput = ref(null)

const phase = ref('cmd') // cmd | username | password | busy
const input = ref('')
const lines = ref([])
const history = ref([])
const histIdx = ref(-1)
const username = ref('')
const shake = ref(false)
const clock = ref('')

const PROMPT = 'guest@ai2pro:~$'

let clockTimer = null
let rafId = 0
let cleanupMatrix = null

const promptLabel = computed(() => {
  if (phase.value === 'username') return 'username:'
  if (phase.value === 'password') return 'password for ' + (username.value || '?') + ':'
  return PROMPT
})

function push(kind, text, prompt = '') {
  lines.value.push({ kind, text, prompt })
  if (lines.value.length > 120) lines.value.splice(0, lines.value.length - 120)
}

function focusInput() {
  if (cmdInput.value && phase.value !== 'busy') cmdInput.value.focus()
}

function startMatrix() {
  const canvas = matrix.value
  if (!canvas) return () => {}
  const ctx = canvas.getContext('2d')
  let cols = 0
  let drops = []
  const chars = '01アイウエオカキクケコABCDEF#$%&*'
  function resize() {
    canvas.width = window.innerWidth
    canvas.height = window.innerHeight
    cols = Math.ceil(canvas.width / 24)
    drops = Array.from({ length: cols }, () => Math.random() * -50)
  }
  resize()
  window.addEventListener('resize', resize)
  let last = 0
  function draw(ts) {
    rafId = requestAnimationFrame(draw)
    if (ts - last < 75) return
    last = ts
    ctx.fillStyle = 'rgba(4, 10, 18, 0.16)'
    ctx.fillRect(0, 0, canvas.width, canvas.height)
    ctx.font = '13px monospace'
    for (let i = 0; i < cols; i++) {
      const ch = chars[Math.floor(Math.random() * chars.length)]
      const x = i * 24
      const y = drops[i] * 18
      ctx.fillStyle = Math.random() > 0.95 ? '#7df9ff' : 'rgba(45, 212, 191, 0.34)'
      ctx.fillText(ch, x, y)
      if (y > canvas.height && Math.random() > 0.975) drops[i] = 0
      drops[i] += 0.55
    }
  }
  rafId = requestAnimationFrame(draw)
  return () => window.removeEventListener('resize', resize)
}

function onKeydown(e) {
  if (phase.value !== 'cmd' || !history.value.length) return
  if (e.key === 'ArrowUp') {
    e.preventDefault()
    histIdx.value = histIdx.value < 0 ? history.value.length - 1 : Math.max(0, histIdx.value - 1)
    input.value = history.value[histIdx.value]
  } else if (e.key === 'ArrowDown') {
    e.preventDefault()
    if (histIdx.value < 0) return
    histIdx.value++
    if (histIdx.value >= history.value.length) {
      histIdx.value = -1
      input.value = ''
    } else {
      input.value = history.value[histIdx.value]
    }
  }
}

function submitLine() {
  if (phase.value === 'busy') return
  const raw = input.value
  const val = raw.trim()
  if (phase.value === 'cmd') {
    push('cmd', val, PROMPT)
    if (val) {
      history.value.push(val)
      histIdx.value = -1
    }
    input.value = ''
    const parts = val.split(/\s+/)
    const cmd = (parts[0] || '').toLowerCase()
    if (cmd === 'help') {
      push('info', '  login [账户名]   登录')
      push('info', '  status           查看状态')
      push('info', '  clear            清空终端')
    } else if (cmd === 'clear') {
      lines.value = []
    } else if (cmd === 'status') {
      push('info', '  CHANNEL=OK  AUTH=PENDING')
    } else if (cmd === 'login' || cmd === 'auth') {
      if (parts[1]) {
        username.value = parts[1]
        phase.value = 'password'
      } else {
        phase.value = 'username'
      }
    } else if (val) {
      push('err', '[ERR] 未知命令：' + cmd)
    }
    return
  }
  if (phase.value === 'username') {
    if (!val) {
      push('err', '[ERR] 账户名不能为空')
      return
    }
    username.value = val
    phase.value = 'password'
    input.value = ''
    return
  }
  if (phase.value === 'password') {
    if (!val) {
      push('err', '[ERR] 密码不能为空')
      return
    }
    doLogin(val)
  }
}

async function doLogin(pwd) {
  phase.value = 'busy'
  input.value = ''
  push('cmd', '•'.repeat(Math.min(Math.max(pwd.length, 1), 16)), 'password for ' + username.value + ':')
  push('info', '> 正在验证…')

  const res = await api.login(username.value, pwd).catch(() => ({ ok: false, data: {} }))
  if (res.ok && res.data && res.data.token) {
    setToken(res.data.token)
    const me = await loadMe()
    if (me) {
      push('ok', '[OK] 登录成功，' + (me.display_name || me.username))
      showToast('欢迎回来，' + (me.display_name || me.username), 'ok')
      const redirect = typeof route.query.redirect === 'string' && route.query.redirect.startsWith('/admin')
        ? route.query.redirect : '/admin/overview'
      setTimeout(() => router.replace(redirect), 320)
      return
    }
  }
  phase.value = 'cmd'
  push('err', '[ERR] ' + ((res.data && res.data.error) || '登录失败，请检查账户名与密码'))
  shake.value = true
  setTimeout(() => { shake.value = false }, 420)
  focusInput()
}

watch(lines, () => {
  nextTick(() => {
    if (scrollBox.value) scrollBox.value.scrollTop = scrollBox.value.scrollHeight
  })
})
watch(phase, () => nextTick(focusInput))

onMounted(() => {
  cleanupMatrix = startMatrix()
  clockTimer = setInterval(() => {
    clock.value = new Date().toLocaleTimeString('zh-CN', { hour12: false })
  }, 1000)
  clock.value = new Date().toLocaleTimeString('zh-CN', { hour12: false })
  focusInput()
})
onUnmounted(() => {
  cancelAnimationFrame(rafId)
  clearInterval(clockTimer)
  if (cleanupMatrix) cleanupMatrix()
})
</script>

<style scoped>
.login-root{position:fixed;inset:0;overflow:hidden;background:radial-gradient(circle at 50% 30%,#0b2430 0%,#050d16 54%,#03070d 100%);color:#e6f4f8;font-family:var(--font-family)}
.cipher-bg{position:absolute;inset:0;opacity:.28;pointer-events:none}
.grid-overlay{position:absolute;inset:0;pointer-events:none;background-image:linear-gradient(rgba(45,212,191,.04) 1px,transparent 1px),linear-gradient(90deg,rgba(45,212,191,.04) 1px,transparent 1px);background-size:44px 44px;mask-image:radial-gradient(circle at 50% 50%,#000 20%,transparent 78%)}
.auth-panel{position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);width:min(780px,92vw);height:min(480px,80vh);display:flex;flex-direction:column;border:1px solid rgba(45,212,191,.3);border-radius:12px;overflow:hidden;background:linear-gradient(160deg,rgba(7,23,32,.95),rgba(4,12,20,.97));box-shadow:0 30px 90px rgba(0,0,0,.65),0 0 50px rgba(45,212,191,.09);font-family:var(--font-mono)}
.auth-panel::before{content:"";position:absolute;top:0;left:0;right:0;height:2px;background:linear-gradient(90deg,transparent,#2dd4bf,#7c5cff,transparent);z-index:2}
.auth-panel.shaking{animation:shake .4s}
@keyframes shake{0%,100%{transform:translate(-50%,-50%)}20%{transform:translate(calc(-50% - 8px),-50%)}40%{transform:translate(calc(-50% + 7px),-50%)}60%{transform:translate(calc(-50% - 5px),-50%)}80%{transform:translate(calc(-50% + 4px),-50%)}}
.terminal-bar{display:flex;align-items:center;gap:7px;padding:10px 14px;border-bottom:1px solid rgba(45,212,191,.18);background:rgba(6,20,28,.9);font-size:11px;color:#71cfc6;flex:none}
.dot{width:8px;height:8px;border-radius:50%}.dot.red{background:#ff5f57}.dot.amber{background:#febc2e}.dot.green{background:#28c840}
.term-title{margin-left:8px;letter-spacing:.8px}.term-clock{margin-left:auto;color:#4e8f8d;font-variant-numeric:tabular-nums}
.term-scroll{flex:1;overflow-y:auto;padding:22px 26px 26px;cursor:text;font-size:13px;line-height:1.75}
.term-scroll::-webkit-scrollbar{width:6px}.term-scroll::-webkit-scrollbar-thumb{background:rgba(45,212,191,.22);border-radius:3px}
.term-line{display:flex;gap:10px;word-break:break-all;white-space:pre-wrap}
.line-prompt{flex:none;color:#2dd4bf;opacity:.85}
.term-line.k-sys .line-text{color:#5e9fa0}
.term-line.k-info .line-text{color:#78b8b7}
.term-line.k-ok .line-text{color:#7ee8a0}
.term-line.k-err .line-text{color:#ff9c96}
.term-line.k-cmd .line-text{color:#e8fbfc}
.term-input-line{display:flex;align-items:center;gap:10px;margin-top:4px}
.line-prompt.active{color:#7df9ff;opacity:1;text-shadow:0 0 10px rgba(125,249,255,.4)}
.cmd-input{flex:1;min-width:0;height:28px;border:0;outline:0;background:transparent;color:#f0fbfc;font-family:var(--font-mono);font-size:13px;caret-color:#7df9ff;padding:0}
.cmd-input:disabled{opacity:.5}
@media (max-width:640px){.auth-panel{height:90vh;width:94vw}.term-scroll{padding:16px}}
</style>
