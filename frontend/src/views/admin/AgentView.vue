<template>
  <section class="view active" id="view-agents">
    <div class="ag-wrap">
      <ActionBar back back-label="返回工作台" back-view="overview" title="智能体管理"
        :actions="barActions" @action="onBarAction" />

      <div class="ag-main">
        <aside class="ag-side">
          <h4 class="ui-card-title">智能体列表</h4>
          <div v-for="item in agentList" :key="item.id" class="ag-agent"
            :class="{ active: selected === item.id }" @click="selected = item.id">
            <div class="ag-agent-name">{{ item.name }}</div>
            <div class="ag-agent-id">{{ item.id }}</div>
            <span class="ag-agent-state" :class="{ off: !item.enabled }">{{ item.enabled ? '已启用' : '已停用' }}</span>
          </div>
        </aside>

        <div v-if="agent" class="ag-content">
          <div class="ui-card">
            <div class="ag-panel-head">
              <div class="ag-enable-head">
                <h4 class="ui-card-title">启用</h4>
                <span class="ui-muted">启用后首页显示对应悬浮入口</span>
              </div>
              <label class="ui-switch">
                <input type="checkbox" :checked="!!currentAgent.enabled" @change="e => toggleAgent(selected, e)">
                {{ currentAgent.enabled ? '已启用' : '已停用' }}
              </label>
            </div>
          </div>
          <template v-if="selected === 'customer_service'">
          <div class="ui-card">
            <h4 class="ui-card-title">执行阶段</h4>
            <TabBar v-model="stage" :tabs="stages" variant="card">
              <template #tab="{ tab }">
                <span class="ui-tab-code">{{ tab.code }}</span>
                <span>{{ tab.name }}</span>
                <span class="ui-tab-driver">{{ tab.driver === 'model' ? '模型驱动' : '规则驱动' }}</span>
              </template>
            </TabBar>
          </div>

          <template v-if="stage === 'S4'">
            <div class="ui-card">
              <div class="ag-panel-head">
                <h4 class="ui-card-title">场景主提示词</h4>
                <TabBar v-model="scene" :tabs="sceneList" variant="boxed" />
              </div>
              <div class="ag-params">
                <span>温度 {{ sceneCfg.temperature }}</span>
                <span>最大输出 {{ sceneCfg.max_tokens }}</span>
              </div>
              <textarea class="ui-textarea" rows="5" v-model="agent.main_prompts[scene]" @input="touch"
                placeholder="填写场景主提示词"></textarea>
              <div class="ag-foot-row">
                <button class="ui-btn ui-btn-text ui-btn-sm" @click="resetMainPrompt">恢复该场景默认</button>
                <span class="ui-muted">{{ (agent.main_prompts[scene] || '').length }} / 2000</span>
              </div>
            </div>

            <div class="ui-card">
              <div class="ag-panel-head">
                <h4 class="ui-card-title">动态提示词注入</h4>
                <span class="ui-muted">按序号升序拼接 · {{ enabledCount }} 项启用</span>
              </div>
              <div class="ag-inj-list">
                <div v-for="it in sortedInjections" :key="it.id" class="ag-inj" :class="{ off: !it.enabled }">
                  <label class="ui-switch"><input type="checkbox" :checked="!!it.enabled" @change="e => toggleInj(it, e)"></label>
                  <div class="ag-inj-main">
                    <div class="ag-inj-title"><b>{{ it.name }}</b><span class="ag-code">{{ it.id }}</span>
                      <span v-if="it.source === 'custom'" class="ui-tag">已编辑</span></div>
                    <div class="ag-inj-meta">顺序 {{ it.order }} · {{ condLabel(it.condition) }} · {{ scopeLabel(it.scope) }}</div>
                  </div>
                  <div class="ag-inj-ops">
                    <button class="ui-btn ui-btn-default ui-btn-sm" @click="openInj(it)">编辑</button>
                    <button class="ui-btn ui-btn-text ui-btn-sm" @click="resetInj(it)">恢复默认</button>
                  </div>
                </div>
              </div>
            </div>

            <div class="ui-card">
              <div class="ag-panel-head"><h4 class="ui-card-title">组装预览</h4></div>
              <div class="ag-preview-input">
                <textarea class="ui-textarea" rows="2" v-model="sampleInput" placeholder="填写访客样例输入"></textarea>
                <button v-perm="'btn:agents:preview'" class="ui-btn ui-btn-primary ui-btn-sm" @click="runPreview">生成预览</button>
              </div>
              <div v-if="preview" class="ag-preview">
                <div class="ag-preview-left">
                  <div class="ag-pv-line">命中场景：{{ sceneLabel[preview.scene] || preview.scene }} · 意图：{{ preview.intent }}</div>
                  <div class="ag-pv-line">主提示词：{{ preview.main_prompt_id }}（{{ preview.main_prompt_chars }} 字）</div>
                  <div v-for="x in preview.injections" :key="x.id" class="ag-pv-line">
                    <span :class="x.triggered ? 'ag-hit' : 'ag-miss'">{{ x.triggered ? '命中' : '未命中' }}</span>
                    {{ nameById[x.id] || x.id }}<template v-if="x.reason"> · {{ reasonLabel(x.reason) }}</template>
                    <template v-if="x.triggered"> · {{ x.chars }} 字</template>
                  </div>
                  <div class="ag-pv-line">系统提示词共 {{ preview.system_chars }} 字<template v-if="preview.truncated"> · 已按上限截断</template></div>
                </div>
                <div class="ag-preview-right">
                  <pre class="ag-pv-text">{{ preview.system }}</pre>
                </div>
              </div>
            </div>
          </template>

          <div v-else class="ui-card">
            <h4 class="ui-card-title">{{ currentStage.name }}</h4>
            <div class="ag-readonly">
              <div>驱动方式：{{ currentStage.driver === 'model' ? '模型驱动' : '规则驱动' }}</div>
              <div>提示词槽位：{{ currentStage.slots }}</div>
              <div>配置归属：客服配置</div>
            </div>
            <button class="ui-btn ui-btn-default ui-btn-sm" @click="goto('service')">前往客服配置</button>
          </div>
          </template>

          <template v-else-if="selected === 'go'">
            <div class="ui-card">
              <div class="ag-panel-head">
                <h4 class="ui-card-title">场景主提示词</h4>
                <span class="ui-muted">{{ goMainChars }} / 2000</span>
              </div>
              <textarea class="ui-textarea" rows="8" v-model="goAgent.main_prompt" @input="touch"
                placeholder="填写围棋智能体主提示词"></textarea>
              <div class="ag-foot-row">
                <button class="ui-btn ui-btn-text ui-btn-sm" @click="resetMainPrompt">恢复该智能体默认</button>
                <span class="ui-muted">对局中点击 AI支援 时读取当前棋局生成一次建议</span>
              </div>
            </div>

            <div class="ui-card">
              <div class="ag-panel-head"><h4 class="ui-card-title">模型参数</h4></div>
              <div class="ag-go-params">
                <label class="ui-field">温度
                  <input class="ui-input" type="number" min="0" max="2" step="0.1" v-model.number="goAgent.temperature" @input="touch">
                </label>
                <label class="ui-field">最大输出
                  <input class="ui-input" type="number" min="100" max="2000" step="50" v-model.number="goAgent.max_tokens" @input="touch">
                </label>
              </div>
            </div>

            <div class="ui-card">
              <div class="ag-panel-head"><h4 class="ui-card-title">组装预览</h4></div>
              <div class="ag-preview-input">
                <textarea class="ui-textarea" rows="2" v-model="goSample" placeholder="填写样例棋局文本，留空使用示例棋盘"></textarea>
                <button v-perm="'btn:agents:preview'" class="ui-btn ui-btn-primary ui-btn-sm" @click="runPreview">生成预览</button>
              </div>
              <div v-if="goPreview" class="ag-preview">
                <div class="ag-preview-left">
                  <div class="ag-pv-line">主提示词：{{ goPreview.main_prompt_chars }} 字</div>
                  <div class="ag-pv-line">系统提示词共 {{ goPreview.system_chars }} 字</div>
                  <div class="ag-pv-line">温度 {{ goPreview.model_params.temperature }} · 最大输出 {{ goPreview.model_params.max_tokens }}</div>
                </div>
                <div class="ag-preview-right"><pre class="ag-pv-text">{{ goPreview.system }}</pre></div>
              </div>
            </div>
          </template>

          <template v-else-if="selected === 'video_extract'">
            <div class="ui-card">
              <div class="ag-panel-head">
                <h4 class="ui-card-title">场景主提示词</h4>
                <span class="ui-muted">{{ videoMainChars }} / 2000</span>
              </div>
              <textarea class="ui-textarea" rows="8" v-model="videoAgent.main_prompt" @input="touch"
                placeholder="填写视频提取智能体主提示词"></textarea>
              <div class="ag-foot-row">
                <button class="ui-btn ui-btn-text ui-btn-sm" @click="resetMainPrompt">恢复该智能体默认</button>
                <span class="ui-muted">首页悬浮按钮打开窗口，调用工具中心 extract_video 工具提取视频</span>
              </div>
            </div>

            <div class="ui-card">
              <div class="ag-panel-head"><h4 class="ui-card-title">模型参数</h4></div>
              <div class="ag-go-params">
                <label class="ui-field">温度
                  <input class="ui-input" type="number" min="0" max="2" step="0.1" v-model.number="videoAgent.temperature" @input="touch">
                </label>
                <label class="ui-field">最大输出
                  <input class="ui-input" type="number" min="100" max="2000" step="50" v-model.number="videoAgent.max_tokens" @input="touch">
                </label>
              </div>
            </div>

            <div class="ui-card">
              <div class="ag-panel-head"><h4 class="ui-card-title">组装预览</h4></div>
              <div class="ag-preview-input">
                <textarea class="ui-textarea" rows="2" v-model="videoSample" placeholder="填写样例视频链接，查看提示词与工具约束"></textarea>
                <button v-perm="'btn:agents:preview'" class="ui-btn ui-btn-primary ui-btn-sm" @click="runPreview">生成预览</button>
              </div>
              <div v-if="videoPreview" class="ag-preview">
                <div class="ag-preview-left">
                  <div class="ag-pv-line">主提示词：{{ videoPreview.main_prompt_chars }} 字</div>
                  <div class="ag-pv-line">系统提示词共 {{ videoPreview.system_chars }} 字</div>
                  <div class="ag-pv-line">调用工具：{{ (videoPreview.tools || []).join('、') }}</div>
                  <div class="ag-pv-line">温度 {{ videoPreview.model_params.temperature }} · 最大输出 {{ videoPreview.model_params.max_tokens }}</div>
                </div>
                <div class="ag-preview-right"><pre class="ag-pv-text">{{ videoPreview.system }}</pre></div>
              </div>
            </div>
          </template>

          <template v-else-if="selected === 'stock'">
            <div class="ui-card">
              <div class="ag-panel-head">
                <h4 class="ui-card-title">场景主提示词</h4>
                <span class="ui-muted">{{ stockMainChars }} / 2000</span>
              </div>
              <textarea class="ui-textarea" rows="8" v-model="stockAgent.main_prompt" @input="touch"
                placeholder="填写股票智能体主提示词"></textarea>
              <div class="ag-foot-row">
                <button class="ui-btn ui-btn-text ui-btn-sm" @click="resetMainPrompt">恢复该智能体默认</button>
                <span class="ui-muted">首页悬浮按钮打开窗口，调用工具中心 get_stock_quote / get_stock_kline 查询行情</span>
              </div>
            </div>

            <div class="ui-card">
              <div class="ag-panel-head"><h4 class="ui-card-title">模型参数</h4></div>
              <div class="ag-go-params">
                <label class="ui-field">温度
                  <input class="ui-input" type="number" min="0" max="2" step="0.1" v-model.number="stockAgent.temperature" @input="touch">
                </label>
                <label class="ui-field">最大输出
                  <input class="ui-input" type="number" min="100" max="2000" step="50" v-model.number="stockAgent.max_tokens" @input="touch">
                </label>
              </div>
            </div>

            <div class="ui-card">
              <div class="ag-panel-head"><h4 class="ui-card-title">组装预览</h4></div>
              <div class="ag-preview-input">
                <textarea class="ui-textarea" rows="2" v-model="stockSample" placeholder="填写样例 A 股代码，查看提示词与工具约束"></textarea>
                <button v-perm="'btn:agents:preview'" class="ui-btn ui-btn-primary ui-btn-sm" @click="runPreview">生成预览</button>
              </div>
              <div v-if="stockPreview" class="ag-preview">
                <div class="ag-preview-left">
                  <div class="ag-pv-line">主提示词：{{ stockPreview.main_prompt_chars }} 字</div>
                  <div class="ag-pv-line">系统提示词共 {{ stockPreview.system_chars }} 字</div>
                  <div class="ag-pv-line">调用工具：{{ (stockPreview.tools || []).join('、') }}</div>
                  <div class="ag-pv-line">温度 {{ stockPreview.model_params.temperature }} · 最大输出 {{ stockPreview.model_params.max_tokens }}</div>
                </div>
                <div class="ag-preview-right"><pre class="ag-pv-text">{{ stockPreview.system }}</pre></div>
              </div>
            </div>
          </template>

          <template v-else-if="selected === 'product_guide'">
            <div class="ui-card">
              <div class="ag-panel-head">
                <h4 class="ui-card-title">场景主提示词</h4>
                <span class="ui-muted">{{ productGuideMainChars }} / 2000</span>
              </div>
              <textarea class="ui-textarea" rows="8" v-model="productGuideAgent.main_prompt" @input="touch"
                placeholder="填写商品导购智能体主提示词"></textarea>
              <div class="ag-foot-row">
                <button class="ui-btn ui-btn-text ui-btn-sm" @click="resetMainPrompt">恢复该智能体默认</button>
                <span class="ui-muted">只读商品中心商品库，按需求推荐和对比商品；商品库暂无价格、库存、销量、评价数据</span>
              </div>
            </div>

            <div class="ui-card">
              <div class="ag-panel-head"><h4 class="ui-card-title">模型参数</h4></div>
              <div class="ag-go-params">
                <label class="ui-field">温度
                  <input class="ui-input" type="number" min="0" max="2" step="0.1" v-model.number="productGuideAgent.temperature" @input="touch">
                </label>
                <label class="ui-field">最大输出
                  <input class="ui-input" type="number" min="100" max="2000" step="50" v-model.number="productGuideAgent.max_tokens" @input="touch">
                </label>
              </div>
            </div>

            <div class="ui-card">
              <div class="ag-panel-head"><h4 class="ui-card-title">组装预览</h4></div>
              <div class="ag-preview-input">
                <textarea class="ui-textarea" rows="2" v-model="productGuideSample" placeholder="填写样例导购需求，例如：推荐一款激光打印机"></textarea>
                <button v-perm="'btn:agents:preview'" class="ui-btn ui-btn-primary ui-btn-sm" @click="runPreview">生成预览</button>
              </div>
              <div v-if="productGuidePreview" class="ag-preview">
                <div class="ag-preview-left">
                  <div class="ag-pv-line">主提示词：{{ productGuidePreview.main_prompt_chars }} 字</div>
                  <div class="ag-pv-line">系统提示词共 {{ productGuidePreview.system_chars }} 字</div>
                  <div class="ag-pv-line">数据来源：{{ (productGuidePreview.sources || []).join('、') || '商品中心商品库' }}</div>
                  <div class="ag-pv-line">温度 {{ productGuidePreview.model_params.temperature }} · 最大输出 {{ productGuidePreview.model_params.max_tokens }}</div>
                </div>
                <div class="ag-preview-right"><pre class="ag-pv-text">{{ productGuidePreview.system }}</pre></div>
              </div>
            </div>
          </template>

          <template v-else-if="selected === 'paper_writer'">
            <div class="ui-card">
              <div class="ag-panel-head">
                <h4 class="ui-card-title">场景主提示词</h4>
                <span class="ui-muted">{{ paperWriterMainChars }} / 2000</span>
              </div>
              <textarea class="ui-textarea" rows="8" v-model="paperWriterAgent.main_prompt" @input="touch"
                placeholder="填写论文全流程写作助手主提示词"></textarea>
              <div class="ag-foot-row">
                <button class="ui-btn ui-btn-text ui-btn-sm" @click="resetMainPrompt">恢复该智能体默认</button>
                <span class="ui-muted">独立论文工作台：项目、8 个阶段、写作改写、外文译文、检查与版本记录</span>
              </div>
            </div>

            <div class="ui-card">
              <div class="ag-panel-head"><h4 class="ui-card-title">模型参数</h4></div>
              <div class="ag-go-params">
                <label class="ui-field">温度
                  <input class="ui-input" type="number" min="0" max="2" step="0.1" v-model.number="paperWriterAgent.temperature" @input="touch">
                </label>
                <label class="ui-field">最大输出
                  <input class="ui-input" type="number" min="100" max="2000" step="50" v-model.number="paperWriterAgent.max_tokens" @input="touch">
                </label>
              </div>
            </div>

            <div class="ui-card">
              <div class="ag-panel-head"><h4 class="ui-card-title">组装预览</h4></div>
              <div class="ag-preview-input">
                <textarea class="ui-textarea" rows="2" v-model="paperWriterSample" placeholder="填写样例论文片段，查看提示词与学术约束"></textarea>
                <button v-perm="'btn:agents:preview'" class="ui-btn ui-btn-primary ui-btn-sm" @click="runPreview">生成预览</button>
              </div>
              <div v-if="paperWriterPreview" class="ag-preview">
                <div class="ag-preview-left">
                  <div class="ag-pv-line">主提示词：{{ paperWriterPreview.main_prompt_chars }} 字</div>
                  <div class="ag-pv-line">系统提示词共 {{ paperWriterPreview.system_chars }} 字</div>
                  <div class="ag-pv-line">数据来源：{{ (paperWriterPreview.sources || []).join('、') || '论文项目空间' }}</div>
                  <div class="ag-pv-line">温度 {{ paperWriterPreview.model_params.temperature }} · 最大输出 {{ paperWriterPreview.model_params.max_tokens }}</div>
                </div>
                <div class="ag-preview-right"><pre class="ag-pv-text">{{ paperWriterPreview.system }}</pre></div>
              </div>
            </div>
          </template>
        </div>
      </div>
    </div>

    <DrawerPanel v-model="drawer.open" :title="drawer.title" width="540px">
      <template v-if="editingInj">
        <div class="ag-dr-form">
          <label class="ui-field">片段名称
            <input class="ui-input" type="text" v-model="editingInj.name" @input="touch">
          </label>
          <label class="ui-field">提示词正文
            <textarea class="ui-textarea" rows="8" v-model="editingInj.content" @input="touch"></textarea>
          </label>
          <div class="ui-field"><span>生效场景</span>
            <div class="ag-dr-checks">
              <label v-for="sc in sceneList" :key="sc.key" class="ui-check">
                <input type="checkbox" :checked="editingInj.scope.includes(sc.key)"
                  @change="e => toggleScope(sc.key, e)">{{ sc.label }}
              </label>
            </div>
          </div>
          <label class="ui-field">触发条件
            <select class="ui-select" v-model="editingInj.condition" @change="touch">
              <option v-for="c in conditionList" :key="c.value" :value="c.value">{{ c.label }}</option>
              <option v-if="isToolCond(editingInj.condition)" :value="editingInj.condition">{{ editingInj.condition }}</option>
              <option v-if="isIntentCond(editingInj.condition)" :value="editingInj.condition">{{ editingInj.condition }}</option>
            </select>
          </label>
          <label class="ui-field">组装顺序
            <input class="ui-input" type="number" min="0" max="999" v-model.number="editingInj.order" @input="touch">
          </label>
          <div class="ag-dr-vars">可用变量：{{ (editingInj.vars || []).join('、') || '无' }}</div>
        </div>
      </template>
    </DrawerPanel>
  </section>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { store, can, markDirty, saveConfig, showToast } from '../../store'
