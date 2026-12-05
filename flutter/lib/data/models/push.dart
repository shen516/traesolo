/// 推送相关模型（A1 Phase 5 客户端接入）。
class PushSettings {
  const PushSettings({
    required this.pushNotification,
    this.quietHoursStart,
    this.quietHoursEnd,
  });

  final bool pushNotification;
  final String? quietHoursStart;
  final String? quietHoursEnd;

  bool get hasQuietHours =>
      quietHoursStart != null && quietHoursEnd != null;

  factory PushSettings.fromJson(Map<String, dynamic> json) {
    return PushSettings(
      pushNotification: json['push_notification'] as bool? ?? true,
      quietHoursStart: json['quiet_hours_start'] as String?,
      quietHoursEnd: json['quiet_hours_end'] as String?,
    );
  }
}

class PushSubscription {
  const PushSubscription({
    required this.id,
    required this.subType,
    this.leagueId,
    this.matchId,
    required this.advanceMinutes,
    required this.isActive,
  });

  final int id;
  final String subType;
  final String? leagueId;
  final String? matchId;
  final int advanceMinutes;
  final bool isActive;

  bool get isMatchLevel => matchId != null && matchId!.isNotEmpty;

  factory PushSubscription.fromJson(Map<String, dynamic> json) {
    return PushSubscription(
      id: json['id'] as int,
      subType: json['sub_type'] as String,
      leagueId: json['league_id'] as String?,
      matchId: json['match_id'] as String?,
      advanceMinutes: json['advance_minutes'] as int? ?? 30,
      isActive: json['is_active'] as bool? ?? true,
    );
  }
}

class PushHistoryEntry {
  const PushHistoryEntry({
    required this.id,
    required this.subType,
    required this.title,
    this.body,
    this.matchId,
    required this.status,
    this.sentAt,
    this.readAt,
    this.createdAt,
  });

  final int id;
  final String subType;
  final String title;
  final String? body;
  final String? matchId;
  final String status;
  final DateTime? sentAt;
  final DateTime? readAt;
  final DateTime? createdAt;

  bool get isUnread => readAt == null && status == 'sent';

  factory PushHistoryEntry.fromJson(Map<String, dynamic> json) {
    return PushHistoryEntry(
      id: json['id'] as int,
      subType: json['sub_type'] as String,
      title: json['title'] as String,
      body: json['body'] as String?,
      matchId: json['match_id'] as String?,
      status: json['status'] as String? ?? 'pending',
      sentAt: _parse(json['sent_at']),
      readAt: _parse(json['read_at']),
      createdAt: _parse(json['created_at']),
    );
  }

  static DateTime? _parse(dynamic raw) {
    if (raw is! String || raw.isEmpty) return null;
    return DateTime.tryParse(raw)?.toLocal();
  }
}

/// 推送类型展示文案（与后端 `SUB_TYPES` 对齐）。
const Map<String, String> pushSubTypeLabels = {
  'kickoff_reminder': '赛前提醒',
  'score_update': '开赛提醒',
  'match_finish': '完赛提醒',
  'data_refresh': '数据更新',
};

String pushSubTypeLabel(String type) => pushSubTypeLabels[type] ?? type;
