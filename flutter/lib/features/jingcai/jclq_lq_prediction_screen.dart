/// 体育竞彩篮球（竞篮）预测页面。
///
/// 对接后端 `/jingcai/lq-prediction`，只读消费预测结果：
/// 玩法 tab（胜负/让分胜负/大小分/胜分差）、销售日筛选、概率条、
/// 建议方向、校准说明、汇总报表 + 命中率回测。
/// 模型基于市场赔率（Shin 去水）+ 历史赛果校准，非独立预测模型。
/// 仅供学习研究与数据分析，不构成投注建议。
library;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/network/api_exception.dart';
import '../../core/providers.dart';
import '../../core/theme.dart';
import '../../data/models/jclq_prediction.dart';
import '../../widgets/skeleton.dart';
import '../auth/auth_state.dart';
import '../common/async_state_pane.dart';

/// 玩法 tab（预测仅覆盖四个全玩法）。
class _PlayTab {
  const _PlayTab(this.key, this.label);
  final String key;
  final String label;
}

const _playTabs = [
  _PlayTab('sf', '胜负'),
  _PlayTab('rfsf', '让分胜负'),
  _PlayTab('dxf', '大小分'),
  _PlayTab('sfc', '胜分差'),
];

const _playNames = {'sf': '胜负', 'rfsf': '让分胜负', 'dxf': '大小分', 'sfc': '胜分差'};

const _sfcLabels = {
  '11': '客胜1-5', '12': '客胜6-10', '13': '客胜11-15',
  '14': '客胜16-20', '15': '客胜21-25', '16': '客胜26+',
  '01': '主胜1-5', '02': '主胜6-10', '03': '主胜11-15',
  '04': '主胜16-20', '05': '主胜21-25', '06': '主胜26+',
};

String _pickLabel(String play, String? pick) {
  if (pick == null) return '-';
  switch (play) {
    case 'sf':
    case 'rfsf':
      return pick == '1' ? '主胜' : (pick == '2' ? '客胜' : pick);
    case 'dxf':
      return pick == '1' ? '大分' : (pick == '2' ? '小分' : pick);
    case 'sfc':
      return _sfcLabels[pick] ?? pick;
    default:
      return pick;
  }
}

class _PredFilter {
  const _PredFilter({this.play = 'sf', this.processDate = ''});
  final String play;
  final String processDate;

  _PredFilter copyWith({String? play, String? processDate}) {
    return _PredFilter(
      play: play ?? this.play,
      processDate: processDate ?? this.processDate,
    );
  }
}

class _PredFilterNotifier extends Notifier<_PredFilter> {
  @override
  _PredFilter build() => const _PredFilter();

  void setPlay(String play) => state = state.copyWith(play: play);
  void setDate(String d) => state = state.copyWith(processDate: d);
}

final _predFilterProvider =
    NotifierProvider<_PredFilterNotifier, _PredFilter>(_PredFilterNotifier.new);

class _PredListNotifier extends AsyncNotifier<JclqPredictionListPage> {
  @override
  Future<JclqPredictionListPage> build() {
    ref.watch(_predFilterProvider);
    return _fetch();
  }

  Future<JclqPredictionListPage> _fetch() {
    final f = ref.read(_predFilterProvider);
    final repo = ref.read(jclqLqPredictionRepositoryProvider);
    return repo.matches(
      play: f.play,
      processDate: f.processDate.isEmpty ? null : f.processDate,
    );
  }

  Future<void> refresh() async {
    state = const AsyncLoading();
    state = await AsyncValue.guard(_fetch);
  }

  Future<void> reload() async {
    state = await AsyncValue.guard(_fetch);
  }
}

final _predListProvider =
    AsyncNotifierProvider.autoDispose<_PredListNotifier, JclqPredictionListPage>(
  _PredListNotifier.new,
);

final _predDatesProvider = FutureProvider.autoDispose<List<String>>((ref) {
  return ref.read(jclqLqPredictionRepositoryProvider).dates();
});

