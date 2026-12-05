import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/config.dart';
import '../../core/notification/push_gateway.dart';
import '../../core/providers.dart';
import '../../core/theme.dart';
import '../../data/models/league.dart';
import '../../data/models/push.dart';
import 'notification_providers.dart';

/// 消息提醒设置页（A1 Phase 5.1）。
///
/// 覆盖：系统通知权限引导 / 全局开关 / 免打扰时段 / 提醒类型订阅 / 通知历史。
/// 声明：推送内容仅含赛程、比分与数据提醒，不构成任何投注建议。
class NotificationSettingsScreen extends ConsumerStatefulWidget {
  const NotificationSettingsScreen({super.key});

  @override
  ConsumerState<NotificationSettingsScreen> createState() =>
      _NotificationSettingsScreenState();
}

class _NotificationSettingsScreenState
    extends ConsumerState<NotificationSettingsScreen> {
  static const _subOptions = <(String, String, String)>[
    ('kickoff_reminder', '赛前提醒', '开赛前 30 分钟提醒'),
    ('score_update', '开赛提醒', '比赛开始时提醒'),
    ('match_finish', '完赛提醒', '比赛结束后提醒比分'),
    ('data_refresh', '数据更新', '赛事数据刷新提醒'),
  ];

  /// 关注联赛可配置的提醒时机
  static const _leagueTypes = <(String, String)>[
    ('kickoff_reminder', '赛前 30 分钟'),
    ('score_update', '开赛时'),
    ('match_finish', '完赛后'),
  ];

  bool _busy = false;
  bool _permissionRequested = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _ensurePermission());
  }

  /// PRD §5.3.2：进入页面时才申请权限，不在 App 启动即弹。
  Future<void> _ensurePermission() async {
    if (_permissionRequested) return;
    _permissionRequested = true;
    final gateway = ref.read(pushGatewayProvider);
    var status = await gateway.permissionStatus();
    if (status == PushPermissionStatus.denied) {
      status = await gateway.requestPermission();
      ref.invalidate(pushPermissionProvider);
    }
  }

  Future<void> _run(
    Future<void> Function() action, {
    String? success,
  }) async {
    if (_busy) return;
    setState(() => _busy = true);
    try {
      await action();
      if (success != null) _toast(success);
    } catch (e) {
      _toast(e.toString(), error: true);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _toast(String message, {bool error = false}) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(message),
        backgroundColor: error ? AppColors.red : null,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('消息提醒')),
      body: RefreshIndicator(
        onRefresh: () async {
          ref.invalidate(pushSettingsProvider);
          ref.invalidate(pushSubscriptionsProvider);
          ref.invalidate(pushHistoryProvider);
          ref.invalidate(pushUnreadCountProvider);
          ref.invalidate(pushPermissionProvider);
        },
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            _permissionSection(),
            const SizedBox(height: 12),
            _globalSwitchSection(),
            const SizedBox(height: 12),
            _quietHoursSection(),
            const SizedBox(height: 12),
            _subscriptionsSection(),
            const SizedBox(height: 12),
            _leagueSection(),
            const SizedBox(height: 12),
            _historySection(),
            const SizedBox(height: 12),
            const Card(
              child: Padding(
                padding: EdgeInsets.all(16),
                child: Text(
                  '推送内容仅包含赛程、比分与数据提醒，不含任何投注建议。'
                  '${AppConfig.disclaimer}',
                  style: TextStyle(color: AppColors.textMuted, fontSize: 12),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  // ── 权限引导 ──────────────────────────────────────

  Widget _permissionSection() {
    final gateway = ref.watch(pushGatewayProvider);
    final perm = ref.watch(pushPermissionProvider);
    final enabled = perm.value == PushPermissionStatus.granted;

    return Card(
      child: Column(
        children: [
          if (!gateway.hasTokenProvider) ...[
            const ListTile(
              leading: Icon(Icons.cloud_off_outlined, color: AppColors.textMuted),
              title: Text('远程推送通道待接入'),
              subtitle: Text(
                '需完成 Firebase 项目配置后方可接收离线推送；'
                '当前设置会保存到服务端，接入后自动生效。',
                style: TextStyle(color: AppColors.textMuted, fontSize: 12),
              ),
            ),
            const Divider(height: 1),
          ],
          perm.when(
            loading: () => const ListTile(
              title: Text('系统通知权限'),
              subtitle: Text('检查中…'),
            ),
            error: (e, _) => ListTile(
              leading: const Icon(Icons.error_outline, color: AppColors.red),
              title: const Text('系统通知权限'),
              subtitle: Text(e.toString(), style: const TextStyle(fontSize: 12)),
            ),
            data: (status) {
              switch (status) {
                case PushPermissionStatus.granted:
                  return const ListTile(
                    leading: Icon(Icons.notifications_active, color: AppColors.green),
                    title: Text('系统通知权限已开启'),
                    subtitle: Text(
                      '可接收赛事提醒通知',
                      style: TextStyle(color: AppColors.textMuted, fontSize: 12),
                    ),
                  );
                case PushPermissionStatus.unsupported:
                  return const ListTile(
                    leading: Icon(Icons.notifications_off_outlined,
                        color: AppColors.textMuted),
                    title: Text('当前平台不支持通知权限'),
                    subtitle: Text(
                      '仅在 Android / iOS 客户端生效',
                      style: TextStyle(color: AppColors.textMuted, fontSize: 12),
                    ),
                  );
                case PushPermissionStatus.denied:
                case PushPermissionStatus.permanentlyDenied:
                  return ListTile(
                    leading: const Icon(Icons.notifications_off_outlined,
                        color: AppColors.gold),
                    title: const Text('通知权限未开启'),
                    subtitle: const Text(
                      '前往系统设置开启后即可接收提醒，App 内浏览不受影响',
                      style: TextStyle(color: AppColors.textMuted, fontSize: 12),
                    ),
                    trailing: TextButton(
                      onPressed: enabled
                          ? null
                          : () async {
                              await gateway.openSystemSettings();
                              ref.invalidate(pushPermissionProvider);
                            },
                      child: const Text('去设置'),
                    ),
                  );
              }
            },
          ),
        ],
      ),
    );
  }

  // ── 全局开关 ──────────────────────────────────────

  Widget _globalSwitchSection() {
    final repo = ref.watch(pushRepositoryProvider);
    return ref.watch(pushSettingsProvider).when(
          loading: () => const Card(
            child: ListTile(title: Text('开启消息提醒'), subtitle: Text('加载中…')),
          ),
          error: (e, _) => Card(
            child: ListTile(
              title: const Text('开启消息提醒'),
              subtitle: Text(e.toString(), style: const TextStyle(fontSize: 12)),
            ),
          ),
          data: (settings) => Card(
            child: SwitchListTile(
              value: settings.pushNotification,
              title: const Text('开启消息提醒'),
              subtitle: const Text(
                '关闭后将不再接收任何赛事推送',
                style: TextStyle(color: AppColors.textMuted, fontSize: 12),
              ),
              onChanged: _busy
                  ? null
                  : (value) async {
                      await _run(
                        () => repo.updateSettings(pushNotification: value),
                        success: value ? '已开启消息提醒' : '已关闭消息提醒',
                      );
                      ref.invalidate(pushSettingsProvider);
                    },
            ),
          ),
        );
  }

  // ── 免打扰 ────────────────────────────────────────

  Widget _quietHoursSection() {
    final repo = ref.watch(pushRepositoryProvider);
    return ref.watch(pushSettingsProvider).when(
          loading: () => const SizedBox.shrink(),
          error: (_, _) => const SizedBox.shrink(),
          data: (settings) {
            final start = settings.quietHoursStart;
            final end = settings.quietHoursEnd;
            return Card(
              child: Column(
                children: [
                  ListTile(
                    leading: const Icon(Icons.bedtime_outlined, color: AppColors.blue),
                    title: const Text('免打扰时段'),
                    subtitle: Text(
                      start != null && end != null
                          ? '$start - $end 内不发送提醒'
                          : '未设置，全天可接收提醒',
                      style: const TextStyle(
                        color: AppColors.textMuted,
                        fontSize: 12,
                      ),
                    ),
                    trailing: (start != null && end != null)
                        ? IconButton(
                            tooltip: '清除',
                            icon: const Icon(Icons.close, size: 18),
                            onPressed: _busy
                                ? null
                                : () async {
                                    await _run(
                                      () => repo.updateSettings(
                                        clearQuietHours: true,
                                      ),
                                      success: '已清除免打扰时段',
                                    );
                                    ref.invalidate(pushSettingsProvider);
                                  },
                          )
                        : null,
                  ),
                  const Divider(height: 1),
                  ListTile(
                    title: const Text('开始时间'),
                    trailing: Text(
                      start ?? '未设置',
                      style: const TextStyle(color: AppColors.textSecondary),
                    ),
                    onTap: _busy ? null : () => _pickQuietHour(settings, true),
                  ),
                  ListTile(
                    title: const Text('结束时间'),
                    trailing: Text(
                      end ?? '未设置',
                      style: const TextStyle(color: AppColors.textSecondary),
                    ),
                    onTap: _busy ? null : () => _pickQuietHour(settings, false),
                  ),
                ],
              ),
            );
          },
        );
  }

  Future<void> _pickQuietHour(PushSettings settings, bool isStart) async {
    final raw = isStart ? settings.quietHoursStart : settings.quietHoursEnd;
    final initial = _parseTime(raw) ?? const TimeOfDay(hour: 22, minute: 0);
    final picked = await showTimePicker(
      context: context,
      initialTime: initial,
      helpText: isStart ? '免打扰开始时间' : '免打扰结束时间',
    );
    if (picked == null) return;

    final start = isStart
        ? _formatTime(picked)
        : (settings.quietHoursStart ?? '22:00');
    final end =
        isStart ? (settings.quietHoursEnd ?? '08:00') : _formatTime(picked);

    await _run(
      () => ref.read(pushRepositoryProvider).updateSettings(
            quietHoursStart: start,
            quietHoursEnd: end,
          ),
      success: '免打扰时段已更新',
    );
    ref.invalidate(pushSettingsProvider);
  }

  static TimeOfDay? _parseTime(String? raw) {
    if (raw == null || raw.isEmpty) return null;
    final parts = raw.split(':');
    if (parts.length != 2) return null;
    final h = int.tryParse(parts[0]);
    final m = int.tryParse(parts[1]);
    if (h == null || m == null || h < 0 || h > 23 || m < 0 || m > 59) {
      return null;
    }
    return TimeOfDay(hour: h, minute: m);
  }

  static String _formatTime(TimeOfDay time) {
    final h = time.hour.toString().padLeft(2, '0');
    final m = time.minute.toString().padLeft(2, '0');
    return '$h:$m';
  }

  // ── 提醒类型订阅 ───────────────────────────────────

  Widget _subscriptionsSection() {
    final repo = ref.watch(pushRepositoryProvider);
    return ref.watch(pushSubscriptionsProvider).when(
          loading: () => const Card(
            child: ListTile(title: Text('提醒类型'), subtitle: Text('加载中…')),
          ),
          error: (e, _) => Card(
            child: ListTile(
              title: const Text('提醒类型'),
              subtitle: Text(e.toString(), style: const TextStyle(fontSize: 12)),
            ),
          ),
          data: (subs) {
            final children = <Widget>[];
            for (var i = 0; i < _subOptions.length; i++) {
              final (type, label, hint) = _subOptions[i];
              final existing = _findSubscription(subs, type);
              if (i > 0) children.add(const Divider(height: 1));
              children.add(
                SwitchListTile(
                  value: existing != null,
                  title: Text(label),
                  subtitle: Text(
                    '$hint · 关注联赛',
                    style: const TextStyle(
                      color: AppColors.textMuted,
                      fontSize: 12,
                    ),
                  ),
                  onChanged: _busy
                      ? null
                      : (value) async {
                          if (value) {
                            await _run(
                              () => repo.upsertSubscription(type),
                              success: '已开启$label',
                            );
                          } else if (existing != null) {
                            await _run(
                              () => repo.deleteSubscription(existing.id),
                              success: '已关闭$label',
                            );
                          }
                          ref.invalidate(pushSubscriptionsProvider);
                        },
                ),
              );
            }
            return Card(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Padding(
                    padding: EdgeInsets.fromLTRB(16, 14, 16, 4),
                    child: Text(
                      '提醒类型',
                      style: TextStyle(fontWeight: FontWeight.w600),
                    ),
                  ),
                  ...children,
                ],
              ),
            );
          },
        );
  }

  static PushSubscription? _findSubscription(
    List<PushSubscription> subs,
    String type,
  ) {
    for (final sub in subs) {
      if (sub.subType == type && sub.leagueId == null && sub.isActive) {
        return sub;
      }
    }
    return null;
  }

  // ── 关注联赛提醒 ──────────────────────────────────

  Widget _leagueSection() {
    final leaguesAsync = ref.watch(followedLeaguesProvider);
    final subsAsync = ref.watch(pushSubscriptionsProvider);

    if (leaguesAsync.isLoading || subsAsync.isLoading) {
      return const Card(
        child: ListTile(title: Text('关注联赛提醒'), subtitle: Text('加载中…')),
      );
    }
    if (leaguesAsync.hasError || subsAsync.hasError) {
      final error = leaguesAsync.error ?? subsAsync.error;
      return Card(
        child: ListTile(
          title: const Text('关注联赛提醒'),
          subtitle: Text(
            error.toString(),
            style: const TextStyle(fontSize: 12),
          ),
        ),
      );
    }

    final leagues = leaguesAsync.value ?? const <LeagueItem>[];
    final subs = subsAsync.value ?? const <PushSubscription>[];

    if (leagues.isEmpty) {
      return const Card(
        child: ListTile(
          leading: Icon(Icons.public_off, color: AppColors.textMuted),
          title: Text('关注联赛提醒'),
          subtitle: Text(
            '尚未关注任何联赛，可在首页关注后单独开启提醒',
            style: TextStyle(color: AppColors.textMuted, fontSize: 12),
          ),
        ),
      );
    }

    final rows = <Widget>[];
    for (var i = 0; i < leagues.length; i++) {
      final league = leagues[i];
      final leagueSubs = subs
          .where((s) => s.isActive && s.leagueId == league.id)
          .toList();
      final enabled = leagueSubs.isNotEmpty;
      if (i > 0) rows.add(const Divider(height: 1));
      rows.add(
        ListTile(
          title: Text(league.name),
          subtitle: Text(
            enabled
                ? '已开启 ${leagueSubs.length} 项提醒，点击行可调整时机'
                : '未开启提醒',
            style: const TextStyle(color: AppColors.textMuted, fontSize: 12),
          ),
          trailing: Switch(
            value: enabled,
            onChanged: _busy
                ? null
                : (value) => _toggleLeague(league, leagueSubs, value),
          ),
          onTap: _busy
              ? null
              : () => _openLeagueTimingSheet(league, leagueSubs),
        ),
      );
    }

    return Card(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Padding(
            padding: EdgeInsets.fromLTRB(16, 14, 16, 4),
            child: Text(
              '关注联赛提醒',
              style: TextStyle(fontWeight: FontWeight.w600),
            ),
          ),
          ...rows,
        ],
      ),
    );
  }

  Future<void> _toggleLeague(
    LeagueItem league,
    List<PushSubscription> leagueSubs,
    bool value,
  ) async {
    final repo = ref.read(pushRepositoryProvider);
    await _run(
      () async {
        if (value) {
          for (final (type, _) in _leagueTypes) {
            if (!leagueSubs.any((s) => s.subType == type)) {
              await repo.upsertSubscription(type, leagueId: league.id);
            }
          }
        } else {
          for (final sub in leagueSubs) {
            await repo.deleteSubscription(sub.id);
          }
        }
      },
      success: value ? '已开启${league.name}提醒' : '已关闭${league.name}提醒',
    );
    ref.invalidate(pushSubscriptionsProvider);
  }

  Future<void> _openLeagueTimingSheet(
    LeagueItem league,
    List<PushSubscription> leagueSubs,
  ) async {
    final selected = <String, bool>{
      for (final (type, _) in _leagueTypes)
        type: leagueSubs.any((s) => s.subType == type),
    };

    final result = await showModalBottomSheet<Map<String, bool>>(
      context: context,
      showDragHandle: true,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSheetState) => SafeArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
                child: Text(
                  '${league.name} 提醒时机',
                  style: const TextStyle(fontWeight: FontWeight.w600),
                ),
              ),
              for (final (type, label) in _leagueTypes)
                CheckboxListTile(
                  value: selected[type] ?? false,
                  title: Text(label),
                  onChanged: (value) =>
                      setSheetState(() => selected[type] = value ?? false),
                ),
              Padding(
                padding: const EdgeInsets.all(16),
                child: SizedBox(
                  width: double.infinity,
                  child: FilledButton(
                    onPressed: () => Navigator.pop(ctx, selected),
                    child: const Text('保存'),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
    if (result == null) return;

    final repo = ref.read(pushRepositoryProvider);
    await _run(
      () async {
        for (final (type, _) in _leagueTypes) {
          final want = result[type] ?? false;
          PushSubscription? existing;
          for (final sub in leagueSubs) {
            if (sub.subType == type) {
              existing = sub;
              break;
            }
          }
          if (want && existing == null) {
            await repo.upsertSubscription(type, leagueId: league.id);
          } else if (!want && existing != null) {
            await repo.deleteSubscription(existing.id);
          }
        }
      },
      success: '提醒时机已更新',
    );
    ref.invalidate(pushSubscriptionsProvider);
  }

  // ── 通知历史 ──────────────────────────────────────

  Widget _historySection() {
    final unread = ref.watch(pushUnreadCountProvider).value ?? 0;
    return ref.watch(pushHistoryProvider).when(
          loading: () => const Card(
            child: ListTile(title: Text('通知历史'), subtitle: Text('加载中…')),
          ),
          error: (e, _) => Card(
            child: ListTile(
              title: const Text('通知历史'),
              subtitle: Text(e.toString(), style: const TextStyle(fontSize: 12)),
            ),
          ),
          data: (items) {
            if (items.isEmpty) {
              return const Card(
                child: ListTile(
                  leading: Icon(Icons.inbox_outlined, color: AppColors.textMuted),
                  title: Text('通知历史'),
                  subtitle: Text(
                    '暂无推送记录',
                    style: TextStyle(color: AppColors.textMuted, fontSize: 12),
                  ),
                ),
              );
            }
            return Card(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Padding(
                    padding: const EdgeInsets.fromLTRB(16, 14, 16, 4),
                    child: Row(
                      children: [
                        const Text(
                          '通知历史',
                          style: TextStyle(fontWeight: FontWeight.w600),
                        ),
                        const Spacer(),
                        if (unread > 0) ...[
                          Text(
                            '$unread 条未读',
                            style: const TextStyle(
                              color: AppColors.gold,
                              fontSize: 12,
                            ),
                          ),
                          TextButton(
                            onPressed: _busy ? null : _markAllRead,
                            child: const Text(
                              '全部已读',
                              style: TextStyle(fontSize: 12),
                            ),
                          ),
                        ],
                      ],
                    ),
                  ),
                  for (var i = 0; i < items.length; i++) ...[
                    if (i > 0) const Divider(height: 1),
                    _historyTile(items[i]),
                  ],
                ],
              ),
            );
          },
        );
  }

  Future<void> _markAllRead() async {
    await _run(
      () async {
        await ref.read(pushRepositoryProvider).markAllRead();
      },
      success: '已全部标记已读',
    );
    ref.invalidate(pushHistoryProvider);
    ref.invalidate(pushUnreadCountProvider);
  }

  Widget _historyTile(PushHistoryEntry item) {
    return ListTile(
      leading: Icon(
        item.isUnread
            ? Icons.mark_email_unread_outlined
            : Icons.mark_email_read_outlined,
        color: item.isUnread ? AppColors.gold : AppColors.textMuted,
      ),
      title: Text(item.title),
      subtitle: Text(
        [
          if (item.body != null && item.body!.isNotEmpty) item.body!,
          pushSubTypeLabel(item.subType),
          _formatDateTime(item.sentAt ?? item.createdAt),
        ].join(' · '),
        style: const TextStyle(color: AppColors.textMuted, fontSize: 12),
      ),
      trailing: item.matchId != null && item.matchId!.isNotEmpty
          ? const Icon(Icons.chevron_right)
          : null,
      onTap: () async {
        if (item.isUnread) {
          try {
            await ref.read(pushRepositoryProvider).markRead(item.id);
          } catch (_) {
            // 已读上报失败不阻断跳转
          }
          ref.invalidate(pushHistoryProvider);
          ref.invalidate(pushUnreadCountProvider);
        }
        final matchId = item.matchId;
        if (matchId != null && matchId.isNotEmpty && mounted) {
          context.push('/match/$matchId');
        }
      },
    );
  }

  static String _formatDateTime(DateTime? time) {
    if (time == null) return '';
    final y = time.year.toString().padLeft(4, '0');
    final mo = time.month.toString().padLeft(2, '0');
    final d = time.day.toString().padLeft(2, '0');
    final h = time.hour.toString().padLeft(2, '0');
    final mi = time.minute.toString().padLeft(2, '0');
    return '$y-$mo-$d $h:$mi';
  }
}
