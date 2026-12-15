import 'package:flutter/material.dart';

import '../bets/my_simulation_bets_screen.dart';
import '../jingcai/jclq_lq_prediction_screen.dart';
import '../predictions/prediction_list_screen.dart';

/// 底部 Tab 的足篮切换容器（对齐设计稿顶部「竞足/竞蓝」切换样式）。
///
/// 足球/篮球两个子页均为独立嵌入面板（embedInTab），自带数据与权限门控。
class SportTabShell extends StatelessWidget {
  const SportTabShell({
    super.key,
    required this.title,
    required this.football,
    required this.basketball,
  });

  final String title;
  final Widget football;
  final Widget basketball;

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 2,
      child: Scaffold(
        appBar: AppBar(
          title: Text(title),
          bottom: const TabBar(
            tabs: [
              Tab(text: '足球'),
              Tab(text: '篮球'),
            ],
          ),
        ),
        body: TabBarView(
          children: [football, basketball],
        ),
      ),
    );
  }
}

/// 底部「预测」Tab：足球=赛事预测列表；篮球=竞篮预测。
class PredictTabScreen extends StatelessWidget {
  const PredictTabScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return const SportTabShell(
      title: '预测',
      football: PredictionListScreen(embedInTab: true),
      basketball: JclqLqPredictionScreen(embedInTab: true),
    );
  }
}

/// 底部「模拟」Tab：足球=我的模拟投注；篮球=建设中占位。
///
/// 产品边界：仅供学习/研究/数据分析，不构成投注建议。
class SimTabScreen extends StatelessWidget {
  const SimTabScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return const SportTabShell(
      title: '模拟',
      football: MySimulationBetsScreen(embedInTab: true),
      basketball: _BasketballSimPlaceholder(),
    );
  }
}

/// 竞篮模拟方案占位：后端暂无竞篮模拟投注数据，诚实标注建设中。
class _BasketballSimPlaceholder extends StatelessWidget {
  const _BasketballSimPlaceholder();

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(Icons.sports_basketball_outlined,
                size: 56,
                color: Theme.of(context).colorScheme.onSurfaceVariant),
            const SizedBox(height: 16),
            const Text(
              '竞篮模拟方案建设中',
              style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
            ),
            const SizedBox(height: 8),
            Text(
              '竞篮预测数据已就绪，模拟方案功能开发中。\n'
              '可先在「预测」Tab 查看竞篮预测结果作对照。',
              textAlign: TextAlign.center,
              style: TextStyle(
                color: Theme.of(context).colorScheme.onSurfaceVariant,
                fontSize: 13,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
