import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'app.dart';
import 'core/config.dart';
import 'core/notification/firebase_bootstrap.dart';
import 'core/providers.dart';
import 'features/auth/auth_state.dart';
import 'router.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  if (AppConfig.isProd && !AppConfig.apiUsesHttps) {
    debugPrint(
      '警告: APP_ENV=prod 但 API_BASE_URL 非 HTTPS，请用 dart-define 修正。',
    );
  }

  // ProviderContainer 提前创建：供 FCM 回调（Token 轮换重上报）在 runApp 后访问
  final container = ProviderContainer();

  // Firebase / FCM（A1 Phase 5.4）：配置文件未就位时静默降级
  await FirebaseBootstrap.initialize(
    onDeepLink: navigateToDeepLink,
    onTokenRefresh: (_) {
      // Token 轮换时重新上报（未登录则由 syncDevice 内部静默失败）
      if (container.read(authProvider).isAuthenticated) {
        container.read(pushRepositoryProvider).syncDevice();
      }
    },
  );

  runApp(
    UncontrolledProviderScope(container: container, child: const TraeSoloApp()),
  );
}
