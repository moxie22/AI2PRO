<template>
  <section class="view active" id="view-governance">
    <div class="view-scroll view-col">
      <ActionBar use-emit-back back-label="返回商品库" title="商品治理" @back="goProducts" />

      <!-- 顶部概览 -->
      <div class="gv-top">
        <div class="gv-top-main">
          <div>
            <h2 class="gv-title">商品治理</h2>
            <p class="gv-desc">先看治理前商品，配置并一键生成治理结果，确认落库后查看标准商品和治理报告。</p>
          </div>
          <div class="gv-top-actions">
            <button class="ui-btn ui-btn-default" @click="goTab('config')">治理配置</button>
            <button class="ui-btn ui-btn-default" :disabled="quickBusy" @click="openQuickConfirm('ai')">AI 治理</button>
            <button class="ui-btn ui-btn-primary" :disabled="quickBusy" @click="openQuickConfirm('rule')">
              {{ quickBusy ? '正在生成治理结果…' : '一键治理' }}
            </button>
          </div>
        </div>

        <div class="gv-summary">
          <button class="gv-sum-item" :class="{ active: activeTab === 'before' }" @click="goTab('before')">
            <span class="gv-sum-label">待治理商品</span>
            <b>{{ pendingTotal.toLocaleString() }}</b>
            <em>待挂类目 {{ overview.unbound.toLocaleString() }} · 待补属性 {{ overview.partial.toLocaleString() }}</em>
          </button>
          <span class="gv-sum-arrow">→</span>
          <button class="gv-sum-item ok" :class="{ active: activeTab === 'after' }" @click="goTab('after')">
            <span class="gv-sum-label">已治理商品</span>
            <b>{{ overview.done.toLocaleString() }}</b>
            <em>标准类目与必填属性完整</em>
          </button>
          <div class="gv-sum-latest">
            <span class="gv-sum-label">最近一次治理</span>
            <template v-if="latestTask">
              <b class="gv-latest-line">{{ latestTask.name || latestTask.id }}
                <span class="gv-badge" :class="statusTone(latestTask.status)">{{ latestTask.status }}</span>
              </b>
              <em>{{ latestTask.id }} · {{ latestTask.acceptedAt || latestTask.executedAt || latestTask.createdAt || '—' }}</em>
            </template>
            <em v-else>尚未发起治理</em>
          </div>
        </div>
      </div>

      <!-- 一级页签 -->
      <nav class="gv-tabs" role="tablist" aria-label="商品治理流程">
        <button v-for="t in tabs" :key="t.key" type="button" role="tab"
          :aria-selected="activeTab === t.key" :class="{ active: activeTab === t.key }"
          @click="goTab(t.key)">{{ t.label }}</button>
      </nav>

      <!-- 1. 治理前商品库 -->
      <div v-show="activeTab === 'before'" class="gv-panel">
        <div class="gv-toolbar">
          <div class="gv-toolbar-left">
            <input v-model.trim="beforeQ" class="gv-input gv-input-search" placeholder="搜索商品名称、编码、品牌、类目"
              @keydown.enter="searchBefore" />
            <select v-model="beforeFilter" class="gv-select" @change="searchBefore">
              <option value="ungoverned">全部待治理</option>
              <option value="unbound">待挂类目</option>
              <option value="partial">待补属性</option>
            </select>
            <button class="ui-btn ui-btn-default ui-btn-sm" @click="searchBefore">查询</button>
          </div>
          <div v-if="selectedIds.length" class="gv-toolbar-right">
            <span class="gv-selected-text">已选 {{ selectedIds.length }} 件</span>
            <button class="ui-btn ui-btn-default ui-btn-sm" @click="clearSelection">清空</button>
            <button class="ui-btn ui-btn-primary ui-btn-sm" @click="useSelected">治理所选</button>
          </div>
        </div>

        <div class="gv-table-wrap">
          <table class="gv-table">
            <thead>
              <tr>
                <th class="gv-col-check">
                  <input type="checkbox" aria-label="全选当前页" :checked="pageAllChecked"
                    @change="togglePageAll($event.target.checked)" />
                </th>
                <th>商品</th>
                <th>品牌</th>
                <th>原类目</th>
                <th>原属性</th>
                <th>当前标题</th>
                <th>治理状态</th>
                <th class="gv-col-op">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="p in before.items" :key="p.id">
                <td class="gv-col-check">
                  <input type="checkbox" :aria-label="'选择' + (p.name || p.id)"
                    :checked="selectedSet.has(p.id)" @change="toggleSelect(p.id, $event.target.checked)" />
                </td>
                <td>
                  <div class="gv-product">
                    <div class="gv-thumb">
                      <img v-if="p.image" :src="p.image" alt="" @error="hideImg" />
                      <span v-else>无图</span>
                    </div>
                    <div class="gv-prod-text">
                      <div class="gv-pname" :title="p.name || ''">{{ p.name || '—' }}</div>
                      <div class="gv-sku">{{ p.id }}</div>
                    </div>
                  </div>
                </td>
                <td>{{ p.brand || '—' }}</td>
                <td>{{ p.category || '—' }}</td>
                <td class="gv-ellipsis" :title="attrSummary(p)">{{ attrSummary(p) }}</td>
                <td class="gv-ellipsis" :title="p.title || ''">{{ p.title || '—' }}</td>
                <td>
                  <span class="gv-badge" :class="govStatusTone(p.govStatus)">{{ govStatusLabel(p.govStatus) }}</span>
                  <div v-if="p.missingRequired && p.missingRequired.length" class="gv-sub">
                    缺：{{ p.missingRequired.slice(0, 2).join('、') }}{{ p.missingRequired.length > 2 ? ' 等' : '' }}
                  </div>
                </td>
                <td><button class="gv-link" type="button" @click="openDetail(p.id)">查看详情</button></td>
              </tr>
              <tr v-if="before.loading">
                <td colspan="8" class="gv-empty">加载中…</td>
              </tr>
              <tr v-else-if="!before.items.length">
                <td colspan="8" class="gv-empty">当前没有待治理商品，全部商品已完成治理。</td>
              </tr>
            </tbody>
          </table>
        </div>
        <Pager v-if="before.total > 0" :page="before.page" :pages="before.pages" :total="before.total"
          :size="before.size" @page="onBeforePage" @size="onBeforeSize" />
      </div>

      <!-- 2. 治理配置 -->
      <div v-show="activeTab === 'config'" class="gv-panel">
        <div class="gv-config-card">
          <div class="gv-card-head">
            <h3>治理范围</h3>
            <p>选择本次要治理的商品范围。</p>
          </div>
          <div class="gv-radio-list">
            <label class="gv-radio" :class="{ active: cfg.scopeMode === 'all' }">
              <input type="radio" value="all" v-model="cfg.scopeMode" />
              <div>
                <b>全部待治理商品</b>
                <span>当前共 {{ pendingTotal.toLocaleString() }} 件商品未达到已治理状态</span>
              </div>
            </label>
            <label class="gv-radio" :class="{ active: cfg.scopeMode === 'filtered' }">
              <input type="radio" value="filtered" v-model="cfg.scopeMode" />
              <div>
                <b>当前筛选结果</b>
                <span>治理前商品库当前条件：{{ beforeFilterLabel }}{{ beforeQ ? ' · 关键词“' + beforeQ + '”' : '' }}，共 {{ before.total.toLocaleString() }} 件</span>
              </div>
            </label>
            <label class="gv-radio" :class="{ active: cfg.scopeMode === 'ids', disabled: !selectedIds.length }">
              <input type="radio" value="ids" v-model="cfg.scopeMode" :disabled="!selectedIds.length" />
              <div>
                <b>已选商品<span v-if="selectedIds.length">（{{ selectedIds.length }} 件）</span></b>
                <span v-if="selectedIds.length">来自治理前商品库勾选</span>
                <span v-else>请先到治理前商品库勾选商品</span>
              </div>
            </label>
          </div>
        </div>

        <div class="gv-config-card">
          <div class="gv-card-head">
            <h3>治理内容</h3>
            <p>系统按标准生成治理建议，确认后才会落库。</p>
          </div>
          <div class="gv-dim-list">
            <label class="gv-dim" :class="{ active: cfg.dimensions.includes('category') }">
              <input type="checkbox" value="category" v-model="cfg.dimensions" />
              <div>
                <b>类目标准化</b>
                <span>把原类目归到标准类目，疑似错挂会在治理结果中提示复核</span>
              </div>
            </label>
            <label class="gv-dim" :class="{ active: cfg.dimensions.includes('attribute') }">
              <input type="checkbox" value="attribute" v-model="cfg.dimensions" />
              <div>
                <b>商品属性补全</b>
                <span>按标准类目补全缺失属性，并提示需要复核的补全项</span>
              </div>
            </label>
            <label class="gv-dim" :class="{ active: cfg.dimensions.includes('title') }">
              <input type="checkbox" value="title" v-model="cfg.dimensions" />
              <div>
                <b>标题优化</b>
                <span>生成更规范的标题，保留原标题用于前后对比</span>
              </div>
            </label>
          </div>
        </div>

        <div class="gv-config-card">
          <button class="gv-fold-head" type="button" @click="cfgAdvancedOpen = !cfgAdvancedOpen">
            <div>
              <h3>高级设置</h3>
              <p>抽样比例、批次名称、大模型兜底</p>
            </div>
            <span class="gv-fold-toggle">{{ cfgAdvancedOpen ? '收起' : '展开' }}</span>
          </button>
          <div v-show="cfgAdvancedOpen" class="gv-advanced">
            <label class="gv-field">
              <span>抽样比例</span>
              <span class="gv-field-inline">
                <input v-model.number="cfg.sampleRate" class="gv-input gv-input-num" type="number" min="1" max="100" />
                <em>%</em>
              </span>
            </label>
            <label class="gv-field gv-field-wide">
              <span>批次名称</span>
              <input v-model.trim="cfg.batchName" class="gv-input" placeholder="不填自动生成，如：一键治理-12月23日" />
            </label>
            <label class="gv-field gv-field-check">
              <span>大模型兜底</span>
              <span class="gv-field-inline">
                <input type="checkbox" v-model="cfg.useLlm" />
                <em>规则判断不了时再由大模型补充</em>
              </span>
            </label>
          </div>
        </div>

        <div class="gv-config-foot">
          <button v-perm="'btn:governance:config'" class="ui-btn ui-btn-default" @click="saveConfig()">保存配置</button>
          <button class="ui-btn ui-btn-primary" :disabled="quickBusy || !cfg.dimensions.length || !scopeCount"
            @click="openConfigConfirm">{{ quickBusy ? '正在生成治理结果…' : '保存并执行治理' }}</button>
        </div>
      </div>

      <!-- 3. 治理后商品库 -->
      <div v-show="activeTab === 'after'" class="gv-panel">
        <div class="gv-toolbar">
          <div class="gv-toolbar-left">
            <input v-model.trim="afterQ" class="gv-input gv-input-search" placeholder="搜索已治理商品名称、编码、类目"
              @keydown.enter="searchAfter" />
            <select v-model="afterBatch" class="gv-select" @change="searchAfter">
              <option value="">全部治理批次</option>
              <option v-for="t in doneBatches" :key="t.id" :value="t.id">{{ t.name || t.id }}（{{ t.id }}）</option>
            </select>
            <select v-model="afterChange" class="gv-select" @change="searchAfter">
              <option value="all">全部变化项</option>
              <option value="category">类目变化</option>
              <option value="attribute">属性变化</option>
              <option value="title">标题变化</option>
            </select>
            <button class="ui-btn ui-btn-default ui-btn-sm" @click="searchAfter">查询</button>
          </div>
        </div>

        <div class="gv-table-wrap">
          <table class="gv-table">
            <thead>
              <tr>
                <th>商品</th>
                <th>标准类目</th>
                <th>标准属性</th>
                <th>标准标题</th>
                <th>最近治理批次</th>
                <th>治理时间</th>
                <th class="gv-col-op">操作</th>
              </tr>
            </thead>
            <tbody>
              <template v-for="p in after.items" :key="p.id">
                <tr>
                  <td>
                    <div class="gv-product">
                      <div class="gv-thumb">
                        <img v-if="p.image" :src="p.image" alt="" @error="hideImg" />
                        <span v-else>无图</span>
                      </div>
                      <div class="gv-prod-text">
                        <div class="gv-pname" :title="p.name || ''">{{ p.name || '—' }}</div>
                        <div class="gv-sku">{{ p.id }}</div>
                      </div>
                    </div>
                  </td>
                  <td>
                    <div v-if="p.governance && p.governance.category" class="gv-diff-cell">
                      <span class="gv-diff-before">{{ p.governance.category.before || '—' }}</span>
                      <span class="gv-diff-arrow">→</span>
                      <span class="gv-diff-after">{{ p.governance.category.after || '—' }}</span>
                    </div>
                    <span v-else>{{ p.categoryPath || p.categoryName || p.category || '—' }}</span>
                  </td>
                  <td>
                    <div v-if="p.governance && p.governance.attrs && p.governance.attrs.length">
                      <span v-for="a in p.governance.attrs.slice(0, 2)" :key="a.name" class="gv-tag">
                        {{ a.name }} <span class="gv-diff-before">{{ a.before || '—' }}</span> → <b>{{ a.after }}</b>
                      </span>
                      <div v-if="p.governance.attrs.length > 2" class="gv-sub">另 {{ p.governance.attrs.length - 2 }} 项属性已补全</div>
                    </div>
                    <span v-else class="gv-muted">{{ p.filledAttrCount || 0 }} / {{ p.requiredCount || 0 }} 项必填属性完整</span>
                  </td>
                  <td>
                    <div v-if="p.governance && p.governance.title" class="gv-diff-cell">
                      <span class="gv-diff-before">{{ p.governance.title.before || '—' }}</span>
                      <span class="gv-diff-arrow">→</span>
                      <span class="gv-diff-after">{{ p.governance.title.after || '—' }}</span>
                    </div>
                    <span v-else>{{ p.stdTitle || p.title || '—' }}</span>
                  </td>
                  <td>
                    <template v-if="p.governance">
                      <div class="gv-cell-main gv-batch-name" :title="p.governance.batchName || p.governance.batchId">{{ p.governance.batchName || p.governance.batchId }}</div>
                      <div class="gv-sub">{{ p.governance.batchId }}</div>
                    </template>
                    <span v-else class="gv-muted">暂无批次记录</span>
                  </td>
                  <td class="gv-time">{{ (p.governance && p.governance.acceptedAt) || p.updatedAt || '—' }}</td>
                  <td>
                    <button class="gv-link" type="button" @click="toggleAfterExpand(p.id)">
                      {{ expandedAfterId === p.id ? '收起对比' : '查看对比' }}
                    </button>
                    <button class="gv-link" type="button" @click="openDetail(p.id)">详情</button>
                  </td>
                </tr>
                <tr v-if="expandedAfterId === p.id" class="gv-expand-row">
                  <td colspan="7">
                    <div v-if="p.governance" class="gv-expand-box">
                      <div class="gv-expand-title">本批次治理前后对比</div>
                      <div v-if="p.governance.category" class="gv-expand-line">
                        <span class="gv-expand-label">类目</span>
                        <span class="gv-diff-before">{{ p.governance.category.before || '—' }}</span>
                        <span class="gv-diff-arrow">→</span>
                        <span class="gv-diff-after">{{ p.governance.category.after || '—' }}</span>
                      </div>
                      <div v-if="p.governance.title" class="gv-expand-line">
                        <span class="gv-expand-label">标题</span>
                        <span class="gv-diff-before">{{ p.governance.title.before || '—' }}</span>
                        <span class="gv-diff-arrow">→</span>
                        <span class="gv-diff-after">{{ p.governance.title.after || '—' }}</span>
                      </div>
                      <div v-if="p.governance.attrs && p.governance.attrs.length" class="gv-expand-attrs">
                        <div v-for="a in p.governance.attrs" :key="a.name" class="gv-expand-line">
                          <span class="gv-expand-label">{{ a.name }}</span>
                          <span class="gv-diff-before">{{ a.before || '—' }}</span>
                          <span class="gv-diff-arrow">→</span>
                          <span class="gv-diff-after">{{ a.after || '—' }}</span>
                        </div>
                      </div>
                    </div>
                    <div v-else class="gv-expand-box gv-muted">该商品没有最近批次的治理对比记录。</div>
                  </td>
                </tr>
              </template>
              <tr v-if="after.loading">
                <td colspan="7" class="gv-empty">加载中…</td>
              </tr>
              <tr v-else-if="!after.items.length">
                <td colspan="7" class="gv-empty">还没有已治理商品，先到治理前商品库执行一键治理。</td>
              </tr>
            </tbody>
          </table>
        </div>
        <Pager v-if="after.total > 0" :page="after.page" :pages="after.pages" :total="after.total"
          :size="after.size" @page="onAfterPage" @size="onAfterSize" />
      </div>

      <!-- 4. 治理报告 -->
      <div v-show="activeTab === 'report'" class="gv-panel">
        <div v-if="!tasks.length" class="gv-empty-card">还没有治理批次，先到治理前商品库执行一键治理。</div>
        <div v-else class="gv-report-layout">
          <aside class="gv-report-history">
            <div class="gv-history-head">治理批次</div>
            <div class="gv-history-list">
              <button v-for="t in tasks" :key="t.id" type="button" class="gv-history-item"
                :class="{ active: selectedTaskId === t.id }" @click="selectReportTask(t.id)">
                <div class="gv-history-top">
                  <b :title="t.name || t.id">{{ t.name || t.id }}</b>
                  <span class="gv-badge" :class="statusTone(t.status)">{{ t.status }}</span>
                </div>
                <div class="gv-history-sub">{{ t.id }}</div>
                <div class="gv-history-sub">{{ (t.dimensionLabels || []).join('、') || '—' }} · {{ (t.total || 0).toLocaleString() }} 件</div>
                <div class="gv-history-sub">{{ t.acceptedAt || t.executedAt || t.createdAt || '—' }}</div>
              </button>
            </div>
          </aside>

          <div class="gv-report-main">
            <div v-if="reportLoading" class="gv-empty-card">报告加载中…</div>
            <div v-else-if="!reportTask" class="gv-empty-card">请选择一个治理批次查看报告。</div>
            <template v-else>
              <div class="gv-report-head">
                <div class="gv-report-title">
                  <h3>{{ reportTask.name || reportTask.id }}</h3>
                  <p>{{ reportTask.id }} · {{ reportTask.scopeLabel || '—' }} · {{ (reportTask.dimensionLabels || []).join('、') || '—' }}
                    · 执行 {{ reportTask.executedAt || reportTask.createdAt || '—' }}
                    <span v-if="reportTask.acceptedAt"> · 落库 {{ reportTask.acceptedAt }}</span>
                  </p>
                </div>
                <div class="gv-report-actions">
                  <button v-if="reportTask.status === '待验收'" class="ui-btn ui-btn-primary ui-btn-sm" @click="openConfirm(reportTask)">继续确认落库</button>
                  <button v-if="reportTask.status === '待验收'" class="ui-btn ui-btn-default ui-btn-sm" @click="askRollback(reportTask)">放弃批次</button>
                  <button v-if="reportTask.status === '已落库'" class="ui-btn ui-btn-default ui-btn-sm gv-danger-btn" @click="askRollback(reportTask)">整批回退</button>
                </div>
              </div>

              <div v-if="reportTask.status === '已回退' || reportTask.status === '已终止'" class="gv-note warn">
                该批次已结束：{{ reportTask.rollbackReason || reportTask.terminationReason || '—' }}
                （{{ reportTask.rolledBackAt || reportTask.acceptedAt || reportTask.createdAt || '—' }}）
              </div>
              <div v-else-if="reportTask.status === '待验收'" class="gv-note info">
                该批次还在待确认状态，原商品数据尚未被修改；可继续查看前后对比并确认落库，或放弃批次。
              </div>

              <div class="gv-report-stats">
                <div class="gv-stat"><span>涉及商品</span><b>{{ reportStats.products.toLocaleString() }}</b></div>
                <div class="gv-stat"><span>类目更新</span><b>{{ reportStats.category.toLocaleString() }}</b></div>
                <div class="gv-stat"><span>属性补全</span><b>{{ reportStats.attribute.toLocaleString() }}</b></div>
                <div class="gv-stat"><span>标题更新</span><b>{{ reportStats.title.toLocaleString() }}</b></div>
                <div class="gv-stat"><span>抽样合格率</span><b>{{ reportStats.passRateText }}</b><em>{{ reportStats.sampleText }}</em></div>
              </div>

              <div v-if="reportPendingCategory" class="gv-note">
                另有 {{ reportPendingCategory }} 件商品的类目建议把握不足，本批次不会自动落库，建议后续人工确认类目后再治理。
              </div>

              <div class="gv-compare-head">
                <h4>前后对比</h4>
                <div class="gv-filter-chips">
                  <button v-for="f in changeFilters" :key="f.key" type="button" class="gv-chip"
                    :class="{ active: reportChange === f.key }" @click="setReportChange(f.key)">
                    {{ f.label }} {{ f.count }}
                  </button>
                </div>
              </div>
              <GovCompareTable :rows="reportPagedRows" :empty-text="reportChange === 'all' ? '本批次没有产生变化的商品。' : '该变化项下暂无商品。'" />

              <div v-if="reportFiltered.length > reportPageSize" class="gv-report-pager">
                <span>共 {{ reportFiltered.length }} 件，第 {{ reportCurrentPage }} / {{ reportTotalPages }} 页</span>
                <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="reportCurrentPage <= 1" @click="reportPage = reportCurrentPage - 1">上一页</button>
                <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="reportCurrentPage >= reportTotalPages" @click="reportPage = reportCurrentPage + 1">下一页</button>
              </div>

              <div v-if="reportTask.logs && reportTask.logs.length" class="gv-report-logs">
                <div class="gv-report-logs-title">治理记录</div>
                <div v-for="(log, idx) in reportTask.logs.slice(-4)" :key="idx" class="gv-log-line">
                  <span>{{ log.at || '—' }}</span>
                  <span>{{ log.text || '' }}</span>
                </div>
              </div>
            </template>
          </div>
        </div>
      </div>
    </div>

    <!-- 执行确认弹窗 -->
    <div v-if="startConfirm.show" class="gv-modal-mask" @click.self="startConfirm.show = false">
      <div class="gv-modal gv-modal-narrow" role="dialog" aria-label="确认执行治理">
        <div class="gv-modal-head">
          <div>
            <h3>确认执行治理</h3>
            <p>本次只生成治理结果，不会直接修改商品数据。</p>
          </div>
          <button class="gv-close" title="关闭" @click="startConfirm.show = false">×</button>
        </div>
        <div class="gv-modal-body">
          <div class="gv-confirm-list">
            <div><span>治理范围</span><b>{{ startConfirm.scopeText }}<template v-if="startConfirm.total">（{{ startConfirm.total.toLocaleString() }} 件）</template></b></div>
            <div><span>治理内容</span><b>{{ startConfirm.dimText }}</b></div>
            <div><span>抽样比例</span><b>{{ startConfirm.payload ? startConfirm.payload.sampleRate : cfg.sampleRate }}%</b></div>
            <div><span>治理方式</span><b>{{ startConfirm.payload && startConfirm.payload.governMode === 'ai' ? 'AI 治理（大模型主导）' : '规则优先' }}</b></div>
            <div><span>大模型兜底</span><b>{{ startConfirm.payload ? (startConfirm.payload.useLlm ? '开启' : '关闭') : (cfg.useLlm ? '开启' : '关闭') }}</b></div>
            <div><span>执行后</span><b>进入治理结果确认，确认后才落库</b></div>
          </div>
          <div v-if="startConfirm.error" class="gv-error">{{ startConfirm.error }}</div>
        </div>
        <div class="gv-modal-foot">
          <button class="ui-btn ui-btn-primary" :disabled="startConfirm.loading || quickBusy" @click="runGovern">
            {{ startConfirm.loading ? '正在生成治理结果…' : '开始治理' }}
          </button>
        </div>
      </div>
    </div>

    <!-- 治理结果确认抽屉 -->
    <div v-if="confirmTask" class="gv-modal-mask" @click.self="closeConfirm">
      <div class="gv-modal gv-modal-wide" role="dialog" aria-label="治理结果确认">
        <div class="gv-modal-head">
          <div>
            <h3>治理结果确认</h3>
            <p>{{ confirmTask.id }} · {{ confirmTask.name }} · {{ confirmTask.scopeLabel || '—' }}</p>
          </div>
          <button class="gv-close" title="关闭" @click="closeConfirm">×</button>
        </div>
        <div class="gv-modal-body">
          <div class="gv-note info">以下是系统生成的治理建议，确认后才会写入商品库；原商品数据在本步之前保持不变。</div>

          <div class="gv-report-stats">
            <div class="gv-stat"><span>涉及商品</span><b>{{ confirmStats.products.toLocaleString() }}</b></div>
            <div class="gv-stat"><span>类目建议</span><b>{{ confirmStats.category.toLocaleString() }}</b></div>
            <div class="gv-stat"><span>属性补全</span><b>{{ confirmStats.attribute.toLocaleString() }}</b></div>
            <div class="gv-stat"><span>标题优化</span><b>{{ confirmStats.title.toLocaleString() }}</b></div>
            <div class="gv-stat"><span>抽样合格率</span><b>{{ confirmStats.passRateText }}</b><em>{{ confirmStats.sampleText }}</em></div>
          </div>

          <div v-if="confirmPendingCategory" class="gv-note">
            另有 {{ confirmPendingCategory }} 件商品的类目建议把握不足，本批次不会自动落库。
          </div>

          <div v-if="confirmTask.sample && confirmTask.sample.length" class="gv-sample-section">
            <div class="gv-sample-head">
              <div>
                <h4>抽样验收（{{ confirmSampleInfo.total }} 件）</h4>
                <span>合格 {{ confirmSampleInfo.qualified }} · 不合格 {{ confirmSampleInfo.unqualified }} · 合格率 {{ (confirmSampleInfo.passRate * 100).toFixed(1) }}%（达标线 95%）</span>
              </div>
            </div>
            <div class="gv-sample-list">
              <div v-for="s in confirmTask.sample" :key="s.id" class="gv-sample-row">
                <div class="gv-sample-name">
                  <b>{{ s.name || s.id }}</b>
                  <span>{{ s.id }} · {{ (s.dimensions || []).join(' / ') || '—' }}</span>
                </div>
                <div class="gv-sample-actions">
                  <button class="ui-btn ui-btn-sm" :class="s.conclusion === '合格' ? 'ui-btn-primary' : 'ui-btn-default'"
                    @click="judgeSample(s, '合格')">合格</button>
                  <button class="ui-btn ui-btn-sm" :class="s.conclusion === '不合格' ? 'ui-btn-primary' : 'ui-btn-default'"
                    @click="judgeSample(s, '不合格')">不合格</button>
                </div>
              </div>
            </div>
          </div>
          <div v-else class="gv-sub gv-sample-empty">本批次没有抽样样本，可直接确认落库。</div>

          <div class="gv-compare-head">
            <h4>治理前后对比（{{ confirmRows.length }} 件）</h4>
          </div>
          <GovCompareTable :rows="confirmPagedRows" empty-text="本批次没有产生需要变更的治理建议，可直接确认完成，或稍后放弃。" />
          <div v-if="confirmRows.length > confirmPageSize" class="gv-report-pager">
            <span>共 {{ confirmRows.length }} 件，第 {{ confirmCurrentPage }} / {{ confirmTotalPages }} 页</span>
            <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="confirmCurrentPage <= 1" @click="confirmPage = confirmCurrentPage - 1">上一页</button>
            <button class="ui-btn ui-btn-default ui-btn-sm" :disabled="confirmCurrentPage >= confirmTotalPages" @click="confirmPage = confirmCurrentPage + 1">下一页</button>
          </div>
        </div>
        <div class="gv-modal-foot">
          <button class="ui-btn ui-btn-default" :disabled="confirmBusy || !sampleDirtyCount" @click="saveSampleJudgments()">
            保存判定{{ sampleDirtyCount ? '（' + sampleDirtyCount + '）' : '' }}
          </button>
          <button class="ui-btn ui-btn-primary" :disabled="confirmBusy || !confirmSampleInfo.passable" @click="confirmAccept">
            {{ confirmBusy ? '正在落库…' : '确认采纳并落库' }}
          </button>
        </div>
      </div>
    </div>

    <!-- 回退弹窗 -->
    <div v-if="rollbackModal.show" class="gv-modal-mask" @click.self="rollbackModal.show = false">
      <div class="gv-modal gv-modal-narrow" role="dialog" aria-label="确认回退">
        <div class="gv-modal-head">
          <div>
            <h3>{{ rollbackModal.task && rollbackModal.task.status === '待验收' ? '放弃这个批次？' : '整批回退？' }}</h3>
            <p>{{ rollbackModal.task && rollbackModal.task.id }}。{{ rollbackModal.task && rollbackModal.task.status === '待验收' ? '待确认结果会被作废，原商品数据不受影响。' : '已落库的商品会恢复到本批次治理前的数据。' }}</p>
          </div>
          <button class="gv-close" title="关闭" @click="rollbackModal.show = false">×</button>
        </div>
        <div class="gv-modal-body">
          <label class="gv-field gv-field-wide">
            <span>原因</span>
            <input v-model.trim="rollbackModal.reason" class="gv-input" placeholder="选填，例如：类目错挂 / 标题不合适" />
          </label>
        </div>
        <div class="gv-modal-foot">
          <button class="ui-btn ui-btn-primary" :disabled="rollbackModal.busy" @click="doRollback">
            {{ rollbackModal.busy ? '处理中…' : (rollbackModal.task && rollbackModal.task.status === '待验收' ? '确认放弃' : '确认回退') }}
          </button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { store, showToast } from '../../store'
