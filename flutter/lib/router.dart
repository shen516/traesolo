import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import 'data/models/simulation.dart';
import 'features/about/about_screen.dart';
import 'features/about/release_history_screen.dart';
import 'features/auth/auth_state.dart';
import 'features/auth/change_password_screen.dart';
import 'features/auth/login_screen.dart';
import 'features/bets/bet_detail_screen.dart';
import 'features/bets/my_simulation_bets_screen.dart';
import 'features/community/community_screen.dart';
import 'features/content/coupons_screen.dart';
import 'features/content/experts_screen.dart';
import 'features/content/news_screen.dart';
import 'features/content/simulation_pick_screen.dart';
import 'features/data/data_screen.dart';
import 'features/home/home_screen.dart';
import 'features/home/module_placeholder_screen.dart';
import 'features/jingcai/jclq_lq_trade_screen.dart';
import 'features/jingcai/jclq_lq_prediction_screen.dart';
import 'features/jingcai/jingcai_screen.dart';
import 'features/lottery/lottery_screen.dart';
import 'features/match_detail/match_detail_screen.dart';
import 'features/matches/matches_screen.dart';
import 'features/profile/notification_settings_screen.dart';
import 'features/profile/profile_screen.dart';
import 'features/predictions/prediction_list_screen.dart';
import 'features/score/score_screen.dart';
import 'features/settings/settings_screen.dart';
import 'features/shell/main_shell.dart';
import 'features/shell/sport_tab_screens.dart';
import 'features/team_detail/team_detail_screen.dart';

final _rootKey = GlobalKey<NavigatorState>();
final _shellKey = GlobalKey<NavigatorState>();

GoRouter? _routerRef;

/// FCM 通知点击深链跳转（A1 Phase 5.4，见 firebase_bootstrap.dart）。
/// 未登录时由 GoRouter redirect 守卫自动落到 /login。
void navigateToDeepLink(String location) {
  _routerRef?.push(location);
}

