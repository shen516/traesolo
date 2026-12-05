<template>
  <div class="jingcai-lq-trade-page">
    <div class="page-head card">
      <div class="page-head-main">
        <h1 class="page-title">体育竞彩篮球列表</h1>
        <p class="page-sub">
          采集自 trade.500.com/jclq 全玩法（单关/混合过关/胜负/让分胜负/大小分/胜分差），
          赛果以全场比赛结果为准（包含加时赛），仅供分析研究，不构成投注建议。
        </p>
      </div>
      <div class="page-head-actions">
        <button
          v-if="canManage"
          class="btn btn-outline"
          :disabled="busyAction"
          @click="doHistory"
        >{{ busyAction === 'history' ? '回补中...' : '历史回补' }}</button>
        <button
          class="btn btn-outline"
          :disabled="busyAction"
          @click="openSummary"
        >汇总报表</button>
        <button
          class="btn btn-outline"
          :disabled="busyAction"
          @click="openSpChanges"
        >SP异动</button>
        <button
          class="btn btn-outline"
          :disabled="busyAction"
          @click="doExport"
        >导出CSV</button>
        <button
          v-if="canRefresh"
          class="btn btn-outline"
          :disabled="refreshing"
          @click="refresh"
        >{{ refreshing ? '刷新中...' : '立即刷新' }}</button>
      </div>
    </div>

    <!-- 玩法 tab -->
    <div class="play-tabs card">
      <button
        v-for="t in playTabs"
        :key="t.key"
        class="play-tab"
        :class="{ active: play === t.key }"
        @click="switchPlay(t.key)"
      >{{ t.label }}</button>
    </div>

    <!-- 筛选栏 -->
    <div class="filter-bar card">
      <div class="filter-section">
        <span class="filter-label">销售日</span>
        <select :value="selectedDate" class="filter-select" @change="onDateChange">
          <option value="">全部</option>
          <option v-for="d in dates" :key="d" :value="d">{{ d }}</option>
        </select>
      </div>
      <div class="filter-section">
        <span class="filter-label">联赛</span>
        <input
          v-model="leagueKeyword"
          class="search-input"
          placeholder="输入联赛名称"
          @keyup.enter="onFilterChange"
        />
      </div>
      <button class="btn btn-sm btn-primary" @click="onFilterChange">查询</button>
      <span class="result-hint">共 <b>{{ matches.length }}</b> 场</span>
    </div>

    <StateBlock v-if="loading" type="loading" text="数据加载中..." />
    <StateBlock v-else-if="errorMsg" type="error" :text="errorMsg" retry-text="重新加载" @retry="loadData" />
    <StateBlock v-else-if="!matches.length" type="empty" :text="`暂无${currentTab.label}数据`">
      <div class="state-extra">
        可点击「立即刷新」，或到定时任务页启用「体育竞彩篮球采集」
      </div>
    </StateBlock>

    <div v-else class="table-card card">
      <div class="table-wrap">
        <table class="trade-table">
          <thead>
            <tr>
              <th class="col-no">场次</th>
              <th class="col-league">赛事</th>
              <th class="col-team">主队</th>
              <th class="col-score">让分</th>
              <th class="col-team">客队</th>
              <th class="col-preset">预设总分</th>
              <th class="col-time">开赛</th>
              <th class="col-status">状态</th>
              <th class="col-play">玩法选项 SP（仅供分析）</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="m in matches" :key="m.process_id">
              <td class="col-no">{{ m.match_num || '-' }}</td>
              <td class="col-league">
                <span class="league-badge">{{ m.league_name || '-' }}</span>
              </td>
              <td class="col-team">{{ m.home_name || '-' }}</td>
              <td class="col-score" :class="handicapClass(m.handicap)">{{ handicapText(m.handicap) }}</td>
              <td class="col-team">{{ m.away_name || '-' }}</td>
              <td class="col-preset">{{ presetTotalText(m) }}</td>
              <td class="col-time">{{ kickoffText(m) }}</td>
              <td class="col-status">
                <span class="sale-badge" :class="'sale-' + (m.sale_status || 'open')">
                  {{ m.sale_status_label || '在售' }}
                </span>
                <span v-if="countdownText(m)" class="countdown">{{ countdownText(m) }}</span>
              </td>
              <td class="col-play">
                <div class="odds-groups">
                  <div v-for="grp in playGroups(m)" :key="grp.play" class="odds-group">
                    <span class="odds-group-label">{{ grp.label }}</span>
                    <div class="odds-btns">
                      <div v-for="opt in grp.options" :key="opt.value" class="odds-btn">
                        <span class="opt-label">{{ opt.label }}</span>
                        <span class="opt-sp">{{ fmtOdds(opt.sp) }}</span>
                      </div>
                    </div>
                  </div>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="page-footnote">仅供学习研究与数据分析，不构成投注建议，请勿用于任何赌博行为。</div>

    <!-- SP 异动弹窗 -->
    <div v-if="spOpen" class="modal-mask" @click.self="spOpen = false">
      <div class="modal-panel">
        <div class="modal-head">
          <h3>SP 异动监测</h3>
          <button class="modal-close" @click="spOpen = false">×</button>
        </div>
        <div class="modal-body">
          <div class="modal-filters">
            <label class="checkbox">
              <input v-model="spOnlyAlert" type="checkbox" @change="loadSpChanges" /> 只看告警（|涨跌幅| ≥ {{ spThreshold * 100 }}%）
            </label>
            <span v-if="spCount" class="modal-count">共 {{ spCount }} 条</span>
          </div>
          <div v-if="spLoading" class="modal-empty">加载中...</div>
          <div v-else-if="!spChanges.length" class="modal-empty">暂无 SP 异动记录（轮询触发后自动记录）</div>
          <table v-else class="sp-table">
            <thead>
              <tr>
                <th>场次</th><th>玩法</th><th>选项</th><th>原SP</th><th>新SP</th><th>涨跌</th><th>时间</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="c in spChanges" :key="c.id">
                <td class="sp-match">
                  <span class="sp-num">{{ c.match_num || '-' }}</span>
                  <span class="sp-teams">{{ c.home_name }} vs {{ c.away_name }}</span>
                </td>
                <td>{{ PLAY_NAMES[c.play] || c.play }}</td>
                <td>{{ optionLabel(c.play, c.option) }}</td>
                <td>{{ fmtOdds(c.old_sp) }}</td>
                <td>{{ fmtOdds(c.new_sp) }}</td>
                <td>
                  <span class="sp-pct" :class="c.alert ? 'sp-alert' : (c.change_pct >= 0 ? 'up' : 'down')">
                    {{ pctText(c.change_pct) }}
                  </span>
                  <span v-if="c.alert" class="sp-alert-tag">告警</span>
                </td>
                <td class="sp-time">{{ c.detected_at }}</td>
              </tr>
            </tbody>
          </table>
          <div class="modal-footnote">仅供分析研究，不构成投注建议。</div>
        </div>
      </div>
    </div>

    <!-- 汇总报表弹窗 -->
    <div v-if="summaryOpen" class="modal-mask" @click.self="summaryOpen = false">
      <div class="modal-panel">
        <div class="modal-head">
          <h3>汇总报表 · {{ summary?.process_date || '—' }}</h3>
          <button class="modal-close" @click="summaryOpen = false">×</button>
        </div>
        <div class="modal-body">
          <div v-if="summaryLoading" class="modal-empty">加载中...</div>
          <div v-else-if="!summary" class="modal-empty">暂无数据</div>
          <template v-else>
            <div class="summary-grid">
              <div class="summary-item">
                <span class="summary-num">{{ summary.total_matches }}</span>
                <span class="summary-label">总场次</span>
              </div>
              <div class="summary-item">
                <span class="summary-num">{{ summary.ended_matches }}</span>
                <span class="summary-label">已开赛/完赛</span>
              </div>
              <div class="summary-item">
                <span class="summary-num">{{ summary.ended_with_result }}</span>
                <span class="summary-label">有赛果</span>
              </div>
              <div class="summary-item">
                <span class="summary-num">
                  {{ summary.result_coverage != null ? (summary.result_coverage * 100).toFixed(1) + '%' : '-' }}
                </span>
                <span class="summary-label">赛果覆盖率</span>
              </div>
              <div class="summary-item">
                <span class="summary-num">{{ summary.kdg_matches }}</span>
                <span class="summary-label">可单关</span>
              </div>
              <div class="summary-item">
                <span class="summary-num">{{ summary.avg_handicap ?? '-' }}</span>
                <span class="summary-label">平均让分</span>
              </div>
            </div>

            <div class="summary-section">
              <h4>按玩法覆盖</h4>
              <div class="summary-rows">
                <div v-for="(cnt, pk) in summary.play_coverage" :key="pk" class="summary-row">
                  <span class="summary-key">{{ PLAY_NAMES[pk] || pk }}</span>
                  <span class="summary-bar-wrap"><span class="summary-bar" :style="{ width: barWidth(cnt, summary.total_matches) }"></span></span>
                  <span class="summary-val">{{ cnt }} 场</span>
                </div>
              </div>
            </div>

            <div class="summary-section">
              <h4>按销售状态</h4>
              <div class="summary-rows">
                <div v-for="(cnt, st) in summary.by_status" :key="st" class="summary-row">
                  <span class="summary-key">{{ st }}</span>
                  <span class="summary-bar-wrap"><span class="summary-bar" :style="{ width: barWidth(cnt, summary.total_matches) }"></span></span>
                  <span class="summary-val">{{ cnt }} 场</span>
                </div>
              </div>
            </div>

            <div v-if="summary.by_league?.length" class="summary-section">
              <h4>按联赛（Top 8）</h4>
              <div class="summary-rows">
                <div v-for="(item, i) in summary.by_league.slice(0, 8)" :key="i" class="summary-row">
                  <span class="summary-key">{{ item[0] }}</span>
                  <span class="summary-bar-wrap"><span class="summary-bar" :style="{ width: barWidth(item[1], summary.total_matches) }"></span></span>
                  <span class="summary-val">{{ item[1] }} 场</span>
                </div>
              </div>
            </div>
            <div class="modal-footnote">仅供分析研究，不构成投注建议。</div>
          </template>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { jingcaiLqTradeApi } from '@/api'
