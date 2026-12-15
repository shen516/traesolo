import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../profile/notification_providers.dart';

class MainShell extends ConsumerStatefulWidget {
  const MainShell({super.key, required this.navigationShell});

  final StatefulNavigationShell navigationShell;

  @override
  ConsumerState<MainShell> createState() => _MainShellState();
}

class _MainShellState extends ConsumerState<MainShell>
    with WidgetsBindingObserver {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // 回到前台时刷新未读角标（失败静默）
    if (state == AppLifecycleState.resumed) {
      ref.invalidate(pushUnreadCountProvider);
    }
  }

  /// 未读角标（PRD §5.5：角标用 `/push/unread_count`）
  Widget _withBadge(int unread, Widget icon) {
    if (unread <= 0) return icon;
    return Badge(
      label: Text(unread > 99 ? '99+' : '$unread'),
      child: icon,
    );
  }

  @override
  Widget build(BuildContext context) {
    final unread = ref.watch(pushUnreadCountProvider).value ?? 0;

    return Scaffold(
      body: widget.navigationShell,
      bottomNavigationBar: NavigationBar(
        selectedIndex: widget.navigationShell.currentIndex,
        onDestinationSelected: widget.navigationShell.goBranch,
        destinations: [
          const NavigationDestination(
            icon: Icon(Icons.home_outlined),
            selectedIcon: Icon(Icons.home),
            label: '首页',
            tooltip: '首页',
          ),
          const NavigationDestination(
            icon: Icon(Icons.scoreboard_outlined),
            selectedIcon: Icon(Icons.scoreboard),
            label: '比分',
            tooltip: '比分',
          ),
          const NavigationDestination(
            icon: Icon(Icons.insights_outlined),
            selectedIcon: Icon(Icons.insights),
            label: '预测',
            tooltip: '预测',
          ),
          const NavigationDestination(
            icon: Icon(Icons.sports_esports_outlined),
            selectedIcon: Icon(Icons.sports_esports),
            label: '模拟',
            tooltip: '模拟',
          ),
          NavigationDestination(
            icon: _withBadge(unread, const Icon(Icons.person_outline)),
            selectedIcon: _withBadge(unread, const Icon(Icons.person)),
            label: '我的',
            tooltip: unread > 0 ? '我的（$unread 条未读提醒）' : '我的',
          ),
        ],
      ),
    );
  }
}
