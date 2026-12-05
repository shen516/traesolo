/// 竞彩篮球（竞篮）预测模型。
///
/// 字段与后端 `/api/v1/jingcai/lq-prediction` 契约对齐
/// （见 backend/services/jclq_prediction_service.py::_pred_to_dict）。
/// 模型基于市场赔率（Shin 去水）+ 历史赛果校准，非独立预测模型。
/// 仅供学习研究与数据分析，不构成投注建议。
library;

/// 单个竞篮预测场次。
class JclqPrediction {
  const JclqPrediction({
    required this.processId,
    this.processDate,
    this.matchNum,
    this.leagueName,
    this.homeName,
    this.awayName,
    this.matchDate,
    this.matchTime,
    this.handicap,
    this.presetTotal,
    this.isEnd = false,
    this.modelVersion,
    this.method,
    this.homeWinProb,
    this.awayWinProb,
    this.handicapHomeProb,
    this.handicapAwayProb,
    this.overProb,
    this.underProb,
    this.scoreDiff = const {},
    this.pickSf,
    this.pickRfsf,
    this.pickDxf,
    this.pickSfc,
    this.sampleSize,
    this.calibrationNote,
    this.updatedAt,
  });

  final String processId;
  final String? processDate;
  final String? matchNum;
  final String? leagueName;
  final String? homeName;
  final String? awayName;
  final String? matchDate;
  final String? matchTime;
  final double? handicap;
  final double? presetTotal;
  final bool isEnd;
  final String? modelVersion;
  final String? method;

  /// 胜平负（胜负）概率。
  final double? homeWinProb;
  final double? awayWinProb;

  /// 让分胜负概率。
  final double? handicapHomeProb;
  final double? handicapAwayProb;

  /// 大小分概率。
  final double? overProb;
  final double? underProb;

  /// 胜分差 `{档位: 概率}`，如 `{'01': 0.18, '11': 0.15}`。
  final Map<String, double> scoreDiff;

  /// 各玩法建议方向（概率最大项）。
  final String? pickSf;
  final String? pickRfsf;
  final String? pickDxf;
  final String? pickSfc;

  final int? sampleSize;
  final String? calibrationNote;
  final String? updatedAt;

