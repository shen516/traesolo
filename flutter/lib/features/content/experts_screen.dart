/// 专家/推荐列表页（仅供分析展示，不构成投注建议）。
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/providers.dart';
import '../../core/theme.dart';
import '../../data/models/content_models.dart';
import 'content_widgets.dart';

final expertsProvider =
    AsyncNotifierProvider<ExpertsNotifier, List<ExpertItem>>(ExpertsNotifier.new);

class ExpertsNotifier extends AsyncNotifier<List<ExpertItem>> {
  @override
  Future<List<ExpertItem>> build() async {
    final repo = ref.watch(contentRepositoryProvider);
    return (await AsyncValue.guard(() => repo.experts(limit: 30))).value ??
        const <ExpertItem>[];
  }
}

class ExpertsScreen extends ConsumerWidget {
  const ExpertsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final async = ref.watch(expertsProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('专家推荐')),
      body: Column(
        children: [
          const ComplianceBar(),
          Expanded(
            child: async.when(
              data: (items) {
                if (items.isEmpty) {
                  return const ContentStatePane.empty('暂无专家数据');
                }
                return ListView.separated(
                  padding: const EdgeInsets.all(12),
                  itemCount: items.length,
                  separatorBuilder: (_, _) => const SizedBox(height: 12),
                  itemBuilder: (_, i) => _ExpertCard(items[i]),
                );
              },
              error: (e, _) => ContentStatePane.error('加载失败：$e'),
              loading: () => const ContentSkeleton(lines: 5),
            ),
          ),
        ],
      ),
    );
  }
}

class _ExpertCard extends StatelessWidget {
  const _ExpertCard(this.item);

  final ExpertItem item;

  @override
  Widget build(BuildContext context) {
    final hit = item.hitRate;
    return Card(
      child: ListTile(
        leading: CircleAvatar(
          backgroundColor: AppColors.bgHover,
          child: Text(item.avatar ?? item.name.characters.first,
              style: const TextStyle(color: AppColors.gold)),
        ),
        title: Text(item.name,
            style: const TextStyle(fontWeight: FontWeight.w600)),
        subtitle: Text(
          [
            if (item.streak > 0) '${item.streak} 连中',
            if (hit != null) '命中率 ${(hit * 100).toStringAsFixed(0)}%',
            item.specialty == 'basketball' ? '篮球' : '足球',
          ].join(' · '),
        ),
        trailing: const Icon(Icons.chevron_right, color: AppColors.textMuted),
        onTap: () {
          // 详情页展示推荐单（当前以内联弹层呈现）
          showModalBottomSheet(
            context: context,
            backgroundColor: AppColors.bgSecondary,
            shape: const RoundedRectangleBorder(
              borderRadius: BorderRadius.vertical(top: Radius.circular(16)),
            ),
            builder: (_) => _ExpertDetailSheet(item),
          );
        },
      ),
    );
  }
}

class _ExpertDetailSheet extends ConsumerWidget {
  const _ExpertDetailSheet(this.item);

  final ExpertItem item;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final detailAsync = ref.watch(
      _expertDetailProvider(item.id),
    );
    return DraggableScrollableSheet(
      initialChildSize: 0.7,
      maxChildSize: 0.95,
      builder: (_, controller) => ListView(
        controller: controller,
        padding: const EdgeInsets.all(16),
        children: [
          Row(
            children: [
              CircleAvatar(
                backgroundColor: AppColors.bgHover,
                child: Text(item.avatar ?? item.name.characters.first,
                    style: const TextStyle(color: AppColors.gold)),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(item.name,
                        style: const TextStyle(
                            fontSize: 16, fontWeight: FontWeight.w600)),
                    if (item.description != null)
                      Text(item.description!,
                          style: const TextStyle(
                              color: AppColors.textMuted, fontSize: 12)),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 16),
          detailAsync.when(
            data: (detail) => Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                for (final r in detail.recommendations) _RecRow(r),
                if (detail.recommendations.isEmpty)
                  const Padding(
                    padding: EdgeInsets.all(16),
                    child: Text('暂无推荐单',
                        style: TextStyle(color: AppColors.textMuted)),
                  ),
                const SizedBox(height: 8),
                Text(detail.note,
                    style: const TextStyle(
                        color: AppColors.textMuted, fontSize: 11)),
              ],
            ),
            error: (e, _) => ContentStatePane.error('加载失败：$e'),
            loading: () => const ContentSkeleton(lines: 2),
          ),
        ],
      ),
    );
  }
}

final _expertDetailProvider =
    FutureProvider.family<ExpertDetail, int?>((ref, id) async {
  if (id == null) return const ExpertDetail();
  return ref.watch(contentRepositoryProvider).expertDetail(id);
});

class _RecRow extends StatelessWidget {
  const _RecRow(this.r);

  final ExpertRecommendationItem r;

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: AppColors.bgCard,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: AppColors.border),
      ),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (r.matchDesc != null)
                  Text(r.matchDesc!,
                      style: const TextStyle(fontWeight: FontWeight.w500)),
                if (r.leagueName != null)
                  Text(r.leagueName!,
                      style: const TextStyle(
                          color: AppColors.textMuted, fontSize: 12)),
              ],
            ),
          ),
          if (r.pick != null)
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
              decoration: BoxDecoration(
                color: AppColors.gold.withValues(alpha: 0.15),
                borderRadius: BorderRadius.circular(6),
              ),
              child: Text(r.pick!,
                  style: const TextStyle(
                      color: AppColors.gold, fontSize: 12)),
            ),
        ],
      ),
    );
  }
}