class JclqLqPredictionScreen extends ConsumerStatefulWidget {
  const JclqLqPredictionScreen({super.key, this.embedInTab = false});

  /// true 时作为底部 Tab 嵌入：不包 Scaffold，AppBar 动作移入页内头部。
  final bool embedInTab;

  @override
  ConsumerState<JclqLqPredictionScreen> createState() =>
      _JclqLqPredictionScreenState();
}

class _JclqLqPredictionScreenState
    extends ConsumerState<JclqLqPredictionScreen> {
  bool _disclaimerExpanded = false;
  bool _summaryLoading = false;
  bool _historyLoading = false;
  final int _historyWindowDays = 30; // M9：可配回看窗口（天）

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(authProvider);
    final filter = ref.watch(_predFilterProvider);
    final asyncList = ref.watch(_predListProvider);
    final datesAsync = ref.watch(_predDatesProvider);

    final actions = _appBarActions();

    final Widget body = !auth.canJingcaiLq
          ? AsyncStatePane.empty(
              message:
                  '当前账号无体育竞彩篮球分析权限。请联系管理员开通 match:jingcai_lq 等相关权限。',
              action: TextButton.icon(
                onPressed: () => context.push('/about'),
                icon: const Icon(Icons.info_outline, size: 18),
                label: const Text('查看关于与权限说明'),
              ),
            )
          : Column(
              children: [
                // 免责声明收起行
                _DisclaimerBar(
                  expanded: _disclaimerExpanded,
                  onToggle: () =>
                      setState(() => _disclaimerExpanded = !_disclaimerExpanded),
                ),
                // 玩法 tab
                _PlayTabs(current: filter.play, onSelect: _switchPlay),
                // 销售日筛选
                _DateBar(
                  datesAsync: datesAsync,
                  current: filter.processDate,
                  onDate: (d) {
                    ref.read(_predFilterProvider.notifier).setDate(d);
                    ref.read(_predListProvider.notifier).refresh();
                  },
                ),
                Expanded(
                  child: asyncList.when(
                    loading: () => const SkeletonList(count: 6),
                    error: (e, _) {
                      if (e is ApiException && e.isForbidden) {
                        return AsyncStatePane.error(
                          error: ApiException(
                            '无权查看竞篮预测数据',
                            statusCode: 403,
                          ),
                          onRetry: () =>
                              ref.read(_predListProvider.notifier).refresh(),
                        );
                      }
                      return AsyncStatePane.error(
                        error: e,
                        onRetry: () =>
                            ref.read(_predListProvider.notifier).refresh(),
                      );
                    },
                    data: (page) {
                      if (page.matches.isEmpty) {
                        return AsyncStatePane.empty(
                          message: '暂无竞篮预测数据（定时任务计算后展示）',
                          onRetry: () =>
                              ref.read(_predListProvider.notifier).refresh(),
                        );
                      }
                      return RefreshIndicator(
                        onRefresh: () =>
                            ref.read(_predListProvider.notifier).refresh(),
                        child: ListView.separated(
                          padding: const EdgeInsets.fromLTRB(12, 8, 12, 16),
                          itemCount: page.matches.length + 1,
                          separatorBuilder: (_, index) =>
                              const SizedBox(height: 10),
                          itemBuilder: (context, index) {
                            if (index == 0) {
                              return Text(
                                '共 ${page.matches.length} 场 · '
                                '${_playNames[filter.play] ?? filter.play} · '
                                '${page.modelVersion ?? ''} · 仅供分析',
                                style: const TextStyle(
                                  color: AppColors.textMuted,
                                  fontSize: 12,
                                ),
                              );
                            }
                            final p = page.matches[index - 1];
                            return _PredCard(pred: p, play: filter.play);
                          },
                        ),
                      );
                    },
                  ),
                ),
              ],
            );

    if (widget.embedInTab) {
      return Column(
        children: [
          Container(
            padding: const EdgeInsets.fromLTRB(16, 8, 4, 8),
            child: Row(
              children: [
                const Text(
                  '体育竞彩篮球预测',
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
                ),
                const Spacer(),
                ..._embedActions(),
              ],
            ),
          ),
          Expanded(child: body),
        ],
      );
    }

    return Scaffold(
      appBar: AppBar(
        title: const Text('体育竞彩篮球预测'),
        actions: actions,
      ),
      body: body,
    );
  }

  List<Widget> _appBarActions() {
    return [
      IconButton(
        tooltip: '汇总报表',
        onPressed: _openSummary,
        icon: _summaryLoading
            ? const SizedBox(
                width: 18,
                height: 18,
                child: CircularProgressIndicator(strokeWidth: 2),
              )
            : const Icon(Icons.summarize),
      ),
      IconButton(
        tooltip: '命中率回测',
        onPressed: _openHistory,
        icon: _historyLoading
            ? const SizedBox(
                width: 18,
                height: 18,
                child: CircularProgressIndicator(strokeWidth: 2),
              )
            : const Icon(Icons.query_stats),
      ),
      IconButton(
        tooltip: '刷新',
        onPressed: () => ref.read(_predListProvider.notifier).refresh(),
        icon: const Icon(Icons.refresh),
      ),
    ];
  }

  /// 嵌入模式下的紧凑动作按钮（替代 AppBar 图标，保持功能可达）。
  List<Widget> _embedActions() {
    IconButton compact({
      String? tooltip,
      VoidCallback? onPressed,
      required Widget icon,
    }) =>
        IconButton(
          tooltip: tooltip,
          onPressed: onPressed,
          icon: icon,
          iconSize: 20,
          visualDensity: VisualDensity.compact,
          padding: const EdgeInsets.all(6),
          constraints: const BoxConstraints(minWidth: 32, minHeight: 32),
        );
    return [
      compact(
        tooltip: '汇总报表',
        onPressed: _openSummary,
        icon: _summaryLoading
            ? const SizedBox(
                width: 18,
                height: 18,
                child: CircularProgressIndicator(strokeWidth: 2),
              )
            : const Icon(Icons.summarize),
      ),
      compact(
        tooltip: '命中率回测',
        onPressed: _openHistory,
        icon: _historyLoading
            ? const SizedBox(
                width: 18,
                height: 18,
                child: CircularProgressIndicator(strokeWidth: 2),
              )
            : const Icon(Icons.query_stats),
      ),
      compact(
        tooltip: '刷新',
        onPressed: () => ref.read(_predListProvider.notifier).refresh(),
        icon: const Icon(Icons.refresh),
      ),
    ];
  }

  void _switchPlay(String key) async {
    if (key == ref.read(_predFilterProvider).play) return;
    ref.read(_predFilterProvider.notifier).setPlay(key);
    await ref.read(_predListProvider.notifier).refresh();
  }

  Future<void> _openSummary() async {
    setState(() {
      _summaryLoading = true;
    });
    try {
      final date = ref.read(_predFilterProvider).processDate;
      final s = await ref
          .read(jclqLqPredictionRepositoryProvider)
          .summary(processDate: date.isEmpty ? null : date);
      if (mounted) {
        _showSheet(
          title: '汇总报表',
          child: _SummarySheetContent(summary: s, playNames: _playNames),
        );
      }
    } catch (e) {
      if (mounted) _snack('汇总加载失败：${_msg(e)}');
    } finally {
      if (mounted) setState(() => _summaryLoading = false);
    }
  }

  Future<void> _openHistory() async {
    setState(() {
      _historyLoading = true;
    });
    try {
      final play = ref.read(_predFilterProvider).play;
      final h = await ref
          .read(jclqLqPredictionRepositoryProvider)
          .history(play: play, windowDays: _historyWindowDays);
      if (mounted) {
        _showSheet(
          title: '命中率回测 · ${_playNames[play] ?? play}',
          child: _HistorySheetContent(history: h),
        );
      }
    } catch (e) {
      if (mounted) _snack('回测加载失败：${_msg(e)}');
    } finally {
      if (mounted) setState(() => _historyLoading = false);
    }
  }

  void _showSheet({required String title, required Widget child}) {
    if (!mounted) return;
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (ctx) => Padding(
        padding: EdgeInsets.only(
          left: 16,
          right: 16,
          bottom: MediaQuery.of(ctx).viewInsets.bottom + 16,
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              title,
              style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
            ),
            const SizedBox(height: 12),
            Flexible(child: child),
          ],
        ),
      ),
    );
  }

  void _snack(String text) {
    if (!mounted) return;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(text)));
  }

  String _msg(Object? e) {
    if (e is ApiException && e.message.isNotEmpty) return e.message;
    return e?.toString() ?? '未知错误';
  }
}

