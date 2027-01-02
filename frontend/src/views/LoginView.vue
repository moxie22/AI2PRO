<template>
  <div class="login-root" :class="{ handoff }">
    <canvas ref="matrix" class="cipher-bg"></canvas>
    <div class="grid-overlay"></div>
    <div class="scanline"></div>

    <section ref="panel" class="auth-panel" :class="{ shaking: shake, handoff }" @click="focusInput">
      <div class="terminal-bar">
        <span class="dot red"></span><span class="dot amber"></span><span class="dot green"></span>
        <span class="term-title">CIPHER_SHELL // AUTH_GATEWAY</span>
        <span class="term-clock">{{ clock }}</span>
      </div>

      <div ref="scrollBox" class="term-scroll" @click="focusInput">
        <div class="term-banner">
          <div class="banner-title">{{ decryptedTitle }}</div>
          <div class="banner-sub">IDENTITY DECRYPTION &amp; PERMISSION MATRIX</div>
        </div>

        <div v-for="(line, i) in lines" :key="i" class="term-line" :class="'k-' + line.kind">
          <span class="line-prompt" v-if="line.prompt">{{ line.prompt }}</span>
          <span class="line-text">{{ line.text }}<span v-if="line.typing" class="type-caret">▍</span></span>
        </div>

        <div class="term-input-line">
          <span class="line-prompt active">{{ promptLabel }}</span>
          <input
            ref="cmdInput"
            v-model="input"
            class="cmd-input"
            :type="phase === 'password' ? 'password' : 'text'"
            :disabled="phase === 'busy'"
            :placeholder="placeholder"
            autocomplete="off"
            autocapitalize="off"
            spellcheck="false"
            @keydown="onKeydown"
            @keyup.enter="submitLine"
          />
          <span class="caret-hint" v-if="phase !== 'busy'">↵</span>
        </div>
      </div>

      <div class="terminal-foot">
        <span class="foot-left"><i class="pulse"></i>{{ handoff ? 'HANDOFF' : phase === 'busy' ? 'DECRYPTING' : 'READY' }}</span>
        <span class="foot-right">{{ icpNo || 'PBKDF2-SHA256 · BEARER SESSION · RBAC' }}</span>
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
const panel = ref(null)
const scrollBox = ref(null)
const cmdInput = ref(null)

const phase = ref('cmd') // cmd | username | password | busy
const input = ref('')
const lines = ref([])
const history = ref([])
const histIdx = ref(-1)
const username = ref('')
const shake = ref(false)
const handoff = ref(false)
const clock = ref('')
const decryptedTitle = ref('Login System')
const icpNo = ref('')

const CIPHER_CHARS = '01ABCDEF#@$%&*<>?/\\|=+~'
const TARGET_TITLE = 'Login System'
const PROMPT = 'guest@Login System:~$'

let titleTimer = null
let clockTimer = null
let busyTimer = null
let rafId = 0
let cleanupMatrix = null
const bootTimers = []
const typeTimers = []
const handoffTimers = []

function clearTyping() {
  typeTimers.forEach(clearInterval)
  typeTimers.length = 0
}

const promptLabel = computed(() => {
  if (phase.value === 'username') return 'username:'
  if (phase.value === 'password') return 'password for ' + (username.value || '?') + ':'
  if (phase.value === 'busy') return 'decrypting:'
  return PROMPT
})
const placeholder = computed(() => {
  if (phase.value === 'username') return '输入系统账户名'
  if (phase.value === 'password') return '输入访问口令'
  if (phase.value === 'busy') return ''
  return '输入 login 开始身份解密，或输入 help'
})

function scrollToBottom() {
  nextTick(() => {
    if (scrollBox.value) scrollBox.value.scrollTop = scrollBox.value.scrollHeight
  })
}

function push(kind, text, prompt = '') {
  lines.value.push({ kind, text, prompt })
  if (lines.value.length > 120) lines.value.splice(0, lines.value.length - 120)
  scrollToBottom()
}