final routerProvider = Provider<GoRouter>((ref) {
  final authNotifier = ref.read(authProvider.notifier);

  final router = GoRouter(
    navigatorKey: _rootKey,
    initialLocation: '/home',
    refreshListenable: authNotifier.authListenable,
    redirect: (context, state) {
      final auth = ref.read(authProvider);
      if (!auth.initialized) return null;

      final loc = state.matchedLocation;
      final loggingIn = loc == '/login';
      final changingPwd = loc == '/change-password';

      if (!auth.isAuthenticated) {
        return loggingIn ? null : '/login';
      }
      if (auth.mustChangePassword) {
        return changingPwd ? null : '/change-password';
      }
      if (loggingIn) {
        return '/home';
      }
      return null;
    },
    routes: [
      GoRoute(
        path: '/login',
        builder: (context, state) => const LoginScreen(),
      ),
      GoRoute(
        path: '/change-password',
        builder: (context, state) => const ChangePasswordScreen(),
      ),
      GoRoute(
        path: '/teams/:id',
        parentNavigatorKey: _rootKey,
        builder: (context, state) {
          final id = state.pathParameters['id']!;
          return TeamDetailScreen(teamId: id);
        },
      ),
      GoRoute(
        path: '/about',
        parentNavigatorKey: _rootKey,
        builder: (context, state) => const AboutScreen(),
      ),
      GoRoute(
        path: '/releases',
        parentNavigatorKey: _rootKey,
        builder: (context, state) => const ReleaseHistoryScreen(),
      ),
      // 社区/开奖：原底部 Tab 降级为 push 路由（入口在「我的」页）
      GoRoute(
        path: '/community',
        parentNavigatorKey: _rootKey,
        builder: (context, state) => const CommunityScreen(),
      ),
      GoRoute(
        path: '/lottery',
        parentNavigatorKey: _rootKey,
        builder: (context, state) => const LotteryScreen(),
      ),
      GoRoute(
        path: '/bets',
        parentNavigatorKey: _rootKey,
        builder: (context, state) => const MySimulationBetsScreen(),
      ),
      // 方案（模拟投注单）详情；串关整组由列表页 extra 传入
      GoRoute(
        path: '/bets/:id',
        parentNavigatorKey: _rootKey,
        builder: (context, state) {
          final id = int.tryParse(state.pathParameters['id'] ?? '') ?? 0;
          final extra = state.extra;
          return BetDetailScreen(
            betId: id,
            initialLegs:
                extra is List<SimulationBet> ? extra : const <SimulationBet>[],
          );
        },
      ),
      // 赛事预测列表（浅色主题，对齐 design/赛事预测.png）
      GoRoute(
        path: '/predictions',
        parentNavigatorKey: _rootKey,
        builder: (context, state) => const PredictionListScreen(),
      ),
      GoRoute(
        path: '/notification-settings',
        parentNavigatorKey: _rootKey,
        builder: (context, state) => const NotificationSettingsScreen(),
      ),
      // 设置聚合页（浅色主题，对齐 design/设置.png）
      GoRoute(
        path: '/settings',
        parentNavigatorKey: _rootKey,
        builder: (context, state) => const SettingsScreen(),
      ),
      // 竞彩篮球全玩法列表（从竞彩 tab 内入口进入，顶层路由）
      GoRoute(
        path: '/jingcai-lq-trade',
        parentNavigatorKey: _rootKey,
        redirect: (context, state) {
          final auth = ref.read(authProvider);
          if (!auth.canJingcaiLq) return '/jingcai';
          return null;
        },
        builder: (context, state) => const JclqLqTradeScreen(),
      ),
      // 竞彩篮球预测（只读分析，从竞彩 tab 内入口进入，顶层路由）
      GoRoute(
        path: '/jingcai-lq-prediction',
        parentNavigatorKey: _rootKey,
        redirect: (context, state) {
          final auth = ref.read(authProvider);
          if (!auth.canJingcaiLq) return '/jingcai';
          return null;
        },
        builder: (context, state) => const JclqLqPredictionScreen(),
      ),
      // 原底部 Tab 页面降为顶层 push 路由（保持旧入口引用兼容）
      GoRoute(
        path: '/matches',
        parentNavigatorKey: _rootKey,
        builder: (context, state) => const MatchesScreen(),
      ),
      GoRoute(
        path: '/data',
        parentNavigatorKey: _rootKey,
        builder: (context, state) => const DataScreen(),
      ),
      GoRoute(
        path: '/jingcai',
        parentNavigatorKey: _rootKey,
        builder: (context, state) => const JingcaiScreen(),
      ),
      // 内容/营销/模拟选号（阶段4 缺失功能前端）
      GoRoute(
        path: '/experts',
        parentNavigatorKey: _rootKey,
        builder: (context, state) => const ExpertsScreen(),
      ),
      GoRoute(
        path: '/news',
        parentNavigatorKey: _rootKey,
        builder: (context, state) => const NewsScreen(),
      ),
      GoRoute(
        path: '/coupons',
        parentNavigatorKey: _rootKey,
        builder: (context, state) => const CouponsScreen(),
      ),
      GoRoute(
        path: '/simulation-picks',
        parentNavigatorKey: _rootKey,
        builder: (context, state) => const SimulationPickScreen(),
      ),
      // 首页宫格入口落地页（建设中占位，避免 SnackBar）
      GoRoute(
        path: '/bigdata',
        parentNavigatorKey: _rootKey,
        builder: (context, state) => const ModulePlaceholderScreen(
          title: '智能大数据',
          icon: '🤖',
          description: '深度数据模型与特征看板功能正在完善。',
        ),
      ),
      GoRoute(
        path: '/daily500',
        parentNavigatorKey: _rootKey,
        builder: (context, state) => const ModulePlaceholderScreen(
          title: '天天500',
          icon: '10赔1',
          description: '精选赛事分析功能正在完善。',
        ),
      ),
      GoRoute(
        path: '/football-trend',
        parentNavigatorKey: _rootKey,
        builder: (context, state) => const ModulePlaceholderScreen(
          title: '竞足走势图',
          icon: '📈',
          description: '竞足指数走势可视化功能正在完善。',
        ),
      ),
      // 深链 huange://open/match/{id} → /match/:id
      GoRoute(
        path: '/match/:id',
        parentNavigatorKey: _rootKey,
        builder: (context, state) {
          final id = state.pathParameters['id']!;
          return MatchDetailScreen(matchId: id);
        },
      ),
      StatefulShellRoute.indexedStack(
        builder: (context, state, navigationShell) {
          return MainShell(navigationShell: navigationShell);
        },
        branches: [
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: '/home',
                builder: (context, state) => const HomeScreen(),
              ),
            ],
          ),
          StatefulShellBranch(
            navigatorKey: _shellKey,
            routes: [
              GoRoute(
                path: '/score',
                builder: (context, state) => const ScoreScreen(),
              ),
            ],
          ),
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: '/predict-tab',
                builder: (context, state) => const PredictTabScreen(),
              ),
            ],
          ),
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: '/sim-tab',
                builder: (context, state) => const SimTabScreen(),
              ),
            ],
          ),
          StatefulShellBranch(
            routes: [
              GoRoute(
                path: '/profile',
                builder: (context, state) => const ProfileScreen(),
              ),
            ],
          ),
        ],
      ),
    ],
  );

  _routerRef = router;
  ref.onDispose(() => _routerRef = null);
  return router;
});
