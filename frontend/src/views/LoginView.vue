<template>
  <div class="login-root">
    <canvas ref="matrix" class="cipher-bg"></canvas>
    <div class="grid-overlay"></div>
    <div class="scanline"></div>

    <div class="login-stage">
      <section class="intel-panel">
        <div class="terminal-bar">
          <span class="dot red"></span><span class="dot amber"></span><span class="dot green"></span>
          <span class="term-title">CIPHER_TERMINAL // AUTH_GATEWAY</span>
          <span class="term-clock">{{ clock }}</span>
        </div>
        <div class="terminal-body">
          <div class="cipher-title" aria-label="系统解密接入">{{ decryptedTitle }}</div>
          <div class="cipher-sub">IDENTITY DECRYPTION &amp; PERMISSION MATRIX</div>
          <div class="log-stream">
            <div v-for="(line, i) in logs" :key="i" class="log-line" :class="{ ready: line.ready }">
              <span class="log-idx">[{{ String(i + 1).padStart(2, '0') }}]</span>
              <span>{{ line.text }}</span>
            </div>
          </div>
          <div class="cipher-metrics">
            <div><span class="m-lab">KEY EXCHANGE</span><b>PBKDF2-SHA256</b></div>
            <div><span class="m-lab">SESSION</span><b>Encrypted Bearer</b></div>
            <div><span class="m-lab">ACCESS SCOPE</span><b>Menu / Button RBAC</b></div>
          </div>
        </div>
      </section>

      <section class="auth-panel" :class="{ shaking: shake }">
        <div class="ring-wrap">
          <svg class="cipher-ring" viewBox="0 0 120 120">
            <circle class="ring-track" cx="60" cy="60" r="48" />
            <circle class="ring-dash" cx="60" cy="60" r="48" />
            <circle class="ring-inner" cx="60" cy="60" r="35" />
            <path class="ring-key" d="M60 40v40M48 52l12-12 12 12M48 68l12 12 12-12" />
          </svg>
          <div class="ring-core">{{ progress }}%</div>
        </div>

        <div class="auth-head">
          <div class="auth-kicker">SECURE ACCESS TERMINAL</div>
          <h2>身份解密</h2>
          <p>输入账户名与口令，解锁系统管理控制台</p>
        </div>

        <form @submit.prevent="submit" autocomplete="off">
          <label class="field">
            <span class="field-label"><i class="glyph">01</i> 账户名 / USERNAME</span>
            <input v-model.trim="username" type="text" placeholder="输入系统账户名" autocomplete="username" autofocus />
          </label>
          <label class="field">
            <span class="field-label"><i class="glyph">02</i> 访问口令 / PASSWORD</span>
            <input v-model="password" :type="showPwd ? 'text' : 'password'" placeholder="输入登录密码"
              autocomplete="current-password" />
            <button type="button" class="eye" @click="showPwd = !showPwd">{{ showPwd ? '隐藏' : '显示' }}</button>
          </label>

          <div class="status-line" :class="{ err: !!error, ok: !!okText }">
            <span class="pulse"></span>{{ error || okText || '通道待命 · 等待凭据输入' }}
          </div>

          <button class="decrypt-btn" type="submit" :disabled="busy">
            <span class="btn-sweep"></span>
            <span>{{ busy ? '正在解密身份…' : '解 密 登 录' }}</span>
            <span class="btn-arrow">→</span>
          </button>
        </form>

        <div class="auth-foot">
          <span>ENCRYPTED CHANNEL</span><span class="sep">·</span><span>仅限授权人员</span>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { api, setToken } from '../api'
import { loadMe, showToast } from '../store'

const router = useRouter()
const route = useRoute()
const matrix = ref(null)
const username = ref('')
const password = ref('')
const showPwd = ref(false)
const busy = ref(false)
const error = ref('')
const okText = ref('')
const shake = ref(false)
const progress = ref(0)
const clock = ref('')
const decryptedTitle = ref('系统解密接入')
const logs = ref([
  { text: 'CIPHER_STREAM 初始化完成，正在建立安全隧道…', ready: false },
  { text: '账户凭据采用 PBKDF2-SHA256 单向派生校验', ready: false },
  { text: '权限矩阵加载：菜单级 / 按钮级访问控制', ready: false },
  { text: '身份解密完成后自动跳转管理控制台', ready: false }
])