import { api } from '../../api'
import ActionBar from '../../components/dash/ActionBar.vue'
import DrawerPanel from '../../components/dash/DrawerPanel.vue'
import TabBar from '../../components/TabBar.vue'

const sceneList = [
  { key: 'chitchat', label: '闲聊' },
  { key: 'query', label: '业务查询' },
  { key: 'clarify', label: '澄清' }
]
const sceneLabel = { chitchat: '闲聊', query: '业务查询', clarify: '澄清' }
const stages = [
  { code: 'S1', name: '输入预处理', driver: 'rule', slots: '无' },
  { code: 'S2', name: '识别', driver: 'rule', slots: '预留' },
  { code: 'S3', name: '路由', driver: 'rule', slots: '预留' },
  { code: 'S4', name: '场景执行', driver: 'model', slots: '三场景主提示词与动态注入片段' },
  { code: 'S5', name: '输出校验', driver: 'rule', slots: '无' }
]
const conditionList = [
  { value: 'always_in_scene', label: '命中生效场景时注入' },
  { value: 'kb_hits_not_empty', label: '知识库检索命中资料时注入' },
  { value: 'tool_schema_not_empty', label: '本轮存在可用工具时注入' },
  { value: 'tool_enabled:query_ontology', label: '启用商品品类工具时注入' },
  { value: 'tool_enabled:query_products', label: '启用商品查询工具时注入' },
  { value: 'has_attachments', label: '用户本轮附带文件时注入' }
]
const reasonLabel = {
  scene_not_matched: '场景不符', kb_hits_empty: '知识库无命中',
  tool_schema_empty: '无可用工具', tool_unavailable: '工具未启用',
  no_attachments: '无附件', intent_not_matched: '意图不符', truncated: '长度截断'
}
const condLabel = (c) => {
  const hit = conditionList.find(x => x.value === c)
  if (hit) return hit.label
  if (String(c).startsWith('tool_enabled:')) return '工具启用：' + c.split(':')[1]
  if (String(c).startsWith('intent_in:')) return '意图命中：' + c.split(':')[1]
  return c
}
const scopeLabel = (arr) => (arr || []).map(k => sceneLabel[k] || k).join('、') || '无'
const isToolCond = (c) => String(c).startsWith('tool_enabled:') &&
  !conditionList.some(x => x.value === c)
