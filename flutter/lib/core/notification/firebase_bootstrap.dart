import 'dart:async';

import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';

/// Firebase 初始化 + FCM 消息路由（A1 Phase 5.4）。
///
/// 设计约束：`google-services.json` / `GoogleService-Info.plist` 未就位时
/// [initialize] 返回 false，所有 FCM 能力静默降级，构建与运行不受影响。
/// 配置文件就位后无需改任何业务代码。
///
/// firebase_messaging 17+ 采用 FID（Firebase Installation ID）直发模型：
/// [register] 完成后 [FirebaseMessaging.onRegistered] 下发 FID，
/// 后端将其作为 FCM HTTP v1 `message.token` 的发送目标。
class FirebaseBootstrap {
  FirebaseBootstrap._();

  /// Firebase 是否初始化成功（PushGateway 据此开启 Token 链路）
  static bool available = false;

  /// 当前设备 FID（Firebase Installation ID），即推送直发目标；
  /// null 表示尚未注册成功。
  static String? currentFid;

  /// 初始化 Firebase 并注册消息路由回调。
  ///
  /// [onDeepLink]：通知点击后的跳转地址（如 `/match/123`）。
  /// [onTokenRefresh]：FID 注册/轮换回调（由调用方决定是否重新上报）。
  static Future<bool> initialize({
    required void Function(String location) onDeepLink,
    required void Function(String fid) onTokenRefresh,
  }) async {
    if (kIsWeb) return false;
    if (defaultTargetPlatform != TargetPlatform.android &&
        defaultTargetPlatform != TargetPlatform.iOS) {
      return false;
    }
    try {
      await Firebase.initializeApp();
    } catch (_) {
      // 配置文件未就位（google-services.json / GoogleService-Info.plist 缺失）
      debugPrint('Firebase 未配置，推送通道降级为不可用');
      return false;
    }

    // FID 注册与轮换：register() 完成后 onRegistered 下发 FID；
    // 设备恢复出厂/清数据/长期未用都会重新下发
    final fidReady = Completer<void>();
    FirebaseMessaging.instance.onRegistered.listen((fid) {
      currentFid = fid;
      if (!fidReady.isCompleted) fidReady.complete();
      onTokenRefresh(fid);
    });
    try {
      await FirebaseMessaging.instance.register();
      await fidReady.future.timeout(const Duration(seconds: 10));
    } catch (e) {
      debugPrint('FCM 注册失败，推送通道降级为不可用: $e');
      return false;
    }
    available = true;

    // 后台消息处理器（应用在后台/被杀死时，系统托盘自动展示通知）
    FirebaseMessaging.onBackgroundMessage(firebaseMessagingBackgroundHandler);

    // 通知点击深链：后台点击（App 存活）
    FirebaseMessaging.onMessageOpenedApp.listen((msg) {
      final loc = _deepLinkLocation(msg.data);
      if (loc != null) onDeepLink(loc);
    });

    // 通知点击深链：冷启动（App 被杀死时点击通知打开）
    unawaited(
      FirebaseMessaging.instance.getInitialMessage().then((msg) {
        if (msg == null) return;
        final loc = _deepLinkLocation(msg.data);
        if (loc != null) onDeepLink(loc);
      }),
    );

    return true;
  }

  /// 从 FCM data payload 解析深链位置；无 match_id 时返回 null（仅展示不跳转）。
  static String? _deepLinkLocation(Map<String, dynamic> data) {
    final matchId = data['match_id'];
    if (matchId == null || matchId.toString().isEmpty) return null;
    return '/match/$matchId';
  }
}

/// 后台消息处理器必须为顶层函数（保留入口防被 tree-shaking 移除）。
@pragma('vm:entry-point')
Future<void> firebaseMessagingBackgroundHandler(RemoteMessage message) async {
  await Firebase.initializeApp();
  // 后台通知由系统托盘展示；此处仅保证 Firebase 已初始化
}
