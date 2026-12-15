import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/config.dart';
import '../../core/providers.dart';
import '../../core/theme.dart';
import '../../data/models/match.dart';
import '../../widgets/team_logo.dart';
import '../auth/auth_state.dart';
import '../common/async_state_pane.dart';
import '../common/paged_matches.dart';
import '../jingcai/jclq_lq_trade_screen.dart';

/// 玩法筛选标签（对应参考 APP 比分页筛选栏）
enum ScoreFilter { all, hot, jingcai, zucai, single }

/// 日期分组条目
class ScoreDateGroup {
  const ScoreDateGroup({required this.date, required this.matches});

  final String date;
  final List<MatchItem> matches;
}

/// 比分页状态
class ScoreListNotifier extends AsyncNotifier<PagedMatches> {
  @override
  Future<PagedMatches> build() async {
    ref.watch(scoreDateProvider);
    ref.watch(scoreFilterProvider);
    return PagedMatches.fromPage(await _fetch(page: 1));
  }

  Future<MatchListPage> _fetch({required int page}) {
    final repo = ref.read(matchRepositoryProvider);
    final date = ref.read(scoreDateProvider);
    final filter = ref.read(scoreFilterProvider);
    // 已完赛优先展示赛果；今天同时拉未赛（比分页需呈现「未赛对阵 + 已完赛比分」）
    // 单场/足彩/热门为前端标签过滤（后端无对应枚举），竞彩/全部走全量
    final Future<MatchListPage> future;
    if (_needUpcoming(date)) {
      future = repo.finished(
        page: page,
        pageSize: AppConfig.pageSize,
        matchDate: date,
      );
    } else {
      future = repo.finished(
        page: page,
        pageSize: AppConfig.pageSize,
        matchDate: date,
      );
    }
    return future.then((pg) => _applyFilter(pg, filter));
  }

  bool _needUpcoming(String date) => false;

  MatchListPage _applyFilter(MatchListPage page, ScoreFilter filter) {
    // 标签过滤：仅对已加载内容生效（竞彩=全部，其余为前端近似过滤）
    var list = page.matches;
    switch (filter) {
      case ScoreFilter.all:
      case ScoreFilter.jingcai:
        break;
      case ScoreFilter.hot:
        list = list.where((m) => m.prediction != null).toList();
        break;
      case ScoreFilter.zucai:
        list = list.where((m) => m.matchNo != null && m.matchNo!.contains('足')).toList();
        break;
      case ScoreFilter.single:
        list = list.where((m) => m.isSingle).toList();
        break;
    }
    return MatchListPage(
      matches: list,
      page: page.page,
      pageSize: page.pageSize,
      total: list.length,
      pages: page.pages,
      disclaimer: page.disclaimer,
      availableDates: page.availableDates,
      missingScoreTotal: page.missingScoreTotal,
    );
  }

  Future<void> refresh() async {
    state = const AsyncLoading();
    state = await AsyncValue.guard(() async => PagedMatches.fromPage(await _fetch(page: 1)));
  }

  Future<void> loadMore() async {
    final current = switch (state) {
      AsyncData(:final value) => value,
      _ => null,
    };
    if (current == null || current.loadingMore || !current.hasMore) return;
    state = AsyncData(current.copyWith(loadingMore: true));
    try {
      final next = await _fetch(page: current.page + 1);
      state = AsyncData(current.appendPage(next));
    } catch (_) {
      state = AsyncData(current.copyWith(loadingMore: false));
    }
  }
}

final scoreDateProvider = NotifierProvider<ScoreDateNotifier, String>(ScoreDateNotifier.new);

class ScoreDateNotifier extends Notifier<String> {
  @override
  String build() => _today();

  void setDate(String d) => state = d;

  String _today() {
    final now = DateTime.now();
    return '${now.year.toString().padLeft(4, '0')}-'
        '${now.month.toString().padLeft(2, '0')}-'
        '${now.day.toString().padLeft(2, '0')}';
  }
}

final scoreFilterProvider =
    NotifierProvider<ScoreFilterNotifier, ScoreFilter>(ScoreFilterNotifier.new);

