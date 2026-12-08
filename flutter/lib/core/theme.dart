import 'package:flutter/material.dart';

/// 对齐 Web `main.css` 深色职业分析色板。
class AppColors {
  AppColors._();

  static const bgPrimary = Color(0xFF0D1B30);
  static const bgSecondary = Color(0xFF132544);
  static const bgCard = Color(0xFF1A3358);
  static const bgHover = Color(0xFF23406A);
  static const border = Color(0xFF2D4F7A);

  static const textPrimary = Color(0xFFF4F8FD);
  static const textSecondary = Color(0xFFC5D2E6);
  static const textMuted = Color(0xFF9AADC8);

  static const gold = Color(0xFFFFD700);
  static const green = Color(0xFF3DFF9A);
  static const blue = Color(0xFF4DE0FF);
  static const red = Color(0xFFFF6B78);
  static const orange = Color(0xFFFFB14A);
}

/// 浅色主题令牌：对齐 `design/赛事预测APP UI 规范.png`（主蓝 #2F6BFF、浅底 #F5F7FA）。
/// 仅用于按设计稿还原的新页面（局部 Theme 包裹），不改动全站深色 AppColors。
class LightColors {
  LightColors._();

  static const primary = Color(0xFF2F6BFF);
  static const primarySoft = Color(0xFF5F8FFF);
  static const bg = Color(0xFFF5F7FA);
  static const card = Color(0xFFFFFFFF);
  static const textPrimary = Color(0xFF1F2937);
  static const textSecondary = Color(0xFF6B7280);
  static const border = Color(0xFFE5E7EB);

  static const green = Color(0xFF22C55E);
  static const red = Color(0xFFEF4444);
  static const orange = Color(0xFFF59E0B);
}

/// 浅色页面主题：新页面用 `Theme(data: buildLightPageTheme(), child: ...)` 包裹。
ThemeData buildLightPageTheme() {
  final base = ThemeData(
    useMaterial3: true,
    brightness: Brightness.light,
    scaffoldBackgroundColor: LightColors.bg,
    colorScheme: const ColorScheme.light(
      primary: LightColors.primary,
      secondary: LightColors.primarySoft,
      surface: LightColors.card,
      error: LightColors.red,
      onPrimary: Colors.white,
      onSurface: LightColors.textPrimary,
    ),
  );

  return base.copyWith(
    appBarTheme: const AppBarTheme(
      backgroundColor: LightColors.card,
      foregroundColor: LightColors.textPrimary,
      elevation: 0,
      centerTitle: true,
      surfaceTintColor: Colors.transparent,
    ),
    cardTheme: CardThemeData(
      color: LightColors.card,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: const BorderSide(color: LightColors.border),
      ),
    ),
    chipTheme: base.chipTheme.copyWith(
      backgroundColor: LightColors.card,
      selectedColor: LightColors.primary,
      side: const BorderSide(color: LightColors.border),
      labelStyle: const TextStyle(color: LightColors.textSecondary, fontSize: 12),
      secondaryLabelStyle: const TextStyle(color: Colors.white, fontSize: 12),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
    ),
    dividerColor: LightColors.border,
    textTheme: base.textTheme.apply(
      bodyColor: LightColors.textPrimary,
      displayColor: LightColors.textPrimary,
    ),
  );
}

ThemeData buildAppTheme() {
  final base = ThemeData(
    useMaterial3: true,
    brightness: Brightness.dark,
    scaffoldBackgroundColor: AppColors.bgPrimary,
    colorScheme: const ColorScheme.dark(
      primary: AppColors.blue,
      secondary: AppColors.gold,
      surface: AppColors.bgSecondary,
      error: AppColors.red,
      onPrimary: AppColors.bgPrimary,
      onSecondary: AppColors.bgPrimary,
      onSurface: AppColors.textPrimary,
      onError: AppColors.textPrimary,
    ),
  );

  return base.copyWith(
    appBarTheme: const AppBarTheme(
      backgroundColor: AppColors.bgSecondary,
      foregroundColor: AppColors.textPrimary,
      elevation: 0,
      centerTitle: true,
    ),
    cardTheme: CardThemeData(
      color: AppColors.bgCard,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(10),
        side: const BorderSide(color: AppColors.border),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: AppColors.bgCard,
      labelStyle: const TextStyle(color: AppColors.textMuted),
      hintStyle: const TextStyle(color: AppColors.textMuted),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: AppColors.border),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: AppColors.border),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: AppColors.blue),
      ),
    ),
    elevatedButtonTheme: ElevatedButtonThemeData(
      style: ElevatedButton.styleFrom(
        backgroundColor: AppColors.blue,
        foregroundColor: AppColors.bgPrimary,
        minimumSize: const Size.fromHeight(48),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
      ),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: AppColors.bgSecondary,
      indicatorColor: AppColors.bgHover,
      labelTextStyle: WidgetStatePropertyAll(
        const TextStyle(color: AppColors.textSecondary, fontSize: 12),
      ),
    ),
    snackBarTheme: const SnackBarThemeData(
      backgroundColor: AppColors.bgCard,
      contentTextStyle: TextStyle(color: AppColors.textPrimary),
    ),
    dividerColor: AppColors.border,
    textTheme: base.textTheme.apply(
      bodyColor: AppColors.textPrimary,
      displayColor: AppColors.textPrimary,
    ),
  );
}