function pushTyped(kind, text, prompt = '', speed = 24) {
  lines.value.push({ kind, text: '', prompt, typing: true })
  if (lines.value.length > 120) lines.value.splice(0, lines.value.length - 120)
  const line = lines.value[lines.value.length - 1]
  scrollToBottom()
  let i = 0
  const timer = setInterval(() => {
    i++
    line.text = text.slice(0, i)
    if (i >= text.length) {
      clearInterval(timer)
      line.typing = false
      const idx = typeTimers.indexOf(timer)
      if (idx >= 0) typeTimers.splice(idx, 1)
    }
  }, speed)
  typeTimers.push(timer)
}

function focusInput() {
  if (cmdInput.value && phase.value !== 'busy') cmdInput.value.focus()
}

function scrambleTitle() {
  let round = 28
  clearInterval(titleTimer)
  titleTimer = setInterval(() => {
    round--
    const locked = TARGET_TITLE.length - Math.max(0, Math.ceil(round / 4))
    let out = ''
    for (let i = 0; i < TARGET_TITLE.length; i++) {
      out += i < locked ? TARGET_TITLE[i] : CIPHER_CHARS[Math.floor(Math.random() * CIPHER_CHARS.length)]
    }
    decryptedTitle.value = out
    if (round <= 0) {
      clearInterval(titleTimer)
      decryptedTitle.value = TARGET_TITLE
    }
  }, 45)
}

function boot() {
  const seq = [
    ['sys', '[BOOT] Login System AUTH GATEWAY // SECURE SHELL'],
    ['info', '[SYS] 安全隧道已建立 · PBKDF2-SHA256 凭据派生 · Bearer 会话'],
    ['info', '[SYS] 权限矩阵就绪：菜单级 / 按钮级访问控制']
  ]
  seq.forEach(([kind, text], i) => {
    bootTimers.push(setTimeout(() => push(kind, text), 160 + i * 260))
  })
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
      pushTyped('info', '  login [账户名]   开始身份解密')
      pushTyped('info', '  status           查看通道状态')
      pushTyped('info', '  clear            清空终端输出')
    } else if (cmd === 'clear') {
      clearTyping()
      lines.value = []
    } else if (cmd === 'status') {
      pushTyped('info', '  CHANNEL=ENCRYPTED  AUTH=PENDING  SCOPE=MENU/BUTTON RBAC')
    } else if (cmd === 'login' || cmd === 'auth') {
      if (parts[1]) {
        username.value = parts[1]
        phase.value = 'password'
        pushTyped('info', '> 账户已接收：' + username.value)
      } else {
        phase.value = 'username'
        pushTyped('info', '> 请输入账户名 / USERNAME')
      }
    } else if (val) {
      pushTyped('err', '[ERR] 未知命令：' + cmd + '（输入 help 查看可用命令）')
    }
    return
  }
  if (phase.value === 'username') {
    if (!val) {
      pushTyped('err', '[ERR] 账户名不能为空')
      return
    }
    username.value = val
    phase.value = 'password'
    pushTyped('info', '> 账户已接收：' + username.value)
    input.value = ''
    return
  }
  if (phase.value === 'password') {
    if (!val) {
      pushTyped('err', '[ERR] 访问口令不能为空')
      return
    }
    doLogin(val)
  }
}

const DECRYPT_STEPS = [
  '校验访问凭据',
  '验证终端指纹',
  '派生会话密钥',
  '解密身份载荷',
  '读取权限矩阵',
  '校验菜单授权',
  '校验按钮授权',
  '同步会话上下文',
  '加载用户配置',
  '建立安全通道',
  '校验令牌签名',
  '完成身份解密'
]

