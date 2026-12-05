/// 竞彩篮球预测 API（只读分析，无投注功能）。
///
/// 对接后端 `/jingcai/lq-prediction`，消费 5 接口：
/// matches / dates / calculate / history / summary。
/// `calculate` 为管理端操作，C 端默认不暴露（需 `jingcai:manage`）。
/// 仅供学习研究与数据分析；任何接口/文案不构成投注建议。
library;

import '../../core/network/api_client.dart';
import '../models/jclq_prediction.dart';

class JclqLqPredictionApi {
  const JclqLqPredictionApi(this._client);

  final ApiClient _client;

  static const _base = '/jingcai/lq-prediction';

  /// 按玩法查预测列表：`GET /matches?play=&process_date=&league_name=&limit=`
  Future<JclqPredictionListPage> matches({
    required String play,
    String? processDate,
    String? leagueName,
    int limit = 500,
  }) async {
    final query = <String, dynamic>{
      'play': play,
      'limit': limit,
      if (processDate != null && processDate.isNotEmpty)
        'process_date': processDate,
      if (leagueName != null && leagueName.isNotEmpty) 'league_name': leagueName,
    };
    return _client.get<JclqPredictionListPage>(
      '$_base/matches',
      queryParameters: query,
      parser: (raw) => JclqPredictionListPage.fromJson(
        Map<String, dynamic>.from(raw as Map),
      ),
    );
  }

  /// 有预测的销售日：`GET /dates`
  Future<List<String>> dates() async {
    return _client.get<List<String>>(
      '$_base/dates',
      parser: (raw) {
        final map = Map<String, dynamic>.from(raw as Map);
        final list = map['dates'];
        if (list is List) return list.map((e) => e.toString()).toList();
        return const [];
      },
    );
  }

  /// 命中率回测：`GET /history?play=&window_days=&min_sample=`
  /// M9：优先 window_days（可配回看窗口），保留 days_back 兜底兼容旧调用。
  Future<JclqPredictionHistory> history({
    required String play,
    int daysBack = 7,
    int? windowDays,
    int minSample = 10,
  }) async {
    final query = <String, dynamic>{
      'play': play,
      'min_sample': minSample,
      if (windowDays != null) 'window_days': windowDays else 'days_back': daysBack,
    };
    return _client.get<JclqPredictionHistory>(
      '$_base/history',
      queryParameters: query,
      parser: (raw) => JclqPredictionHistory.fromJson(
        Map<String, dynamic>.from(raw as Map),
      ),
    );
  }

  /// 汇总报表：`GET /summary?process_date=`
  Future<JclqPredictionSummary> summary({String? processDate}) async {
    final query = <String, dynamic>{
      if (processDate != null && processDate.isNotEmpty)
        'process_date': processDate,
    };
    return _client.get<JclqPredictionSummary>(
      '$_base/summary',
      queryParameters: query.isEmpty ? null : query,
      parser: (raw) => JclqPredictionSummary.fromJson(
        Map<String, dynamic>.from(raw as Map),
      ),
    );
  }
}
