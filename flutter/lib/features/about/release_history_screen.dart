import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/providers.dart';
import '../../core/theme.dart';
import '../../data/models/release.dart';

/// 历史版本页：最新版高亮卡 + 分页列表 + 下拉刷新/加载更多。
class ReleaseHistoryScreen extends ConsumerWidget {
  const ReleaseHistoryScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final asyncPage = ref.watch(releaseListProvider);

    return Scaffold(
      appBar: AppBar(title: const Text('历史版本')),
      body: asyncPage.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => Center(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text('加载失败：$e', textAlign: TextAlign.center,
                  style: const TextStyle(color: AppColors.textSecondary)),
              const SizedBox(height: 12),
              FilledButton(
                onPressed: () =>
                    ref.invalidate(releaseListProvider),
                child: const Text('重试'),
              ),
            ],
          ),
        ),
        data: (page) => RefreshIndicator(
          onRefresh: () async => ref.invalidate(releaseListProvider),
          child: page.items.isEmpty
              ? ListView(
                  children: const [
                    SizedBox(height: 120),
                    Icon(Icons.history, size: 48, color: AppColors.textMuted),
                    SizedBox(height: 12),
                    Center(
                      child: Text('暂无版本记录',
                          style: TextStyle(color: AppColors.textMuted)),
                    ),
                  ],
                )
              : _ReleaseList(page: page),
        ),
      ),
    );
  }
}

class _ReleaseList extends ConsumerStatefulWidget {
  const _ReleaseList({required this.page});

  final ReleasePage page;

  @override
  ConsumerState<_ReleaseList> createState() => _ReleaseListState();
}

class _ReleaseListState extends ConsumerState<_ReleaseList> {
  bool _loadingMore = false;

  Future<void> _onLoadMore() async {
    if (_loadingMore) return;
    setState(() => _loadingMore = true);
    try {
      await ref
          .read(releaseListProvider.notifier)
          .loadMore();
    } finally {
      if (mounted) setState(() => _loadingMore = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final items = widget.page.items;
    return ListView.separated(
      padding: const EdgeInsets.all(16),
      itemCount: items.length + 1,
      separatorBuilder: (_, _) => const SizedBox(height: 10),
      itemBuilder: (context, index) {
        if (index == items.length) {
          if (!widget.page.hasMore) {
            return const Padding(
              padding: EdgeInsets.symmetric(vertical: 16),
              child: Center(
                child: Text('没有更多了',
                    style: TextStyle(color: AppColors.textMuted, fontSize: 12)),
              ),
            );
          }
          return Padding(
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: Center(
              child: _loadingMore
                  ? const SizedBox(
                      width: 22,
                      height: 22,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : OutlinedButton(
                      onPressed: _onLoadMore,
                      child: const Text('加载更多'),
                    ),
            ),
          );
        }
        final release = items[index];
        return index == 0
            ? _LatestReleaseCard(release: release)
            : _ReleaseCard(release: release);
      },
    );
  }
}

class _LatestReleaseCard extends StatelessWidget {
  const _LatestReleaseCard({required this.release});

  final AppRelease release;

  @override
  Widget build(BuildContext context) {
    return Card(
      color: AppColors.gold.withValues(alpha: 0.08),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                  decoration: BoxDecoration(
                    color: AppColors.gold,
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: const Text('最新版本',
                      style: TextStyle(
                          fontSize: 11,
                          color: Colors.black87,
                          fontWeight: FontWeight.w600)),
                ),
              ],
            ),
            const SizedBox(height: 10),
            Text(release.version,
                style: const TextStyle(
                    fontSize: 20, fontWeight: FontWeight.w700)),
            const SizedBox(height: 4),
            Text(
              '${_fmtDate(release.releasedAt)} · ${release.platform} · 构建号 ${release.buildNumber}',
              style: const TextStyle(
                  color: AppColors.textSecondary, fontSize: 12),
            ),
            if (release.changelog != null && release.changelog!.isNotEmpty) ...[
              const SizedBox(height: 8),
              Text(release.changelog!,
                  style: const TextStyle(
                      color: AppColors.textSecondary, height: 1.4)),
            ],
          ],
        ),
      ),
    );
  }
}

class _ReleaseCard extends StatefulWidget {
  const _ReleaseCard({required this.release});

  final AppRelease release;

  @override
  State<_ReleaseCard> createState() => _ReleaseCardState();
}

class _ReleaseCardState extends State<_ReleaseCard> {
  bool _expanded = false;

  @override
  Widget build(BuildContext context) {
    final release = widget.release;
    final changelog = release.changelog;
    final hasChangelog = changelog != null && changelog.isNotEmpty;
    return Card(
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: hasChangelog ? () => setState(() => _expanded = !_expanded) : null,
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(release.version,
                        style: const TextStyle(
                            fontSize: 15, fontWeight: FontWeight.w600)),
                  ),
                  Container(
                    padding:
                        const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                    decoration: BoxDecoration(
                      color: Theme.of(context)
                          .colorScheme
                          .surfaceContainerHighest,
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Text('build ${release.buildNumber}',
                        style: const TextStyle(
                            fontSize: 11, color: AppColors.textSecondary)),
                  ),
                ],
              ),
              const SizedBox(height: 4),
              Text(
                '${_fmtDate(release.releasedAt)} · ${release.platform}',
                style: const TextStyle(
                    color: AppColors.textMuted, fontSize: 12),
              ),
              if (hasChangelog) ...[
                const SizedBox(height: 6),
                Text(
                  changelog,
                  maxLines: _expanded ? null : 2,
                  overflow: _expanded ? null : TextOverflow.ellipsis,
                  style: const TextStyle(
                      color: AppColors.textSecondary,
                      fontSize: 13,
                      height: 1.4),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

String _fmtDate(DateTime? dt) {
  if (dt == null) return '—';
  final local = dt.toLocal();
  return '${local.year}-${local.month.toString().padLeft(2, '0')}-${local.day.toString().padLeft(2, '0')}';
}