async function doLogin(pwd) {
  phase.value = 'busy'
  input.value = ''
  push('cmd', '•'.repeat(Math.min(Math.max(pwd.length, 1), 16)), 'password for ' + username.value + ':')
  let tick = 0
  clearInterval(busyTimer)
  const progressDone = new Promise(resolve => {
    busyTimer = setInterval(() => {
      tick++
      const pct = Math.min(95, Math.round(tick * 100 / (DECRYPT_STEPS.length + 1)))
      const filled = Math.round(pct / 10)
      push('sys', '> ' + (DECRYPT_STEPS[tick - 1] || '解密身份与权限矩阵') +
        ' [' + '█'.repeat(filled) + '░'.repeat(10 - filled) + '] ' + pct + '%')
      if (tick >= DECRYPT_STEPS.length) {
        clearInterval(busyTimer)
        resolve()
      }
    }, 280)
  })

  const authDone = (async () => {
    const res = await api.login(username.value, pwd).catch(() => ({ ok: false, data: {} }))
    if (!(res.ok && res.data && res.data.token)) return { res, me: null }
    setToken(res.data.token)
    return { res, me: await loadMe() }
  })()

  const [{ res, me }] = await Promise.all([authDone, progressDone])
  if (me) {
    push('sys', '> 身份解密完成 [██████████] 100%')
    pushTyped('ok', '[OK] 身份解密成功 · 权限矩阵已同步', '', 18)
    pushTyped('ok', '[OK] 欢迎回来，' + (me.display_name || me.username) + ' · 正在进入控制台…', '', 18)
    showToast('欢迎回来，' + (me.display_name || me.username), 'ok')
    const redirect = typeof route.query.redirect === 'string' && route.query.redirect.startsWith('/admin')
      ? route.query.redirect : '/admin/overview'
    handoffTimers.push(
      setTimeout(() => push('sys', '> 装载工作台模块 [██████████] 100%'), 650),
      setTimeout(() => pushTyped('sys', '> 挂载路由 ' + redirect + ' · 同步会话令牌 · 就绪', '', 16), 1150),
      setTimeout(() => pushTyped('ok', '> HANDOFF → CONSOLE // ACCESS GRANTED', '', 16), 1950),
      setTimeout(() => { handoff.value = true }, 2550),
      setTimeout(() => router.replace(redirect), 3000)
    )
    return
  }
  phase.value = 'cmd'
  pushTyped('err', '[ERR] ' + ((res.data && res.data.error) || '身份解密失败，请检查账户名与口令'), '', 18)
  pushTyped('info', '> 会话已重置，输入 login 重新接入')
  shake.value = true
  setTimeout(() => { shake.value = false }, 420)
  focusInput()
}

watch(lines, scrollToBottom, { deep: true, flush: 'post' })
watch(phase, () => nextTick(focusInput))

onMounted(() => {
  cleanupMatrix = startMatrix()
  scrambleTitle()
  boot()
  clockTimer = setInterval(() => {
    clock.value = new Date().toLocaleTimeString('zh-CN', { hour12: false })
  }, 1000)
  clock.value = new Date().toLocaleTimeString('zh-CN', { hour12: false })
  focusInput()
  fetch('/api/site-config', { cache: 'no-store' })
    .then(r => r.json())
    .then(cfg => { if (cfg) icpNo.value = cfg.icp_no || '' })
    .catch(() => {})
})
onUnmounted(() => {
  cancelAnimationFrame(rafId)
  clearInterval(titleTimer)
  clearInterval(clockTimer)
  clearInterval(busyTimer)
  bootTimers.forEach(clearTimeout)
  handoffTimers.forEach(clearTimeout)
  clearTyping()
  if (cleanupMatrix) cleanupMatrix()
})
</script>