const isIntentCond = (c) => String(c).startsWith('intent_in:')

const selected = ref('customer_service')
const agent = computed(() => store.cfg && store.cfg.agents && store.cfg.agents.customer_service)
const goAgent = computed(() => (store.cfg && store.cfg.agents && store.cfg.agents.go) || {})
const videoAgent = computed(() => (store.cfg && store.cfg.agents && store.cfg.agents.video_extract) || {})
const stockAgent = computed(() => (store.cfg && store.cfg.agents && store.cfg.agents.stock) || {})
const productGuideAgent = computed(() => (store.cfg && store.cfg.agents && store.cfg.agents.product_guide) || {})
const paperWriterAgent = computed(() => (store.cfg && store.cfg.agents && store.cfg.agents.paper_writer) || {})
const agentList = computed(() => [agent.value, goAgent.value, videoAgent.value, stockAgent.value, productGuideAgent.value, paperWriterAgent.value].filter(Boolean))
const goMainChars = computed(() => (goAgent.value.main_prompt || '').length)
const videoMainChars = computed(() => (videoAgent.value.main_prompt || '').length)
const stockMainChars = computed(() => (stockAgent.value.main_prompt || '').length)
const productGuideMainChars = computed(() => (productGuideAgent.value.main_prompt || '').length)
const paperWriterMainChars = computed(() => (paperWriterAgent.value.main_prompt || '').length)
const stage = ref('S4')
const scene = ref('query')
const currentStage = computed(() => stages.find(s => s.code === stage.value) || stages[3])
const sceneCfg = computed(() => ((store.cfg && store.cfg.scenes) || {})[scene.value] || {})
const sortedInjections = computed(() =>
  [...((agent.value && agent.value.injections) || [])]
    .sort((a, b) => (a.order || 0) - (b.order || 0) || String(a.id).localeCompare(String(b.id))))
