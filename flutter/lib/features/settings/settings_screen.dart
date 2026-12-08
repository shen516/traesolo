import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/config.dart';
import '../../core/providers.dart';
import '../../core/theme.dart';
import '../../data/models/user.dart';
import '../auth/auth_state.dart';

/// 设置聚合页，浅色主题，对齐 design/设置.png。
///
/// 账号设置（个人资料/修改密码/消息提醒）、数据设置（推送开关/刷新频率/默认联赛，
/// 对接 GET/PUT /users/{id}/preferences）、关于（版本/协议/隐私）、退出登录。
class SettingsScreen extends ConsumerStatefulWidget {
  const SettingsScreen({super.key});

  @override
  ConsumerState<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends ConsumerState<SettingsScreen> {
  static const _refreshOptions = {
    'realtime': '实时',
    '5min': '5 分钟',
    '15min': '15 分钟',
    '30min': '30 分钟',
    '1hour': '1 小时',
  };

  bool _saving = false;

  int? get _userId {
    final id = ref.read(authProvider).user?.id;
    return id is int ? id : null;
  }

  Future<void> _save(
    String message, {
    bool? pushNotification,
    String? refreshRate,
    String? defaultLeagueId,
  }) async {
    final userId = _userId;
    if (userId == null || _saving) return;
    setState(() => _saving = true);
    try {
      await ref.read(userRepositoryProvider).updatePreferences(
            userId,
            pushNotification: pushNotification,
            refreshRate: refreshRate,
            defaultLeagueId: defaultLeagueId,
          );
      ref.invalidate(userPreferencesProvider);
      if (mounted) {
        ScaffoldMessenger.of(context)
          ..hideCurrentSnackBar()
          ..showSnackBar(SnackBar(content: Text(message)));
      }
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context)
          ..hideCurrentSnackBar()
          ..showSnackBar(const SnackBar(content: Text('保存失败，请重试')));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _pickRefreshRate(UserPreferences pref) async {
    final value = await showModalBottomSheet<String>(
      context: context,
      builder: (ctx) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: _refreshOptions.entries
              .map((e) => ListTile(
                    title: Text(e.value),
                    trailing: e.key == pref.refreshRate
                        ? const Icon(Icons.check, color: LightColors.primary)
                        : null,
                    onTap: () => Navigator.pop(ctx, e.key),
                  ))
              .toList(),
        ),
      ),
    );
    if (value != null && value != pref.refreshRate) {
      await _save('刷新频率已更新', refreshRate: value);
    }
  }

  Future<void> _pickDefaultLeague(UserPreferences pref) async {
    final leagues = await ref.read(leagueRepositoryProvider).selectable();
    if (!mounted) return;
    final value = await showModalBottomSheet<String>(
      context: context,
      builder: (ctx) => SafeArea(
        child: ListView(
          shrinkWrap: true,
          children: [
            ListTile(
              title: const Text('不设置默认联赛'),
              trailing: pref.defaultLeagueId.isEmpty
                  ? const Icon(Icons.check, color: LightColors.primary)
                  : null,
              onTap: () => Navigator.pop(ctx, ''),
            ),
            ...leagues.map((l) => ListTile(
                  title: Text(l.name),
                  trailing: l.id == pref.defaultLeagueId
                      ? const Icon(Icons.check, color: LightColors.primary)
                      : null,
                  onTap: () => Navigator.pop(ctx, l.id),
                )),
          ],
        ),
      ),
    );
    if (value != null && value != pref.defaultLeagueId) {
      await _save('默认联赛已更新', defaultLeagueId: value);
    }
  }

