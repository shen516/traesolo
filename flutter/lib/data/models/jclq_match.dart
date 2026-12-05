/// 竞彩篮球（竞篮）比赛与 SP 数据模型。
///
/// 字段与后端 `/api/v1/jingcai/lq-trade/matches` 契约对齐
/// （见 backend/services/jclq_trade_service.py::query_matches）。
/// 仅供学习研究与数据分析，不构成投注建议。
library;

/// 单个竞篮场次。
class JclqMatch {
  const JclqMatch({
    required this.processId,
    this.processDate,
    this.matchNum,
    this.fixtureId,
    this.leagueName,
    this.homeName,
    this.awayName,
    this.matchDate,
    this.matchTime,
    this.buyEndTime,
    this.isEnd = false,
    this.handicap,
    this.presetTotal,
    this.kdg = false,
    this.subactive = const {},
    this.odds = const {},
    this.result,
    this.homeGoals,
    this.awayGoals,
    this.updatedAt,
    this.saleStatus = 'open',
    this.saleStatusLabel = '在售',
    this.buyEndDt,
    this.kickoffDt,
    this.remainingSeconds,
    this.closed = false,
  });

  final String processId;
  final String? processDate;
  final String? matchNum;
  final String? fixtureId;
  final String? leagueName;
  final String? homeName;
  final String? awayName;
  final String? matchDate;
  final String? matchTime;
  final String? buyEndTime;
  final bool isEnd;
  final double? handicap;
  final double? presetTotal;
  final bool kdg;

  /// 玩法可单关标记，如 `{'sf': {'dg': true, 'gg': true}, 'hc': {'dg': true}}`。
  final Map<String, dynamic> subactive;

  /// 玩法 → { 选项值 → SP }，如 `{'sf': {'1': 1.85, '2': 1.95}}`。
  final Map<String, dynamic> odds;

  final String? result;
  final int? homeGoals;
  final int? awayGoals;
  final String? updatedAt;

  /// 销售时序派生（见 derive_sale_status）：open | closing | closed | started | ended。
  final String saleStatus;
  final String saleStatusLabel;
  final String? buyEndDt;
  final String? kickoffDt;
  final int? remainingSeconds;
  final bool closed;

  factory JclqMatch.fromJson(Map<String, dynamic> json) {
    int? asInt(dynamic v) {
      if (v == null) return null;
      if (v is int) return v;
      if (v is num) return v.toInt();
      return int.tryParse(v.toString());
    }

    double? asDouble(dynamic v) {
      if (v == null) return null;
      if (v is num) return v.toDouble();
      return double.tryParse(v.toString());
    }

    Map<String, dynamic> asMap(dynamic v) {
      if (v is Map<String, dynamic>) return v;
      if (v is Map) return Map<String, dynamic>.from(v);
      return const {};
    }

    return JclqMatch(
      processId: (json['process_id'] ?? '').toString(),
      processDate: json['process_date']?.toString(),
      matchNum: json['match_num']?.toString(),
      fixtureId: json['fixture_id']?.toString(),
      leagueName: json['league_name']?.toString(),
      homeName: json['home_name']?.toString(),
      awayName: json['away_name']?.toString(),
      matchDate: json['match_date']?.toString(),
      matchTime: json['match_time']?.toString(),
      buyEndTime: json['buy_end_time']?.toString(),
      isEnd: json['is_end'] == true,
      handicap: asDouble(json['handicap']),
      presetTotal: asDouble(json['preset_total']),
      kdg: json['kdg'] == true,
      subactive: asMap(json['subactive']),
      odds: asMap(json['odds']),
      result: json['result']?.toString(),
      homeGoals: asInt(json['home_goals']),
      awayGoals: asInt(json['away_goals']),
      updatedAt: json['updated_at']?.toString(),
      saleStatus: (json['sale_status'] ?? 'open').toString(),
      saleStatusLabel: (json['sale_status_label'] ?? '在售').toString(),
      buyEndDt: json['buy_end_dt']?.toString(),
      kickoffDt: json['kickoff_dt']?.toString(),
      remainingSeconds: asInt(json['remaining_seconds']),
      closed: json['closed'] == true,
    );
  }

  /// 让分文本：负（主让）带符号、正（客让）带 + 号。
  String get handicapText {
    final h = handicap;
    if (h == null) return '-';
    if (h == 0) return '0';
    if (h > 0) return '+${_trimZero(h)}';
    return _trimZero(h);
  }

  /// 预设总分文本。
  String get presetTotalText {
    final v = presetTotal;
    if (v == null) return '-';
    return _trimZero(v);
  }

  /// 开赛时间文本：`MM-DD HH:MM`。
  String get kickoffText {
    final d = matchDate ?? '';
    final t = matchTime ?? '';
    if (d.isEmpty) return t.isEmpty ? '-' : t;
    final md = d.length > 5 ? d.substring(5) : d;
    if (t.isEmpty) return md;
    return '$md $t';
  }

  static String _trimZero(double v) {
    if (v == v.roundToDouble()) {
      return v.toInt().toString();
    }
    return v.toString();
  }
}

