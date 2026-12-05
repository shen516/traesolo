import 'package:flutter/material.dart';

import '../../core/config.dart';
import '../../core/theme.dart';

/// 开奖页（占位，阶段3 对接开奖信息）。
///
/// 产品边界：仅供学习/研究/数据分析，不构成投注建议。
class LotteryScreen extends StatelessWidget {
  const LotteryScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('开奖')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: const [
          Card(
            child: Padding(
              padding: EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(Icons.emoji_events_outlined,
                      size: 48, color: AppColors.gold),
                  SizedBox(height: 12),
                  Text(
                    '开奖页建设中',
                    style:
                        TextStyle(fontSize: 18, fontWeight: FontWeight.w600),
                  ),
                  SizedBox(height: 8),
                  Text(
                    '竞彩/北单/足彩开奖信息将在此展示，含期号、赛果与状态。',
                    style: TextStyle(color: AppColors.textSecondary, height: 1.45),
                  ),
                  SizedBox(height: 10),
                  Text(
                    AppConfig.disclaimer,
                    style: TextStyle(color: AppColors.textMuted, height: 1.4),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
