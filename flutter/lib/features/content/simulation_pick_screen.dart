/// 模拟选号单页——只落 simulation_picks，绝不写 predictions 表。
///
/// 仅供学习研究/数据分析，不构成投注建议；页面常驻合规声明。
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/providers.dart';
import '../../core/theme.dart';
import '../../data/models/content_models.dart';
import 'content_widgets.dart';

final simulationPicksProvider = AsyncNotifierProvider<SimulationPicksNotifier,
    List<SimulationPickItem>>(SimulationPicksNotifier.new);

class SimulationPicksNotifier extends AsyncNotifier<List<SimulationPickItem>> {
  @override
  Future<List<SimulationPickItem>> build() async {
    final repo = ref.watch(contentRepositoryProvider);
    return (await AsyncValue.guard(() => repo.simulationPicks())).value ??
        const <SimulationPickItem>[];
  }
}

class SimulationPickScreen extends ConsumerWidget {
  const SimulationPickScreen({super.key, this.embedInTab = false});

  /// true 时作为首页 Tab 内容嵌入，不渲染独立 Scaffold/AppBar。
  final bool embedInTab;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final async = ref.watch(simulationPicksProvider);
    final body = Column(
      children: [
        const ComplianceBar(text: '模拟选号仅供学习研究，不构成投注建议'),
        Expanded(
          child: async.when(
            data: (items) {
              if (items.isEmpty) {
                return const ContentStatePane.empty('暂无选号单，点右上角新增');
              }
              return ListView.separated(
                padding: const EdgeInsets.all(12),
                itemCount: items.length,
                separatorBuilder: (_, _) => const SizedBox(height: 12),
                itemBuilder: (_, i) => _PickCard(items[i]),
              );
            },
            error: (e, _) => ContentStatePane.error('加载失败：$e'),
            loading: () => const ContentSkeleton(lines: 4),
          ),
        ),
      ],
    );
    if (embedInTab) return body;
    return Scaffold(
      appBar: AppBar(
        title: const Text('模拟选号'),
        actions: [
          IconButton(
            icon: const Icon(Icons.add),
            onPressed: () => _openCreateSheet(context, ref),
            tooltip: '新增选号',
          ),
        ],
      ),
      body: body,
    );
  }

  void _openCreateSheet(BuildContext context, WidgetRef ref) {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.bgSecondary,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(16)),
      ),
      builder: (_) => _CreatePickSheet(ref),
    );
  }
}

class _CreatePickSheet extends ConsumerStatefulWidget {
  const _CreatePickSheet(this.ref);
  final WidgetRef ref;

  @override
  ConsumerState<_CreatePickSheet> createState() => _CreatePickSheetState();
}

class _CreatePickSheetState extends ConsumerState<_CreatePickSheet> {
  final _formKey = GlobalKey<FormState>();
  final _matchDescCtrl = TextEditingController();
  final _leagueCtrl = TextEditingController();
  final _pickCtrl = TextEditingController();
  String _sport = 'football';

  @override
  void dispose() {
    _matchDescCtrl.dispose();
    _leagueCtrl.dispose();
    _pickCtrl.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!(_formKey.currentState?.validate() ?? false)) return;
    final repo = widget.ref.read(contentRepositoryProvider);
    try {
      await repo.createSimulationPick({
        'sport': _sport,
        'match_desc': _matchDescCtrl.text.trim(),
        'league_name': _leagueCtrl.text.trim(),
        'pick': _pickCtrl.text.trim(),
      });
      if (mounted) Navigator.of(context).pop();
      widget.ref.invalidate(simulationPicksProvider);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('保存失败：$e')));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(
        left: 16,
        right: 16,
        top: 16,
        bottom: MediaQuery.of(context).viewInsets.bottom + 16,
      ),
      child: Form(
        key: _formKey,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text('新增模拟选号',
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
            const SizedBox(height: 12),
            SegmentedButton<String>(
              segments: const [
                ButtonSegment(value: 'football', label: Text('足球')),
                ButtonSegment(value: 'basketball', label: Text('篮球')),
              ],
              selected: {_sport},
              onSelectionChanged: (s) => setState(() => _sport = s.first),
            ),
            const SizedBox(height: 12),
            TextFormField(
              controller: _matchDescCtrl,
              decoration: const InputDecoration(labelText: '场次描述（如 曼城 vs 阿森纳）'),
            ),
            const SizedBox(height: 12),
            TextFormField(
              controller: _leagueCtrl,
              decoration: const InputDecoration(labelText: '联赛'),
            ),
            const SizedBox(height: 12),
            TextFormField(
              controller: _pickCtrl,
              decoration: const InputDecoration(labelText: '选号方向（如 主胜）'),
              validator: (v) => (v == null || v.trim().isEmpty) ? '请输入选号方向' : null,
            ),
            const SizedBox(height: 16),
            ElevatedButton(onPressed: _submit, child: const Text('保存选号单')),
          ],
        ),
      ),
    );
  }
}

class _PickCard extends StatelessWidget {
  const _PickCard(this.item);
  final SimulationPickItem item;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: ListTile(
        leading: const Icon(Icons.sports_soccer, color: AppColors.blue),
        title: Text(item.matchDesc ?? '未命名场次',
            style: const TextStyle(fontWeight: FontWeight.w600)),
        subtitle: Text(
          [
            if (item.leagueName != null) item.leagueName!,
            if (item.pick != null) '选号：${item.pick}',
            if (item.confidence != null)
              '置信 ${(item.confidence! * 100).toStringAsFixed(0)}%',
          ].join(' · '),
        ),
        trailing: Text(
          switch (item.status) {
            'hit' => '命中',
            'miss' => '未中',
            'void' => '走盘',
            _ => '待定',
          },
          style: TextStyle(
            color: switch (item.status) {
              'hit' => AppColors.green,
              'miss' => AppColors.red,
              _ => AppColors.textMuted,
            },
            fontSize: 12,
          ),
        ),
      ),
    );
  }
}