import { api } from '../../api'
import ActionBar from '../../components/dash/ActionBar.vue'
import Pager from '../../components/Pager.vue'
import GovCompareTable from '../../components/GovCompareTable.vue'

const router = useRouter()
const route = useRoute()
const tabs = [
  { key: 'before', label: '治理前商品库' },
  { key: 'config', label: '治理配置' },
  { key: 'after', label: '治理后商品库' },
  { key: 'report', label: '治理报告' }
]
const activeTab = ref('before')
const quickBusy = ref(false)

const overview = reactive({ total: 0, unbound: 0, partial: 0, done: 0 })
const pendingTotal = computed(() => (overview.unbound || 0) + (overview.partial || 0))
const tasks = ref([])
const latestTask = computed(() => tasks.value[0] || null)

const DIM_LABEL = { category: '类目标准化', attribute: '商品属性补全', title: '标题优化' }
const CHANGE_LABEL = { category: '类目', attribute: '属性', title: '标题' }

// ---------- 概览 / 批次列表 ----------
async function loadOverview() {
  try {
    const [gs, ts] = await Promise.all([
      api.governanceStats(''),
      api.govTasks({ page: 1, size: 20 })
    ])
    overview.total = gs.total || 0
    overview.unbound = gs.unbound || 0
    overview.partial = gs.partial || 0
    overview.done = gs.done || 0
    tasks.value = ts.items || []
  } catch (e) {
    showToast('治理概览加载失败：' + e.message, 'err')
  }
}