import { hasAnyPermission } from '@/utils/permissions'
import { fmtOdds, formatHandicap } from '@/utils/matchMeta'
import StateBlock from '@/components/common/StateBlock.vue'

const route = useRoute()
const router = useRouter()

// 玩法 tab（路由 /jingcai-lq-trade/:play）
const playTabs = [
  { key: 'dg', label: '单关' },
  { key: 'hhgg', label: '混合过关' },
  { key: 'sf', label: '胜负' },
  { key: 'rfsf', label: '让分胜负' },
  { key: 'dxf', label: '大小分' },
  { key: 'sfc', label: '胜分差' },
]

const PLAY_NAMES = { sf: '胜负', rfsf: '让分胜负', dxf: '大小分', sfc: '胜分差' }
const FULL_PLAYS = ['sf', 'rfsf', 'dxf', 'sfc']

// 与后端 PLAY_OPTION_ORDER 保持一致（sfc 键为零填充字符串：11~16 客胜、01~06 主胜）
const PLAY_OPTION_ORDER = {
  sf: ['2', '1'],
  rfsf: ['2', '1'],
  dxf: ['1', '2'],
  sfc: ['11', '12', '13', '14', '15', '16', '01', '02', '03', '04', '05', '06'],
}

const SFC_LABELS = {
  '11': '客胜1-5', '12': '客胜6-10', '13': '客胜11-15', '14': '客胜16-20', '15': '客胜21-25', '16': '客胜26+',
  '01': '主胜1-5', '02': '主胜6-10', '03': '主胜11-15', '04': '主胜16-20', '05': '主胜21-25', '06': '主胜26+',
}