<style scoped>
.login-root{position:fixed;inset:0;overflow:hidden;background:radial-gradient(circle at 50% 30%,#0b2430 0%,#050d16 54%,#03070d 100%);color:#e6f4f8;font-family:var(--font-family)}
.cipher-bg{position:absolute;inset:0;opacity:.4;pointer-events:none}
.grid-overlay{position:absolute;inset:0;pointer-events:none;background-image:linear-gradient(rgba(45,212,191,.04) 1px,transparent 1px),linear-gradient(90deg,rgba(45,212,191,.04) 1px,transparent 1px);background-size:44px 44px;mask-image:radial-gradient(circle at 50% 50%,#000 20%,transparent 78%)}
.scanline{position:absolute;left:0;right:0;height:120px;pointer-events:none;background:linear-gradient(180deg,transparent,rgba(45,212,191,.07),transparent);animation:scan 7s linear infinite}
@keyframes scan{0%{top:-130px}100%{top:100%}}
.auth-panel{position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);width:min(780px,92vw);height:min(560px,86vh);display:flex;flex-direction:column;border:1px solid rgba(45,212,191,.3);border-radius:12px;overflow:hidden;background:linear-gradient(160deg,rgba(7,23,32,.95),rgba(4,12,20,.97));box-shadow:0 30px 90px rgba(0,0,0,.65),0 0 50px rgba(45,212,191,.09);font-family:var(--font-mono)}
.auth-panel::before{content:"";position:absolute;top:0;left:0;right:0;height:2px;background:linear-gradient(90deg,transparent,#2dd4bf,#7c5cff,transparent);z-index:2}
.auth-panel.shaking{animation:shake .4s}
.login-root.handoff{opacity:.2;transition:opacity .45s ease-in}
.login-root.handoff .auth-panel{opacity:0;transform:translate(-50%,-50%) scale(.97);transition:opacity .45s ease-in,transform .45s ease-in}
.login-root.handoff .scanline{animation-duration:.6s}
.type-caret{display:inline-block;margin-left:1px;color:#7df9ff;animation:blink .7s steps(1) infinite}
@keyframes blink{50%{opacity:0}}
@keyframes shake{0%,100%{transform:translate(-50%,-50%)}20%{transform:translate(calc(-50% - 8px),-50%)}40%{transform:translate(calc(-50% + 7px),-50%)}60%{transform:translate(calc(-50% - 5px),-50%)}80%{transform:translate(calc(-50% + 4px),-50%)}}
.terminal-bar{display:flex;align-items:center;gap:7px;padding:10px 14px;border-bottom:1px solid rgba(45,212,191,.18);background:rgba(6,20,28,.9);font-size:11px;color:#71cfc6;flex:none}
.dot{width:8px;height:8px;border-radius:50%}.dot.red{background:#ff5f57}.dot.amber{background:#febc2e}.dot.green{background:#28c840}
.term-title{margin-left:8px;letter-spacing:.8px}.term-clock{margin-left:auto;color:#4e8f8d;font-variant-numeric:tabular-nums}
.term-scroll{flex:1;min-height:0;overflow-y:auto;padding:22px 26px 26px;cursor:text;font-size:13px;line-height:1.75}
.term-scroll::-webkit-scrollbar{width:6px}.term-scroll::-webkit-scrollbar-thumb{background:rgba(45,212,191,.22);border-radius:3px}
.term-banner{margin-bottom:18px;padding-bottom:16px;border-bottom:1px dashed rgba(45,212,191,.2)}
.banner-title{font-size:28px;font-weight:800;letter-spacing:4px;color:#8ff7ec;text-shadow:0 0 22px rgba(45,212,191,.45);white-space:nowrap}
.banner-sub{margin-top:4px;font-size:10px;letter-spacing:2.4px;color:#4b9897}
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
.cmd-input::placeholder{color:#3b6568}
.cmd-input:disabled{opacity:.5}
.caret-hint{font-size:11px;color:#3d7575;flex:none}
.terminal-foot{flex:none;display:flex;align-items:center;justify-content:space-between;padding:9px 16px;border-top:1px solid rgba(45,212,191,.16);background:rgba(6,20,28,.86);font-size:10px;letter-spacing:1.1px;color:#4e8f8d}
.foot-left{display:flex;align-items:center;gap:7px;color:#2dd4bf}
.pulse{width:6px;height:6px;border-radius:50%;background:currentColor;box-shadow:0 0 8px currentColor;animation:pulse 1.4s infinite}
@keyframes pulse{50%{opacity:.25}}
@media (max-width:640px){.auth-panel{height:90vh;width:94vw}.term-scroll{padding:16px}.banner-title{font-size:20px;letter-spacing:2px}.foot-right{display:none}}
</style>