function statusTone(status) {
  if (status === '已落库') return 'ok'
  if (status === '待验收' || status === '待执行' || status === '执行中') return 'warn'
  if (status === '已回退' || status === '已终止') return 'muted'
  return 'info'
}
function govStatusLabel(s) {
  return ({ unbound: '待挂类目', partial: '待补属性', done: '已治理' })[s] || '未治理'
}
function govStatusTone(s) {
  if (s === 'done') return 'ok'
  if (s === 'partial') return 'warn'
  if (s === 'unbound') return 'danger'
  return 'muted'
}
function hideImg(e) { e.target.style.display = 'none' }
function openDetail(id) { router.push('/admin/products/' + encodeURIComponent(id)) }
function goProducts() { router.push('/admin/products') }

// ---------- 治理前商品库 ----------
const before = reactive({ items: [], total: 0, page: 1, size: 20, pages: 1, loading: false })
const beforeQ = ref('')
const beforeFilter = ref('ungoverned')
const selectedIds = ref([])
const selectedSet = computed(() => new Set(selectedIds.value))
const beforeFilterLabel = computed(() => ({
  ungoverned: '全部待治理', unbound: '待挂类目', partial: '待补属性'
})[beforeFilter.value] || '全部待治理')

async function loadBefore(page = before.page) {
  before.loading = true
  try {
    const res = await api.products(page, before.size, beforeQ.value, { status: beforeFilter.value })
    before.items = res.items || []
    before.total = res.total || 0
    before.page = res.page || 1
    before.pages = res.pages || 1
  } catch (e) {
    showToast('待治理商品加载失败：' + e.message, 'err')
  } finally {
    before.loading = false
  }
}
function searchBefore() { before.page = 1; loadBefore(1) }
function onBeforePage(p) { before.page = p; loadBefore(p) }
function onBeforeSize(s) { before.size = s; before.page = 1; loadBefore(1) }
function attrSummary(p) {
  const attrs = (p.attrs || []).filter(a => String(a.value || '').trim())
  if (!attrs.length) return '—'
  const text = attrs.slice(0, 2).map(a => a.name + '：' + a.value).join('；')
  return text + (attrs.length > 2 ? ' 等' + attrs.length + '项' : '')
}
function toggleSelect(id, checked) {
  if (checked) {
    if (!selectedIds.value.includes(id)) selectedIds.value = [...selectedIds.value, id]
  } else {
    selectedIds.value = selectedIds.value.filter(x => x !== id)
  }
}
const pageAllChecked = computed(() => before.items.length > 0 && before.items.every(p => selectedSet.value.has(p.id)))
function togglePageAll(checked) {
  const ids = before.items.map(p => p.id)
  if (checked) {
    const set = new Set(selectedIds.value)
    ids.forEach(id => set.add(id))
    selectedIds.value = Array.from(set)
  } else {
    const rm = new Set(ids)
    selectedIds.value = selectedIds.value.filter(id => !rm.has(id))
  }
}
function clearSelection() { selectedIds.value = [] }
function useSelected() {
  if (!selectedIds.value.length) { showToast('请先勾选商品', 'err'); return }
  cfg.scopeMode = 'ids'
  activeTab.value = 'config'
}