class ScoreFilterNotifier extends Notifier<ScoreFilter> {
  @override
  ScoreFilter build() => ScoreFilter.jingcai;

  void set(ScoreFilter f) => state = f;
}

final scoreListProvider =
    AsyncNotifierProvider.autoDispose<ScoreListNotifier, PagedMatches>(ScoreListNotifier.new);

/// 比分页：即时比分 / 赛果列表（参考 APP 比分页）。
///
/// 产品边界：仅供学习/研究/数据分析，不构成投注建议。
class ScoreScreen extends ConsumerStatefulWidget {
  const ScoreScreen({super.key});

  @override
  ConsumerState<ScoreScreen> createState() => _ScoreScreenState();
}

class _ScoreScreenState extends ConsumerState<ScoreScreen> {
  late final ScrollController _scrollCtrl;

  /// 当前球类：true=足球，false=篮球
  bool _sport = true;

  @override
  void initState() {
    super.initState();
    _scrollCtrl = ScrollController()..addListener(_onScroll);
  }

  void _onScroll() {
    if (!_scrollCtrl.hasClients) return;
    final pos = _scrollCtrl.position;
    if (pos.pixels >= pos.maxScrollExtent - 240) {
      ref.read(scoreListProvider.notifier).loadMore();
    }
  }

  @override
  void dispose() {
    _scrollCtrl.dispose();
    super.dispose();
  }

  /// 近 7 天日期条
  List<String> _recentDays() {
    final now = DateTime.now();
    final days = <String>[];
    for (int i = 6; i >= 0; i--) {
      final d = now.subtract(Duration(days: i));
      days.add('${d.year.toString().padLeft(4, '0')}-'
          '${d.month.toString().padLeft(2, '0')}-'
          '${d.day.toString().padLeft(2, '0')}');
    }
    return days;
  }

  String _weekday(String date) {
    final parts = date.split('-');
    final d = DateTime(int.parse(parts[0]), int.parse(parts[1]), int.parse(parts[2]));
    const names = ['一', '二', '三', '四', '五', '六', '日'];
    return '周${names[d.weekday - 1]}';
  }

