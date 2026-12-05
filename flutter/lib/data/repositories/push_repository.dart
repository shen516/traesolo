import 'package:shared_preferences/shared_preferences.dart';

import '../../core/config.dart';
import '../../core/notification/push_gateway.dart';
import '../api/push_api.dart';
import '../models/push.dart';

/// 推送数据仓库：接口代理 + 设备 Token 生命周期管理。
///
/// Token 生命周期（PRD §5.2.1）：登录后上报 → 刷新时覆盖 → 登出注销。
class PushRepository {
  PushRepository(this._api, this._gateway);

  final PushApi _api;
  final PushGateway _gateway;

  static const _deviceIdKey = 'traesolo_push_device_id';

  bool get hasTokenProvider => _gateway.hasTokenProvider;

  Future<PushSettings> getSettings() => _api.getSettings();

  Future<PushSettings> updateSettings({
    bool? pushNotification,
    String? quietHoursStart,
    String? quietHoursEnd,
    bool clearQuietHours = false,
  }) {
    if (clearQuietHours) {
      return _api.updateSettings(
        pushNotification: pushNotification,
        quietHoursStart: '',
        quietHoursEnd: '',
      );
    }
    return _api.updateSettings(
      pushNotification: pushNotification,
      quietHoursStart: quietHoursStart,
      quietHoursEnd: quietHoursEnd,
    );
  }

  Future<List<PushSubscription>> listSubscriptions() => _api.listSubscriptions();

  Future<PushSubscription> upsertSubscription(
    String subType, {
    String? leagueId,
    String? matchId,
    int advanceMinutes = 30,
  }) {
    return _api.upsertSubscription(
      subType: subType,
      leagueId: leagueId,
      matchId: matchId,
      advanceMinutes: advanceMinutes,
    );
  }

  Future<void> deleteSubscription(int id) => _api.deleteSubscription(id);

  Future<List<PushHistoryEntry>> listHistory({
    int limit = 50,
    int offset = 0,
    bool unreadOnly = false,
  }) {
    return _api.listHistory(
      limit: limit,
      offset: offset,
      unreadOnly: unreadOnly,
    );
  }

  Future<int> unreadCount() => _api.unreadCount();

  Future<void> markRead(int historyId) => _api.markRead(historyId);

  Future<int> markAllRead() => _api.markAllRead();

  /// 登录成功后同步设备 Token；无远端通道时静默跳过（不阻塞登录）。
  Future<bool> syncDevice() async {
    try {
      final token = await _gateway.token();
      if (token == null || token.isEmpty) return false;
      final data = await _api.registerDevice(
        fcmToken: token,
        platform: _gateway.platformName,
        appVersion: AppConfig.appVersion,
      );
      final id = data['id'];
      if (id is int) {
        final prefs = await SharedPreferences.getInstance();
        await prefs.setInt(_deviceIdKey, id);
      }
      return true;
    } catch (_) {
      // 弱网/未配置：不阻塞登录，失败静默
      return false;
    }
  }

  /// 登出时注销设备（软删除），失败不影响登出流程。
  Future<void> revokeDevice() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final id = prefs.getInt(_deviceIdKey);
      if (id == null) return;
      await _api.unregisterDevice(id);
      await prefs.remove(_deviceIdKey);
    } catch (_) {
      // 忽略：登出不应被推送注销阻塞
    }
  }
}