const play = ref(route.params.play || 'dg')
const matches = ref([])
const dates = ref([])
const selectedDate = ref('')
const leagueKeyword = ref('')
const loading = ref(false)
const refreshing = ref(false)
const errorMsg = ref('')

const canRefresh = computed(() =>
  hasAnyPermission('jingcai:manage', 'schedule:manage')
)
const canManage = computed(() =>
  hasAnyPermission('jingcai:manage')
)
const currentTab = computed(() =>
  playTabs.find((t) => t.key === play.value) || playTabs[0]
)

watch(
  () => route.params.play,
  (p) => {
    if (p && p !== play.value) {
      play.value = p
      loadData()
    }
  }
)

function switchPlay(key) {
  if (key === play.value) return
  router.push({ path: `/jingcai-lq-trade/${key}` })
}

function optionLabel(p, v) {
  if (p === 'sf' || p === 'rfsf') {
    if (v === '1') return '主胜'
    if (v === '2') return '主负'
    return v
  }
  if (p === 'dxf') {
    if (v === '1') return '大'
    if (v === '2') return '小'
    return v
  }
  if (p === 'sfc') return SFC_LABELS[v] || v
  return v
}

function activePlays(m) {
  if (play.value === 'dg') {
    // 单关 tab：仅展示该场 subactive 中标记可单关（dg=true）的玩法组
    return FULL_PLAYS.filter((p) => m.subactive?.[p]?.dg === true)
  }
  if (play.value === 'hhgg') return FULL_PLAYS
  return [play.value]
}

