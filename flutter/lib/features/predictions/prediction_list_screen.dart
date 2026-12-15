import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/providers.dart';
import '../../core/theme.dart';
import '../../data/models/match.dart';

/// 赛事预测列表（浅色主题，对齐 design/赛事预测.png 与 预测.png）。
///
/// 数据来源：`GET /matches/upcoming?view=summary`，列表已内嵌 `prediction` 摘要
/// （三路概率 / 主比分 / 总进球 / 倾向 / 信心），无需新增后端接口。
/// 仅展示已产出模型预测的场次；半全场摘要后端暂未提供，标注为「详见比赛详情」。
class PredictionListScreen extends ConsumerStatefulWidget {
  const PredictionListScreen({super.key, this.embedInTab = false});

  /// true 时作为底部 Tab 嵌入：不显示 AppBar，标题由足篮切换容器提供。
  final bool embedInTab;

  @override
  ConsumerState<PredictionListScreen> createState() =>
      _PredictionListScreenState();
}

class _PredictionListScreenState extends ConsumerState<PredictionListScreen> {
  static const _pageSize = 20;
  static const _playTypes = <(String, String)>[
    ('all', '全部'),
    ('spf', '胜平负'),
    ('bf', '比分'),
    ('hspf', '半全场'),
    ('tg', '进球数'),
  ];

  String _play = 'all';
  final List<MatchItem> _items = [];
  int _page = 1;
  int _total = 0;
  bool _loading = false;
  bool _hasMore = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load(reset: true);
  }

  Future<void> _load({bool reset = false}) async {
    if (_loading) return;
    if (reset) {
      _page = 1;
      _items.clear();
      _hasMore = true;
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final repo = ref.read(matchRepositoryProvider);
      final pageData =
          await repo.upcoming(page: _page, pageSize: _pageSize);
      if (!mounted) return;
      setState(() {
        if (reset) _items.clear();
        _items.addAll(pageData.matches.where((m) => m.prediction != null));
        _total = pageData.total;
        _hasMore = pageData.matches.isNotEmpty && pageData.page < pageData.pages;
        _page += 1;
      });
    } catch (e) {
      if (mounted) setState(() => _error = _describe(e));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  String _describe(Object e) {
    final text = e.toString();
    if (text.contains('SocketException') ||
        text.contains('Connection') ||
        text.contains('timed out')) {
      return '网络连接失败，请检查网络后重新加载';
    }
    if (text.contains('401') || text.contains('登录')) {
      return '登录已失效，请重新登录';
    }
    if (text.contains('403') || text.contains('权限')) {
      return '当前账号无权查看赛事预测';
    }
    return '加载失败，请稍后重试';
  }

  @override
  Widget build(BuildContext context) {
    final Widget body = RefreshIndicator(
      onRefresh: () => _load(reset: true),
      child: CustomScrollView(
        physics: const AlwaysScrollableScrollPhysics(),
        slivers: [
          SliverToBoxAdapter(child: _buildHeader()),
          ..._buildBody(),
        ],
      ),
    );

    return Theme(
      data: buildLightPageTheme(),
      child: widget.embedInTab
          // 底部 Tab 嵌入：无 AppBar，标题由足篮切换容器提供
          ? Scaffold(body: body)
          : Scaffold(
              appBar: AppBar(
                title: const Text('赛事预测'),
                actions: [
                  TextButton(
                    onPressed: () => context.push('/jingcai-lq-prediction'),
                    child: const Text('竞篮 ›'),
                  ),
                ],
              ),
              body: body,
            ),
    );
  }

  Widget _buildHeader() {
    return Padding(
      padding: const EdgeInsets.fromLTRB(12, 12, 12, 4),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            height: 34,
            child: ListView.separated(
              scrollDirection: Axis.horizontal,
              itemCount: _playTypes.length,
              separatorBuilder: (_, _) => const SizedBox(width: 8),
              itemBuilder: (context, i) {
                final (value, label) = _playTypes[i];
                return ChoiceChip(
                  label: Text(label),
                  selected: _play == value,
                  showCheckmark: false,
                  onSelected: (_) => setState(() => _play = value),
                );
              },
            ),
          ),
          const SizedBox(height: 8),
          Text(
            _total > 0
                ? '仅展示已产出模型预测的场次，共 $_total 场赛程'
                : '数据仅供学习研究与数据分析，不构成任何投注建议',
            style: const TextStyle(
                color: LightColors.textSecondary, fontSize: 12),
          ),
        ],
      ),
    );
  }

  List<Widget> _buildBody() {
    if (_error != null) {
      return [
        SliverFillRemaining(
          hasScrollBody: false,
          child: _LightState(
            icon: Icons.wifi_off,
            text: _error!,
            actionText: '重新加载',
            onAction: () => _load(reset: true),
          ),
        ),
      ];
    }
    if (_items.isEmpty && _loading) {
      return [
        SliverPadding(
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 12),
          sliver: SliverList.separated(
            itemCount: 4,
            separatorBuilder: (_, _) => const SizedBox(height: 10),
            itemBuilder: (_, _) => const _LightSkeletonCard(),
          ),
        ),
      ];
    }
    if (_items.isEmpty) {
      return const [
        SliverFillRemaining(
          hasScrollBody: false,
          child: _LightState(
            icon: Icons.inbox_outlined,
            text: '暂无赛事预测\n模型计算完成后可在此查看',
          ),
        ),
      ];
    }
    return [
      SliverPadding(
        padding: const EdgeInsets.fromLTRB(12, 8, 12, 12),
        sliver: SliverList.separated(
          itemCount: _items.length + 1,
          separatorBuilder: (_, _) => const SizedBox(height: 10),
          itemBuilder: (context, i) {
            if (i == _items.length) return _buildFooter();
            final m = _items[i];
            return _PredictionCard(
              match: m,
              play: _play,
              onTap: () => context.push('/match/${m.id}'),
            );
          },
        ),
      ),
    ];
  }

  Widget _buildFooter() {
    if (_loading) {
      return const Padding(
        padding: EdgeInsets.all(16),
        child: Center(
          child: SizedBox(
            width: 22,
            height: 22,
            child: CircularProgressIndicator(strokeWidth: 2),
          ),
        ),
      );
    }
    if (_hasMore) {
      return Padding(
        padding: const EdgeInsets.symmetric(vertical: 4),
        child: Center(
          child: TextButton(
            onPressed: () => _load(),
            child: const Text('加载更多'),
          ),
        ),
      );
    }
    return const Padding(
      padding: EdgeInsets.all(16),
      child: Center(
        child: Text('没有更多了',
            style:
                TextStyle(color: LightColors.textSecondary, fontSize: 12)),
      ),
    );
  }
}

