<template>
  <div class="jclq-prediction-page">
    <div class="page-head card">
      <div class="page-head-main">
        <h1 class="page-title">体育竞彩篮球预测</h1>
        <p class="page-sub">
          市场赔率反推（Shin 去水）+ 历史赛果校准，输出全玩法概率与建议方向（概率最大项）。
          仅供分析研究，不构成投注建议。
        </p>
      </div>
      <div class="page-head-actions">
        <button
          v-if="canManage"
          class="btn btn-outline"
          :disabled="busyAction"
          @click="doCalculate"
        >{{ busyAction === 'calculate' ? '计算中...' : '手动计算' }}</button>
        <button
          class="btn btn-outline"
          :disabled="busyAction"
          @click="openSummary"
        >汇总报表</button>
        <button
          class="btn btn-outline"
          :disabled="busyAction"
          @click="openBacktest"
        >命中率回测</button>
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
      <span class="model-version">v{{ modelVersion }} · {{ methodLabel }}</span>
    </div>

    <StateBlock v-if="loading" type="loading" text="数据加载中..." />
    <StateBlock v-else-if="errorMsg" type="error" :text="errorMsg" retry-text="重新加载" @retry="loadData" />
    <StateBlock v-else-if="!matches.length" type="empty" :text="`暂无${currentTab.label}预测`">
      <div class="state-extra">
        可点击「手动计算」，或到定时任务页启用相关任务后由调度自动计算
      </div>
    </StateBlock>

    <div v-else class="table-card card">
      <div class="table-wrap">
        <table class="pred-table">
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
              <th class="col-prob">概率/建议（仅供分析）</th>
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
                <span class="sale-badge" :class="m.is_end ? 'sale-ended' : 'sale-open'">
                  {{ m.is_end ? '已完赛' : '未赛' }}
                </span>
              </td>
              <td class="col-prob">
                <div class="prob-groups">
                  <div v-for="grp in probGroups(m)" :key="grp.play" class="prob-group">
                    <span class="prob-group-label">{{ grp.label }}</span>
                    <div class="prob-items">
                      <div v-for="opt in grp.options" :key="opt.key" class="prob-item" :class="{ pick: opt.pick }">
                        <span class="prob-label">{{ opt.label }}</span>
                        <span class="prob-val">{{ pct(opt.prob) }}</span>
                        <span v-if="opt.pick" class="prob-pick">建议</span>
                      </div>
                    </div>
                  </div>
                </div>
                <div v-if="m.sample_size" class="calib-note">
                  校准 n={{ m.sample_size }}{{ m.calibration_note ? ' · ' + m.calibration_note : '' }}
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="page-footnote">仅供学习研究与数据分析，不构成投注建议，请勿用于任何赌博行为。</div>

    <!-- 汇总报表弹窗 -->
    <div v-if="summaryOpen" class="modal-mask" @click.self="summaryOpen = false">
      <div class="modal-panel">
        <div class="modal-head">
          <h3>预测汇总 · {{ summary?.process_date || '—' }}</h3>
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
                <span class="summary-label">已完赛</span>
              </div>
              <div class="summary-item">
                <span class="summary-num">{{ summary.calibrated_matches }}</span>
                <span class="summary-label">已校准</span>
              </div>
              <div class="summary-item">
                <span class="summary-num">{{ summary.avg_confidence != null ? pct(summary.avg_confidence) : '-' }}</span>
                <span class="summary-label">平均置信度</span>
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
            <div class="modal-footnote">模型 v{{ summary.model_version }} · 仅供分析研究，不构成投注建议。</div>
          </template>
        </div>
      </div>
    </div>

    <!-- 命中率回测弹窗 -->
    <div v-if="btOpen" class="modal-mask" @click.self="btOpen = false">
      <div class="modal-panel bt-panel">
        <div class="modal-head">
          <h3>命中率回测 · {{ PLAY_NAMES[btPlay] || btPlay }}</h3>
          <button class="modal-close" @click="btOpen = false">×</button>
        </div>
        <div class="modal-body">
          <div class="modal-filters">
            <span class="filter-label">玩法</span>
            <select v-model="btPlay" class="filter-select" @change="loadBacktest">
              <option v-for="pk in fullPlays" :key="pk" :value="pk">{{ PLAY_NAMES[pk] }}</option>
            </select>
            <span class="filter-label">天数</span>
            <select v-model="btDays" class="filter-select" @change="loadBacktest">
              <option v-for="d in [3, 7, 14, 30, 90, 180]" :key="d" :value="d">{{ d }} 天</option>
            </select>
            <span class="filter-label">最小样本</span>
            <select v-model="btMinSample" class="filter-select" @change="loadBacktest">
              <option v-for="n in [1, 5, 10, 20, 30]" :key="n" :value="n">{{ n }}</option>
            </select>
          </div>
          <div v-if="btLoading" class="modal-empty">加载中...</div>
          <div v-else-if="!bt" class="modal-empty">暂无数据</div>
          <template v-else>
            <div class="bt-grid">
              <div class="summary-item">
                <span class="summary-num">{{ bt.total }}</span>
                <span class="summary-label">总样本</span>
              </div>
              <div class="summary-item">
                <span class="summary-num">{{ bt.valid }}</span>
                <span class="summary-label">有效样本</span>
              </div>
              <div class="summary-item">
                <span class="summary-num">{{ bt.hits }}</span>
                <span class="summary-label">命中数</span>
              </div>
              <div class="summary-item">
                <span class="summary-num">{{ bt.hit_rate != null ? pct(bt.hit_rate) : '-' }}</span>
                <span class="summary-label">命中率</span>
              </div>
              <div class="summary-item">
                <span class="summary-num">{{ bt.avg_confidence != null ? pct(bt.avg_confidence) : '-' }}</span>
                <span class="summary-label">平均置信度</span>
              </div>
              <div class="summary-item">
                <span class="summary-num">{{ bt.brier != null ? bt.brier : '-' }}</span>
                <span class="summary-label">Brier</span>
              </div>
            </div>

            <div class="summary-section">
              <h4>走盘 / 置信度缺失</h4>
              <div class="bt-grid">
                <div class="summary-item">
                  <span class="summary-num">{{ bt.walk_off_count }}</span>
                  <span class="summary-label">走盘样本</span>
                </div>
                <div class="summary-item">
                  <span class="summary-num">{{ bt.conf_missing_count }}</span>
                  <span class="summary-label">置信度缺失</span>
                </div>
              </div>
            </div>

            <div class="summary-section">
              <h4>按联赛分桶</h4>
              <div v-if="!bt.by_league?.length" class="modal-empty">无完赛样本</div>
              <table v-else class="bt-table">
                <thead>
                  <tr><th>联赛</th><th>样本</th><th>命中率</th><th>平均置信度</th><th>Brier</th><th>状态</th></tr>
                </thead>
                <tbody>
                  <tr v-for="(b, i) in bt.by_league" :key="i">
                    <td>{{ b.league_name }}</td>
                    <td>{{ b.count }}</td>
                    <td>{{ b.hit_rate != null ? pct(b.hit_rate) : '-' }}</td>
                    <td>{{ b.avg_confidence != null ? pct(b.avg_confidence) : '-' }}</td>
                    <td>{{ b.brier != null ? b.brier : '-' }}</td>
                    <td>
                      <span class="bt-badge" :class="b.insufficient ? 'warn' : 'ok'">
                        {{ b.insufficient ? '样本不足' : '充分' }}
                      </span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div class="summary-section">
              <h4>按置信度分桶</h4>
              <div v-if="!bt.by_confidence?.length" class="modal-empty">无完赛样本</div>
              <table v-else class="bt-table">
                <thead>
                  <tr><th>置信度</th><th>样本</th><th>命中率</th><th>平均置信度</th><th>Brier</th><th>状态</th></tr>
                </thead>
                <tbody>
                  <tr v-for="(b, i) in bt.by_confidence" :key="i">
                    <td>{{ b.bin_label }}</td>
                    <td>{{ b.count }}</td>
                    <td>{{ b.hit_rate != null ? pct(b.hit_rate) : '-' }}</td>
                    <td>{{ b.avg_confidence != null ? pct(b.avg_confidence) : '-' }}</td>
                    <td>{{ b.brier != null ? b.brier : '-' }}</td>
                    <td>
                      <span class="bt-badge" :class="b.insufficient ? 'warn' : 'ok'">
                        {{ b.insufficient ? '样本不足' : '充分' }}
                      </span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div class="summary-section">
              <h4>样本明细（前 50 条）</h4>
              <div v-if="!bt.samples?.length" class="modal-empty">无完赛样本</div>
              <table v-else class="bt-table">
                <thead>
                  <tr><th>场次</th><th>球队</th><th>预测</th><th>实际</th><th>命中</th><th>置信度</th></tr>
                </thead>
                <tbody>
                  <tr v-for="(s, i) in bt.samples.slice(0, 50)" :key="i">
                    <td class="bt-match">
                      <span class="sp-num">{{ s.match_num || '-' }}</span>
                      <span class="sp-teams">{{ s.home_name }} vs {{ s.away_name }}</span>
                    </td>
                    <td>{{ s.league_name || '-' }}</td>
                    <td>{{ optionLabel(btPlay, s.predicted) }}</td>
                    <td>{{ optionLabel(btPlay, s.actual) }}</td>
                    <td>
                      <span class="bt-hit" :class="s.hit ? 'hit' : 'miss'">{{ s.hit ? '✓' : '✗' }}</span>
                    </td>
                    <td>{{ s.confidence != null ? pct(s.confidence) : '-' }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div class="modal-footnote">仅供分析研究，不构成投注建议。</div>
          </template>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { jingcaiLqPredictionApi } from '@/api'
import { hasAnyPermission } from '@/utils/permissions'
import { formatHandicap } from '@/utils/matchMeta'
import StateBlock from '@/components/common/StateBlock.vue'

const route = useRoute()
const router = useRouter()

const playTabs = [
  { key: 'sf', label: '胜负' },
  { key: 'rfsf', label: '让分胜负' },
  { key: 'dxf', label: '大小分' },
  { key: 'sfc', label: '胜分差' },
]

const PLAY_NAMES = { sf: '胜负', rfsf: '让分胜负', dxf: '大小分', sfc: '胜分差' }
const fullPlays = ['sf', 'rfsf', 'dxf', 'sfc']

const SFC_LABELS = {
  '11': '客胜1-5', '12': '客胜6-10', '13': '客胜11-15', '14': '客胜16-20', '15': '客胜21-25', '16': '客胜26+',
  '01': '主胜1-5', '02': '主胜6-10', '03': '主胜11-15', '04': '主胜16-20', '05': '主胜21-25', '06': '主胜26+',
}

const play = ref(route.params.play || 'sf')
const matches = ref([])
const dates = ref([])
const selectedDate = ref('')
const leagueKeyword = ref('')
const loading = ref(false)
const errorMsg = ref('')
const modelVersion = ref('')
const methodLabel = ref('')

const canManage = computed(() =>
  hasAnyPermission('jingcai:manage', 'schedule:manage')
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
  router.push({ path: `/jingcai-lq-prediction/${key}` })
}

function optionLabel(p, v) {
  if (p === 'sf' || p === 'rfsf') {
    if (v === 'H') return '主胜'
    if (v === 'A') return '主负'
    if (v === '1') return '主胜'
    if (v === '2') return '主负'
    return v
  }
  if (p === 'dxf') {
    if (v === 'O') return '大'
    if (v === 'U') return '小'
    if (v === '1') return '大'
    if (v === '2') return '小'
    return v
  }
  if (p === 'sfc') return SFC_LABELS[v] || v
  return v
}

function probGroups(m) {
  const groups = []
  // 当前玩法：sf / rfsf / dxf / sfc 各自独立展示
  const p = play.value
  if (p === 'sf') {
    if (m.home_win_prob == null && m.away_win_prob == null) return []
    groups.push({
      play: 'sf',
      label: '胜负',
      options: [
        { key: 'H', label: '主胜', prob: m.home_win_prob, pick: m.pick_sf === 'H' },
        { key: 'A', label: '主负', prob: m.away_win_prob, pick: m.pick_sf === 'A' },
      ],
    })
  } else if (p === 'rfsf') {
    if (m.handicap_home_prob == null && m.handicap_away_prob == null) return []
    groups.push({
      play: 'rfsf',
      label: '让分胜负',
      options: [
        { key: 'H', label: '让主胜', prob: m.handicap_home_prob, pick: m.pick_rfsf === 'H' },
        { key: 'A', label: '让主负', prob: m.handicap_away_prob, pick: m.pick_rfsf === 'A' },
      ],
    })
  } else if (p === 'dxf') {
    if (m.over_prob == null && m.under_prob == null) return []
    groups.push({
      play: 'dxf',
      label: '大小分',
      options: [
        { key: 'O', label: '大', prob: m.over_prob, pick: m.pick_dxf === 'O' },
        { key: 'U', label: '小', prob: m.under_prob, pick: m.pick_dxf === 'U' },
      ],
    })
  } else if (p === 'sfc') {
    const sd = m.score_diff || {}
    const keys = Object.keys(sd)
    if (!keys.length) return []
    const away = keys.filter((k) => k.startsWith('1')).sort()
    const home = keys.filter((k) => k.startsWith('0')).sort()
    const mk = (ks) => ks.map((k) => ({
      key: k, label: SFC_LABELS[k] || k, prob: sd[k], pick: m.pick_sfc === k,
    }))
    if (away.length) groups.push({ play: 'sfc-away', label: '胜分差·客胜', options: mk(away) })
    if (home.length) groups.push({ play: 'sfc-home', label: '胜分差·主胜', options: mk(home) })
  }
  return groups
}

function pct(v) {
  if (v == null || v === '') return '-'
  return `${(Number(v) * 100).toFixed(1)}%`
}

function handicapText(hc) {
  const t = formatHandicap(hc)
  return t == null || t === '' ? '-' : t
}

function handicapClass(hc) {
  const n = Number(hc)
  if (hc == null || hc === '' || !Number.isFinite(n) || n === 0) return ''
  return n < 0 ? 'handicap-home' : 'handicap-away'
}

function presetTotalText(m) {
  const v = m.preset_total
  if (v == null || v === '') return '-'
  return String(v)
}

function kickoffText(m) {
  if (!m.match_date) return m.match_time || '-'
  const md = String(m.match_date).slice(5)
  return m.match_time ? `${md} ${m.match_time}` : md
}

async function loadData(silent = false) {
  if (!silent) loading.value = true
  errorMsg.value = ''
  try {
    const params = { play: play.value }
    if (selectedDate.value) params.process_date = selectedDate.value
    if (leagueKeyword.value) params.league_name = leagueKeyword.value
    const res = await jingcaiLqPredictionApi.getMatches(params)
    matches.value = res.matches || []
    dates.value = res.dates || []
    modelVersion.value = res.model_version || ''
    methodLabel.value = res.method === 'market_calibrated' ? '市场反推+校准' : (res.method || '')
  } catch (e) {
    if (!silent) errorMsg.value = e?.message || '加载失败'
  } finally {
    if (!silent) loading.value = false
  }
}

// ===== 手动计算 =====
const busyAction = ref('')

async function doCalculate() {
  busyAction.value = 'calculate'
  errorMsg.value = ''
  try {
    const params = { recalculate: false, limit: 500 }
    if (selectedDate.value) params.process_date = selectedDate.value
    const res = await jingcaiLqPredictionApi.calculate(params)
    alert(`计算完成：新增 ${res?.predicted ?? 0} 场，跳过 ${res?.skipped ?? 0} 场（${res?.message || ''}）`)
    await loadData()
  } catch (e) {
    errorMsg.value = e?.message || '计算失败'
  } finally {
    busyAction.value = ''
  }
}

// ===== 汇总报表 =====
const summaryOpen = ref(false)
const summaryLoading = ref(false)
const summary = ref(null)

function barWidth(val, total) {
  if (!total) return '0%'
  return `${Math.min(100, Math.round((val / total) * 100))}%`
}

async function openSummary() {
  summaryOpen.value = true
  summaryLoading.value = true
  summary.value = null
  try {
    const params = {}
    if (selectedDate.value) params.process_date = selectedDate.value
    summary.value = await jingcaiLqPredictionApi.getSummary(params)
  } catch (e) {
    alert('汇总加载失败：' + (e?.message || '未知错误'))
  } finally {
    summaryLoading.value = false
  }
}

// ===== 命中率回测 =====
const btOpen = ref(false)
const btLoading = ref(false)
const bt = ref(null)
const btPlay = ref('sf')
const btDays = ref(7)
const btMinSample = ref(10)

async function loadBacktest() {
  btLoading.value = true
  bt.value = null
  try {
    bt.value = await jingcaiLqPredictionApi.getHistory({
      play: btPlay.value,
      window_days: btDays.value,
      min_sample: btMinSample.value,
    })
  } catch (e) {
    alert('回测加载失败：' + (e?.message || '未知错误'))
  } finally {
    btLoading.value = false
  }
}

function openBacktest() {
  btOpen.value = true
  btPlay.value = play.value
  loadBacktest()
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
.model-version {
  font-size: 12px;
  color: #999;
  font-family: 'Consolas', 'Menlo', monospace;
  margin-left: auto;
}
.table-card {
  overflow: hidden;
}
.table-wrap {
  overflow-x: auto;
  -webkit-overflow-scrolling: touch;
}
.pred-table {
  width: 100%;
  max-width: 100%;
  border-collapse: collapse;
  font-size: 13px;
  table-layout: fixed;
}
.pred-table th,
.pred-table td {
  padding: 8px 6px;
  border-bottom: 1px solid var(--border-color, #eee);
  text-align: center;
  vertical-align: middle;
}
.pred-table th {
  background: var(--bg-secondary, #f7f8fa);
  color: var(--text-secondary, #666);
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.col-no { width: 6%; }
.col-league { width: 8%; }
.col-team {
  width: 10%;
  white-space: normal;
  word-break: break-word;
}
.col-score { width: 5%; }
.col-preset { width: 6%; white-space: nowrap; color: #8a8a8a; font-family: 'Consolas', 'Menlo', monospace; }
.col-time { width: 8%; white-space: nowrap; }
.col-status { width: 7%; white-space: nowrap; }
.col-prob {
  width: 36%;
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
.handicap-home { color: #0f8a56; }
.handicap-away { color: #c62828; }
.sale-badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 12px;
  line-height: 1.4;
}
.sale-open { background: #e6f7ef; color: #0f8a56; }
.sale-ended { background: #f0f0f0; color: #8a8a8a; }

/* 概率展示 */
.prob-groups {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.prob-group {
  display: flex;
  align-items: flex-start;
  gap: 4px;
  flex-wrap: wrap;
}
.prob-group-label {
  flex: 0 0 auto;
  font-size: 11px;
  color: #999;
  padding: 4px 2px;
  text-align: right;
  white-space: nowrap;
}
.prob-items {
  display: flex;
  flex-wrap: wrap;
  gap: 3px;
  flex: 1;
  min-width: 0;
}
.prob-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-width: 64px;
  padding: 3px 6px;
  border: 1px solid #e0e0e0;
  border-radius: 4px;
  background: #fff;
  font-size: 12px;
  line-height: 1.25;
}
.prob-item.pick {
  border-color: #137aac;
  background: #eef6fc;
}
.prob-label {
  color: #333;
}
.prob-val {
  color: #137aac;
  font-family: 'Consolas', 'Menlo', monospace;
  font-weight: 600;
}
.prob-pick {
  font-size: 10px;
  color: #fff;
  background: #137aac;
  padding: 1px 4px;
  border-radius: 3px;
}
.calib-note {
  margin-top: 4px;
  font-size: 11px;
  color: #999;
}
.page-footnote {
  margin-top: 12px;
  font-size: 12px;
  color: #b71c1c;
}

/* 弹窗 */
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
.bt-panel {
  width: 780px;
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
  gap: 12px;
  margin-bottom: 12px;
  font-size: 13px;
}
.modal-footnote {
  margin-top: 12px;
  font-size: 12px;
  color: #b71c1c;
}

/* 汇总 / 回测 */
.summary-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 10px;
  margin-bottom: 16px;
}
.bt-grid {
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
.bt-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}
.bt-table th,
.bt-table td {
  padding: 6px 8px;
  border-bottom: 1px solid var(--border-color, #f0f0f0);
  text-align: left;
  white-space: nowrap;
}
.bt-table th {
  background: var(--bg-secondary, #f7f8fa);
  color: var(--text-secondary, #666);
}
.bt-match {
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
.bt-hit.hit { color: #0f8a56; }
.bt-hit.miss { color: #c62828; }
.bt-badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 10px;
  font-size: 12px;
  font-weight: 500;
}
.bt-badge.ok { color: #0f8a56; background: rgba(15, 138, 86, 0.1); }
.bt-badge.warn { color: #b26a00; background: rgba(178, 106, 0, 0.1); }
</style>
