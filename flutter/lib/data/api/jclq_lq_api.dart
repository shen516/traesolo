/// 竞彩篮球全玩法数据 API（只读，无投注功能）。
///
/// 与竞彩足球 JingcaiApi 完全平行，对接后端 `/jingcai/lq-trade`。
/// 仅供学习研究与数据分析；任何接口/文案不构成投注建议。
library;

import '../../core/network/api_client.dart';
import '../models/jclq_match.dart';

class JclqLqApi {
  const JclqLqApi(this._client);

  final ApiClient _client;

  static const _base = '/jingcai/lq-trade';

  /// 竞篮场次列表：`GET /matches?play=&process_date=&league_name=&only_single=`
  Future<JclqMatchListPage> matches({
    required String play,
    String? processDate,
    String? leagueName,
    bool onlySingle = false,
  }) async {
    final query = <String, dynamic>{
      'play': play,
      if (processDate != null && processDate.isNotEmpty)
        'process_date': processDate,
      if (leagueName != null && leagueName.isNotEmpty) 'league_name': leagueName,
      if (onlySingle) 'only_single': true,
    };
    return _client.get<JclqMatchListPage>(
      '$_base/matches',
      queryParameters: query,
      parser: (raw) => JclqMatchListPage.fromJson(
        Map<String, dynamic>.from(raw as Map),
      ),
    );
  }

  /// 销售日列表：`GET /dates`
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

  /// 手动触发一次全玩法采集：`POST /refresh?days_ahead=`
  Future<Map<String, dynamic>> refresh({int daysAhead = 7}) async {
    return _client.post<Map<String, dynamic>>(
      '$_base/refresh',
      queryParameters: {'days_ahead': daysAhead},
      parser: (raw) => Map<String, dynamic>.from(raw as Map),
    );
  }

  /// 历史数据回补：`POST /history?days_back=`
  Future<Map<String, dynamic>> history({int daysBack = 7}) async {
    return _client.post<Map<String, dynamic>>(
      '$_base/history',
      queryParameters: {'days_back': daysBack},
      parser: (raw) => Map<String, dynamic>.from(raw as Map),
    );
  }

  /// SP 异动：`GET /sp-changes?play=&only_alert=&limit=`
  Future<JclqSpChangePage> spChanges({
    String? play,
    bool onlyAlert = false,
    int limit = 100,
  }) async {
    final query = <String, dynamic>{
      'limit': limit,
      if (play != null && play.isNotEmpty) 'play': play,
      if (onlyAlert) 'only_alert': true,
    };
    return _client.get<JclqSpChangePage>(
      '$_base/sp-changes',
      queryParameters: query,
      parser: (raw) => JclqSpChangePage.fromJson(
        Map<String, dynamic>.from(raw as Map),
      ),
    );
  }

  /// 汇总报表：`GET /summary?process_date=`
  Future<JclqSummary> summary({String? processDate}) async {
    final query = <String, dynamic>{
      if (processDate != null && processDate.isNotEmpty)
        'process_date': processDate,
    };
    return _client.get<JclqSummary>(
      '$_base/summary',
      queryParameters: query.isEmpty ? null : query,
      parser: (raw) =>
          JclqSummary.fromJson(Map<String, dynamic>.from(raw as Map)),
    );
  }
}