// ---------- 治理配置 ----------
const CFG_KEY = 'cs-gov-config-v1'
const cfg = reactive({ scopeMode: 'all', dimensions: ['category', 'attribute', 'title'], sampleRate: 5, batchName: '', useLlm: true })
const cfgAdvancedOpen = ref(false)
const scopeCount = computed(() => {
  if (cfg.scopeMode === 'all') return pendingTotal.value
  if (cfg.scopeMode === 'filtered') return before.total
  return selectedIds.value.length
})
function loadSavedConfig() {
  try {
    const d = JSON.parse(localStorage.getItem(CFG_KEY) || 'null')
    if (!d) return
    // 已选商品只在当前页面会话内有效，不跨页面/刷新恢复，避免回到治理页后范围为空
    if (['all', 'filtered'].includes(d.scopeMode)) cfg.scopeMode = d.scopeMode
    if (Array.isArray(d.dimensions)) cfg.dimensions = d.dimensions.filter(x => DIM_LABEL[x])
    if (d.sampleRate) cfg.sampleRate = Math.min(100, Math.max(1, Number(d.sampleRate) || 5))
    cfg.batchName = String(d.batchName || '')
    if (typeof d.useLlm === 'boolean') cfg.useLlm = d.useLlm
  } catch (e) { /* ignore corrupt local config */ }
}
function saveConfig(silent = false) {
  if (!cfg.dimensions.length) { showToast('至少选择一项治理内容', 'err'); return false }
  if (cfg.scopeMode === 'ids' && !selectedIds.value.length) { showToast('还没有勾选商品，请先到治理前商品库选择', 'err'); return false }
  try {
    localStorage.setItem(CFG_KEY, JSON.stringify({
      scopeMode: cfg.scopeMode, dimensions: cfg.dimensions,
      sampleRate: cfg.sampleRate, batchName: cfg.batchName, useLlm: cfg.useLlm !== false
    }))
  } catch (e) { /* ignore storage errors */ }
  if (!silent) showToast('治理配置已保存', 'ok')
  return true
}

