/// 内容模块共用小组件（合规条 / 状态面板 / 骨架屏）。
library;

import 'package:flutter/material.dart';

import '../../core/config.dart';
import '../../core/theme.dart';

/// 常驻合规声明条（参考 APP 顶部文案，明确非购彩平台）。
class ComplianceBar extends StatelessWidget {
  const ComplianceBar({super.key, this.text});

  final String? text;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      color: AppColors.bgSecondary,
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      child: Row(
        children: [
          const Icon(Icons.info_outline, size: 14, color: AppColors.gold),
          const SizedBox(width: 6),
          Expanded(
            child: Text(
              text ?? '${AppConfig.appName} 非购彩平台，仅提供官方信息展示',
              style: const TextStyle(
                color: AppColors.textMuted,
                fontSize: 12,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// 简易错误/空态面板。
class ContentStatePane extends StatelessWidget {
  const ContentStatePane.error(this.message, {super.key, this.onRetry})
      : _isError = true;
  const ContentStatePane.empty(this.message, {super.key, this.onRetry})
      : _isError = false;

  final String message;
  final bool _isError;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              _isError ? Icons.error_outline : Icons.inbox_outlined,
              color: _isError ? AppColors.red : AppColors.textMuted,
              size: 40,
            ),
            const SizedBox(height: 12),
            Text(
              message,
              textAlign: TextAlign.center,
              style: const TextStyle(color: AppColors.textMuted),
            ),
            if (_isError && onRetry != null) ...[
              const SizedBox(height: 12),
              TextButton.icon(
                onPressed: onRetry,
                icon: const Icon(Icons.refresh),
                label: const Text('重试'),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

/// 骨架屏（加载中）。
class ContentSkeleton extends StatelessWidget {
  const ContentSkeleton({super.key, this.lines = 3});

  final int lines;

  @override
  Widget build(BuildContext context) {
    return ListView.builder(
      padding: const EdgeInsets.all(12),
      itemCount: lines,
      itemBuilder: (_, _) => Container(
        height: 72,
        margin: const EdgeInsets.only(bottom: 12),
        decoration: BoxDecoration(
          color: AppColors.bgCard,
          borderRadius: BorderRadius.circular(10),
          border: Border.all(color: AppColors.border),
        ),
      ),
    );
  }
}