function playGroups(m) {
  const groups = []
  for (const p of activePlays(m)) {
    const odds = m.odds?.[p]
    if (!odds) continue
    const order = PLAY_OPTION_ORDER[p] || Object.keys(odds)
    const options = order
      .filter((v) => odds[v] != null)
      .map((v) => ({ value: v, label: optionLabel(p, v), sp: odds[v] }))
    if (!options.length) continue
    if (p === 'sfc') {
      // 胜分差 12 选项：客胜组 / 主胜组分两行展示
      const away = options.filter((o) => o.value.startsWith('1'))
      const home = options.filter((o) => o.value.startsWith('0'))
      if (away.length) groups.push({ play: 'sfc-away', label: '胜分差·客胜', options: away })
      if (home.length) groups.push({ play: 'sfc-home', label: '胜分差·主胜', options: home })
    } else {
      groups.push({ play: p, label: PLAY_NAMES[p] || p, options })
    }
  }
  return groups
}

function handicapText(hc) {
  const t = formatHandicap(hc)
  return t == null || t === '' ? '-' : t
}

function handicapClass(hc) {
  const n = Number(hc)
  if (hc == null || hc === '' || !Number.isFinite(n) || n === 0) return ''
  // 与足球让球颜色规则一致：负（主让）绿、正（客让）红
  return n < 0 ? 'handicap-home' : 'handicap-away'
}

function presetTotalText(m) {
  const v = m.preset_total ?? m.odds?.preset_total
  if (v == null || v === '') return '-'
  return String(v)
}

function kickoffText(m) {
  if (!m.match_date) return m.match_time || '-'
  const md = String(m.match_date).slice(5)
  return m.match_time ? `${md} ${m.match_time}` : md
}

async function loadData(silent = false) {
  if (!silent) {
    loading.value = true
  }
  errorMsg.value = ''
  try {
    const params = { play: play.value }
    if (selectedDate.value) params.process_date = selectedDate.value
    if (leagueKeyword.value) params.league_name = leagueKeyword.value
    const res = await jingcaiLqTradeApi.getMatches(params)
    matches.value = res.matches || []
    dates.value = res.dates || []
  } catch (e) {
    if (!silent) errorMsg.value = e?.message || '加载失败'
  } finally {
    if (!silent) loading.value = false
  }
}

// ===== 销售时序倒计时 + 静默轮询 =====

const POLL_INTERVAL = 60_000 // 60 秒静默轮询列表
const nowTick = ref(Date.now())
let pollTimer = null

// 每 30 秒刷新一次倒计时（不重新请求数据）
const tickTimer = setInterval(() => {
  nowTick.value = Date.now()
}, 30_000)

