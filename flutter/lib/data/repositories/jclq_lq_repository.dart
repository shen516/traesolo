/// 竞彩篮球（竞篮）数据仓库，透传 JclqLqApi。
library;

import '../api/jclq_lq_api.dart';
import '../models/jclq_match.dart';

class JclqLqRepository {
  const JclqLqRepository(this.api);

  final JclqLqApi api;

  Future<JclqMatchListPage> matches({
    required String play,
    String? processDate,
    String? leagueName,
    bool onlySingle = false,
  }) {
    return api.matches(
      play: play,
      processDate: processDate,
      leagueName: leagueName,
      onlySingle: onlySingle,
    );
  }

  Future<List<String>> dates() => api.dates();

  Future<Map<String, dynamic>> refresh({int daysAhead = 7}) =>
      api.refresh(daysAhead: daysAhead);

  Future<Map<String, dynamic>> history({int daysBack = 7}) =>
      api.history(daysBack: daysBack);

  Future<JclqSpChangePage> spChanges({
    String? play,
    bool onlyAlert = false,
    int limit = 100,
  }) =>
      api.spChanges(play: play, onlyAlert: onlyAlert, limit: limit);

  Future<JclqSummary> summary({String? processDate}) =>
      api.summary(processDate: processDate);
}