function defaultBatchName() {
  const d = new Date()
  return '一键治理-' + (d.getMonth() + 1) + '月' + d.getDate() + '日'
}
async function fetchFilteredIds() {
  const ids = []
  let page = 1
  let pages = 1
  while (page <= pages && ids.length < 1000) {
    const res = await api.products(page, 50, beforeQ.value, { status: beforeFilter.value })
    pages = res.pages || 1
    ;(res.items || []).forEach(p => ids.push(p.id))
    page += 1
  }
  return ids.slice(0, 1000)
}
async function buildPayloadFromCfg(governMode = 'rule') {
  if (!cfg.dimensions.length) throw new Error('至少选择一项治理内容')
  let scopeType = 'pending'
  let ids = []
  if (cfg.scopeMode === 'ids') {
    if (!selectedIds.value.length) throw new Error('请先在治理前商品库勾选商品')
    scopeType = 'ids'
    ids = selectedIds.value.slice(0, 1000)
  } else if (cfg.scopeMode === 'filtered') {
    if (!beforeQ.value.trim() && beforeFilter.value === 'ungoverned') {
      scopeType = 'pending'
    } else {
      ids = await fetchFilteredIds()
      if (!ids.length) throw new Error('当前筛选结果没有可治理的商品')
      scopeType = 'ids'
    }
  }
  return {
    name: cfg.batchName || defaultBatchName(),
    scopeType,
    ids,
    dimensions: [...cfg.dimensions],
    sampleRate: Number(cfg.sampleRate) || 5,
    useLlm: governMode === 'ai' ? true : cfg.useLlm !== false,
    governMode,
    ruleVersion: 'TPL-R41',
    window: '22:00-06:00',
    priority: 'P2'
  }
}

const startConfirm = reactive({ show: false, payload: null, scopeText: '', dimText: '', total: 0, loading: false, error: '' })

async function prepareStart(governMode = 'rule') {
  if (!saveConfig(true)) return false
  const payload = await buildPayloadFromCfg(governMode)
  startConfirm.payload = payload
  startConfirm.scopeText = payload.scopeType === 'pending' ? '全部待治理商品' : '指定商品'
  startConfirm.total = payload.scopeType === 'pending' ? pendingTotal.value : payload.ids.length
  startConfirm.dimText = payload.dimensions.map(d => DIM_LABEL[d] || d).join('、')
  startConfirm.error = ''
  return true
}
async function openConfigConfirm(governMode = 'rule') {
  try {
    if (await prepareStart(governMode)) startConfirm.show = true
  } catch (e) { showToast(e.message, 'err') }
}
async function openQuickConfirm(governMode = 'rule') {
  if (cfg.scopeMode === 'ids' && !selectedIds.value.length) {
    showToast('已选商品为空，请到治理前商品库重新勾选', 'err')
    activeTab.value = 'before'
    return
  }
  if (cfg.scopeMode === 'all' && pendingTotal.value === 0) {
    showToast('当前没有待治理商品', 'err')
    return
  }
  try {
    if (await prepareStart(governMode)) startConfirm.show = true
  } catch (e) { showToast(e.message, 'err') }
}
async function runGovern() {
  if (!startConfirm.payload) return
  quickBusy.value = true
  startConfirm.loading = true
  startConfirm.error = ''
  try {
    const created = await api.govTaskCreate(startConfirm.payload)
    if (!created.ok) {
      startConfirm.error = (created.data && created.data.error) || '创建治理批次失败'
      return
    }
    const tid = created.data.task.id
    const ran = await api.govTaskRun(tid)
    if (!ran.ok) {
      startConfirm.error = (ran.data && ran.data.error) || '生成治理结果失败'
      return
    }
    const task = ran.data.task
    startConfirm.show = false
    selectedTaskId.value = task.id
    reportTask.value = task
    reportChange.value = 'all'
    reportPage.value = 1
    confirmPage.value = 1
    confirmTask.value = cloneTask(task)
    activeTab.value = 'report'
    await loadOverview()
  } catch (e) {
    startConfirm.error = e.message || '执行失败'
  } finally {
    quickBusy.value = false
    startConfirm.loading = false
  }
}

// ---------- 治理结果对比 ----------
function buildCompareRows(task) {
  if (!task || !task.results) return []
  const map = new Map()
  const ensure = (id, item) => {
    let row = map.get(id)
    if (!row) {
      row = { id, name: (item && item.name) || '', image: (item && item.image) || '',
        changes: [], attrs: [], category: null, title: null, review: [] }
      map.set(id, row)
    }
    return row
  }
  const results = task.results || {}
  for (const it of results.category?.auto || []) {
    const id = String(it.id || '').trim()
    if (!id) continue
    const row = ensure(id, it)
    row.category = {
      before: it.fromPath || it.fromCategory || '—',
      after: it.toPath || it.toName || '—'
    }
    if (!row.changes.includes('category')) row.changes.push('category')
  }
  for (const it of results.attribute?.items || []) {
    const id = String(it.id || '').trim()
    if (!id || !String(it.standardValue || '').trim()) continue
    const row = ensure(id, it)
    row.attrs.push({ name: it.attrName || '属性', before: it.rawValue || '—', after: it.standardValue })
    if (!row.changes.includes('attribute')) row.changes.push('attribute')
    if (it.route === 'AI兜底' || (typeof it.confidence === 'number' && it.confidence > 0 && it.confidence < 0.8)) {
      const msg = (it.attrName || '属性') + '：AI/低置信补全，建议复核'
      if (!row.review.includes(msg)) row.review.push(msg)
    }
  }
  for (const it of results.title?.items || []) {
    const id = String(it.id || '').trim()
    if (!id || !String(it.candidate || '').trim()) continue
    const row = ensure(id, it)
    if (it.selfCheck && it.selfCheck !== '通过') {
      const msg = '标题自检未通过，未纳入落库'
      if (!row.review.includes(msg)) row.review.push(msg)
      continue
    }
    row.title = { before: it.originalTitle || '—', after: it.candidate || '—' }
    if (!row.changes.includes('title')) row.changes.push('title')
  }
  return Array.from(map.values()).filter(r => r.changes.length || r.review.length)
}
function sampleInfo(task) {
  const sample = task?.sample || []
  const total = sample.length
  const qualified = sample.filter(s => s.conclusion === '合格').length
  const unjudged = sample.filter(s => s.conclusion !== '合格' && s.conclusion !== '不合格').length
  const unqualified = Math.max(0, total - qualified - unjudged)
  const passRate = total ? qualified / total : 1
  return {
    total, qualified, unqualified, unjudged,
    passRate: Math.round(passRate * 10000) / 10000,
    passable: total === 0 || (unjudged === 0 && passRate >= 0.95)
  }
}
function pendingCategoryCount(task) {
  const arr = task?.results?.category?.pending
  return Array.isArray(arr) ? arr.length : 0
}
function buildStats(task, rows) {
  const sample = sampleInfo(task)
  const summary = task?.resultSummary || null
  const products = summary && summary.updatedProducts != null ? summary.updatedProducts : rows.length
  const category = summary && summary.categoryUpdated != null ? summary.categoryUpdated : rows.filter(r => r.category).length
  const attribute = summary && summary.attributesFilled != null ? summary.attributesFilled : rows.reduce((n, r) => n + (r.attrs ? r.attrs.length : 0), 0)
  const title = summary && summary.titlesUpdated != null ? summary.titlesUpdated : rows.filter(r => r.title).length
  const rate = summary && summary.samplePassRate != null ? summary.samplePassRate : sample.passRate
  return {
    products, category, attribute, title,
    passRateText: sample.total ? (rate * 100).toFixed(1) + '%' : '—',
    sampleText: sample.total ? `${sample.qualified}/${sample.total} 件合格` : '无抽样样本'
  }
}

