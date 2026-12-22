<template>
  <section class="view" id="view-service">
    <div class="sv-wrap" :class="{ 'is-editing': editing }">
      <div class="sv-toolbar">
        <button class="ui-btn ui-btn-default ui-btn-sm" @click="goto('conversations')">对话管理</button>
        <span class="sv-spacer"></span>
        <template v-if="editing">
          <span class="sv-editing">编辑中</span>
          <button class="ui-btn ui-btn-default ui-btn-sm" @click="resetAll">恢复默认布局</button>
        </template>
        <button class="sv-hidden-edit" :class="{ active: editing }" @click="toggleEdit"
                :title="editing ? '完成编辑' : '编辑布局'">⠿</button>
      </div>

      <div class="sv-canvas" ref="boardEl">
        <template v-if="editing">
          <span v-for="(x,i) in snap.v" :key="'v'+i" class="snap-line snap-v" :style="{ left: x + 'px' }"></span>
          <span v-for="(y,i) in snap.h" :key="'h'+i" class="snap-line snap-h" :style="{ top: y + 'px' }"></span>
        </template>

        <!-- 基础参数 -->
        <ConfigControl title="基础参数" sub="客服名称 / 欢迎语 / 模型" :pos="pos.basic"
          :dragging="dragging === 'basic'" :editing="editing"
          @move="e => onPointerDown(e,'basic','move')" @resize="e => onPointerDown(e,'basic','resize')">
          <div class="f-grid">
            <label>客服名称<input v-model="cfg.bot_name" @input="touch" placeholder="产品咨询客服"></label>
            <label>欢迎语<input v-model="cfg.welcome" @input="touch" placeholder="你好，有什么可以帮你？"></label>
            <label>模型<input v-model="cfg.model" @input="touch" placeholder="deepseek-chat"></label>
            <label>全局温度 {{ cfg.temperature }}<input type="range" min="0" max="2" step="0.1" v-model.number="cfg.temperature" @input="touch"></label>
            <label>最大输出<input type="number" min="1" max="4000" v-model.number="cfg.max_tokens" @input="touch"></label>
          </div>
        </ConfigControl>

        <!-- 场景参数 -->
        <ConfigControl title="场景参数" sub="闲聊 / 业务查询 / 澄清" :pos="pos.scenes"
          :dragging="dragging === 'scenes'" :editing="editing"
          @move="e => onPointerDown(e,'scenes','move')" @resize="e => onPointerDown(e,'scenes','resize')">
          <div v-for="key in ['chitchat','query','clarify']" :key="key" class="scene-block">
            <b>{{ sceneLabel[key] }}</b>
            <div class="f-grid">
              <label>温度 <input type="number" min="0" max="2" step="0.1" v-model.number="scenes[key].temperature" @input="touch"></label>
              <label>最大输出 <input type="number" min="1" max="4000" v-model.number="scenes[key].max_tokens" @input="touch"></label>
              <template v-if="key === 'clarify'">
                <label>选项数 <input type="number" min="2" max="5" v-model.number="scenes[key].options_count" @input="touch"></label>
                <label>最大轮数 <input type="number" min="1" max="5" v-model.number="scenes[key].max_rounds" @input="touch"></label>
              </template>
            </div>
            <label class="full">场景提示词<textarea rows="2" v-model="scenes[key].prompt" @input="touch"></textarea></label>
          </div>
        </ConfigControl>

        <!-- 预处理器 -->
        <ConfigControl title="预处理器" sub="纠错 / 归一化 / 别名" :pos="pos.pre"
          :dragging="dragging === 'pre'" :editing="editing"
          @move="e => onPointerDown(e,'pre','move')" @resize="e => onPointerDown(e,'pre','resize')">
          <label class="sw"><input type="checkbox" v-model="pre.enabled" @change="touch">启用预处理</label>
          <div class="f-grid">
            <label class="sw"><input type="checkbox" v-model="pre.normalize_width" @change="touch">全半角归一化</label>
            <label class="sw"><input type="checkbox" v-model="pre.normalize_space" @change="touch">空白归一化</label>
          </div>
          <div class="tbl-title">纠错词典 <button class="mini" @click="addRow(pre,'corrections',{from:'',to:''})">＋</button></div>
          <div class="rows">
            <div v-for="(r,i) in pre.corrections" :key="i" class="row">
              <input v-model="r.from" @input="touch" placeholder="错误写法">
              <span>→</span>
              <input v-model="r.to" @input="touch" placeholder="正确写法">
              <button class="mini" @click="delRow(pre.corrections,i)">×</button>
            </div>
          </div>
          <div class="tbl-title">别名映射 <button class="mini" @click="addRow(pre,'aliases',{from:'',to:''})">＋</button></div>
          <div class="rows">
            <div v-for="(r,i) in pre.aliases" :key="i" class="row">
              <input v-model="r.from" @input="touch" placeholder="别名">
              <span>→</span>
              <input v-model="r.to" @input="touch" placeholder="标准词">
              <button class="mini" @click="delRow(pre.aliases,i)">×</button>
            </div>
          </div>
        </ConfigControl>

        <!-- 实体识别器（业务实体） -->
        <ConfigControl title="实体识别器" sub="业务实体：品牌/品类/商品ID/城市/日期" :pos="pos.ent"
          :dragging="dragging === 'ent'" :editing="editing"
          @move="e => onPointerDown(e,'ent','move')" @resize="e => onPointerDown(e,'ent','resize')">
          <label class="sw"><input type="checkbox" v-model="ent.enabled" @change="touch">启用业务实体识别</label>
          <label class="full">实体类型（逗号分隔）<input v-model="entTypes" @input="syncEntTypes" placeholder="brand,category,product_id,city,date"></label>
          <div class="tbl-title">词典条目 <button class="mini" @click="addRow(ent,'dict',{value:'',type:'brand',aliases:[],intent:''})">＋</button></div>
          <div class="rows">
            <div v-for="(r,i) in ent.dict" :key="i" class="row wrap">
              <input v-model="r.value" @input="touch" placeholder="标准值">
              <input v-model="r.type" @input="touch" placeholder="类型">
              <input v-model="r.aliasesText" @input="syncAliases(r)" placeholder="别名(逗号分隔)">
              <input v-model="r.intent" @input="touch" placeholder="关联意图">
              <button class="mini" @click="delRow(ent.dict,i)">×</button>
            </div>
          </div>
          <div class="tbl-title">正则规则 <button class="mini" @click="addRow(ent,'regex',{pattern:'',type:'product_id'})">＋</button></div>
          <div class="rows">
            <div v-for="(r,i) in ent.regex" :key="i" class="row">
              <input v-model="r.pattern" @input="touch" placeholder="正则表达式">
              <input v-model="r.type" @input="touch" placeholder="类型">
              <button class="mini" @click="delRow(ent.regex,i)">×</button>
            </div>
          </div>
        </ConfigControl>

        <!-- 意图分类器 -->
        <ConfigControl title="意图分类器" sub="决定路由场景" :pos="pos.intent"
          :dragging="dragging === 'intent'" :editing="editing"
          @move="e => onPointerDown(e,'intent','move')" @resize="e => onPointerDown(e,'intent','resize')">
          <label class="sw"><input type="checkbox" v-model="clf.enabled" @change="touch">启用意图分类</label>
          <label class="full">置信度阈值 {{ clf.threshold }}<input type="range" min="0" max="1" step="0.05" v-model.number="clf.threshold" @input="touch"></label>
          <div class="tbl-title">意图列表</div>
          <div class="rows">
            <div v-for="(r,i) in clf.intents" :key="i" class="intent-row">
              <div class="row">
                <input v-model="r.name" @input="touch" placeholder="意图名">
                <select v-model="r.scene" @change="touch"><option value="chitchat">闲聊</option><option value="query">业务查询</option><option value="clarify">澄清</option></select>
                <input type="number" v-model.number="r.priority" @input="touch" title="优先级">
                <label class="sw"><input type="checkbox" v-model="r.enabled" @change="touch">启用</label>
                <button class="mini" @click="delRow(clf.intents,i)">×</button>
              </div>
              <input class="full" v-model="r.description" @input="touch" placeholder="描述">
              <input class="full" v-model="examplesText[i]" @input="syncExamples(r,i)" placeholder="示例词（逗号分隔）">
            </div>
          </div>
        </ConfigControl>

        <!-- 命名实体识别系统（通用命名实体） -->
        <ConfigControl title="命名实体识别系统" sub="通用命名实体：人名/机构/地名/时间/数字" :pos="pos.ner"
          :dragging="dragging === 'ner'" :editing="editing"
          @move="e => onPointerDown(e,'ner','move')" @resize="e => onPointerDown(e,'ner','resize')">
          <label class="sw"><input type="checkbox" v-model="ner.enabled" @change="touch">启用 NER</label>
          <label class="full">实体类型（逗号分隔）<input v-model="nerTypes" @input="syncNerTypes" placeholder="person,organization,location,time,number"></label>
          <label class="full">识别提示词<textarea rows="2" v-model="ner.prompt" @input="touch"></textarea></label>
          <div class="tbl-title">类型关键词映射 <button class="mini" @click="addRow(ner,'type_map',{type:'',keywords:[]})">＋</button></div>
          <div class="rows">
            <div v-for="(r,i) in ner.type_map" :key="i" class="row">
              <input v-model="r.type" @input="touch" placeholder="类型">
              <input v-model="r.keywordsText" @input="syncNerKeywords(r)" placeholder="关键词(逗号分隔)">
              <button class="mini" @click="delRow(ner.type_map,i)">×</button>
            </div>
          </div>
        </ConfigControl>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, reactive, ref, onMounted, watch } from 'vue'