const enabledCount = computed(() => sortedInjections.value.filter(x => x.enabled).length)
const nameById = computed(() =>
  Object.fromEntries(sortedInjections.value.map(x => [x.id, x.name || x.id])))
const barActions = computed(() => [
  { key: 'reset', label: '恢复默认', kind: 'secondary', icon: '↺' },
  ...(can('btn:agents:save') ? [{ key: 'save', label: '保存配置', kind: 'primary', icon: '✓' }] : [])
])
const currentAgent = computed(() => targetAgent(selected.value) || {})

const drawer = reactive({ open: false, title: '' })
const editingInj = ref(null)
const sampleInput = ref('')
const preview = ref(null)
const goSample = ref('')
const goPreview = ref(null)
const videoSample = ref('')
const videoPreview = ref(null)
const stockSample = ref('')
const stockPreview = ref(null)
const productGuideSample = ref('')
const productGuidePreview = ref(null)
const paperWriterSample = ref('')
const paperWriterPreview = ref(null)

function touch() { markDirty() }
function goto(v) { window.dispatchEvent(new CustomEvent('cs-goto', { detail: v })) }
function onBarAction(key) {
  if (key === 'save') saveConfig()
  else if (key === 'reset') resetAll()
}
function targetAgent(id) {
  if (id === 'go') return goAgent.value
  if (id === 'video_extract') return videoAgent.value
  if (id === 'stock') return stockAgent.value
  if (id === 'product_guide') return productGuideAgent.value
  if (id === 'paper_writer') return paperWriterAgent.value
  return agent.value
}
async function toggleAgent(id, e) {
  const target = targetAgent(id)
  if (!target) return
  target.enabled = e.target.checked
  touch()
  await saveConfig()
}
function toggleInj(item, e) {
  item.enabled = e.target.checked
  touch()
}
function openInj(item) {
  editingInj.value = item
  drawer.title = item.name
  drawer.open = true
}
function toggleScope(key, e) {
  const list = editingInj.value.scope || []
  const i = list.indexOf(key)
  if (e.target.checked && i < 0) list.push(key)
  if (!e.target.checked && i >= 0) list.splice(i, 1)
  touch()
}
async function defaults(which = selected.value) {
  return api.agentDefaults(which === 'go' ? 'go'
    : which === 'video_extract' ? 'video_extract'
      : which === 'stock' ? 'stock'
        : which === 'product_guide' ? 'product_guide'
          : which === 'paper_writer' ? 'paper_writer' : '')
}
async function resetMainPrompt() {
  const d = await defaults()
  if (selected.value === 'go') goAgent.value.main_prompt = d.main_prompt
  else if (selected.value === 'video_extract') videoAgent.value.main_prompt = d.main_prompt
  else if (selected.value === 'stock') stockAgent.value.main_prompt = d.main_prompt
  else if (selected.value === 'product_guide') productGuideAgent.value.main_prompt = d.main_prompt
  else if (selected.value === 'paper_writer') paperWriterAgent.value.main_prompt = d.main_prompt
  else agent.value.main_prompts[scene.value] = d.main_prompts[scene.value]
  touch()
  showToast('已恢复默认，点击保存配置生效', 'ok')
}
async function resetInj(item) {
  const d = await defaults()
  const def = (d.injections || []).find(x => x.id === item.id)
  if (!def) return
  Object.assign(item, def)
  touch()
  showToast('已恢复默认，点击保存配置生效', 'ok')
}
async function resetAll() {
  const d = await defaults()
  Object.assign(targetAgent(selected.value), d)
  touch()
  preview.value = null
  goPreview.value = null
  videoPreview.value = null
  stockPreview.value = null
  productGuidePreview.value = null
  paperWriterPreview.value = null
  showToast('已恢复默认，点击保存配置生效', 'ok')
}
async function runPreview() {
  let payload
  if (selected.value === 'go') {
    payload = { agent: 'go', draft: goAgent.value, position: goSample.value }
  } else if (selected.value === 'video_extract') {
    payload = { agent: 'video_extract', draft: videoAgent.value, sample_input: videoSample.value }
  } else if (selected.value === 'stock') {
    payload = { agent: 'stock', draft: stockAgent.value, sample_input: stockSample.value }
  } else if (selected.value === 'product_guide') {
    payload = { agent: 'product_guide', draft: productGuideAgent.value, sample_input: productGuideSample.value }
  } else if (selected.value === 'paper_writer') {
    payload = { agent: 'paper_writer', draft: paperWriterAgent.value, sample_input: paperWriterSample.value }
  } else {
    payload = { sample_input: sampleInput.value, agent: 'customer_service', draft: agent.value }
  }
  const res = await api.agentPreview(payload)
  if (!res.ok) {
    showToast('预览失败：' + (res.data.error || res.status) +
      (res.data.path ? ' · ' + res.data.path : ''), 'err')
    return
  }
  if (selected.value === 'go') goPreview.value = res.data
  else if (selected.value === 'video_extract') videoPreview.value = res.data
  else if (selected.value === 'stock') stockPreview.value = res.data
  else if (selected.value === 'product_guide') productGuidePreview.value = res.data
  else if (selected.value === 'paper_writer') paperWriterPreview.value = res.data
  else preview.value = res.data
}
</script>