// ---------- 确认抽屉 ----------
const confirmTask = ref(null)
const confirmBusy = ref(false)
const confirmPage = ref(1)
const confirmPageSize = 10
const confirmRows = computed(() => buildCompareRows(confirmTask.value))
const confirmStats = computed(() => buildStats(confirmTask.value, confirmRows.value))
const confirmPendingCategory = computed(() => pendingCategoryCount(confirmTask.value))
const confirmSampleInfo = computed(() => sampleInfo(confirmTask.value))
const confirmTotalPages = computed(() => Math.max(1, Math.ceil(confirmRows.value.length / confirmPageSize)))
const confirmCurrentPage = computed(() => Math.min(Math.max(1, confirmPage.value), confirmTotalPages.value))
const confirmPagedRows = computed(() => {
  const start = (confirmCurrentPage.value - 1) * confirmPageSize
  return confirmRows.value.slice(start, start + confirmPageSize)
})
function cloneTask(task) {
  return task ? JSON.parse(JSON.stringify(task)) : null
}
function openConfirm(task) {
  confirmTask.value = cloneTask(task)
  confirmPage.value = 1
}
function closeConfirm() { if (!confirmBusy.value) confirmTask.value = null }
const sampleDirtyCount = computed(() =>
  ((confirmTask.value && confirmTask.value.sample) || []).filter(s => s._dirty).length
)
function judgeSample(s, conclusion) {
  // 只更新当前弹窗内的草稿，不写后端；点“保存判定”或“确认采纳并落库”后才记录
  s.conclusion = conclusion
  s._dirty = true
}
async function saveSampleJudgments(silent = false) {
  const task = confirmTask.value
  if (!task) return true
  const dirty = (task.sample || []).filter(s => s._dirty)
  if (!dirty.length) {
    if (!silent) showToast('没有待保存的判定', 'ok')
    return true
  }
  try {
    let latest = null
    for (const s of dirty) {
      const res = await api.govTaskJudge(task.id, s.id, s.conclusion, s.note || '')
      if (!res.ok) { showToast((res.data && res.data.error) || '保存判定失败', 'err'); return false }
      latest = res.data.task || latest
    }
    if (latest) {
      confirmTask.value = cloneTask(latest)
      if (reportTask.value && reportTask.value.id === latest.id) reportTask.value = cloneTask(latest)
    }
    if (!silent) showToast('判定已保存', 'ok')
    return true
  } catch (e) {
    showToast('保存判定失败：' + e.message, 'err')
    return false
  }
}
async function confirmAccept() {
  if (!confirmTask.value) return
  confirmBusy.value = true
  try {
    if (sampleDirtyCount.value && !(await saveSampleJudgments(true))) return
    const res = await api.govTaskAccept(confirmTask.value.id)
    if (!res.ok) { showToast((res.data && res.data.error) || '落库失败', 'err'); return }
    const doneTask = res.data.task
    selectedTaskId.value = doneTask.id
    reportTask.value = doneTask
    confirmTask.value = null
    clearSelection()
    showToast('已确认落库，可在治理后商品库查看', 'ok')
    await loadOverview()
    await Promise.all([loadAfter(1), loadBefore(1)])
    activeTab.value = 'after'
  } catch (e) {
    showToast('落库失败：' + e.message, 'err')
  } finally {
    confirmBusy.value = false
  }
}

// ---------- 治理后商品库 ----------
const after = reactive({ items: [], total: 0, page: 1, size: 20, pages: 1, loading: false })
const afterQ = ref('')
const afterBatch = ref('')
const afterChange = ref('all')
const expandedAfterId = ref('')
const doneBatches = computed(() => tasks.value.filter(t => t.status === '已落库'))

async function loadAfter(page = after.page) {
  after.loading = true
  try {
    const res = await api.products(page, after.size, afterQ.value, {
      status: 'done', batchId: afterBatch.value, change: afterChange.value
    })
    after.items = res.items || []
    after.total = res.total || 0
    after.page = res.page || 1
    after.pages = res.pages || 1
  } catch (e) {
    showToast('已治理商品加载失败：' + e.message, 'err')
  } finally {
    after.loading = false
  }
}
function searchAfter() {
  after.page = 1
  expandedAfterId.value = ''
  loadAfter(1)
}
function onAfterPage(p) { after.page = p; loadAfter(p) }
function onAfterSize(s) { after.size = s; after.page = 1; loadAfter(1) }
function toggleAfterExpand(id) { expandedAfterId.value = expandedAfterId.value === id ? '' : id }

// ---------- 治理报告 ----------
const selectedTaskId = ref('')
const reportTask = ref(null)
const reportLoading = ref(false)
const reportChange = ref('all')
const reportPage = ref(1)
const reportPageSize = 10
const reportRows = computed(() => buildCompareRows(reportTask.value))
const reportStats = computed(() => buildStats(reportTask.value, reportRows.value))
const reportPendingCategory = computed(() => pendingCategoryCount(reportTask.value))
const changeFilters = computed(() => {
  const rows = reportRows.value
  return [
    { key: 'all', label: '全部变化', count: rows.length },
    { key: 'category', label: '类目', count: rows.filter(r => r.changes.includes('category')).length },
    { key: 'attribute', label: '属性', count: rows.filter(r => r.changes.includes('attribute')).length },
    { key: 'title', label: '标题', count: rows.filter(r => r.changes.includes('title')).length }
  ]
})
const reportFiltered = computed(() => {
  if (reportChange.value === 'all') return reportRows.value
  return reportRows.value.filter(r => r.changes.includes(reportChange.value))
})
const reportTotalPages = computed(() => Math.max(1, Math.ceil(reportFiltered.value.length / reportPageSize)))
const reportCurrentPage = computed(() => Math.min(Math.max(1, reportPage.value), reportTotalPages.value))
const reportPagedRows = computed(() => {
  const start = (reportCurrentPage.value - 1) * reportPageSize
  return reportFiltered.value.slice(start, start + reportPageSize)
})
function setReportChange(key) {
  reportChange.value = key
  reportPage.value = 1
}
async function loadReportTask(id) {
  reportLoading.value = true
  try {
    const res = await api.govTask(id)
    if (res.ok && res.task) reportTask.value = res.task
    else showToast(res.error || '加载治理报告失败', 'err')
  } catch (e) {
    showToast('加载治理报告失败：' + e.message, 'err')
  } finally {
    reportLoading.value = false
  }
}
async function selectReportTask(id) {
  selectedTaskId.value = id
  reportChange.value = 'all'
  reportPage.value = 1
  await loadReportTask(id)
}
async function ensureReport() {
  if (selectedTaskId.value) {
    await loadReportTask(selectedTaskId.value)
    return
  }
  if (!tasks.value.length) await loadOverview()
  if (tasks.value.length) await selectReportTask(tasks.value[0].id)
}
function goTab(key) {
  activeTab.value = key
  if (key === 'before') loadBefore(before.page)
  else if (key === 'after') loadAfter(after.page)
  else if (key === 'report') ensureReport()
}

// ---------- 回退 ----------
const rollbackModal = reactive({ show: false, task: null, reason: '', busy: false })
function askRollback(task) {
  rollbackModal.task = task
  rollbackModal.reason = ''
  rollbackModal.show = true
}
async function doRollback() {
  if (!rollbackModal.task) return
  rollbackModal.busy = true
  try {
    const res = await api.govTaskRollback(
      rollbackModal.task.id,
      rollbackModal.reason || (rollbackModal.task.status === '待验收' ? '放弃待确认批次' : '人工回退')
    )
    if (!res.ok) { showToast((res.data && res.data.error) || '操作失败', 'err'); return }
    rollbackModal.show = false
    showToast(rollbackModal.task.status === '待验收' ? '批次已放弃' : '批次已回退', 'ok')
    await loadOverview()
    if (reportTask.value && reportTask.value.id === rollbackModal.task.id && res.data.task) {
      reportTask.value = res.data.task
    }
    await Promise.all([loadBefore(before.page), loadAfter(after.page)])
  } catch (e) {
    showToast('操作失败：' + e.message, 'err')
  } finally {
    rollbackModal.busy = false
  }
}

onMounted(() => {
  loadSavedConfig()
  const pid = String(route.query.productId || '').trim()
  if (pid) {
    selectedIds.value = [pid]
    cfg.scopeMode = 'ids'
  }
  loadOverview()
  loadBefore(1)
})
</script>

<style scoped>
/* 顶部概览 */
.gv-top { background: var(--color-bg); border: 1px solid var(--color-border-light); border-radius: var(--radius-lg); padding: 14px 18px; box-shadow: var(--shadow-card); margin-bottom: 12px; }
.gv-top-main { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; flex-wrap: wrap; margin-bottom: 12px; }
.gv-title { margin: 0 0 4px; font-size: var(--font-size-lead); font-weight: 650; color: var(--color-text); }
.gv-desc { margin: 0; font-size: var(--font-size-sm); color: var(--color-text-secondary); line-height: 1.55; }
.gv-top-actions { display: flex; gap: 8px; align-items: center; flex: none; }
.gv-summary { display: flex; align-items: stretch; gap: 12px; flex-wrap: wrap; border-top: 1px solid var(--color-border-light); padding-top: 12px; }
.gv-sum-item { flex: 1; min-width: 190px; display: flex; flex-direction: column; align-items: flex-start; gap: 2px; text-align: left; border: 1px solid transparent; background: transparent; border-radius: var(--radius); padding: 6px 8px; cursor: pointer; font-family: var(--font-family); }
.gv-sum-item:hover { background: var(--color-bg-layout); }
.gv-sum-item.active { border-color: var(--color-border); background: var(--color-bg-layout); }
.gv-sum-label { font-size: var(--font-size-aux); color: var(--color-text-secondary); }
.gv-sum-item b { font-size: 24px; line-height: 1.25; font-weight: 650; color: var(--color-text); }
.gv-sum-item em { font-style: normal; font-size: var(--font-size-aux); color: var(--color-text-tertiary); }
.gv-sum-item.ok b { color: var(--color-success); }
.gv-sum-arrow { display: flex; align-items: center; color: var(--color-text-tertiary); font-size: 18px; }
.gv-sum-latest { flex: 1.4; min-width: 240px; padding: 6px 8px 6px 14px; border-left: 1px solid var(--color-border-light); display: flex; flex-direction: column; gap: 3px; justify-content: center; }
.gv-sum-latest em { font-style: normal; font-size: var(--font-size-aux); color: var(--color-text-tertiary); }
.gv-latest-line { font-size: var(--font-size-body); font-weight: 600; color: var(--color-text); display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }

/* 页签 */
.gv-tabs { display: flex; gap: 24px; border-bottom: 1px solid var(--color-border-light); margin-bottom: 12px; padding: 0 4px; flex: 0 0 auto; }
.gv-tabs button { appearance: none; border: none; background: transparent; padding: 9px 2px 10px; font-size: var(--font-size-body); color: var(--color-text-secondary); cursor: pointer; position: relative; font-family: var(--font-family); }
.gv-tabs button:hover { color: var(--color-text); }
.gv-tabs button.active { color: var(--color-primary); font-weight: 600; }
.gv-tabs button.active::after { content: ''; position: absolute; left: 0; right: 0; bottom: -1px; height: 2px; background: var(--color-primary); border-radius: 1px; }

.gv-panel { display: flex; flex-direction: column; gap: 10px; flex: 0 0 auto; }
.gv-toolbar { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; background: var(--color-bg); border: 1px solid var(--color-border-light); border-radius: var(--radius-lg); padding: 10px 12px; box-shadow: var(--shadow-card); }
.gv-toolbar-left, .gv-toolbar-right { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.gv-toolbar-right { padding-left: 4px; }
.gv-input, .gv-select, input.gv-input, select.gv-select { width: auto; height: 32px; box-sizing: border-box; border: 1px solid var(--color-border); border-radius: var(--radius); background: var(--color-bg); color: var(--color-text); font-size: var(--font-size-sm); font-family: var(--font-family); padding: 0 9px; outline: none; }
input.gv-input[type=text], input.gv-input[type=number], select.gv-select { width: auto; padding: 0 9px; background: var(--color-bg); }
select.gv-select { padding-right: 26px; min-width: 132px; }
.gv-input:focus, .gv-select:focus { border-color: var(--color-primary); }
.gv-panel input.gv-input-search { width: 290px; }
.gv-panel input.gv-input-num, input.gv-input-num[type=number] { width: 72px; }
.gv-selected-text { font-size: var(--font-size-sm); color: var(--color-text-secondary); }

/* 表格 */
.gv-table-wrap { background: var(--color-bg); border: 1px solid var(--color-border-light); border-radius: var(--radius-lg); overflow-x: auto; box-shadow: var(--shadow-card); }
.gv-table { width: 100%; border-collapse: collapse; font-size: var(--font-size-sm); }
.gv-table th { text-align: left; padding: 9px 10px; background: var(--color-bg-layout); color: var(--color-text-secondary); font-weight: 500; white-space: nowrap; border-bottom: 1px solid var(--color-border-light); }
.gv-table td { padding: 9px 10px; border-bottom: 1px solid var(--color-border-light); vertical-align: middle; color: var(--color-text); }
.gv-table tr:last-child td { border-bottom: none; }
.gv-table tbody tr:hover > td { background: #fafbfc; }
.gv-col-check { width: 38px; text-align: center; }
.gv-col-op { width: 128px; white-space: nowrap; }
.gv-product { display: flex; align-items: center; gap: 9px; min-width: 170px; }
.gv-thumb { width: 40px; height: 40px; border-radius: var(--radius); background: var(--color-bg-layout); overflow: hidden; display: flex; align-items: center; justify-content: center; color: var(--color-text-tertiary); font-size: 10px; flex: none; }
.gv-thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
.gv-prod-text { min-width: 0; }
.gv-pname { font-weight: 500; color: var(--color-text); line-height: 1.4; max-width: 260px; overflow: hidden; text-overflow: ellipsis; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
.gv-sku { font-family: var(--font-mono); font-size: var(--font-size-aux); color: var(--color-text-tertiary); margin-top: 2px; }
.gv-cell-main { font-weight: 500; }
.gv-batch-name { max-width: 170px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.gv-ellipsis { max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.gv-muted { color: var(--color-text-tertiary); }
.gv-sub { font-size: var(--font-size-aux); color: var(--color-text-tertiary); line-height: 1.45; margin-top: 2px; }
.gv-time { white-space: nowrap; color: var(--color-text-secondary); font-family: var(--font-mono); font-size: var(--font-size-aux); }
.gv-link { appearance: none; border: none; background: transparent; color: var(--color-primary); cursor: pointer; padding: 2px 4px; font-size: var(--font-size-sm); font-family: var(--font-family); white-space: nowrap; }
.gv-link + .gv-link { margin-left: 4px; }
.gv-link:hover { text-decoration: underline; }
.gv-empty { text-align: center; color: var(--color-text-tertiary); padding: 32px 12px !important; }
.gv-empty-card { background: var(--color-bg); border: 1px solid var(--color-border-light); border-radius: var(--radius-lg); padding: 34px 16px; text-align: center; color: var(--color-text-tertiary); font-size: var(--font-size-sm); }
.gv-badge { display: inline-flex; align-items: center; padding: 1px 7px; line-height: 19px; border-radius: var(--radius-pill); font-size: 11px; white-space: nowrap; background: var(--color-bg-layout); color: var(--color-text-secondary); }
.gv-badge.ok { background: color-mix(in srgb, var(--color-success) 12%, transparent); color: var(--color-success); }
.gv-badge.warn { background: color-mix(in srgb, var(--color-warning) 14%, transparent); color: var(--color-warning); }
.gv-badge.danger { background: color-mix(in srgb, var(--color-danger) 12%, transparent); color: var(--color-danger); }
.gv-badge.info { background: var(--color-primary-bg); color: var(--color-primary); }
.gv-badge.muted { background: var(--color-bg-layout); color: var(--color-text-tertiary); }
.gv-tag { display: inline-block; margin: 0 4px 3px 0; padding: 1px 6px; border-radius: var(--radius-sm); background: var(--color-bg-layout); color: var(--color-text-secondary); font-size: 11px; line-height: 18px; }
.gv-tag b { color: var(--color-text); font-weight: 600; }
.gv-diff-cell { display: flex; align-items: baseline; gap: 5px; flex-wrap: wrap; line-height: 1.45; }
.gv-diff-before { color: var(--color-text-tertiary); text-decoration: line-through; text-decoration-color: rgba(143,149,158,.55); }
.gv-diff-arrow { color: var(--color-text-tertiary); font-size: 12px; }
.gv-diff-after { color: var(--color-text); font-weight: 500; }
.gv-expand-row > td { background: var(--color-bg-layout) !important; padding: 12px 16px; }
.gv-expand-box { background: var(--color-bg); border: 1px solid var(--color-border-light); border-radius: var(--radius); padding: 10px 12px; }
.gv-expand-title { font-size: var(--font-size-aux); color: var(--color-text-secondary); font-weight: 600; margin-bottom: 6px; }
.gv-expand-line { display: flex; align-items: baseline; gap: 6px; flex-wrap: wrap; font-size: var(--font-size-sm); margin-bottom: 4px; line-height: 1.5; }
.gv-expand-line:last-child { margin-bottom: 0; }
.gv-expand-label { flex: none; min-width: 52px; color: var(--color-text-secondary); font-size: var(--font-size-aux); }
.gv-expand-attrs { margin-top: 4px; padding-top: 4px; border-top: 1px dashed var(--color-border-light); }

/* 配置 */
.gv-config-card { background: var(--color-bg); border: 1px solid var(--color-border-light); border-radius: var(--radius-lg); padding: 14px 16px; box-shadow: var(--shadow-card); }
.gv-card-head h3 { margin: 0 0 3px; font-size: var(--font-size-section); font-weight: 600; color: var(--color-text); }
.gv-card-head p { margin: 0 0 10px; font-size: var(--font-size-aux); color: var(--color-text-tertiary); }
.gv-radio-list { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
.gv-radio, .gv-dim { display: flex; align-items: flex-start; gap: 8px; border: 1px solid var(--color-border-light); border-radius: var(--radius); padding: 10px 11px; cursor: pointer; background: var(--color-bg); transition: border-color .15s, background .15s; }
.gv-radio:hover, .gv-dim:hover { border-color: var(--color-border); }
.gv-radio.active, .gv-dim.active { border-color: var(--color-primary); background: var(--color-primary-bg); }
.gv-radio.disabled { opacity: .55; cursor: not-allowed; }
.gv-radio input, .gv-dim input { margin: 2px 0 0; accent-color: var(--color-primary); flex: none; }
.gv-radio b, .gv-dim b { display: block; font-size: var(--font-size-body); font-weight: 600; color: var(--color-text); line-height: 1.45; }
.gv-radio span, .gv-dim span { display: block; font-size: var(--font-size-aux); color: var(--color-text-tertiary); line-height: 1.5; margin-top: 2px; }
.gv-dim-list { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
.gv-fold-head { display: flex; width: 100%; align-items: center; justify-content: space-between; border: none; background: transparent; padding: 0; cursor: pointer; font-family: var(--font-family); text-align: left; }
.gv-fold-head h3 { margin: 0 0 3px; font-size: var(--font-size-section); font-weight: 600; color: var(--color-text); }
.gv-fold-head p { margin: 0; font-size: var(--font-size-aux); color: var(--color-text-tertiary); }
.gv-fold-toggle { color: var(--color-primary); font-size: var(--font-size-sm); }
.gv-advanced { display: flex; flex-wrap: wrap; gap: 16px; align-items: flex-end; margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--color-border-light); }
.gv-field { display: flex; flex-direction: column; gap: 5px; font-size: var(--font-size-aux); color: var(--color-text-secondary); }
.gv-field-wide { flex: 1; min-width: 260px; }
.gv-field-wide input.gv-input { width: 100%; }
.gv-field-inline { display: flex; align-items: center; gap: 5px; }
.gv-field-inline em { font-style: normal; color: var(--color-text-secondary); font-size: var(--font-size-sm); }
.gv-field-check .gv-field-inline { min-height: 34px; }
.gv-field-check input[type="checkbox"] { accent-color: var(--color-primary); }
.gv-config-foot { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; padding: 2px 2px 4px; }
.gv-hint { font-size: var(--font-size-aux); color: var(--color-text-tertiary); }

/* 报告 */
.gv-report-layout { display: grid; grid-template-columns: 250px minmax(0, 1fr); gap: 12px; align-items: start; }
.gv-report-history { background: var(--color-bg); border: 1px solid var(--color-border-light); border-radius: var(--radius-lg); padding: 12px 10px; box-shadow: var(--shadow-card); position: sticky; top: 0; }
.gv-history-head { font-size: var(--font-size-aux); font-weight: 600; color: var(--color-text-secondary); padding: 0 6px 8px; }
.gv-history-list { display: flex; flex-direction: column; gap: 6px; max-height: 68vh; overflow-y: auto; padding-right: 2px; }
.gv-history-item { appearance: none; text-align: left; width: 100%; border: 1px solid transparent; border-radius: var(--radius); padding: 8px 8px; background: transparent; cursor: pointer; font-family: var(--font-family); }
.gv-history-item:hover { background: var(--color-bg-layout); }
.gv-history-item.active { background: var(--color-primary-bg); border-color: rgba(51,112,255,.25); }
.gv-history-top { display: flex; align-items: center; justify-content: space-between; gap: 6px; margin-bottom: 3px; }
.gv-history-top b { font-size: var(--font-size-sm); color: var(--color-text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.gv-history-sub { font-size: var(--font-size-aux); color: var(--color-text-tertiary); line-height: 1.5; }
.gv-report-main { background: var(--color-bg); border: 1px solid var(--color-border-light); border-radius: var(--radius-lg); padding: 14px 16px; box-shadow: var(--shadow-card); min-width: 0; display: flex; flex-direction: column; gap: 12px; }
.gv-report-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }
.gv-report-title h3 { margin: 0 0 4px; font-size: var(--font-size-section); font-weight: 650; color: var(--color-text); }
.gv-report-title p { margin: 0; font-size: var(--font-size-aux); color: var(--color-text-tertiary); line-height: 1.55; }
.gv-report-actions { display: flex; gap: 8px; flex-wrap: wrap; }
.gv-danger-btn { color: var(--color-danger) !important; border-color: color-mix(in srgb, var(--color-danger) 30%, var(--color-border)) !important; }
.gv-note { background: var(--color-bg-layout); border-radius: var(--radius); padding: 8px 10px; font-size: var(--font-size-aux); color: var(--color-text-secondary); line-height: 1.55; }
.gv-note.info { background: var(--color-primary-bg); color: var(--color-text-secondary); }
.gv-note.warn { background: color-mix(in srgb, var(--color-warning) 10%, transparent); }
.gv-report-stats { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 8px; }
.gv-stat { border: 1px solid var(--color-border-light); background: var(--color-bg-layout); border-radius: var(--radius); padding: 9px 11px; min-width: 0; }
.gv-stat span { display: block; font-size: var(--font-size-aux); color: var(--color-text-secondary); }
.gv-stat b { display: block; font-size: var(--font-size-lead); font-weight: 650; color: var(--color-text); line-height: 1.35; margin-top: 2px; }
.gv-stat em { display: block; font-style: normal; font-size: var(--font-size-aux); color: var(--color-text-tertiary); margin-top: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.gv-compare-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
.gv-compare-head h4 { margin: 0; font-size: var(--font-size-body); font-weight: 600; color: var(--color-text); }
.gv-filter-chips { display: flex; gap: 6px; flex-wrap: wrap; }
.gv-chip { appearance: none; border: 1px solid var(--color-border-light); background: var(--color-bg); color: var(--color-text-secondary); border-radius: var(--radius-pill); padding: 3px 10px; font-size: var(--font-size-aux); cursor: pointer; font-family: var(--font-family); }
.gv-chip:hover { border-color: var(--color-border); color: var(--color-text); }
.gv-chip.active { border-color: var(--color-primary); background: var(--color-primary-bg); color: var(--color-primary); }
.gv-report-pager { display: flex; justify-content: flex-end; align-items: center; gap: 8px; font-size: var(--font-size-aux); color: var(--color-text-secondary); flex-wrap: wrap; }
.gv-report-logs { border-top: 1px solid var(--color-border-light); padding-top: 10px; }
.gv-report-logs-title { font-size: var(--font-size-aux); font-weight: 600; color: var(--color-text-secondary); margin-bottom: 4px; }
.gv-log-line { display: flex; gap: 10px; font-size: var(--font-size-aux); color: var(--color-text-tertiary); line-height: 1.65; }
.gv-log-line span:first-child { flex: none; font-family: var(--font-mono); }

/* 弹窗 */
.gv-modal-mask { position: fixed; inset: 0; background: rgba(31,35,41,.45); z-index: 180; display: flex; align-items: center; justify-content: center; padding: 20px; }
.gv-modal { background: var(--color-bg); border-radius: 10px; box-shadow: var(--shadow-pop); display: flex; flex-direction: column; max-height: 90vh; overflow: hidden; width: min(720px, 94vw); }
.gv-modal.gv-modal-narrow { width: min(520px, 94vw); }
.gv-modal.gv-modal-wide { width: min(1120px, 96vw); }
.gv-modal-head { padding: 14px 18px; border-bottom: 1px solid var(--color-border-light); display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex: none; }
.gv-modal-head h3 { margin: 0 0 3px; font-size: var(--font-size-section); font-weight: 650; color: var(--color-text); }
.gv-modal-head p { margin: 0; font-size: var(--font-size-aux); color: var(--color-text-tertiary); line-height: 1.5; }
.gv-close { flex: 0 0 auto; width: 28px; height: 28px; border: 0; background: transparent; color: var(--color-text-tertiary); font-size: var(--font-size-page); line-height: 1; cursor: pointer; border-radius: var(--radius); }
.gv-close:hover { background: var(--color-bg-hover); color: var(--color-text); }
.gv-modal-body { padding: 14px 18px; overflow-y: auto; display: flex; flex-direction: column; gap: 12px; flex: 1 1 auto; min-height: 0; overscroll-behavior: contain; }
.gv-modal-body > * { flex-shrink: 0; }
.gv-modal-foot { padding: 12px 18px; border-top: 1px solid var(--color-border-light); display: flex; justify-content: flex-end; align-items: center; gap: 8px; flex: none; }
.gv-confirm-list { display: flex; flex-direction: column; gap: 8px; }
.gv-confirm-list > div { display: grid; grid-template-columns: 76px 1fr; gap: 10px; align-items: baseline; font-size: var(--font-size-sm); }
.gv-confirm-list span { color: var(--color-text-secondary); }
.gv-confirm-list b { color: var(--color-text); font-weight: 500; line-height: 1.55; }
.gv-error { color: var(--color-danger); font-size: var(--font-size-sm); line-height: 1.5; }
.gv-sample-section { border: 1px solid var(--color-border-light); border-radius: var(--radius); overflow: hidden; }
.gv-sample-head { background: var(--color-bg-layout); padding: 9px 12px; }
.gv-sample-head h4 { margin: 0 0 2px; font-size: var(--font-size-sm); font-weight: 600; color: var(--color-text); }
.gv-sample-head span { font-size: var(--font-size-aux); color: var(--color-text-tertiary); }
.gv-sample-list { max-height: none; overflow: visible; }
.gv-sample-row { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 8px 12px; border-top: 1px solid var(--color-border-light); }
.gv-sample-name { min-width: 0; }
.gv-sample-name b { display: block; font-size: var(--font-size-sm); font-weight: 500; color: var(--color-text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.gv-sample-name span { display: block; font-size: var(--font-size-aux); color: var(--color-text-tertiary); margin-top: 2px; }
.gv-sample-actions { display: flex; gap: 6px; flex: none; }
.gv-sample-empty { padding: 4px 0; }

@media (max-width: 980px) {
  .gv-radio-list, .gv-dim-list { grid-template-columns: 1fr; }
  .gv-report-layout { grid-template-columns: 1fr; }
  .gv-report-history { position: static; }
  .gv-history-list { max-height: 180px; }
  .gv-report-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .gv-input-search { width: 220px; }
}
</style>