import '../../core/network/api_client.dart';
import '../models/user.dart';

/// 用户偏好 API（GET/PUT /users/{id}/preferences）。
class UserApi {
  UserApi(this._client);

  final ApiClient _client;

  Future<UserPreferences> getPreferences(int userId) async {
    final data = await _client.get<Map<String, dynamic>>(
      '/users/$userId/preferences',
      parser: (raw) => Map<String, dynamic>.from(raw as Map),
    );
    return UserPreferences.fromJson(data);
  }

  Future<UserPreferences> updatePreferences(
    int userId, {
    bool? pushNotification,
    String? refreshRate,
    String? defaultLeagueId,
  }) async {
    final data = await _client.put<Map<String, dynamic>>(
      '/users/$userId/preferences',
      data: {
        'push_notification': ?pushNotification,
        'refresh_rate': ?refreshRate,
        'default_league_id': ?defaultLeagueId,
      },
      parser: (raw) => Map<String, dynamic>.from(raw as Map),
    );
    // 返回结构：{message, preferences}
    final pref = data['preferences'];
    if (pref is Map<String, dynamic>) {
      return UserPreferences.fromJson(pref);
    }
    // 兜底：保存成功但结构异常时回读
    return getPreferences(userId);
  }
}