const CIPHER_CHARS = '01ABCDEF#@$%&*<>?/\\|=+~'
const TARGET_TITLE = '系统解密接入'
let titleTimer = null
let logTimer = null
let clockTimer = null
let rafId = 0
let busyTimer = null

function scrambleTitle() {
  let round = 30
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

function revealLogs() {
  let i = 0
  clearInterval(logTimer)
  logTimer = setInterval(() => {
    if (i >= logs.value.length) { clearInterval(logTimer); return }
    logs.value[i].ready = true
    i++
  }, 620)
}

function startMatrix() {
  const canvas = matrix.value
  if (!canvas) return
  const ctx = canvas.getContext('2d')
  let cols = 0, drops = []
  const chars = '01アイウエオカキクケコABCDEF#$%&*'
  function resize() {
    canvas.width = window.innerWidth
    canvas.height = window.innerHeight
    cols = Math.ceil(canvas.width / 22)
    drops = Array.from({ length: cols }, () => Math.random() * -50)
  }
  resize()
  window.addEventListener('resize', resize)
  let last = 0
  function draw(ts) {
    rafId = requestAnimationFrame(draw)
    if (ts - last < 65) return
    last = ts
    ctx.fillStyle = 'rgba(4, 10, 18, 0.14)'
    ctx.fillRect(0, 0, canvas.width, canvas.height)
    ctx.font = '13px monospace'
    for (let i = 0; i < cols; i++) {
      const ch = chars[Math.floor(Math.random() * chars.length)]
      const x = i * 22
      const y = drops[i] * 18
      ctx.fillStyle = Math.random() > 0.94 ? '#7df9ff' : 'rgba(45, 212, 191, 0.42)'
      ctx.fillText(ch, x, y)
      if (y > canvas.height && Math.random() > 0.975) drops[i] = 0
      drops[i] += 0.6
    }
  }
  rafId = requestAnimationFrame(draw)
  return () => window.removeEventListener('resize', resize)
}

async function submit() {
  if (busy.value) return
  error.value = ''
  okText.value = ''
  if (!username.value || !password.value) {
    error.value = '请输入账户名与访问口令'
    shake.value = true
    setTimeout(() => { shake.value = false }, 420)
    return
  }
  busy.value = true
  progress.value = 0
  clearInterval(busyTimer)
  busyTimer = setInterval(() => {
    progress.value = Math.min(92, progress.value + 11)
  }, 90)

  const res = await api.login(username.value, password.value).catch(() => ({ ok: false, data: {} }))
  if (res.ok && res.data && res.data.token) {
    setToken(res.data.token)
    const me = await loadMe()
    if (me) {
      progress.value = 100
      okText.value = '身份解密成功 · 权限矩阵已同步'
      showToast('欢迎回来，' + (me.display_name || me.username), 'ok')
      const redirect = typeof route.query.redirect === 'string' && route.query.redirect.startsWith('/admin')
        ? route.query.redirect : '/admin/overview'
      setTimeout(() => router.replace(redirect), 380)
      return
    }
  }
  clearInterval(busyTimer)
  busy.value = false
  progress.value = 0
  error.value = (res.data && res.data.error) || '解密失败，请检查账户名与密码'
  shake.value = true
  setTimeout(() => { shake.value = false }, 420)
}

let cleanupMatrix = null
onMounted(() => {
  cleanupMatrix = startMatrix()
  scrambleTitle()
  revealLogs()
  clockTimer = setInterval(() => {
    clock.value = new Date().toLocaleTimeString('zh-CN', { hour12: false })
  }, 1000)
  clock.value = new Date().toLocaleTimeString('zh-CN', { hour12: false })
})
onUnmounted(() => {
  cancelAnimationFrame(rafId)
  clearInterval(titleTimer)
  clearInterval(logTimer)
  clearInterval(clockTimer)
  clearInterval(busyTimer)
  if (cleanupMatrix) cleanupMatrix()
})
</script>

<style scoped>
.login-root{position:fixed;inset:0;overflow:hidden;background:radial-gradient(circle at 20% 25%,#0b2430 0%,#050d16 52%,#03070d 100%);color:#e6f4f8;font-family:var(--font-family)}
.cipher-bg{position:absolute;inset:0;opacity:.55;pointer-events:none}
.grid-overlay{position:absolute;inset:0;pointer-events:none;background-image:linear-gradient(rgba(45,212,191,.05) 1px,transparent 1px),linear-gradient(90deg,rgba(45,212,191,.05) 1px,transparent 1px);background-size:44px 44px;mask-image:radial-gradient(circle at 50% 50%,#000 20%,transparent 78%)}
.scanline{position:absolute;left:0;right:0;height:120px;pointer-events:none;background:linear-gradient(180deg,transparent,rgba(45,212,191,.09),transparent);animation:scan 7s linear infinite}
@keyframes scan{0%{top:-130px}100%{top:100%}}
.login-stage{position:relative;z-index:2;height:100%;display:flex;align-items:center;justify-content:center;gap:54px;padding:32px;max-width:1240px;margin:0 auto}
.intel-panel{width:560px;max-width:48vw}
.terminal-bar{display:flex;align-items:center;gap:7px;padding:10px 14px;border:1px solid rgba(45,212,191,.24);border-bottom:0;border-radius:12px 12px 0 0;background:rgba(6,20,28,.86);font-family:var(--font-mono);font-size:11px;color:#71cfc6}
.dot{width:8px;height:8px;border-radius:50%}.dot.red{background:#ff5f57}.dot.amber{background:#febc2e}.dot.green{background:#28c840}
.term-title{margin-left:8px;letter-spacing:.8px}.term-clock{margin-left:auto;color:#4e8f8d}
.terminal-body{border:1px solid rgba(45,212,191,.24);border-radius:0 0 12px 12px;background:linear-gradient(160deg,rgba(7,24,34,.92),rgba(4,12,20,.88));padding:30px 28px 26px;box-shadow:0 24px 70px rgba(0,0,0,.55)}
.cipher-title{font-size:36px;font-weight:800;letter-spacing:4px;color:#8ff7ec;text-shadow:0 0 24px rgba(45,212,191,.55);font-family:var(--font-mono);white-space:nowrap}
.cipher-sub{margin-top:6px;font-family:var(--font-mono);font-size:11px;letter-spacing:2.6px;color:#4b9897}
.log-stream{margin-top:28px;padding:16px 0;border-top:1px dashed rgba(45,212,191,.2);border-bottom:1px dashed rgba(45,212,191,.2);display:flex;flex-direction:column;gap:10px;min-height:126px}
.log-line{font-family:var(--font-mono);font-size:12px;color:#39706f;display:flex;gap:10px;transition:color .35s}
.log-line.ready{color:#a9e6df}.log-idx{color:#2dd4bf;opacity:.7}
.cipher-metrics{margin-top:22px;display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.cipher-metrics>div{display:flex;flex-direction:column;gap:3px}
.m-lab{font-family:var(--font-mono);font-size:10px;letter-spacing:1.2px;color:#4c8a89}
.cipher-metrics b{font-size:12px;color:#d9f6f3;font-weight:600}
.auth-panel{width:420px;flex:0 0 420px;position:relative;border:1px solid rgba(45,212,191,.32);border-radius:16px;padding:34px 34px 26px;background:linear-gradient(155deg,rgba(8,28,38,.94),rgba(5,14,22,.96));box-shadow:0 28px 80px rgba(0,0,0,.62),0 0 45px rgba(45,212,191,.1);overflow:hidden}
.auth-panel::before{content:"";position:absolute;top:0;left:0;right:0;height:2px;background:linear-gradient(90deg,transparent,#2dd4bf,#7c5cff,transparent)}
.auth-panel.shaking{animation:shake .4s}
@keyframes shake{0%,100%{transform:translateX(0)}20%{transform:translateX(-8px)}40%{transform:translateX(7px)}60%{transform:translateX(-5px)}80%{transform:translateX(4px)}}
.ring-wrap{position:relative;width:96px;height:96px;margin:0 auto 14px}
.cipher-ring{width:96px;height:96px;animation:spin 16s linear infinite}
.ring-track{fill:none;stroke:rgba(45,212,191,.12);stroke-width:2}
.ring-dash{fill:none;stroke:#2dd4bf;stroke-width:2;stroke-dasharray:18 12 4 12;stroke-linecap:round}
.ring-inner{fill:none;stroke:rgba(124,92,255,.38);stroke-width:1;stroke-dasharray:3 5}
.ring-key{fill:none;stroke:#7df9ff;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
@keyframes spin{to{transform:rotate(360deg)}}
.ring-core{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;font-family:var(--font-mono);font-size:16px;font-weight:700;color:#8ff7ec}
.auth-head{text-align:center;margin-bottom:24px}
.auth-kicker{font-family:var(--font-mono);font-size:10px;letter-spacing:2.5px;color:#2dd4bf}
.auth-head h2{margin-top:6px;font-size:26px;font-weight:700;letter-spacing:3px;color:#f0fbfc}
.auth-head p{margin-top:6px;font-size:12px;color:#7ba5a8}
.field{display:block;position:relative;margin-bottom:16px}
.field-label{display:flex;align-items:center;gap:8px;font-family:var(--font-mono);font-size:11px;letter-spacing:1px;color:#79b7b5;margin-bottom:7px}
.glyph{font-style:normal;color:#2dd4bf;border:1px solid rgba(45,212,191,.35);border-radius:4px;padding:0 4px;font-size:10px}
.field input{width:100%;height:44px;padding:0 56px 0 13px;border:1px solid rgba(45,212,191,.24);border-radius:8px;background:rgba(3,12,18,.82);color:#e8fbfc;font-size:14px;outline:none;transition:border-color .2s,box-shadow .2s}
.field input::placeholder{color:#416b6d}
.field input:focus{border-color:#2dd4bf;box-shadow:0 0 0 3px rgba(45,212,191,.12)}
.eye{position:absolute;right:10px;bottom:11px;border:0;background:none;color:#5aa6a3;font-size:11px;cursor:pointer}
.status-line{margin:4px 0 16px;padding:8px 10px;border-radius:6px;background:rgba(45,212,191,.06);font-family:var(--font-mono);font-size:11px;color:#6bb5b2;display:flex;align-items:center;gap:8px;min-height:32px}
.status-line.err{background:rgba(255,95,87,.1);color:#ff9c96}
.status-line.ok{background:rgba(40,200,64,.1);color:#8ae89a}
.pulse{width:7px;height:7px;border-radius:50%;background:currentColor;box-shadow:0 0 8px currentColor;animation:pulse 1.4s infinite}
@keyframes pulse{50%{opacity:.25}}
.decrypt-btn{width:100%;height:46px;border:1px solid #2dd4bf;border-radius:8px;background:linear-gradient(90deg,#0d9488,#0891b2 55%,#6d28d9);color:#fff;font-size:15px;font-weight:700;letter-spacing:3px;cursor:pointer;position:relative;overflow:hidden;display:flex;align-items:center;justify-content:center;gap:10px;transition:filter .2s,transform .15s}
.decrypt-btn:hover:not(:disabled){filter:brightness(1.15)}
.decrypt-btn:active:not(:disabled){transform:scale(.985)}
.decrypt-btn:disabled{opacity:.72;cursor:wait}
.btn-sweep{position:absolute;top:0;bottom:0;width:70px;background:linear-gradient(90deg,transparent,rgba(255,255,255,.35),transparent);transform:translateX(-90px);animation:sweep 2.6s ease-in-out infinite}
@keyframes sweep{0%,30%{transform:translateX(-90px)}75%,100%{transform:translateX(420px)}}
.btn-arrow{font-size:17px;letter-spacing:0}
.auth-foot{margin-top:20px;text-align:center;font-family:var(--font-mono);font-size:10px;letter-spacing:1.6px;color:#487d7e}
.auth-foot .sep{margin:0 8px}
@media (max-width:960px){.login-stage{gap:24px}.intel-panel{display:none}.auth-panel{width:min(420px,92vw);flex-basis:auto}}
</style>