class _PredictionCard extends StatelessWidget {
  const _PredictionCard({
    required this.match,
    required this.play,
    required this.onTap,
  });

  final MatchItem match;
  final String play;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final p = match.prediction!;
    final conf = _confidencePct(p);
    return Card(
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Text(match.league.name,
                      style: const TextStyle(
                          color: LightColors.textSecondary, fontSize: 12)),
                  const SizedBox(width: 8),
                  Text(match.matchTime ?? '',
                      style: const TextStyle(
                          color: LightColors.textSecondary, fontSize: 12)),
                  const Spacer(),
                  if (conf != null)
                    _pill('信心 ${conf.toStringAsFixed(0)}%'),
                ],
              ),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(
                    child: Text(
                      match.homeTeam.displayName,
                      textAlign: TextAlign.right,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                          fontSize: 14, fontWeight: FontWeight.w600),
                    ),
                  ),
                  const Padding(
                    padding: EdgeInsets.symmetric(horizontal: 10),
                    child: Text('VS',
                        style: TextStyle(
                            color: LightColors.textSecondary, fontSize: 11)),
                  ),
                  Expanded(
                    child: Text(
                      match.awayTeam.displayName,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                          fontSize: 14, fontWeight: FontWeight.w600),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 10),
              _playRow(p),
              const SizedBox(height: 10),
              _probBar(p),
            ],
          ),
        ),
      ),
    );
  }

  Widget _playRow(PredictionSummary p) {
    switch (play) {
      case 'spf':
        return _kv('胜平负', _tendency(p.tendency));
      case 'bf':
        return _kv('比分', p.mainScore ?? '—');
      case 'tg':
        return _kv('进球数', _goals(p.totalGoals));
      case 'hspf':
        return _kv('半全场', '详见比赛详情');
      default:
        return Wrap(
          spacing: 8,
          runSpacing: 6,
          children: [
            _pill('胜平负 ${_tendency(p.tendency)}'),
            _pill('比分 ${p.mainScore ?? '—'}'),
            _pill('进球 ${_goals(p.totalGoals)}'),
          ],
        );
    }
  }

  Widget _kv(String k, String v) {
    return Row(
      children: [
        Text('$k：',
            style: const TextStyle(
                color: LightColors.textSecondary, fontSize: 12)),
        Text(v,
            style: const TextStyle(
                color: LightColors.textPrimary,
                fontSize: 13,
                fontWeight: FontWeight.w600)),
      ],
    );
  }

  Widget _probBar(PredictionSummary p) {
    final h = p.homeWinProb ?? 0;
    final d = p.drawProb ?? 0;
    final a = p.awayWinProb ?? 0;
    final sum = h + d + a;
    if (sum <= 0) return const SizedBox.shrink();
    final fh = (h * 100).round();
    final fd = (d * 100).round();
    final fa = (a * 100).round();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        ClipRRect(
          borderRadius: BorderRadius.circular(4),
          child: SizedBox(
            height: 6,
            child: Row(
              children: [
                if (fh > 0)
                  Expanded(
                    flex: fh,
                    child: Container(color: LightColors.primary),
                  ),
                if (fd > 0)
                  Expanded(
                    flex: fd,
                    child: Container(color: LightColors.border),
                  ),
                if (fa > 0)
                  Expanded(
                    flex: fa,
                    child: Container(color: LightColors.primarySoft),
                  ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 4),
        Text(
          '主 ${(h * 100).toStringAsFixed(0)}% · 平 ${(d * 100).toStringAsFixed(0)}% · 客 ${(a * 100).toStringAsFixed(0)}%',
          style: const TextStyle(
              color: LightColors.textSecondary, fontSize: 11),
        ),
      ],
    );
  }

  Widget _pill(String text) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: LightColors.primary.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(6),
      ),
      child: Text(
        text,
        style: const TextStyle(
            color: LightColors.primary,
            fontSize: 11,
            fontWeight: FontWeight.w500),
      ),
    );
  }
}

