import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter/foundation.dart';
import 'package:permission_handler/permission_handler.dart';

import 'firebase_bootstrap.dart';

/// 系统通知权限状态（与 FCM Token 通道解耦）。
enum PushPermissionStatus {
  granted,
  denied,
  permanentlyDenied,
  unsupported,
}

/// 通知能力网关。
///
/// 封装「系统通知权限」与「远端推送 Token」（A1 Phase 5.4）：
/// - [remoteAvailable] 由 Firebase 初始化结果决定（见 [FirebaseBootstrap]），
///   配置文件未就位时 Token 链路静默降级，不伪造占位 Token。
/// - Token 上报/注销链路见 `PushRepository.syncDevice`。
class PushGateway {
  const PushGateway({this.remoteAvailable = false});

  /// 远端推送通道是否已接入（Firebase 初始化成功）
  final bool remoteAvailable;

  /// 远端推送通道是否已接入
  bool get hasTokenProvider => remoteAvailable;

  /// 上报后端的平台标识（与后端 `push_devices.platform` 对齐）
  String get platformName {
    if (kIsWeb) return 'web';
    switch (defaultTargetPlatform) {
      case TargetPlatform.iOS:
        return 'ios';
      case TargetPlatform.android:
        return 'android';
      default:
        return 'unknown';
    }
  }

  bool get _permissionSupported =>
      !kIsWeb &&
      (defaultTargetPlatform == TargetPlatform.android ||
          defaultTargetPlatform == TargetPlatform.iOS);

  Future<PushPermissionStatus> permissionStatus() async {
    if (!_permissionSupported) return PushPermissionStatus.unsupported;
    return _map(await Permission.notification.status);
  }

  /// 申请系统通知权限（PRD：仅在进入消息提醒页/首次订阅时调用）
  Future<PushPermissionStatus> requestPermission() async {
    if (!_permissionSupported) return PushPermissionStatus.unsupported;
    return _map(await Permission.notification.request());
  }

  Future<void> openSystemSettings() => openAppSettings();

  /// 远端推送目标（FID，Firebase Installation ID）；
  /// Firebase 未配置或未注册成功时恒为 null。
  ///
  /// firebase_messaging 17+ 中 getToken/onTokenRefresh 已弃用，
  /// FID 由 FirebaseBootstrap 在 register() 后缓存。
  Future<String?> token() async {
    if (!remoteAvailable) return null;
    return FirebaseBootstrap.currentFid;
  }

  /// iOS：申请 APNs 权限与角标能力（FCM 在 iOS 上依赖 APNs）。
  Future<PushPermissionStatus> requestIosProvisionalPermission() async {
    if (kIsWeb || defaultTargetPlatform != TargetPlatform.iOS) {
      return requestPermission();
    }
    final settings = await FirebaseMessaging.instance.requestPermission(
      provisional: true,
      badge: true,
      alert: true,
      sound: true,
    );
    switch (settings.authorizationStatus) {
      case AuthorizationStatus.authorized:
      case AuthorizationStatus.provisional:
        return PushPermissionStatus.granted;
      case AuthorizationStatus.denied:
      case AuthorizationStatus.deniedPermanently:
      case AuthorizationStatus.notDetermined:
        return PushPermissionStatus.denied;
    }
  }

  static PushPermissionStatus _map(PermissionStatus status) {
    if (status.isGranted || status.isLimited || status.isProvisional) {
      return PushPermissionStatus.granted;
    }
    if (status.isPermanentlyDenied) {
      return PushPermissionStatus.permanentlyDenied;
    }
    if (status.isDenied) return PushPermissionStatus.denied;
    return PushPermissionStatus.unsupported;
  }
}
