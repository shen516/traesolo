/// 资讯列表/详情页（仅展示官方信息与分析，不构成投注建议）。
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/providers.dart';
import '../../core/theme.dart';
import '../../data/models/content_models.dart';
import 'content_widgets.dart';

final newsProvider =
    AsyncNotifierProvider<NewsNotifier, List<NewsItem>>(NewsNotifier.new);

class NewsNotifier extends AsyncNotifier<List<NewsItem>> {
  @override
  Future<List<NewsItem>> build() async {
    final repo = ref.watch(contentRepositoryProvider);
    return (await AsyncValue.guard(() => repo.news(limit: 30))).value ??
        const <NewsItem>[];
  }
}

class NewsScreen extends ConsumerWidget {
  const NewsScreen({super.key, this.embedInTab = false});

  /// true 时作为首页 Tab 内容嵌入，不渲染独立 Scaffold/AppBar。
  final bool embedInTab;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final async = ref.watch(newsProvider);
    final body = Column(
      children: [
        const ComplianceBar(),
        Expanded(
          child: async.when(
            data: (items) {
              if (items.isEmpty) {
                return const ContentStatePane.empty('暂无资讯');
              }
              return ListView.separated(
                padding: const EdgeInsets.all(12),
                itemCount: items.length,
                separatorBuilder: (_, _) => const SizedBox(height: 12),
                itemBuilder: (_, i) => _NewsCard(items[i]),
              );
            },
            error: (e, _) => ContentStatePane.error('加载失败：$e'),
            loading: () => const ContentSkeleton(lines: 5),
          ),
        ),
      ],
    );
    if (embedInTab) return body;
    return Scaffold(
      appBar: AppBar(title: const Text('资讯')),
      body: body,
    );
  }
}

class _NewsCard extends StatelessWidget {
  const _NewsCard(this.item);

  final NewsItem item;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: ListTile(
        title: Text(item.title, maxLines: 2, overflow: TextOverflow.ellipsis),
        subtitle: Padding(
          padding: const EdgeInsets.only(top: 6),
          child: Text(
            [
              item.category,
              if (item.source != null) item.source!,
            ].join(' · '),
            style: const TextStyle(color: AppColors.textMuted, fontSize: 12),
          ),
        ),
        trailing: const Icon(Icons.chevron_right, color: AppColors.textMuted),
        onTap: () => Navigator.of(context).push(
          MaterialPageRoute(builder: (_) => NewsDetailScreen(item.id)),
        ),
      ),
    );
  }
}

class NewsDetailScreen extends ConsumerWidget {
  const NewsDetailScreen(this.id, {super.key});

  final int? id;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final async = ref.watch(newsDetailProvider(id));
    return Scaffold(
      appBar: AppBar(title: const Text('资讯详情')),
      body: async.when(
        data: (d) => ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Text(d.title,
                style: const TextStyle(
                    fontSize: 18, fontWeight: FontWeight.w700)),
            const SizedBox(height: 8),
            Text(
              [
                d.category,
                if (d.source != null) d.source!,
                if (d.publishedAt != null) d.publishedAt!,
              ].join(' · '),
              style: const TextStyle(color: AppColors.textMuted, fontSize: 12),
            ),
            const SizedBox(height: 16),
            Text(d.content ?? d.summary ?? ''),
            const SizedBox(height: 20),
            const ComplianceBar(text: '仅供学习研究，不构成投注建议。'),
          ],
        ),
        error: (e, _) => ContentStatePane.error('加载失败：$e'),
        loading: () => const ContentSkeleton(lines: 6),
      ),
    );
  }
}

final newsDetailProvider = FutureProvider.family<NewsDetail, int?>((ref, id) async {
  if (id == null) return const NewsDetail();
  return ref.watch(contentRepositoryProvider).newsDetail(id);
});