class _LightSkeletonCard extends StatelessWidget {
  const _LightSkeletonCard();

  @override
  Widget build(BuildContext context) {
    Widget bar(double width, double height) => Container(
          width: width,
          height: height,
          decoration: BoxDecoration(
            color: LightColors.border,
            borderRadius: BorderRadius.circular(6),
          ),
        );
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            bar(120, 12),
            const SizedBox(height: 12),
            bar(double.infinity, 16),
            const SizedBox(height: 10),
            bar(180, 12),
            const SizedBox(height: 10),
            bar(double.infinity, 6),
          ],
        ),
      ),
    );
  }
}

class _LightState extends StatelessWidget {
  const _LightState({
    required this.icon,
    required this.text,
    this.actionText,
    this.onAction,
  });

  final IconData icon;
  final String text;
  final String? actionText;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 40, color: LightColors.textSecondary),
            const SizedBox(height: 12),
            Text(
              text,
              textAlign: TextAlign.center,
              style: const TextStyle(
                  color: LightColors.textSecondary, fontSize: 13),
            ),
            if (actionText != null && onAction != null) ...[
              const SizedBox(height: 14),
              FilledButton(onPressed: onAction, child: Text(actionText!)),
            ],
          ],
        ),
      ),
    );
  }
}

double? _confidencePct(PredictionSummary p) {
  final vals = [p.homeWinProb, p.drawProb, p.awayWinProb]
      .whereType<double>()
      .toList();
  if (vals.isEmpty) return null;
  return vals.reduce((a, b) => a > b ? a : b) * 100;
}

String _tendency(String? v) {
  final raw = (v ?? '').trim();
  if (raw.isEmpty) return '—';
  final up = raw.toUpperCase();
  if (up == 'H' || up == 'HOME' || raw == '主胜') return '主胜';
  if (up == 'D' || up == 'DRAW' || raw == '平' || raw == '平局') return '平局';
  if (up == 'A' || up == 'AWAY' || raw == '客胜') return '客胜';
  // 后端 tendency 实际是中文情景描述，按关键词归一到三路
  if (raw.contains('主队占优') || raw.contains('主队微优')) return '主胜';
  if (raw.contains('客队占优') || raw.contains('客队微优')) return '客胜';
  if (raw.contains('势均力敌') || raw.contains('平局')) return '平局';
  return raw.length > 8 ? '${raw.substring(0, 8)}…' : raw;
}

String _goals(dynamic v) {
  if (v == null) return '—';
  final s = v.toString();
  if (s.isEmpty) return '—';
  return s.endsWith('球') ? s : '$s球';
}