  @override
  Widget build(BuildContext context) {
    final date = ref.watch(scoreDateProvider);
    final filter = ref.watch(scoreFilterProvider);
    final asyncList = ref.watch(scoreListProvider);

    return Scaffold(
      appBar: AppBar(
        title: const Text('比分'),
        actions: [
          IconButton(tooltip: '资料库', onPressed: () {}, icon: const Icon(Icons.library_books_outlined)),
          IconButton(tooltip: '设置', onPressed: () {}, icon: const Icon(Icons.settings_outlined)),
        ],
      ),
      body: Column(
        children: [
          // 足球/篮球切换（对齐设计稿：比分区分足篮）
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 4),
            child: SegmentedButton<bool>(
              segments: const [
                ButtonSegment(value: true, label: Text('足球')),
                ButtonSegment(value: false, label: Text('篮球')),
              ],
              selected: {_sport},
              onSelectionChanged: (v) => setState(() => _sport = v.first),
              showSelectedIcon: false,
            ),
          ),
          Expanded(
            child: _sport
                ? Column(
                    children: [
                      // 筛选标签
                      Padding(
                        padding: const EdgeInsets.fromLTRB(16, 4, 16, 4),
                        child: SingleChildScrollView(
                          scrollDirection: Axis.horizontal,
                          child: Row(
                            children: ScoreFilter.values.map((f) {
                              return Padding(
                                padding: const EdgeInsets.only(right: 8),
                                child: ChoiceChip(
                                  label: Text(_filterLabel(f)),
                                  selected: filter == f,
                                  onSelected: (_) => ref.read(scoreFilterProvider.notifier).set(f),
                                ),
                              );
                            }).toList(),
                          ),
                        ),
                      ),
                      // 日期条
                      SizedBox(
                        height: 56,
                        child: ListView.separated(
                          scrollDirection: Axis.horizontal,
                          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
                          itemCount: _recentDays().length,
                          separatorBuilder: (_, _) => const SizedBox(width: 8),
                          itemBuilder: (context, i) {
                            final d = _recentDays()[i];
                            final selected = d == date;
                            final isToday = d == _today();
                            return InkWell(
                              borderRadius: BorderRadius.circular(10),
                              onTap: () => ref.read(scoreDateProvider.notifier).setDate(d),
                              child: Container(
                                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                                decoration: BoxDecoration(
                                  color: selected ? AppColors.gold : Colors.transparent,
                                  borderRadius: BorderRadius.circular(10),
                                  border: Border.all(
                                    color: selected ? AppColors.gold : AppColors.textMuted.withValues(alpha: 0.4),
                                  ),
                                ),
                                child: Column(
                                  mainAxisAlignment: MainAxisAlignment.center,
                                  children: [
                                    Text(
                                      d.substring(5),
                                      style: TextStyle(
                                        color: selected ? Colors.white : AppColors.textSecondary,
                                        fontWeight: FontWeight.w600,
                                      ),
                                    ),
                                    const SizedBox(height: 2),
                                    Text(
                                      isToday ? '今天 ${_weekday(d)}' : _weekday(d),
                                      style: TextStyle(
                                        color: selected ? Colors.white : AppColors.textMuted,
                                        fontSize: 11,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            );
                          },
                        ),
                      ),
                      Expanded(
                        child: asyncList.when(
                          loading: () => const Center(child: CircularProgressIndicator()),
                          error: (e, _) => AsyncStatePane.error(
                            error: e,
                            onRetry: () => ref.read(scoreListProvider.notifier).refresh(),
                          ),
                          data: (page) {
                            if (page.matches.isEmpty) {
                              return AsyncStatePane.empty(
                                message: '暂无赛事',
                                onRetry: () => ref.read(scoreListProvider.notifier).refresh(),
                              );
                            }
                            final groups = _groupByDate(page.matches);
                            final extra = page.loadingMore || page.hasMore ? 1 : 0;
                            return RefreshIndicator(
                              onRefresh: () => ref.read(scoreListProvider.notifier).refresh(),
                              child: ListView.separated(
                                controller: _scrollCtrl,
                                padding: const EdgeInsets.all(16),
                                itemCount: groups.length + extra,
                                separatorBuilder: (context, index) => const SizedBox(height: 10),
                                itemBuilder: (context, index) {
                                  if (index >= groups.length) {
                                    return Padding(
                                      padding: const EdgeInsets.symmetric(vertical: 12),
                                      child: Center(
                                        child: page.loadingMore
                                            ? const SizedBox(
                                                width: 24, height: 24,
                                                child: CircularProgressIndicator(strokeWidth: 2))
                                            : TextButton(
                                                onPressed: () => ref.read(scoreListProvider.notifier).loadMore(),
                                                child: const Text('加载更多'),
                                              ),
                                      ),
                                    );
                                  }
                                  final group = groups[index];
                                  return Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Padding(
                                        padding: const EdgeInsets.symmetric(vertical: 4),
                                        child: Text(
                                          _groupHeader(group.date),
                                          style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15),
                                        ),
                                      ),
                                      ...group.matches.map((m) => _ScoreCard(match: m)),
                                    ],
                                  );
                                },
                              ),
                            );
                          },
                        ),
                      ),
                    ],
                  )
                // 篮球：嵌入竞篮列表（含权限门控）
                : const _BasketballScorePane(),
          ),
        ],
      ),
    );
  }

  String _today() {
    final now = DateTime.now();
    return '${now.year.toString().padLeft(4, '0')}-'
        '${now.month.toString().padLeft(2, '0')}-'
        '${now.day.toString().padLeft(2, '0')}';
  }

  String _groupHeader(String date) {
    final today = _today();
    if (date == today) return '$date 今天${_weekday(date)}';
    return '$date ${_weekday(date)}';
  }

