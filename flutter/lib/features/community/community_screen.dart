import 'package:flutter/material.dart';

import '../../core/config.dart';
import '../../core/theme.dart';

/// 社区页（占位，阶段3 对接专家/推荐/资讯内容流）。
///
/// 产品边界：仅供学习/研究/数据分析，不构成投注建议。
class CommunityScreen extends StatelessWidget {
  const CommunityScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('社区')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: const [
          Card(
            child: Padding(
              padding: EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(Icons.forum_outlined, size: 48, color: AppColors.gold),
                  SizedBox(height: 12),
                  Text(
                    '社区建设中',
                    style:
                        TextStyle(fontSize: 18, fontWeight: FontWeight.w600),
                  ),
                  SizedBox(height: 8),
                  Text(
                    '专家推荐、热门专家连中榜、资讯内容流将在此展示，含专家命中/连中统计。',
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