import { store, markDirty } from '../../store'
import ConfigControl from '../../components/dash/ConfigControl.vue'
import { useDragResize } from '../../composables/useDragResize'

const cfg = computed(() => store.cfg)
const editing = ref(false)
const boardEl = ref(null)
const sceneLabel = { chitchat: 'A 闲聊', query: 'B 业务查询', clarify: 'C 澄清' }

// 默认布局：按用户调整的三列结构固化（左：基础参数+场景参数；中：预处理+实体识别+NER；右：意图分类器整列）
const defaults = {
  basic:  { x: 0,    y: 0,  w: 32, h: 26 },
  scenes: { x: 0,    y: 26, w: 32, h: 74 },
  pre:    { x: 32.5, y: 0,  w: 32, h: 26 },
  ent:    { x: 32.5, y: 26, w: 32, h: 38 },
  ner:    { x: 32.5, y: 64, w: 32, h: 36 },
  intent: { x: 65,   y: 0,  w: 35, h: 100 }
}
const minSize = { w: 18, h: 16 }
const { layout, dragging, snap, setBoard, loadLayout, resetLayout, shouldSuppressClick, onPointerDown: doPointer } =
  useDragResize('service-config')
const pos = computed(() => layout)

function onPointerDown(e, id, mode) { doPointer(e, id, mode, minSize) }
function toggleEdit() { editing.value = !editing.value }
function resetAll() { resetLayout(defaults) }
function touch() { markDirty() }
function goto(v) { window.dispatchEvent(new CustomEvent('cs-goto', { detail: v })) }