class _DisclaimerBar extends StatelessWidget {
  const _DisclaimerBar({required this.expanded, required this.onToggle});

  final bool expanded;
  final VoidCallback onToggle;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      color: AppColors.bgSecondary,
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
      child: InkWell(
        onTap: onToggle,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              '概率为市场赔率（Shin 去水）+ 历史赛果校准，非独立预测模型。'
              '仅供分析研究，不构成投注建议。',
              maxLines: expanded ? null : 1,
              overflow: expanded ? null : TextOverflow.ellipsis,
              style: const TextStyle(
                color: AppColors.textMuted,
                fontSize: 11,
                height: 1.35,
              ),
            ),
            const SizedBox(height: 2),
            Text(
              expanded ? '收起 ▲' : '展开 ▼',
              style: const TextStyle(color: AppColors.textMuted, fontSize: 10),
            ),
          ],
        ),
      ),
    );
  }
}

class _PlayTabs extends StatelessWidget {
  const _PlayTabs({required this.current, required this.onSelect});

  final String current;
  final ValueChanged<String> onSelect;

  @override
  Widget build(BuildContext context) {
    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      padding: const EdgeInsets.fromLTRB(12, 8, 12, 4),
      child: Row(
        children: [
          for (final t in _playTabs)
            Padding(
              padding: const EdgeInsets.only(right: 8),
              child: ChoiceChip(
                label: Text(t.label),
                selected: t.key == current,
                onSelected: (_) => onSelect(t.key),
              ),
            ),
        ],
      ),
    );
  }
}