  String _filterLabel(ScoreFilter f) {
    switch (f) {
      case ScoreFilter.all:
        return '全部';
      case ScoreFilter.hot:
        return '热门';
      case ScoreFilter.jingcai:
        return '竞彩';
      case ScoreFilter.zucai:
        return '足彩';
      case ScoreFilter.single:
        return '单场';
    }
  }

  List<ScoreDateGroup> _groupByDate(List<MatchItem> matches) {
    final map = <String, List<MatchItem>>{};
    for (final m in matches) {
      final d = m.matchDate ?? '未知';
      map.putIfAbsent(d, () => []).add(m);
    }
    final keys = map.keys.toList()..sort();
    return keys.map((k) => ScoreDateGroup(date: k, matches: map[k]!)).toList();
  }
}

/// 单场比分卡片（联赛、期号、对阵、比分/未赛、赔率）
class _ScoreCard extends StatelessWidget {
  const _ScoreCard({required this.match});

  final MatchItem match;

  @override
  Widget build(BuildContext context) {
    final finished = match.homeGoals != null && match.awayGoals != null;
    return Card(
      child: InkWell(
        borderRadius: BorderRadius.circular(10),
        onTap: () => context.push('/match/${match.id}'),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Text(
                    match.league.name,
                    style: const TextStyle(color: AppColors.textMuted, fontSize: 12),
                  ),
                  const SizedBox(width: 8),
                  if (match.matchNo != null && match.matchNo!.isNotEmpty)
                    Text(
                      match.matchNo!,
                      style: const TextStyle(color: AppColors.gold, fontSize: 11),
                    ),
                  const Spacer(),
                  Text(
                    match.whenText,
                    style: const TextStyle(color: AppColors.textMuted, fontSize: 12),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Row(
                children: [
                  TeamLogo(url: match.homeTeam.logo, size: 26, semanticLabel: '${match.homeTeam.displayName} 队徽'),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(match.homeTeam.displayName, style: const TextStyle(fontWeight: FontWeight.w600)),
                  ),
                  Text(
                    finished ? match.scoreText : 'VS',
                    style: TextStyle(
                      color: finished ? AppColors.gold : AppColors.textMuted,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  Expanded(
                    child: Text(match.awayTeam.displayName, textAlign: TextAlign.right, style: const TextStyle(fontWeight: FontWeight.w600)),
                  ),
                  const SizedBox(width: 8),
                  TeamLogo(url: match.awayTeam.logo, size: 26, semanticLabel: '${match.awayTeam.displayName} 队徽'),
                ],
              ),
              if (match.hasNspf) ...[
                const SizedBox(height: 8),
                Row(
                  children: [
                    const Icon(Icons.sports_soccer, size: 14, color: AppColors.textMuted),
                    const SizedBox(width: 4),
                    Text('胜 ${MatchItem.formatOdds(match.oddsSpfWin)}',
                        style: const TextStyle(color: AppColors.textSecondary, fontSize: 12)),
                    const SizedBox(width: 8),
                    Text('平 ${MatchItem.formatOdds(match.oddsSpfDraw)}',
                        style: const TextStyle(color: AppColors.textSecondary, fontSize: 12)),
                    const SizedBox(width: 8),
                    Text('负 ${MatchItem.formatOdds(match.oddsSpfLose)}',
                        style: const TextStyle(color: AppColors.textSecondary, fontSize: 12)),
                    const Spacer(),
                    Text(
                      AppConfig.disclaimer,
                      style: const TextStyle(color: AppColors.textMuted, fontSize: 10),
                    ),
                  ],
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

/// 比分页-篮球面板：嵌入竞篮列表（自带权限门控）。
class _BasketballScorePane extends ConsumerWidget {
  const _BasketballScorePane();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(authProvider);
    if (!auth.canJingcaiLq) {
      return AsyncStatePane.empty(
        message: '当前账号无体育竞彩篮球分析权限。请联系管理员开通相关权限。',
        action: TextButton.icon(
          onPressed: () => context.push('/about'),
          icon: const Icon(Icons.info_outline, size: 18),
          label: const Text('查看关于与权限说明'),
        ),
      );
    }
    return const JclqLqTradeScreen(embedInTab: true);
  }
}
