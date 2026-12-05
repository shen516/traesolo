import request from './http'

/**
 * 体育竞彩篮球预测模型接口（市场赔率反推 + 历史赛果校准）。
 * 仅输出概率与建议方向（概率最大项），不输出投注金额/期望值。
 * 仅供学习研究与数据分析，不构成投注建议。
 * 后端路由前缀 /api/v1/jingcai/lq-prediction。
 */
export const jingcaiLqPredictionApi = {
  // 按玩法查询预测列表
  // play: dg | hhgg | sf | rfsf | dxf | sfc
  getMatches: (params = {}) => request.get('/jingcai/lq-prediction/matches', { params }),
  // 有预测的销售日列表（倒序）
  getDates: (params = {}) => request.get('/jingcai/lq-prediction/dates', { params }),
  // 手动触发预测计算并落库（仅管理权限）
  calculate: (params = {}) => request.post('/jingcai/lq-prediction/calculate', null, { params, timeout: 180000 }),
  // 历史命中率回测（基于已完赛样本，仅供分析）
  getHistory: (params = {}) => request.get('/jingcai/lq-prediction/history', { params }),
  // 预测汇总报表
  getSummary: (params = {}) => request.get('/jingcai/lq-prediction/summary', { params }),
}