class _DateBar extends StatelessWidget {
  const _DateBar({
    required this.datesAsync,
    required this.current,
    required this.onDate,
  });

  final AsyncValue<List<String>> datesAsync;
  final String current;
  final ValueChanged<String> onDate;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(12, 0, 12, 8),
      child: Card(
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
          child: datesAsync.when(
            loading: () => const SizedBox(
              height: 40,
              child: Center(
                child: SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(strokeWidth: 2),
                ),
              ),
            ),
            error: (_, _) => const SizedBox(
              height: 40,
              child: Center(
                child: Text(
                  '销售日加载失败',
                  style: TextStyle(color: AppColors.textMuted, fontSize: 12),
                ),
              ),
            ),
            data: (dates) {
              if (dates.isEmpty) {
                return const SizedBox(
                  height: 40,
                  child: Center(
                    child: Text(
                      '暂无销售日',
                      style:
                          TextStyle(color: AppColors.textMuted, fontSize: 12),
                    ),
                  ),
                );
              }
              return Row(
                children: [
                  const Icon(Icons.calendar_today,
                      size: 16, color: AppColors.textMuted),
                  const SizedBox(width: 8),
                  Expanded(
                    child: DropdownButton<String>(
                      value: current.isEmpty ? null : current,
                      isExpanded: true,
                      hint: const Text('全部销售日'),
                      items: [
                        const DropdownMenuItem<String>(
                          value: '',
                          child: Text('全部销售日'),
                        ),
                        for (final d in dates)
                          DropdownMenuItem<String>(
                            value: d,
                            child: Text(d),
                          ),
                      ],
                      onChanged: (v) => onDate(v ?? ''),
                    ),
                  ),
                ],
              );
            },
          ),
        ),
      ),
    );
  }
}

class _PredCard extends StatelessWidget {
  const _PredCard({required this.pred, required this.play});

  final JclqPrediction pred;
  final String play;

