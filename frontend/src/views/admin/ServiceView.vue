<template>
  <section class="view active" id="view-service">
    <div class="view-scroll">
      <div class="ui-crumb"><button class="ui-crumb-link" @click="goto('service')">客服中心</button></div>
      <div class="ui-form c2">
        <div class="card">
          <div class="ui-field"><label>客服名称</label><input type="text" id="bot_name" v-model="cfg.bot_name" placeholder="产品咨询客服" @input="onInput"></div>
          <div class="ui-field"><label>欢迎语</label><input type="text" id="welcome" v-model="cfg.welcome" placeholder="你好，有什么可以帮你？" @input="onInput"></div>
          <div class="ui-field">
            <label>模型</label>
            <div class="control"><input type="text" id="model" v-model="cfg.model" placeholder="deepseek-chat" @input="onInput">
              <div class="presets" id="modelPresets">
                <button v-for="m in ['deepseek-chat', 'deepseek-reasoner']" :key="m" :data-model="m" @click="setModel(m)">{{ m }}</button>
              </div></div>
          </div>
          <div class="ui-field">
            <label>温度 temperature</label>
            <div class="control"><div class="range-row">
              <input type="range" id="tempRange" min="0" max="2" step="0.1" :value="cfg.temperature" @input="setTemp($event)">
              <input type="number" id="temperature" step="0.1" min="0" max="2" v-model="cfg.temperature" @input="onInput">
            </div></div>
          </div>
          <div class="ui-field">
            <label>最大输出 max_tokens</label>
            <div class="control"><div class="range-row">
              <input type="range" id="tokRange" min="100" max="4000" step="50" :value="cfg.max_tokens" @input="setTok($event)">
              <input type="number" id="max_tokens" step="50" min="1" v-model="cfg.max_tokens" @input="onInput">
            </div></div>
          </div>
        </div>
        <div class="card">
          <h4>访客视角预览</h4>
          <div class="preview">
            <div class="pv-head"><span class="pv-bot" id="pvBot">{{ pvBot }}</span><span class="pv-name" id="pvName">{{ pvName }}</span><span class="pv-tag">在线</span></div>
            <div class="pv-meta">今天</div>
            <div class="bubble" id="pvBubble">{{ pvBubble }}</div>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue'
import { store, markDirty } from '../../store'

const cfg = computed(() => store.cfg)
const pvName = computed(() => String(cfg.value.bot_name || '').trim() || '产品咨询客服')
const pvBot = computed(() => pvName.value.slice(0, 1).toUpperCase())
const pvBubble = computed(() => String(cfg.value.welcome || '').trim() || '你好，有什么可以帮你？')

function onInput() { markDirty() }
function setModel(m) { cfg.value.model = m; markDirty() }
function setTemp(e) { cfg.value.temperature = e.target.value; markDirty() }
function setTok(e) { cfg.value.max_tokens = e.target.value; markDirty() }
function goto(view) { window.dispatchEvent(new CustomEvent('cs-goto', { detail: view })) }
</script>