// 配置对象引用（loadAll 后才有值），缺省结构兜底
function ensure(key) {
  if (!cfg.value[key] || typeof cfg.value[key] !== 'object') cfg.value[key] = {}
  return cfg.value[key]
}
const scenes = computed(() => ensure('scenes'))
const pre = computed(() => ensure('preprocessor'))
const ent = computed(() => ensure('entity_recognizer'))
const clf = computed(() => ensure('intent_classifier'))
const ner = computed(() => ensure('ner'))

// 场景对象兜底
watch(scenes, (s) => {
  ;['chitchat', 'query', 'clarify'].forEach(k => { if (!s[k]) s[k] = {} })
}, { immediate: true, deep: true })

const entTypes = ref('')
const nerTypes = ref('')
const examplesText = reactive({})
function syncEntTypes() { ent.value.types = entTypes.value.split(',').map(x => x.trim()).filter(Boolean); touch() }
function syncNerTypes() { ner.value.types = nerTypes.value.split(',').map(x => x.trim()).filter(Boolean); touch() }
function syncAliases(r) { r.aliases = String(r.aliasesText || '').split(',').map(x => x.trim()).filter(Boolean); touch() }
function syncNerKeywords(r) { r.keywords = String(r.keywordsText || '').split(',').map(x => x.trim()).filter(Boolean); touch() }
function syncExamples(r, i) {
  r.examples = String(examplesText[i] || '').split(',').map(x => x.trim()).filter(Boolean)
  touch()
}
function addRow(obj, key, tpl) {
  if (!Array.isArray(obj[key])) obj[key] = []
  obj[key].push(JSON.parse(JSON.stringify(tpl)))
  touch()
}
function delRow(arr, i) { if (Array.isArray(arr)) { arr.splice(i, 1); touch() } }