/// 竞篮列表响应：`{play, count, matches[], option_order[], dates[]}`。
class JclqMatchListPage {
  const JclqMatchListPage({
    required this.play,
    required this.count,
    required this.matches,
    this.optionOrder = const [],
    this.dates = const [],
  });

  final String play;
  final int count;
  final List<JclqMatch> matches;
  final List<String> optionOrder;
  final List<String> dates;

  factory JclqMatchListPage.fromJson(Map<String, dynamic> json) {
    final list = json['matches'];
    final order = json['option_order'];
    final dates = json['dates'];
    return JclqMatchListPage(
      play: (json['play'] ?? '').toString(),
      count: (json['count'] as num?)?.toInt() ?? 0,
      matches: list is List
          ? list
              .whereType<Map>()
              .map((e) => JclqMatch.fromJson(Map<String, dynamic>.from(e)))
              .toList()
          : const [],
      optionOrder:
          order is List ? order.map((e) => e.toString()).toList() : const [],
      dates: dates is List ? dates.map((e) => e.toString()).toList() : const [],
    );
  }
}

/// 竞篮 SP 异动记录。
class JclqSpChange {
  const JclqSpChange({
    required this.id,
    this.matchNum,
    this.homeName,
    this.awayName,
    this.play,
    this.option,
    this.oldSp,
    this.newSp,
    this.changePct,
    this.alert = false,
    this.detectedAt,
  });

  final String id;
  final String? matchNum;
  final String? homeName;
  final String? awayName;
  final String? play;
  final String? option;
  final double? oldSp;
  final double? newSp;
  final double? changePct;
  final bool alert;
  final String? detectedAt;

  factory JclqSpChange.fromJson(Map<String, dynamic> json) {
    double? asDouble(dynamic v) {
      if (v == null) return null;
      if (v is num) return v.toDouble();
      return double.tryParse(v.toString());
    }

    return JclqSpChange(
      id: (json['id'] ?? '').toString(),
      matchNum: json['match_num']?.toString(),
      homeName: json['home_name']?.toString(),
      awayName: json['away_name']?.toString(),
      play: json['play']?.toString(),
      option: json['option']?.toString(),
      oldSp: asDouble(json['old_sp']),
      newSp: asDouble(json['new_sp']),
      changePct: asDouble(json['change_pct']),
      alert: json['alert'] == true,
      detectedAt: json['detected_at']?.toString(),
    );
  }
}

/// 竞篮 SP 异动响应：`{changes[], count, threshold, note}`。
class JclqSpChangePage {
  const JclqSpChangePage({
    required this.changes,
    required this.count,
    this.threshold,
    this.note,
  });

  final List<JclqSpChange> changes;
  final int count;
  final double? threshold;
  final String? note;

  factory JclqSpChangePage.fromJson(Map<String, dynamic> json) {
    final list = json['changes'];
    return JclqSpChangePage(
      changes: list is List
          ? list
              .whereType<Map>()
              .map((e) => JclqSpChange.fromJson(Map<String, dynamic>.from(e)))
              .toList()
          : const [],
      count: (json['count'] as num?)?.toInt() ?? 0,
      threshold: (json['threshold'] as num?)?.toDouble(),
      note: json['note']?.toString(),
    );
  }
}

/// 竞篮汇总报表。
class JclqSummary {
  const JclqSummary({
    this.processDate,
    this.totalMatches = 0,
    this.endedMatches = 0,
    this.endedWithResult = 0,
    this.resultCoverage,
    this.kdgMatches = 0,
    this.avgHandicap,
    this.playCoverage = const {},
    this.byStatus = const {},
    this.byLeague = const [],
  });

  final String? processDate;
  final int totalMatches;
  final int endedMatches;
  final int endedWithResult;
  final double? resultCoverage;
  final int kdgMatches;
  final double? avgHandicap;
  final Map<String, int> playCoverage;
  final Map<String, int> byStatus;
  final List<List<dynamic>> byLeague;

  factory JclqSummary.fromJson(Map<String, dynamic> json) {
    Map<String, int> asIntMap(dynamic v) {
      if (v is Map) {
        return v.map((k, value) => MapEntry(k.toString(), (value as num?)?.toInt() ?? 0));
      }
      return const {};
    }

    final league = json['by_league'];
    return JclqSummary(
      processDate: json['process_date']?.toString(),
      totalMatches: (json['total_matches'] as num?)?.toInt() ?? 0,
      endedMatches: (json['ended_matches'] as num?)?.toInt() ?? 0,
      endedWithResult: (json['ended_with_result'] as num?)?.toInt() ?? 0,
      resultCoverage: (json['result_coverage'] as num?)?.toDouble(),
      kdgMatches: (json['kdg_matches'] as num?)?.toInt() ?? 0,
      avgHandicap: (json['avg_handicap'] as num?)?.toDouble(),
      playCoverage: asIntMap(json['play_coverage']),
      byStatus: asIntMap(json['by_status']),
      byLeague: league is List
          ? league.whereType<List>().map((e) => e).toList()
          : const [],
    );
  }
}
