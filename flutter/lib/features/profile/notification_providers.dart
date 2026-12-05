import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/notification/push_gateway.dart';
import '../../core/providers.dart';
import '../../data/models/league.dart';
import '../../data/models/push.dart';

final pushSettingsProvider = FutureProvider.autoDispose<PushSettings>((ref) {
  return ref.watch(pushRepositoryProvider).getSettings();
});

/// 已关注联赛（关注联赛提醒开关的数据源）
final followedLeaguesProvider =
    FutureProvider.autoDispose<List<LeagueItem>>((ref) async {
  final state = await ref.watch(followRepositoryProvider).list();
  return state.leagues;
});

final pushSubscriptionsProvider =
    FutureProvider.autoDispose<List<PushSubscription>>((ref) {
  return ref.watch(pushRepositoryProvider).listSubscriptions();
});

final pushHistoryProvider =
    FutureProvider.autoDispose<List<PushHistoryEntry>>((ref) {
  return ref.watch(pushRepositoryProvider).listHistory();
});

final pushUnreadCountProvider = FutureProvider.autoDispose<int>((ref) {
  return ref.watch(pushRepositoryProvider).unreadCount();
});

final pushPermissionProvider =
    FutureProvider.autoDispose<PushPermissionStatus>((ref) {
  return ref.watch(pushGatewayProvider).permissionStatus();
});
