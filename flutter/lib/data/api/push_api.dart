import '../../core/network/api_client.dart';
import '../models/push.dart';

/// 推送接口封装（后端前缀 `/api/v1/push`）。
class PushApi {
  PushApi(this._client);

  final ApiClient _client;

  Future<Map<String, dynamic>> registerDevice({
    required String fcmToken,
    required String platform,
    String? appVersion,
  }) {
    return _client.post<Map<String, dynamic>>(
      '/push/devices',
      data: {
        'fcm_token': fcmToken,
        'platform': platform,
        'app_version': ?appVersion,
      },
      parser: (raw) => Map<String, dynamic>.from(raw as Map? ?? const {}),
    );
  }

  Future<void> unregisterDevice(int deviceId) async {
    await _client.delete<Map<String, dynamic>>(
      '/push/devices/$deviceId',
      parser: (raw) => Map<String, dynamic>.from(raw as Map? ?? const {}),
    );
  }

  Future<PushSettings> getSettings() {
    return _client.get<PushSettings>(
      '/push/settings',
      parser: (raw) => PushSettings.fromJson(
        Map<String, dynamic>.from(raw as Map? ?? const {}),
      ),
    );
  }

  Future<PushSettings> updateSettings({
    bool? pushNotification,
    String? quietHoursStart,
    String? quietHoursEnd,
  }) {
    return _client.put<PushSettings>(
      '/push/settings',
      data: {
        'push_notification': ?pushNotification,
        'quiet_hours_start': ?quietHoursStart,
        'quiet_hours_end': ?quietHoursEnd,
      },
      parser: (raw) => PushSettings.fromJson(
        Map<String, dynamic>.from(raw as Map? ?? const {}),
      ),
    );
  }

  Future<List<PushSubscription>> listSubscriptions() {
    return _client.get<List<PushSubscription>>(
      '/push/subscriptions',
      parser: (raw) => (raw as List? ?? const [])
          .map((e) => PushSubscription.fromJson(
                Map<String, dynamic>.from(e as Map),
              ))
          .toList(),
    );
  }

  Future<PushSubscription> upsertSubscription({
    required String subType,
    String? leagueId,
    String? matchId,
    int advanceMinutes = 30,
  }) {
    return _client.post<PushSubscription>(
      '/push/subscriptions',
      data: {
        'sub_type': subType,
        'league_id': ?leagueId,
        'match_id': ?matchId,
        'advance_minutes': advanceMinutes,
      },
      parser: (raw) => PushSubscription.fromJson(
        Map<String, dynamic>.from(raw as Map? ?? const {}),
      ),
    );
  }

  Future<void> deleteSubscription(int subscriptionId) async {
    await _client.delete<Map<String, dynamic>>(
      '/push/subscriptions/$subscriptionId',
      parser: (raw) => Map<String, dynamic>.from(raw as Map? ?? const {}),
    );
  }

  Future<List<PushHistoryEntry>> listHistory({
    int limit = 50,
    int offset = 0,
    bool unreadOnly = false,
  }) {
    return _client.get<List<PushHistoryEntry>>(
      '/push/history',
      queryParameters: {
        'limit': limit,
        'offset': offset,
        'unread_only': unreadOnly,
      },
      parser: (raw) => (raw as List? ?? const [])
          .map((e) => PushHistoryEntry.fromJson(
                Map<String, dynamic>.from(e as Map),
              ))
          .toList(),
    );
  }

  Future<int> unreadCount() {
    return _client.get<int>(
      '/push/unread_count',
      parser: (raw) =>
          (Map<String, dynamic>.from(raw as Map? ?? const {}))['unread_count']
              as int? ??
          0,
    );
  }

  Future<void> markRead(int historyId) async {
    await _client.post<Map<String, dynamic>>(
      '/push/history/$historyId/read',
      parser: (raw) => Map<String, dynamic>.from(raw as Map? ?? const {}),
    );
  }

  Future<int> markAllRead() {
    return _client.post<int>(
      '/push/history/read_all',
      parser: (raw) => (Map<String, dynamic>.from(raw as Map? ?? const {}))[
              'updated'] as int? ??
          0,
    );
  }
}
