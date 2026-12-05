/// 竞彩篮球预测仓库（只读分析）。
///
/// 包装 `JclqLqPredictionApi`，供 provider 注入页面消费。
/// 仅供学习研究与数据分析，不构成投注建议。
library;

import '../api/jclq_lq_prediction_api.dart';
import '../models/jclq_prediction.dart';

class JclqLqPredictionRepository {
  const JclqLqPredictionRepository(this._api);

  final JclqLqPredictionApi _api;

  Future<JclqPredictionListPage> matches({
    required String play,
    String? processDate,
    String? leagueName,
    int limit = 500,
  }) {
    return _api.matches(
      play: play,
      processDate: processDate,
      leagueName: leagueName,
      limit: limit,
    );
  }

  Future<List<String>> dates() => _api.dates();

  Future<JclqPredictionHistory> history({
    required String play,
    int daysBack = 7,
    int? windowDays,
    int minSample = 10,
  }) {
    return _api.history(
      play: play,
      daysBack: daysBack,
      windowDays: windowDays,
      minSample: minSample,
    );
  }

  Future<JclqPredictionSummary> summary({String? processDate}) {
    return _api.summary(processDate: processDate);
  }
}