  @override
  Widget build(BuildContext context) {
    final pick = pred.pickOf(play);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // 头部：场次 / 赛事 / 开赛
            Row(
              children: [
                if (pred.matchNum != null && pred.matchNum!.isNotEmpty) ...[
                  Container(
                    padding:
                        const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                    decoration: BoxDecoration(
                      color: AppColors.bgSecondary,
                      borderRadius: BorderRadius.circular(4),
                      border: Border.all(color: AppColors.border),
                    ),
                    child: Text(
                      pred.matchNum!,
                      style: const TextStyle(
                        fontSize: 11,
                        color: AppColors.gold,
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                ],
                Expanded(
                  child: Text(
                    pred.leagueName ?? '-',
                    style: const TextStyle(
                      color: AppColors.textMuted,
                      fontSize: 12,
                    ),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
                Text(
                  pred.kickoffText,
                  style: const TextStyle(
                    color: AppColors.textMuted,
                    fontSize: 12,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 10),
            // 主客队 + 盘口/总分
            Row(
              children: [
                Expanded(
                  child: Text(
                    pred.homeName ?? '-',
                    style: const TextStyle(fontWeight: FontWeight.w600),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
                Column(
                  children: [
                    Text(
                      '让 ${pred.handicapText}',
                      style: const TextStyle(
                        fontSize: 11,
                        color: AppColors.textSecondary,
                      ),
                    ),
                    Text(
                      '总分 ${pred.presetTotalText}',
                      style: const TextStyle(
                        fontSize: 11,
                        color: AppColors.textSecondary,
                      ),
                    ),
                  ],
                ),
                Expanded(
                  child: Text(
                    pred.awayName ?? '-',
                    textAlign: TextAlign.right,
                    style: const TextStyle(fontWeight: FontWeight.w600),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 10),
            // 当前玩法概率条
            ..._playProbRows(context),
            // 建议方向
            const SizedBox(height: 8),
            Row(
              children: [
                Text(
                  '建议：${_pickLabel(play, pick.pick)}',
                  style: const TextStyle(
                    fontWeight: FontWeight.w600,
                    color: AppColors.gold,
                    fontSize: 13,
                  ),
                ),
                if (pick.prob != null) ...[
                  const SizedBox(width: 6),
                  Text(
                    '（${(pick.prob! * 100).toStringAsFixed(1)}%）',
                    style: const TextStyle(
                      color: AppColors.textMuted,
                      fontSize: 11,
                    ),
                  ),
                ],
              ],
            ),
            // 校准说明
            if (pred.calibrationNote != null &&
                pred.calibrationNote!.isNotEmpty) ...[
              const SizedBox(height: 4),
              Text(
                pred.calibrationNote!,
                style: const TextStyle(
                  color: AppColors.textMuted,
                  fontSize: 11,
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  /// 当前玩法下的概率条列表。
  List<Widget> _playProbRows(BuildContext context) {
    switch (play) {
      case 'sf':
        return [
          _probRow(context, '主胜', pred.homeWinProb, AppColors.blue),
          _probRow(context, '客胜', pred.awayWinProb, AppColors.orange),
        ];
      case 'rfsf':
        return [
          _probRow(context, '主队赢盘', pred.handicapHomeProb, AppColors.blue),
          _probRow(context, '客队赢盘', pred.handicapAwayProb, AppColors.orange),
        ];
      case 'dxf':
        return [
          _probRow(context, '大分', pred.overProb, AppColors.blue),
          _probRow(context, '小分', pred.underProb, AppColors.orange),
        ];
      case 'sfc':
        return pred
            .topScoreDiff(3)
            .map((e) => _probRow(
                  context,
                  _sfcLabels[e.key] ?? e.key,
                  e.value,
                  AppColors.gold,
                ))
            .toList();
      default:
        return const [];
    }
  }

  Widget _probRow(BuildContext context, String label, double? prob, Color color) {
    final v = prob;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Row(
        children: [
          SizedBox(
            width: 76,
            child: Text(
              label,
              style: const TextStyle(
                color: AppColors.textSecondary,
                fontSize: 12,
              ),
              overflow: TextOverflow.ellipsis,
            ),
          ),
          Expanded(
            child: ClipRRect(
              borderRadius: BorderRadius.circular(3),
              child: LinearProgressIndicator(
                value: (v ?? 0).clamp(0, 1),
                minHeight: 8,
                backgroundColor: AppColors.bgSecondary,
                color: color,
              ),
            ),
          ),
          const SizedBox(width: 8),
          SizedBox(
            width: 52,
            child: Text(
              v == null ? '-' : '${(v * 100).toStringAsFixed(1)}%',
              textAlign: TextAlign.right,
              style: const TextStyle(
                color: AppColors.textMuted,
                fontSize: 11,
                fontFeatures: [FontFeature.tabularFigures()],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// 汇总报表弹窗内容。
class _SummarySheetContent extends StatelessWidget {
  const _SummarySheetContent({required this.summary, required this.playNames});

  final JclqPredictionSummary summary;
  final Map<String, String> playNames;

  @override
  Widget build(BuildContext context) {
    final plays = summary.playCoverage.entries.toList()
      ..sort((a, b) => a.key.compareTo(b.key));
    return SingleChildScrollView(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _infoRow('销售日', summary.processDate ?? '-'),
          _infoRow('总场次', '${summary.totalMatches}'),
          _infoRow('已完赛', '${summary.endedMatches}'),
          _infoRow(
            '平均置信度',
            summary.avgConfidence == null
                ? '-'
                : '${(summary.avgConfidence! * 100).toStringAsFixed(1)}%',
          ),
          _infoRow('已校准场次', '${summary.calibratedMatches}'),
          _infoRow('模型版本', summary.modelVersion ?? '-'),
          _infoRow('方法', summary.method ?? '-'),
          if (plays.isNotEmpty) ...[
            const SizedBox(height: 8),
            const Text(
              '玩法覆盖',
              style: TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
            ),
            const SizedBox(height: 4),
            for (final e in plays)
              _infoRow(playNames[e.key] ?? e.key, '${e.value}'),
          ],
          if (summary.note != null && summary.note!.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text(
              summary.note!,
              style: const TextStyle(
                color: AppColors.textMuted,
                fontSize: 11,
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _infoRow(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(
            label,
            style: const TextStyle(
              color: AppColors.textSecondary,
              fontSize: 12,
            ),
          ),
          Text(
            value,
            style: const TextStyle(fontSize: 12),
          ),
        ],
      ),
    );
  }
}

/// 命中率回测弹窗内容。
class _HistorySheetContent extends StatelessWidget {
  const _HistorySheetContent({required this.history});

  final JclqPredictionHistory history;

  static const _binHeader = TextStyle(
    fontWeight: FontWeight.w600,
    fontSize: 11,
    color: AppColors.textSecondary,
  );

  @override
  Widget build(BuildContext context) {
    return SingleChildScrollView(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _infoRow('有效样本', '${history.valid}'),
          _infoRow('命中', '${history.hits}'),
          _infoRow(
            '命中率',
            history.hitRate == null
                ? '-'
                : '${(history.hitRate! * 100).toStringAsFixed(1)}%',
          ),
          _infoRow(
            '平均置信度',
            history.avgConfidence == null
                ? '-'
                : '${(history.avgConfidence! * 100).toStringAsFixed(1)}%',
          ),
          _infoRow('Brier 分数', _fmt(history.brier)),
          _infoRow('走盘样本', '${history.walkOffCount}'),
          _infoRow('置信度缺失', '${history.confMissingCount}'),
          _infoRow('模型版本', history.modelVersion ?? '-'),
          if (history.byLeague.isNotEmpty) ...[
            const SizedBox(height: 10),
            const Text(
              '按联赛分桶',
              style: TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
            ),
            const SizedBox(height: 4),
            _binTable(history.byLeague, labelOf: (b) => b.leagueName ?? '-'),
          ],
          if (history.byConfidence.isNotEmpty) ...[
            const SizedBox(height: 10),
            const Text(
              '按置信度分桶',
              style: TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
            ),
            const SizedBox(height: 4),
            _binTable(history.byConfidence, labelOf: (b) => b.binLabel ?? '-'),
          ],
          if (history.samples.isNotEmpty) ...[
            const SizedBox(height: 8),
            const Text(
              '最近样本',
              style: TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
            ),
            const SizedBox(height: 4),
            for (final s in history.samples.take(10))
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 3),
                child: Row(
                  children: [
                    Icon(
                      s.hit ? Icons.check_circle : Icons.cancel,
                      size: 14,
                      color: s.hit ? AppColors.green : AppColors.red,
                    ),
                    const SizedBox(width: 6),
                    Expanded(
                      child: Text(
                        '${s.homeName ?? '-'} vs ${s.awayName ?? '-'}',
                        style: const TextStyle(fontSize: 12),
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                    Text(
                      '建议 ${s.predicted ?? '-'} / 实际 ${s.actual ?? '-'}',
                      style: const TextStyle(
                        color: AppColors.textMuted,
                        fontSize: 11,
                      ),
                    ),
                  ],
                ),
              ),
          ],
          if (history.note != null && history.note!.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text(
              history.note!,
              style: const TextStyle(
                color: AppColors.textMuted,
                fontSize: 11,
              ),
            ),
          ],
        ],
      ),
    );
  }

  Widget _infoRow(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(
            label,
            style: const TextStyle(
              color: AppColors.textSecondary,
              fontSize: 12,
            ),
          ),
          Text(
            value,
            style: const TextStyle(fontSize: 12),
          ),
        ],
      ),
    );
  }

  Widget _binTable(
    List<JclqPredictionBin> bins, {
    required String Function(JclqPredictionBin) labelOf,
  }) {
    return Container(
      width: double.infinity,
      decoration: BoxDecoration(
        border: Border.all(color: AppColors.border),
        borderRadius: BorderRadius.circular(6),
      ),
      child: Column(
        children: [
          Container(
            color: AppColors.bgSecondary,
            padding: const EdgeInsets.symmetric(vertical: 6, horizontal: 8),
            child: Row(
              children: const [
                Expanded(flex: 3, child: Text('桶', style: _binHeader)),
                Expanded(flex: 2, child: Text('样本', style: _binHeader)),
                Expanded(flex: 3, child: Text('命中率', style: _binHeader)),
                Expanded(flex: 3, child: Text('置信度', style: _binHeader)),
                Expanded(flex: 2, child: Text('Brier', style: _binHeader)),
                Expanded(flex: 2, child: Text('状态', style: _binHeader)),
              ],
            ),
          ),
          for (final b in bins)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 6, horizontal: 8),
              child: Row(
                children: [
                  Expanded(
                    flex: 3,
                    child: Text(labelOf(b), style: const TextStyle(fontSize: 11)),
                  ),
                  Expanded(
                    flex: 2,
                    child: Text('${b.count}', style: const TextStyle(fontSize: 11)),
                  ),
                  Expanded(
                    flex: 3,
                    child: Text(
                      b.hitRate == null ? '-' : _pct(b.hitRate!),
                      style: const TextStyle(fontSize: 11),
                    ),
                  ),
                  Expanded(
                    flex: 3,
                    child: Text(
                      b.avgConfidence == null ? '-' : _pct(b.avgConfidence!),
                      style: const TextStyle(fontSize: 11),
                    ),
                  ),
                  Expanded(
                    flex: 2,
                    child: Text(_fmt(b.brier), style: const TextStyle(fontSize: 11)),
                  ),
                  Expanded(
                    flex: 2,
                    child: Text(
                      b.insufficient ? '不足' : '充分',
                      style: TextStyle(
                        fontSize: 11,
                        color: b.insufficient ? AppColors.orange : AppColors.green,
                      ),
                    ),
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }

  String _pct(double v) => '${(v * 100).toStringAsFixed(1)}%';

  String _fmt(double? v) {
    if (v == null) return '-';
    return v.toStringAsFixed(3);
  }
}