function countdownText(m) {
  if (!m || m.closed) return ''
  // 读取 nowTick 以建立响应式依赖，使倒计时每 30 秒重算（Vue 在渲染时收集依赖）
  void nowTick.value
  const sec = m.remaining_seconds
  if (sec == null || sec <= 0) return ''
  const h = Math.floor(sec / 3600)
  const min = Math.floor((sec % 3600) / 60)
  const s = sec % 60
  const pad = (n) => String(n).padStart(2, '0')
  if (h > 0) return `${h}:${pad(min)}:${pad(s)}`
  return `${min}:${pad(s)}`
}

function startPolling() {
  stopPolling()
  pollTimer = setInterval(() => {
    // 静默轮询：有场次处于「在售/临场」时拉取最新 SP
    if (matches.value.some((m) => !m.closed && m.sale_status !== 'ended')) {
      loadData(true)
    }
  }, POLL_INTERVAL)
}

function stopPolling() {
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

async function refresh() {
  refreshing.value = true
  errorMsg.value = ''
  try {
    await jingcaiLqTradeApi.refresh({ days_ahead: 1 })
    await loadData()
  } catch (e) {
    errorMsg.value = e?.message || '刷新失败'
  } finally {
    refreshing.value = false
  }
}

// ===== 历史回补 / 导出 / 报表 / SP 异动 =====

const busyAction = ref('')

function pctText(pct) {
  if (pct == null) return '-'
  const v = (pct * 100).toFixed(2)
  return `${v > 0 ? '+' : ''}${v}%`
}

function barWidth(val, total) {
  if (!total) return '0%'
  return `${Math.min(100, Math.round((val / total) * 100))}%`
}

async function doHistory() {
  busyAction.value = 'history'
  try {
    const res = await jingcaiLqTradeApi.history({ days_back: 7 })
    alert(`历史回补完成：新增 ${res?.saved_count ?? 0} 场，更新 ${res?.updated_count ?? 0} 场（${res?.days_back ?? 7} 天）`)
    await loadData()
  } catch (e) {
    alert('历史回补失败：' + (e?.message || '未知错误'))
  } finally {
    busyAction.value = ''
  }
}

async function doExport() {
  busyAction.value = 'export'
  try {
    const params = { play: play.value }
    if (selectedDate.value) params.process_date = selectedDate.value
    // http.js 拦截器已把响应归一化为 response.data；blob 响应时 response.data 即 Blob 本身，
    // 因此这里直接使用返回值，不要再 .data 解包（否则得到 undefined → 导出空文件）。
    const blob = await jingcaiLqTradeApi.exportCsv(params)
    if (!blob || blob.size === 0) {
      alert('没有可导出的数据' + (selectedDate.value ? `（${selectedDate.value}）` : ''))
      return
    }
    const url = window.URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `jingcai_lq_trade_${selectedDate.value || 'latest'}.csv`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    window.URL.revokeObjectURL(url)
    alert(`导出成功：${a.download}（${blob.size} 字节）`)
  } catch (e) {
    alert('导出失败：' + (e?.message || '未知错误'))
  } finally {
    busyAction.value = ''
  }
}

// 汇总报表
const summaryOpen = ref(false)
const summaryLoading = ref(false)
const summary = ref(null)

async function openSummary() {
  summaryOpen.value = true
  summaryLoading.value = true
  summary.value = null
  try {
    const params = {}
    if (selectedDate.value) params.process_date = selectedDate.value
    summary.value = await jingcaiLqTradeApi.getSummary(params)
  } catch (e) {
    alert('汇总加载失败：' + (e?.message || '未知错误'))
  } finally {
    summaryLoading.value = false
  }
}

// SP 异动
const spOpen = ref(false)
const spLoading = ref(false)
const spChanges = ref([])
const spCount = ref(0)
const spThreshold = ref(0.2)
const spOnlyAlert = ref(false)

async function loadSpChanges() {
  spLoading.value = true
  try {
    const params = { play: play.value, limit: 100 }
    if (spOnlyAlert.value) params.only_alert = true
    const res = await jingcaiLqTradeApi.getSpChanges(params)
    spChanges.value = res?.changes || []
    spCount.value = res?.count || 0
    spThreshold.value = res?.threshold ?? 0.2
  } catch (e) {
    alert('SP 异动加载失败：' + (e?.message || '未知错误'))
  } finally {
    spLoading.value = false
  }
}

function openSpChanges() {
  spOpen.value = true
  loadSpChanges()
}

function onDateChange(e) {
  selectedDate.value = e.target.value
  loadData()
}

function onFilterChange() {
  loadData()
}

onMounted(() => {
  loadData()
  startPolling()
})

onUnmounted(() => {
  stopPolling()
  clearInterval(tickTimer)
})
</script>

<style scoped>
.play-tabs {
  display: flex;
  gap: 4px;
  padding: 8px 12px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}
.play-tab {
  border: 1px solid transparent;
  background: transparent;
  color: var(--text-secondary, #666);
  padding: 6px 16px;
  border-radius: 6px;
  cursor: pointer;
  font-size: 14px;
  transition: all 0.2s;
}
.play-tab:hover {
  background: rgba(0, 0, 0, 0.05);
}
.play-tab.active {
  background: var(--primary, #137aac);
  color: #fff;
}
.filter-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}
.filter-section {
  display: flex;
  align-items: center;
  gap: 8px;
}
.filter-label {
  font-size: 13px;
  color: var(--text-secondary, #666);
}
.filter-select,
.search-input {
  padding: 6px 10px;
  border: 1px solid var(--border-color, #ddd);
  border-radius: 6px;
  font-size: 13px;
}
.result-hint {
  font-size: 13px;
  color: var(--text-secondary, #666);
}
.table-card {
  overflow: hidden;
}
.table-wrap {
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
}
.trade-table {
  width: 100%;
  max-width: 100%;
  border-collapse: collapse;
  font-size: 13px;
  table-layout: fixed;
}
.trade-table th,
.trade-table td {
  padding: 8px 6px;
  border-bottom: 1px solid var(--border-color, #eee);
  text-align: center;
  vertical-align: middle;
}
.trade-table th {
  background: var(--bg-secondary, #f7f8fa);
  color: var(--text-secondary, #666);
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
/* 列宽分配：固定 table-layout 后按比例约束 */
.col-no { width: 5%; }
.col-league { width: 8%; }
.col-team {
  width: 10%;
  white-space: normal;
  word-break: break-word;
}
.col-score { width: 5%; }
.col-preset { width: 6%; white-space: nowrap; }
.col-time { width: 8%; white-space: nowrap; }
.col-status { width: 8%; white-space: nowrap; }
.col-play {
  width: 42%;
  text-align: left;
  white-space: normal;
  word-break: break-word;
}
.league-badge {
  display: inline-block;
  background: #137aac;
  color: #fff;
  padding: 2px 6px;
  border-radius: 4px;
  font-size: 12px;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
/* 让分：负（主让）绿 / 正（客让）红 */
.handicap-home { color: #0f8a56; }
.handicap-away { color: #c62828; }
/* 预设总分：灰色展示 */
.col-preset { color: #8a8a8a; font-family: 'Consolas', 'Menlo', monospace; }

/* 销售状态徽标 */
.sale-badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 12px;
  line-height: 1.4;
}
.sale-open { background: #e6f7ef; color: #0f8a56; }
.sale-closing { background: #fff7e6; color: #c47b00; }
.sale-closed { background: #fdecec; color: #c0392b; }
.sale-started { background: #eef2f7; color: #5a6b82; }
.sale-ended { background: #f0f0f0; color: #8a8a8a; }
.countdown {
  display: block;
  margin-top: 4px;
  font-size: 12px;
  color: #c47b00;
  font-variant-numeric: tabular-nums;
}

/* SP 选项展示（纯数据展示，无选号交互） */
.odds-groups {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.odds-group {
  display: flex;
  align-items: flex-start;
  gap: 4px;
  flex-wrap: wrap;
}
.odds-group-label {
  flex: 0 0 auto;
  font-size: 11px;
  color: #999;
  padding: 4px 2px;
  text-align: right;
  white-space: nowrap;
}
.odds-btns {
  display: flex;
  flex-wrap: wrap;
  gap: 3px;
  flex: 1;
  min-width: 0;
}
.odds-btn {
  display: inline-flex;
  flex-direction: column;
  align-items: center;
  min-width: 38px;
  padding: 2px 5px;
  border: 1px solid #e0e0e0;
  border-radius: 4px;
  background: #fff;
  font-size: 11px;
  line-height: 1.25;
}
.odds-btn .opt-sp {
  color: #137aac;
  font-family: 'Consolas', 'Menlo', monospace;
}

.page-footnote {
  margin-top: 12px;
  font-size: 12px;
  color: #b71c1c;
}

/* 弹窗 / SP 异动 / 汇总 */
.modal-mask {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.45);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
}
.modal-panel {
  background: #fff;
  border-radius: 10px;
  width: 720px;
  max-width: 92vw;
  max-height: 84vh;
  display: flex;
  flex-direction: column;
  box-shadow: 0 8px 30px rgba(0, 0, 0, 0.18);
}
.modal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 18px;
  border-bottom: 1px solid var(--border-color, #eee);
}
.modal-head h3 {
  margin: 0;
  font-size: 16px;
}
.modal-close {
  border: none;
  background: transparent;
  font-size: 20px;
  cursor: pointer;
  color: #999;
  line-height: 1;
}
.modal-body {
  padding: 14px 18px;
  overflow-y: auto;
}
.modal-empty {
  padding: 40px 0;
  text-align: center;
  color: #999;
  font-size: 13px;
}
.modal-filters {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-bottom: 10px;
  font-size: 13px;
}
.checkbox {
  display: flex;
  align-items: center;
  gap: 4px;
  cursor: pointer;
}
.modal-count {
  color: var(--text-secondary, #666);
}
.modal-footnote {
  margin-top: 12px;
  font-size: 12px;
  color: #b71c1c;
}

/* SP 异动表 */
.sp-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}
.sp-table th,
.sp-table td {
  padding: 6px 8px;
  border-bottom: 1px solid var(--border-color, #f0f0f0);
  text-align: left;
  white-space: nowrap;
}
.sp-table th {
  background: var(--bg-secondary, #f7f8fa);
  color: var(--text-secondary, #666);
}
.sp-match {
  display: flex;
  flex-direction: column;
}
.sp-num {
  font-size: 11px;
  color: #999;
}
.sp-teams {
  font-weight: 500;
}
.sp-pct {
  font-family: 'Consolas', 'Menlo', monospace;
}
.sp-pct.up { color: #c62828; }
.sp-pct.down { color: #0f8a56; }
.sp-pct.sp-alert {
  color: #fff;
  background: #c62828;
  padding: 1px 6px;
  border-radius: 4px;
}
.sp-alert-tag {
  margin-left: 4px;
  background: #c62828;
  color: #fff;
  font-size: 10px;
  padding: 1px 4px;
  border-radius: 3px;
}
.sp-time {
  color: #999;
  font-size: 11px;
}

/* 汇总 */
.summary-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
  margin-bottom: 16px;
}
.summary-item {
  background: var(--bg-secondary, #f7f8fa);
  border-radius: 8px;
  padding: 12px;
  text-align: center;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.summary-num {
  font-size: 20px;
  font-weight: 700;
  color: #137aac;
  font-family: 'Consolas', 'Menlo', monospace;
}
.summary-label {
  font-size: 12px;
  color: var(--text-secondary, #666);
}
.summary-section {
  margin-bottom: 14px;
}
.summary-section h4 {
  margin: 0 0 8px 0;
  font-size: 13px;
  color: var(--text-secondary, #666);
}
.summary-rows {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.summary-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
}
.summary-key {
  flex: 0 0 90px;
  color: #333;
}
.summary-bar-wrap {
  flex: 1;
  height: 10px;
  background: var(--bg-secondary, #f0f2f5);
  border-radius: 5px;
  overflow: hidden;
}
.summary-bar {
  display: block;
  height: 100%;
  background: #137aac;
  border-radius: 5px;
}
.summary-val {
  flex: 0 0 56px;
  text-align: right;
  color: var(--text-secondary, #666);
}
</style>
