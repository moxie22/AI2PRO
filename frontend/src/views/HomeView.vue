<template>
  <div class="home-page">
    <video id="hero" :poster="heroPoster" :autoplay="heroAutoplay" muted loop playsinline preload="none" fetchpriority="low"></video>
    <button id="mute-btn" type="button" :aria-label="muted ? '开启声音' : '静音'"
      :title="muted ? '开启声音' : '静音'" @click="toggleMute"
      v-html="muted ? ICON_MUTED : ICON_SOUND"></button>
    <footer id="home-foot" v-if="icpNo || footerText">
      <span>{{ footerText }}</span><span v-if="icpNo">{{ icpNo }}</span>
    </footer>
  </div>
</template>

<script setup>
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { mountWidget } from '../widget'

const muted = ref(true)
const heroPoster = ref('')
const heroVideo = ref('/hero.mp4')
const heroAutoplay = ref(true)
const heroDeferLoad = ref(true)
const icpNo = ref('')
const footerText = ref('')
const ICON_MUTED = '<svg viewBox="0 0 24 24"><path d="M11 5 6 9H3v6h3l5 4z"></path><path d="m16 9 5 6m0-6-5 6"></path></svg>'
const ICON_SOUND = '<svg viewBox="0 0 24 24"><path d="M11 5 6 9H3v6h3l5 4z"></path><path d="M15.5 8.5a5 5 0 0 1 0 7"></path><path d="M18.5 5.5a9 9 0 0 1 0 13"></path></svg>'

let started = false
let timer = null
function startHeroVideo() {
  if (started) return
  started = true
  const v = document.getElementById('hero')
  if (!v) return
  v.dataset.src = heroVideo.value
  v.src = heroVideo.value
  v.load()
  v.play().catch(() => {})
}
function scheduleHeroVideo() {
  if (document.readyState === 'complete') {
    timer = window.setTimeout(startHeroVideo, 0)
  } else {
    window.addEventListener('load', () => { timer = window.setTimeout(startHeroVideo, 0) }, { once: true })
  }
}
function toggleMute() {
  const v = document.getElementById('hero')
  if (!v) return
  if (!started) startHeroVideo()
  muted.value = !muted.value
  v.muted = muted.value
  if (!v.muted && v.paused) v.play().catch(() => {})
}

onMounted(async () => {
  mountWidget()
  try {
    const r = await fetch('/api/site-config', { cache: 'no-store' })
    const cfg = await r.json()
    if (cfg && cfg.site_name) document.title = cfg.site_name
    heroPoster.value = (cfg && cfg.hero_poster) || '/hero-poster.jpg'
    heroVideo.value = (cfg && cfg.hero_video) || '/hero.mp4'
    if (cfg && cfg.hero_autoplay !== undefined) heroAutoplay.value = !!cfg.hero_autoplay
    if (cfg && cfg.hero_defer_load !== undefined) heroDeferLoad.value = !!cfg.hero_defer_load
    icpNo.value = (cfg && cfg.icp_no) || ''
    footerText.value = (cfg && cfg.footer_text) || ''
  } catch (e) {
    heroPoster.value = '/hero-poster.jpg'
  }
  if (!heroDeferLoad.value) startHeroVideo()
  else scheduleHeroVideo()
})
onBeforeUnmount(() => { if (timer) window.clearTimeout(timer) })
</script>

<style scoped>
.home-page :deep(*) { box-sizing: border-box; }
.home-page { position: fixed; inset: 0; overflow: hidden; background: #000; }
#hero { position: fixed; inset: 0; width: 100%; height: 100%; object-fit: cover; display: block; }
#mute-btn {
  position: fixed; top: 20px; right: 20px; z-index: 20;
  width: 40px; height: 40px; padding: 0;
  display: flex; align-items: center; justify-content: center;
  border: 1px solid rgba(255,255,255,.55); border-radius: 50%;
  background: rgba(0,0,0,.38); color: #fff; cursor: pointer;
  backdrop-filter: blur(4px); transition: background .18s, transform .18s;
}
#mute-btn:hover { background: rgba(0,0,0,.55); }
#mute-btn:active { transform: scale(.94); }
#home-foot {
  position: fixed; left: 20px; bottom: 16px; z-index: 15;
  display: flex; gap: 12px; align-items: center;
  font-size: 11px; color: rgba(255,255,255,.72);
  text-shadow: 0 1px 4px rgba(0,0,0,.6);
}
#mute-btn :deep(svg) { width: 20px; height: 20px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
</style>