function hydrateText() {
  entTypes.value = (ent.value.types || []).join(',')
  nerTypes.value = (ner.value.types || []).join(',')
  ;(ent.value.dict || []).forEach(r => { r.aliasesText = (r.aliases || []).join(',') })
  ;(ner.value.type_map || []).forEach(r => { r.keywordsText = (r.keywords || []).join(',') })
  ;(clf.value.intents || []).forEach((r, i) => { examplesText[i] = (r.examples || []).join(',') })
}

// 旧默认布局坐标（026 初版），用于迁移：用户此前看到的是这份默认，替换为新默认；
// 用户真实拖拽过的自定义布局不在此列，予以保留。
const OLD_DEFAULTS = {
  basic:  { x: 0,  y: 0,  w: 34, h: 34 },
  scenes: { x: 34, y: 0,  w: 33, h: 48 },
  pre:    { x: 67, y: 0,  w: 33, h: 48 },
  ent:    { x: 0,  y: 34, w: 34, h: 66 },
  intent: { x: 34, y: 48, w: 33, h: 52 },
  ner:    { x: 67, y: 48, w: 33, h: 52 }
}
function migrateOldLayout() {
  try {
    const key = 'dash:layout:service-config'
    const raw = localStorage.getItem(key)
    if (!raw) return
    const saved = JSON.parse(raw)
    const ids = Object.keys(OLD_DEFAULTS)
    // 每一项都与旧默认完全一致 → 判定为从未自定义，清掉让新默认生效
    const isOldDefault = ids.every(id => saved[id] &&
      ['x', 'y', 'w', 'h'].every(k => Math.abs(saved[id][k] - OLD_DEFAULTS[id][k]) < 0.01))
    if (isOldDefault) localStorage.removeItem(key)
  } catch (e) {}
}

onMounted(() => {
  setBoard(boardEl.value)
  migrateOldLayout()
  loadLayout(defaults)
  hydrateText()
})
watch(() => store.cfg, () => hydrateText(), { deep: true })
</script>

<style scoped>
.sv-wrap{height:100%;display:flex;flex-direction:column;min-height:0}
.sv-toolbar{flex:0 0 auto;display:flex;align-items:center;gap:8px;padding:8px 12px;border-bottom:1px solid var(--color-border-light)}
.sv-spacer{flex:1}
.sv-editing{font-size:var(--font-size-aux);color:var(--color-primary)}
.sv-hidden-edit{width:26px;height:26px;border:1px solid transparent;background:transparent;color:var(--color-text-tertiary);
  border-radius:var(--radius);cursor:pointer;font-size:14px;opacity:.25;transition:opacity .15s}
.sv-wrap:hover .sv-hidden-edit,.sv-hidden-edit.active{opacity:1;border-color:var(--color-border)}
.sv-hidden-edit.active{color:var(--color-primary)}
.sv-canvas{flex:1;min-height:0;position:relative;overflow:hidden;background:var(--color-bg-layout);border-radius:var(--radius)}
.snap-line{position:absolute;background:var(--color-primary);opacity:.5;pointer-events:none;z-index:9}
.snap-v{top:0;bottom:0;width:1px}.snap-h{left:0;right:0;height:1px}
.f-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:6px 10px}
.f-grid label,.full{display:flex;flex-direction:column;gap:3px;font-size:var(--font-size-aux);color:var(--color-text-secondary);min-width:0}
.f-grid input,.full input,.full textarea,.row input,.row select,.intent-row input{width:100%;padding:4px 7px;border:1px solid var(--color-border);
  border-radius:var(--radius-sm);font-size:var(--font-size-aux);color:var(--color-text);background:var(--color-bg);min-width:0}
.full{margin-top:6px}
.sw{flex-direction:row!important;align-items:center;gap:5px!important}
.sw input{width:auto!important}
.scene-block{padding:6px 0;border-bottom:1px solid var(--color-border-light)}
.scene-block b{font-size:var(--font-size-aux);color:var(--color-primary)}
.tbl-title{display:flex;align-items:center;gap:6px;margin:7px 0 4px;font-size:var(--font-size-aux);font-weight:600;color:var(--color-text-secondary)}
.mini{width:20px;height:20px;padding:0;border:1px solid var(--color-border);border-radius:var(--radius-sm);
  background:var(--color-bg);color:var(--color-text-secondary);cursor:pointer;line-height:1}
.rows{display:flex;flex-direction:column;gap:4px}
.row{display:flex;align-items:center;gap:5px}
.row.wrap{flex-wrap:wrap}
.row.wrap input{flex:1 1 40%}
.intent-row{padding:5px;border:1px solid var(--color-border-light);border-radius:var(--radius-sm)}
</style>
