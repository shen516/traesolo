import 'package:flutter/material.dart';

import '../../core/theme.dart';

/// 首页宫格模块落地页（建设中占位）。
///
/// 供 /bigdata、/daily500、/football-trend 等尚未实现完整功能的入口使用，
/// 避免「建设中」SnackBar，提供明确页面反馈。
/// 产品边界：仅供学习/研究/数据分析，不构成投注建议。
class ModulePlaceholderScreen extends StatelessWidget {
  const ModulePlaceholderScreen({
    super.key,
    required this.title,
    required this.icon,
    this.description,
  });

  final String title;
  final String icon;
  final String? description;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(title)),
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Text(icon, style: const TextStyle(fontSize: 56)),
              const SizedBox(height: 16),
              Text(
                '$title 建设中',
                style: const TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.w600,
                ),
              ),
              const SizedBox(height: 8),
              Text(
                description ?? '该模块功能正在完善，敬请期待。',
                textAlign: TextAlign.center,
                style: const TextStyle(
                  color: AppColors.textSecondary,
                  fontSize: 13,
                ),
              ),
              const SizedBox(height: 8),
              const Text(
                '仅供学习研究，不构成投注建议',
                style: TextStyle(color: AppColors.textMuted, fontSize: 11),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