  factory JclqPrediction.fromJson(Map<String, dynamic> json) {
    double? asDouble(dynamic v) {
      if (v == null) return null;
      if (v is num) return v.toDouble();
      return double.tryParse(v.toString());
    }

    int? asInt(dynamic v) {
      if (v == null) return null;
      if (v is int) return v;
      if (v is num) return v.toInt();
      return int.tryParse(v.toString());
    }

    final sd = json['score_diff'];
    final scoreDiff = <String, double>{};
    if (sd is Map) {
      sd.forEach((k, v) {
        final prob = asDouble(v);
        if (prob != null) scoreDiff[k.toString()] = prob;
      });
    }

    return JclqPrediction(
      processId: (json['process_id'] ?? '').toString(),
      processDate: json['process_date']?.toString(),
      matchNum: json['match_num']?.toString(),
      leagueName: json['league_name']?.toString(),
      homeName: json['home_name']?.toString(),
      awayName: json['away_name']?.toString(),
      matchDate: json['match_date']?.toString(),
      matchTime: json['match_time']?.toString(),
      handicap: asDouble(json['handicap']),
      presetTotal: asDouble(json['preset_total']),
      isEnd: json['is_end'] == true,
      modelVersion: json['model_version']?.toString(),
      method: json['method']?.toString(),
      homeWinProb: asDouble(json['home_win_prob']),
      awayWinProb: asDouble(json['away_win_prob']),
      handicapHomeProb: asDouble(json['handicap_home_prob']),
      handicapAwayProb: asDouble(json['handicap_away_prob']),
      overProb: asDouble(json['over_prob']),
      underProb: asDouble(json['under_prob']),
      scoreDiff: scoreDiff,
      pickSf: json['pick_sf']?.toString(),
      pickRfsf: json['pick_rfsf']?.toString(),
      pickDxf: json['pick_dxf']?.toString(),
      pickSfc: json['pick_sfc']?.toString(),
      sampleSize: asInt(json['sample_size']),
      calibrationNote: json['calibration_note']?.toString(),
      updatedAt: json['updated_at']?.toString(),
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

  /// 当前玩法下的建议方向 + 对应概率。
  /// [play]：sf/rfsf/dxf/sfc。
  ({String? pick, double? prob}) pickOf(String play) {
    switch (play) {
      case 'sf':
        final p = pickSf;
        return (pick: p, prob: p == '1' ? homeWinProb : awayWinProb);
      case 'rfsf':
        final p = pickRfsf;
        return (pick: p, prob: p == '1' ? handicapHomeProb : handicapAwayProb);
      case 'dxf':
        final p = pickDxf;
        return (pick: p, prob: p == '1' ? overProb : underProb);
      case 'sfc':
        final p = pickSfc;
        return (pick: p, prob: p == null ? null : scoreDiff[p]);
      default:
        return (pick: null, prob: null);
    }
  }

  /// 胜分差概率 TopN（降序）。
  List<MapEntry<String, double>> topScoreDiff(int n) {
    final entries = scoreDiff.entries.toList()
      ..sort((a, b) => b.value.compareTo(a.value));
    return entries.take(n).toList();
  }

  static String _trimZero(double v) {
    if (v == v.roundToDouble()) {
      return v.toInt().toString();
    }
    return v.toString();
  }
}

/// 竞篮预测列表响应：`{play, count, matches[], model_version, method, note, dates[]}`。
class JclqPredictionListPage {
  const JclqPredictionListPage({
    required this.play,
    required this.count,
    required this.matches,
    this.modelVersion,
    this.method,
    this.note,
    this.dates = const [],
  });

  final String play;
  final int count;
  final List<JclqPrediction> matches;
  final String? modelVersion;
  final String? method;
  final String? note;
  final List<String> dates;

  factory JclqPredictionListPage.fromJson(Map<String, dynamic> json) {
    final list = json['matches'];
    final dates = json['dates'];
    return JclqPredictionListPage(
      play: (json['play'] ?? '').toString(),
      count: (json['count'] as num?)?.toInt() ?? 0,
      matches: list is List
          ? list
              .whereType<Map>()
              .map((e) => JclqPrediction.fromJson(Map<String, dynamic>.from(e)))
              .toList()
          : const [],
      modelVersion: json['model_version']?.toString(),
      method: json['method']?.toString(),
      note: json['note']?.toString(),
      dates: dates is List ? dates.map((e) => e.toString()).toList() : const [],
    );
  }
}

/// 竞篮预测回测样本。
class JclqPredictionSample {
  const JclqPredictionSample({
    required this.processId,
    this.processDate,
    this.matchNum,
    this.leagueName,
    this.homeName,
    this.awayName,
    this.actual,
    this.predicted,
    this.hit = false,
    this.confidence,
  });

  final String processId;
  final String? processDate;
  final String? matchNum;
  final String? leagueName;
  final String? homeName;
  final String? awayName;
  final String? actual;
  final String? predicted;
  final bool hit;
  final double? confidence;

  factory JclqPredictionSample.fromJson(Map<String, dynamic> json) {
    return JclqPredictionSample(
      processId: (json['process_id'] ?? '').toString(),
      processDate: json['process_date']?.toString(),
      matchNum: json['match_num']?.toString(),
      leagueName: json['league_name']?.toString(),
      homeName: json['home_name']?.toString(),
      awayName: json['away_name']?.toString(),
      actual: json['actual']?.toString(),
      predicted: json['predicted']?.toString(),
      hit: json['hit'] == true,
      confidence: (json['confidence'] as num?)?.toDouble(),
    );
  }
}

/// 竞篮预测回测桶（按联赛或置信度）：`{league_name,bin_label,count,hit_rate,avg_confidence,brier,insufficient}`。
class JclqPredictionBin {
  const JclqPredictionBin({
    this.leagueName,
    this.binLabel,
    required this.count,
    this.hitRate,
    this.avgConfidence,
    this.brier,
    this.insufficient = false,
  });

  final String? leagueName;
  final String? binLabel;
  final int count;
  final double? hitRate;
  final double? avgConfidence;
  final double? brier;
  final bool insufficient;

  factory JclqPredictionBin.fromJson(Map<String, dynamic> json) {
    return JclqPredictionBin(
      leagueName: json['league_name']?.toString(),
      binLabel: json['bin_label']?.toString(),
      count: (json['count'] as num?)?.toInt() ?? 0,
      hitRate: (json['hit_rate'] as num?)?.toDouble(),
      avgConfidence: (json['avg_confidence'] as num?)?.toDouble(),
      brier: (json['brier'] as num?)?.toDouble(),
      insufficient: json['insufficient'] == true,
    );
  }
}

/// 竞篮预测回测响应：`{play,total,valid,hits,hit_rate,avg_confidence,brier,samples[],model_version,note,walk_off_count,conf_missing_count,min_sample,window_days,by_league[],by_confidence[]}`。
class JclqPredictionHistory {
  const JclqPredictionHistory({
    required this.play,
    required this.total,
    required this.valid,
    required this.hits,
    this.hitRate,
    this.avgConfidence,
    this.brier,
    this.samples = const [],
    this.modelVersion,
    this.note,
    this.walkOffCount = 0,
    this.confMissingCount = 0,
    this.minSample = 10,
    this.windowDays,
    this.byLeague = const [],
    this.byConfidence = const [],
  });

  final String play;
  final int total;
  final int valid;
  final int hits;
  final double? hitRate;
  final double? avgConfidence;
  final double? brier;
  final List<JclqPredictionSample> samples;
  final String? modelVersion;
  final String? note;
  final int walkOffCount;
  final int confMissingCount;
  final int minSample;
  final int? windowDays;
  final List<JclqPredictionBin> byLeague;
  final List<JclqPredictionBin> byConfidence;

  factory JclqPredictionHistory.fromJson(Map<String, dynamic> json) {
    final list = json['samples'];
    return JclqPredictionHistory(
      play: (json['play'] ?? '').toString(),
      total: (json['total'] as num?)?.toInt() ?? 0,
      valid: (json['valid'] as num?)?.toInt() ?? 0,
      hits: (json['hits'] as num?)?.toInt() ?? 0,
      hitRate: (json['hit_rate'] as num?)?.toDouble(),
      avgConfidence: (json['avg_confidence'] as num?)?.toDouble(),
      brier: (json['brier'] as num?)?.toDouble(),
      samples: list is List
          ? list
              .whereType<Map>()
              .map((e) =>
                  JclqPredictionSample.fromJson(Map<String, dynamic>.from(e)))
              .toList()
          : const [],
      modelVersion: json['model_version']?.toString(),
      note: json['note']?.toString(),
      walkOffCount: (json['walk_off_count'] as num?)?.toInt() ?? 0,
      confMissingCount: (json['conf_missing_count'] as num?)?.toInt() ?? 0,
      minSample: (json['min_sample'] as num?)?.toInt() ?? 10,
      windowDays: (json['window_days'] as num?)?.toInt(),
      byLeague: _bins(json['by_league']),
      byConfidence: _bins(json['by_confidence']),
    );
  }

  static List<JclqPredictionBin> _bins(dynamic raw) {
    if (raw is! List) return const [];
    return raw
        .whereType<Map>()
        .map((e) => JclqPredictionBin.fromJson(Map<String, dynamic>.from(e)))
        .toList();
  }
}

/// 竞篮预测汇总报表：`{process_date,total_matches,ended_matches,play_coverage,avg_confidence,calibrated_matches,model_version,method,note}`。
class JclqPredictionSummary {
  const JclqPredictionSummary({
    this.processDate,
    this.totalMatches = 0,
    this.endedMatches = 0,
    this.playCoverage = const {},
    this.avgConfidence,
    this.calibratedMatches = 0,
    this.modelVersion,
    this.method,
    this.note,
  });

  final String? processDate;
  final int totalMatches;
  final int endedMatches;
  final Map<String, int> playCoverage;
  final double? avgConfidence;
  final int calibratedMatches;
  final String? modelVersion;
  final String? method;
  final String? note;

  factory JclqPredictionSummary.fromJson(Map<String, dynamic> json) {
    final coverage = json['play_coverage'];
    final playCoverage = <String, int>{};
    if (coverage is Map) {
      coverage.forEach((k, v) {
        playCoverage[k.toString()] = (v as num?)?.toInt() ?? 0;
      });
    }
    return JclqPredictionSummary(
      processDate: json['process_date']?.toString(),
      totalMatches: (json['total_matches'] as num?)?.toInt() ?? 0,
      endedMatches: (json['ended_matches'] as num?)?.toInt() ?? 0,
      playCoverage: playCoverage,
      avgConfidence: (json['avg_confidence'] as num?)?.toDouble(),
      calibratedMatches: (json['calibrated_matches'] as num?)?.toInt() ?? 0,
      modelVersion: json['model_version']?.toString(),
      method: json['method']?.toString(),
      note: json['note']?.toString(),
    );
  }
}