<style scoped>
.ag-wrap{flex:1;min-height:0;display:flex;flex-direction:column;
  padding:var(--page-pad-top) var(--page-pad-x) var(--page-pad-bottom)}
.ag-main{display:flex;gap:12px;min-height:0;flex:1}
.ag-side{flex:0 0 210px;background:var(--color-bg);border:1px solid var(--color-border);
  border-radius:var(--radius-lg);padding:12px;box-shadow:var(--shadow-card);align-self:flex-start;
  max-height:100%;overflow:auto}
.ag-content{flex:1;min-width:0;display:flex;flex-direction:column;gap:12px;overflow:auto}
.ag-panel-head{display:flex;align-items:center;gap:12px;margin-bottom:10px}
.ag-panel-head .ui-card-title{margin:0}
.ag-agent{border:1px solid var(--color-border-light);border-radius:var(--radius);padding:10px;cursor:pointer;margin-bottom:8px}
.ag-agent.active{border-color:var(--color-primary);background:var(--color-bg-hover)}
.ag-agent-name{font-size:var(--font-size-aux);font-weight:600;color:var(--color-text)}
.ag-agent-id{font-size:var(--font-size-caption);color:var(--color-text-tertiary);margin:2px 0 8px}
.ag-agent-state{display:inline-block;font-size:var(--font-size-caption);color:var(--color-primary);
  background:var(--color-bg-hover);border-radius:var(--radius-sm);padding:1px 6px}