  Future<void> _logout() async {
    final confirm = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('退出登录'),
        content: const Text('确定退出当前账号？'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('取消'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('退出', style: TextStyle(color: LightColors.red)),
          ),
        ],
      ),
    );
    if (confirm == true) {
      await ref.read(authProvider.notifier).logout();
    }
  }

  void _showProfile() {
    final user = ref.read(authProvider).user;
    showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('个人资料'),
        content: Text(
          '用户名：${user?.username ?? '-'}\n'
          '邮箱：${user?.email ?? '未设置'}\n'
          '角色：${ref.read(authProvider).roles.join('、')}',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('知道了'),
          ),
        ],
      ),
    );
  }

  void _showLegal(String title, String body) {
    showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(title),
        content: Text(body),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('知道了'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final prefAsync = ref.watch(userPreferencesProvider);
    return Theme(
      data: buildLightPageTheme(),
      child: Scaffold(
        appBar: AppBar(title: const Text('设置')),
        body: prefAsync.when(
          loading: () => const Center(child: CircularProgressIndicator()),
          error: (e, _) => _SettingsError(
            message: '偏好加载失败，请下拉重试',
            onRetry: () => ref.invalidate(userPreferencesProvider),
          ),
          data: (pref) => RefreshIndicator(
            onRefresh: () async => ref.refresh(userPreferencesProvider),
            child: ListView(
              padding: const EdgeInsets.all(16),
              children: [
                _SectionTitle('账号设置'),
                _SettingsGroup(children: [
                  _SettingsTile(
                    icon: Icons.person_outline,
                    title: '个人资料',
                    onTap: _showProfile,
                  ),
                  _SettingsTile(
                    icon: Icons.lock_outline,
                    title: '修改密码',
                    onTap: () => context.push('/change-password'),
                  ),
                  _SettingsTile(
                    icon: Icons.notifications_outlined,
                    title: '消息提醒',
                    subtitle: '赛前/开赛/完赛提醒与免打扰',
                    onTap: () => context.push('/notification-settings'),
                  ),
                ]),
                const SizedBox(height: 16),
                _SectionTitle('数据设置'),
                _SettingsGroup(children: [
                  SwitchListTile(
                    secondary: const Icon(Icons.campaign_outlined,
                        color: LightColors.primary),
                    title: const Text('预测通知'),
                    subtitle: const Text('有新预测结果时提醒',
                        style: TextStyle(fontSize: 12)),
                    value: pref.pushNotification,
                    onChanged: _saving
                        ? null
                        : (v) => _save(v ? '预测通知已开启' : '预测通知已关闭',
                            pushNotification: v),
                  ),
                  _SettingsTile(
                    icon: Icons.sync,
                    title: '数据刷新频率',
                    trailing: Text(
                      _refreshOptions[pref.refreshRate] ?? pref.refreshRate,
                      style: const TextStyle(
                          color: LightColors.textSecondary, fontSize: 13),
                    ),
                    onTap: () => _pickRefreshRate(pref),
                  ),
                  _SettingsTile(
                    icon: Icons.sports_soccer,
                    title: '默认联赛',
                    trailing: Text(
                      pref.defaultLeagueId.isEmpty ? '未设置' : pref.defaultLeagueId,
                      style: const TextStyle(
                          color: LightColors.textSecondary, fontSize: 13),
                    ),
                    onTap: () => _pickDefaultLeague(pref),
                  ),
                ]),
                const SizedBox(height: 16),
                _SectionTitle('关于'),
                _SettingsGroup(children: [
                  _SettingsTile(
                    icon: Icons.history,
                    title: '版本信息',
                    trailing: Text(
                      'v${AppConfig.appVersion}',
                      style: const TextStyle(
                          color: LightColors.textSecondary, fontSize: 13),
                    ),
                    onTap: () => context.push('/releases'),
                  ),
                  _SettingsTile(
                    icon: Icons.description_outlined,
                    title: '用户协议',
                    onTap: () => _showLegal(
                      '用户协议',
                      '本应用仅供学习、研究与数据分析使用，'
                          '所有数据与预测内容均不构成任何投注建议，'
                          '请勿将分析结果用于任何形式的赌博活动。',
                    ),
                  ),
                  _SettingsTile(
                    icon: Icons.privacy_tip_outlined,
                    title: '隐私说明',
                    onTap: () => _showLegal(
                      '隐私说明',
                      '应用仅在您登录后采集账号相关数据用于提供分析服务，'
                          '不会向任何第三方出售您的个人信息。'
                          '详情请见 Web 端隐私政策。',
                    ),
                  ),
                  _SettingsTile(
                    icon: Icons.info_outline,
                    title: '关于与免责声明',
                    onTap: () => context.push('/about'),
                  ),
                ]),
                const SizedBox(height: 24),
                SizedBox(
                  height: 44,
                  child: OutlinedButton(
                    style: OutlinedButton.styleFrom(
                      foregroundColor: LightColors.red,
                      side: const BorderSide(color: LightColors.red),
                    ),
                    onPressed: _saving ? null : _logout,
                    child: const Text('退出登录'),
                  ),
                ),
                const SizedBox(height: 12),
                const Text(
                  AppConfig.disclaimer,
                  textAlign: TextAlign.center,
                  style: TextStyle(
                      color: LightColors.textSecondary, fontSize: 11),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _SectionTitle extends StatelessWidget {
  const _SectionTitle(this.text);

  final String text;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(left: 4, bottom: 8),
      child: Text(
        text,
        style: const TextStyle(
          color: LightColors.textSecondary,
          fontSize: 12,
          fontWeight: FontWeight.w600,
        ),
      ),
    );
  }
}

class _SettingsGroup extends StatelessWidget {
  const _SettingsGroup({required this.children});

  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    return Card(
      margin: EdgeInsets.zero,
      child: Column(
        children: [
          for (var i = 0; i < children.length; i++) ...[
            if (i > 0) const Divider(height: 1, indent: 52),
            children[i],
          ],
        ],
      ),
    );
  }
}

class _SettingsTile extends StatelessWidget {
  const _SettingsTile({
    required this.icon,
    required this.title,
    this.subtitle,
    this.trailing,
    this.onTap,
  });

  final IconData icon;
  final String title;
  final String? subtitle;
  final Widget? trailing;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    return ListTile(
      leading: Icon(icon, color: LightColors.primary),
      title: Text(title),
      subtitle: subtitle == null
          ? null
          : Text(subtitle!,
              style:
                  const TextStyle(color: LightColors.textSecondary, fontSize: 12)),
      trailing: trailing ?? const Icon(Icons.chevron_right),
      onTap: onTap,
    );
  }
}

class _SettingsError extends StatelessWidget {
  const _SettingsError({required this.message, required this.onRetry});

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          const Icon(Icons.cloud_off, size: 48, color: LightColors.textSecondary),
          const SizedBox(height: 12),
          Text(message, style: const TextStyle(color: LightColors.textSecondary)),
          const SizedBox(height: 16),
          FilledButton(onPressed: onRetry, child: const Text('重新加载')),
        ],
      ),
    );
  }
}
