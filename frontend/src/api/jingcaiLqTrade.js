import request from './http'

/**
 * 体育竞彩篮球全玩法接口（trade.500.com/jclq 列表：单关/混合过关/胜负/让分胜负/大小分/胜分差）。
 * 只读列表展示，无投注功能。后端路由前缀 /api/v1/jingcai/lq-trade。
 */
export const jingcaiLqTradeApi = {
  // 按玩法查询在售比赛列表
  // play: dg | hhgg | sf | rfsf | dxf | sfc
  getMatches: (params = {}) => request.get('/jingcai/lq-trade/matches', { params }),
  // 有数据的销售日列表（倒序）
  getDates: (params = {}) => request.get('/jingcai/lq-trade/dates', { params }),
  // 触发全玩法采集（days_ahead 1-14，仅管理员/采集权限）
  refresh: (params = {}) => request.post('/jingcai/lq-trade/refresh', null, { params, timeout: 180000 }),
  // 历史数据回补（近 days_back 个销售日 SP，1-7，仅管理权限）
  history: (params = {}) => request.post('/jingcai/lq-trade/history', null, { params, timeout: 600000 }),
  // 最近 SP 异动记录（仅供分析）
  getSpChanges: (params = {}) => request.get('/jingcai/lq-trade/sp-changes', { params }),
  // 数据导出（CSV 下载，参数同 /matches）
  exportCsv: (params = {}) => request.get('/jingcai/lq-trade/export', { params, responseType: 'blob' }),
  // 汇总统计报表
  getSummary: (params = {}) => request.get('/jingcai/lq-trade/summary', { params }),
}