.ag-agent-state.off{color:var(--color-text-tertiary);background:var(--color-bg-layout)}
.ag-enable-head{display:flex;flex-direction:column;gap:3px}
.ag-enable-head .ui-card-title{margin:0}
.ag-params{display:flex;gap:16px;font-size:var(--font-size-caption);color:var(--color-text-tertiary);margin-bottom:8px}
.ag-foot-row{display:flex;align-items:center;justify-content:space-between;margin-top:6px}
.ag-inj-list{display:flex;flex-direction:column;gap:6px}
.ag-inj{display:flex;align-items:center;gap:10px;padding:8px 10px;border:1px solid var(--color-border-light);
  border-radius:var(--radius)}
.ag-inj.off{opacity:.58}
.ag-inj-main{flex:1;min-width:0}
.ag-inj-title{display:flex;align-items:center;gap:8px;font-size:var(--font-size-aux);color:var(--color-text)}
.ag-code,.ag-tag{font-size:var(--font-size-caption);color:var(--color-text-tertiary);
  font-family:var(--font-mono)}
.ag-inj-meta{font-size:var(--font-size-caption);color:var(--color-text-tertiary);margin-top:2px}
.ag-inj-ops{display:flex;gap:6px;flex:0 0 auto}
.ag-preview-input{display:flex;gap:8px;align-items:flex-start}
.ag-preview-input textarea{flex:1}
.ag-preview{display:flex;gap:12px;margin-top:10px;border-top:1px solid var(--color-border-light);padding-top:10px}
.ag-preview-left{flex:0 0 42%;min-width:0}
.ag-preview-right{flex:1;min-width:0}
.ag-pv-line{font-size:var(--font-size-caption);color:var(--color-text-secondary);line-height:1.7}
.ag-hit{color:var(--color-primary);font-weight:600;margin-right:4px}
.ag-miss{color:var(--color-text-tertiary);margin-right:4px}
.ag-pv-text{margin:0;padding:8px;border:1px solid var(--color-border-light);border-radius:var(--radius-sm);
  background:var(--color-bg-layout);font-size:var(--font-size-caption);color:var(--color-text);
  white-space:pre-wrap;word-break:break-word;max-height:260px;overflow:auto}
.ag-readonly{display:flex;flex-direction:column;gap:6px;font-size:var(--font-size-aux);
  color:var(--color-text-secondary);margin-bottom:10px}
.ag-dr-form{display:flex;flex-direction:column;gap:12px}
.ag-dr-checks{display:flex;gap:14px}
.ag-dr-vars{font-size:var(--font-size-caption);color:var(--color-text-tertiary)}
.ag-go-params{display:flex;gap:16px;flex-wrap:wrap}
.ag-go-params .ui-field{width:160px}
</style>
