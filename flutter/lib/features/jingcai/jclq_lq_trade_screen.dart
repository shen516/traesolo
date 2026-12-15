/// 体育竞彩篮球（竞篮）列表页面。
///
/// 对接后端 `/jingcai/lq-trade`，复刻前端 Vue `JingcaiLqTradeList.vue` 功能：
/// 6 玩法 tab（单关/混合过关/胜负/让分胜负/大小分/胜分差）、销售日/联赛筛选、
/// 让分颜色（负主让绿/正客让红）、胜分差客胜/主胜两行、销售状态徽标、倒计时、
/// SP 纯数据展示（无点击交互）、历史回补/汇总报表/SP 异动。
/// 仅供学习研究与数据分析，不构成投注建议。
library;

import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/network/api_exception.dart';
import '../../core/providers.dart';
import '../../core/theme.dart';
import '../../data/models/jclq_match.dart';
import '../../widgets/skeleton.dart';
import '../auth/auth_state.dart';
import '../common/async_state_pane.dart';

/// 玩法 tab。
class JclqPlay {
  const JclqPlay(this.key, this.label);
  final String key;
  final String label;
}

const kJclqPlayTabs = [
  JclqPlay('dg', '单关'),
  JclqPlay('hhgg', '混合过关'),
  JclqPlay('sf', '胜负'),
  JclqPlay('rfsf', '让分胜负'),
  JclqPlay('dxf', '大小分'),
  JclqPlay('sfc', '胜分差'),
];

const kJclqPlayNames = {
  'sf': '胜负',
  'rfsf': '让分胜负',
  'dxf': '大小分',
  'sfc': '胜分差',
};

const kJclqFullPlays = ['sf', 'rfsf', 'dxf', 'sfc'];

/// 与后端 PLAY_OPTION_ORDER 保持一致（sfc 零填充：11~16 客胜、01~06 主胜）。
const kJclqPlayOptionOrder = {
  'sf': ['2', '1'],
  'rfsf': ['2', '1'],
  'dxf': ['1', '2'],
  'sfc': [
    '11', '12', '13', '14', '15', '16',
    '01', '02', '03', '04', '05', '06',
  ],
};

const kJclqSfcLabels = {
  '11': '客胜1-5', '12': '客胜6-10', '13': '客胜11-15',
  '14': '客胜16-20', '15': '客胜21-25', '16': '客胜26+',
  '01': '主胜1-5', '02': '主胜6-10', '03': '主胜11-15',
  '04': '主胜16-20', '05': '主胜21-25', '06': '主胜26+',
};

String _jclqOptionLabel(String play, String value) {
  if (play == 'sf' || play == 'rfsf') {
    if (value == '1') return '主胜';
    if (value == '2') return '主负';
    return value;
  }
  if (play == 'dxf') {
    if (value == '1') return '大';
    if (value == '2') return '小';
    return value;
  }
  if (play == 'sfc') return kJclqSfcLabels[value] ?? value;
  return value;
}

class JclqFilter {
  const JclqFilter({this.play = 'dg', this.processDate = '', this.leagueName = ''});
  final String play;
  final String processDate;
  final String leagueName;

  JclqFilter copyWith({String? play, String? processDate, String? leagueName}) {
    return JclqFilter(
      play: play ?? this.play,
      processDate: processDate ?? this.processDate,
      leagueName: leagueName ?? this.leagueName,
    );
  }
}

class JclqFilterNotifier extends Notifier<JclqFilter> {
  @override
  JclqFilter build() => const JclqFilter();

  void setPlay(String play) => state = state.copyWith(play: play);
  void setDate(String d) => state = state.copyWith(processDate: d);
  void setLeague(String l) => state = state.copyWith(leagueName: l);
}

final jclqFilterProvider =
    NotifierProvider<JclqFilterNotifier, JclqFilter>(JclqFilterNotifier.new);

class JclqListNotifier extends AsyncNotifier<JclqMatchListPage> {
  @override
  Future<JclqMatchListPage> build() {
    ref.watch(jclqFilterProvider);
    return _fetch();
  }

  Future<JclqMatchListPage> _fetch() {
    final f = ref.read(jclqFilterProvider);
    final repo = ref.read(jclqLqRepositoryProvider);
    return repo.matches(
      play: f.play,
      processDate: f.processDate.isEmpty ? null : f.processDate,
      leagueName: f.leagueName.trim().isEmpty ? null : f.leagueName.trim(),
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

final jclqListProvider =
    AsyncNotifierProvider.autoDispose<JclqListNotifier, JclqMatchListPage>(
  JclqListNotifier.new,
);

class JclqLqTradeScreen extends ConsumerStatefulWidget {
  const JclqLqTradeScreen({super.key, this.embedInTab = false});

  /// true 时作为底部 Tab 嵌入：不包 Scaffold，AppBar 动作移入页内头部。
  final bool embedInTab;

  @override
  ConsumerState<JclqLqTradeScreen> createState() => _JclqLqTradeScreenState();
}

class _JclqLqTradeScreenState extends ConsumerState<JclqLqTradeScreen> {
  late final TextEditingController _leagueCtrl;
  Timer? _pollTimer;
  bool _busy = false;
  bool _summaryOpen = false;
  bool _summaryLoading = false;
  JclqSummary? _summary;
  bool _spOpen = false;
  bool _spLoading = false;
  bool _spOnlyAlert = false;
  List<JclqSpChange> _spChanges = const [];
  int _spCount = 0;
  double _spThreshold = 0.2;

  @override
  void initState() {
    super.initState();
    _leagueCtrl = TextEditingController(
      text: ref.read(jclqFilterProvider).leagueName,
    );
    // 60 秒静默轮询：有场次在售/临场时拉最新 SP
    _pollTimer = Timer.periodic(const Duration(seconds: 60), (_) async {
      final page = ref.read(jclqListProvider).value;
      if (page == null) return;
      final hasOpen = page.matches.any(
        (m) => !m.closed && m.saleStatus != 'ended',
      );
      if (hasOpen) await ref.read(jclqListProvider.notifier).reload();
    });
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    _leagueCtrl.dispose();
    super.dispose();
  }

  Future<void> _switchPlay(String key) async {
    if (key == ref.read(jclqFilterProvider).play) return;
    ref.read(jclqFilterProvider.notifier).setPlay(key);
    await ref.read(jclqListProvider.notifier).refresh();
  }

  Future<void> _refresh() async {
    final auth = ref.read(authProvider);
    if (!auth.canJingcaiLq) return;
    setState(() => _busy = true);
    try {
      final repo = ref.read(jclqLqRepositoryProvider);
      await repo.refresh(daysAhead: 1);
      await ref.read(jclqListProvider.notifier).refresh();
      if (mounted) {
        _snack('竞篮数据刷新完成');
      }
    } catch (e) {
      if (mounted) _snack('刷新失败：${_msg(e)}');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _history() async {
    setState(() => _busy = true);
    try {
      final repo = ref.read(jclqLqRepositoryProvider);
      final res = await repo.history(daysBack: 7);
      final saved = (res['saved_count'] ?? 0).toString();
      final updated = (res['updated_count'] ?? 0).toString();
      await ref.read(jclqListProvider.notifier).reload();
      if (mounted) {
        _snack('历史回补完成：新增 $saved 场，更新 $updated 场（7 天）');
      }
    } catch (e) {
      if (mounted) _snack('历史回补失败：${_msg(e)}');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _openSummary() async {
    setState(() {
      _summaryOpen = true;
      _summaryLoading = true;
      _summary = null;
    });
    try {
      final date = ref.read(jclqFilterProvider).processDate;
      final s = await ref
          .read(jclqLqRepositoryProvider)
          .summary(processDate: date.isEmpty ? null : date);
      if (mounted) setState(() => _summary = s);
    } catch (e) {
      if (mounted) _snack('汇总加载失败：${_msg(e)}');
    } finally {
      if (mounted) setState(() => _summaryLoading = false);
    }
  }

  Future<void> _openSpChanges() async {
    setState(() {
      _spOpen = true;
      _spLoading = true;
      _spChanges = const [];
      _spCount = 0;
    });
    await _loadSpChanges();
  }

  Future<void> _loadSpChanges() async {
    setState(() => _spLoading = true);
    try {
      final f = ref.read(jclqFilterProvider);
      final page = await ref.read(jclqLqRepositoryProvider).spChanges(
            play: f.play,
            onlyAlert: _spOnlyAlert,
            limit: 100,
          );
      if (mounted) {
        setState(() {
          _spChanges = page.changes;
          _spCount = page.count;
          _spThreshold = page.threshold ?? 0.2;
        });
      }
    } catch (e) {
      if (mounted) _snack('SP 异动加载失败：${_msg(e)}');
    } finally {
      if (mounted) setState(() => _spLoading = false);
    }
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

  String _countdownText(JclqMatch m) {
    if (m.closed) return '';
    final sec = m.remainingSeconds;
    if (sec == null || sec <= 0) return '';
    final h = sec ~/ 3600;
    final min = (sec % 3600) ~/ 60;
    final s = sec % 60;
    String pad(int n) => n.toString().padLeft(2, '0');
    if (h > 0) return '$h:${pad(min)}:${pad(s)}';
    return '${pad(min)}:${pad(s)}';
  }

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(authProvider);
    final filter = ref.watch(jclqFilterProvider);
    final asyncList = ref.watch(jclqListProvider);
    final actions = _appBarActions(auth);

    if (widget.embedInTab) {
      return _embedBody(
        actions: _embedActions(auth),
        child: _content(
          auth: auth,
          filter: filter,
          asyncList: asyncList,
        ),
      );
    }

    return Scaffold(
      appBar: AppBar(
        title: const Text('体育竞彩篮球'),
        actions: actions,
      ),
      body: _content(auth: auth, filter: filter, asyncList: asyncList),
    );
  }

  List<Widget> _appBarActions(AuthState auth) {
    return [
      IconButton(
        tooltip: '历史回补',
        onPressed: _busy ? null : _history,
        icon: const Icon(Icons.history),
      ),
      IconButton(
        tooltip: '汇总报表',
        onPressed: _busy ? null : _openSummary,
        icon: const Icon(Icons.summarize),
      ),
      IconButton(
        tooltip: 'SP异动',
        onPressed: _busy ? null : _openSpChanges,
        icon: const Icon(Icons.show_chart),
      ),
      if (auth.canJingcaiLq)
        IconButton(
          tooltip: '立即刷新',
          onPressed: _busy ? null : _refresh,
          icon: const Icon(Icons.refresh),
        ),
    ];
  }

  Widget _embedBody({required List<Widget> actions, required Widget child}) {
    return Column(
      children: [
        Container(
          padding: const EdgeInsets.fromLTRB(16, 8, 4, 8),
          child: Row(
            children: [
              const Text(
                '体育竞彩篮球',
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
              ),
              const Spacer(),
              ...actions,
            ],
          ),
        ),
        Expanded(child: child),
      ],
    );
  }

  /// 嵌入模式下的紧凑动作按钮（替代 AppBar 图标，保持功能可达）。
  List<Widget> _embedActions(AuthState auth) {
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
        tooltip: '历史回补',
        onPressed: _busy ? null : _history,
        icon: const Icon(Icons.history),
      ),
      compact(
        tooltip: '汇总报表',
        onPressed: _busy ? null : _openSummary,
        icon: const Icon(Icons.summarize),
      ),
      compact(
        tooltip: 'SP异动',
        onPressed: _busy ? null : _openSpChanges,
        icon: const Icon(Icons.show_chart),
      ),
      if (auth.canJingcaiLq)
        compact(
          tooltip: '立即刷新',
          onPressed: _busy ? null : _refresh,
          icon: const Icon(Icons.refresh),
        ),
    ];
  }

  Widget _content({
    required AuthState auth,
    required JclqFilter filter,
    required AsyncValue<JclqMatchListPage> asyncList,
  }) {
    return Stack(
      children: [
        Positioned.fill(
          child: !auth.canJingcaiLq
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
                    // 免责声明
                    const _DisclaimerBar(),
                    // 玩法 tab
                    _PlayTabs(
                      current: filter.play,
                      onSelect: _switchPlay,
                    ),
                    // 筛选栏
                    _FilterBar(
                      filter: filter,
                      leagueCtrl: _leagueCtrl,
                      onDate: (d) {
                        ref.read(jclqFilterProvider.notifier).setDate(d);
                        ref.read(jclqListProvider.notifier).refresh();
                      },
                      onLeague: () {
                        ref
                            .read(jclqFilterProvider.notifier)
                            .setLeague(_leagueCtrl.text);
                        ref.read(jclqListProvider.notifier).refresh();
                      },
                    ),
                    Expanded(
                      child: asyncList.when(
                        loading: () => const SkeletonList(count: 6),
                        error: (e, _) {
                          if (e is ApiException && e.isForbidden) {
                            return AsyncStatePane.error(
                              error: ApiException(
                                '无权查看体育竞彩篮球数据',
                                statusCode: 403,
                              ),
                              onRetry: () => ref
                                  .read(jclqListProvider.notifier)
                                  .refresh(),
                            );
                          }
                          return AsyncStatePane.error(
                            error: e,
                            onRetry: () =>
                                ref.read(jclqListProvider.notifier).refresh(),
                          );
                        },
                        data: (page) {
                          if (page.matches.isEmpty) {
                            return AsyncStatePane.empty(
                              message: '暂无竞篮数据',
                              onRetry: () => ref
                                  .read(jclqListProvider.notifier)
                                  .refresh(),
                            );
                          }
                          return RefreshIndicator(
                            onRefresh: () => ref
                                .read(jclqListProvider.notifier)
                                .refresh(),
                            child: ListView.separated(
                              padding: const EdgeInsets.fromLTRB(12, 8, 12, 16),
                              itemCount: page.matches.length + 1,
                              separatorBuilder: (_, index) =>
                                  const SizedBox(height: 10),
                              itemBuilder: (context, index) {
                                if (index == 0) {
                                  final playLabel = kJclqPlayTabs
                                      .firstWhere(
                                        (t) => t.key == filter.play,
                                        orElse: () => kJclqPlayTabs.first,
                                      )
                                      .label;
                                  return Text(
                                    '共 ${page.matches.length} 场 · '
                                    '$playLabel · 仅供分析',
                                    style: const TextStyle(
                                      color: AppColors.textMuted,
                                      fontSize: 12,
                                    ),
                                  );
                                }
                                  final m = page.matches[index - 1];
                                  return _JclqCard(
                                    match: m,
                                    play: filter.play,
                                    countdown: _countdownText(m),
                                  );
                                },
                              ),
                            );
                          },
                        ),
                      ),
                    ],
                  ),
          ),
          // 汇总报表弹窗
          ..._summarySheet(context),
          // SP 异动弹窗
          ..._spSheet(context),
        ],
    );
  }

  List<Widget> _summarySheet(BuildContext context) {
    if (!_summaryOpen) return const [];
    final s = _summary;
    return [
      ModalBarrier(
        dismissible: true,
        onDismiss: () => setState(() => _summaryOpen = false),
      ),
      Align(
        alignment: Alignment.bottomCenter,
        child: _SheetPanel(
          title: '汇总报表 · ${s?.processDate ?? '—'}',
          onClose: () => setState(() => _summaryOpen = false),
          child: _summaryLoading
              ? const Padding(
                  padding: EdgeInsets.all(32),
                  child: Center(child: CircularProgressIndicator()),
                )
              : s == null
                  ? const Padding(
                      padding: EdgeInsets.all(32),
                      child: Center(child: Text('暂无数据')),
                    )
                  : _SummaryBody(summary: s),
        ),
      ),
    ];
  }

  List<Widget> _spSheet(BuildContext context) {
    if (!_spOpen) return const [];
    return [
      ModalBarrier(
        dismissible: true,
        onDismiss: () => setState(() => _spOpen = false),
      ),
      Align(
        alignment: Alignment.bottomCenter,
        child: _SheetPanel(
          title: 'SP 异动监测',
          onClose: () => setState(() => _spOpen = false),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Switch(
                    value: _spOnlyAlert,
                    onChanged: (v) {
                      setState(() => _spOnlyAlert = v);
                      _loadSpChanges();
                    },
                  ),
                  const SizedBox(width: 4),
                  Expanded(
                    child: Text(
                      '只看告警（|涨跌幅| ≥ ${(_spThreshold * 100).toStringAsFixed(0)}%）',
                      style: const TextStyle(fontSize: 13),
                    ),
                  ),
                  Text(
                    '共 $_spCount 条',
                    style: const TextStyle(
                      color: AppColors.textMuted,
                      fontSize: 12,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              if (_spLoading)
                const Padding(
                  padding: EdgeInsets.all(24),
                  child: Center(child: CircularProgressIndicator()),
                )
              else if (_spChanges.isEmpty)
                const Padding(
                  padding: EdgeInsets.all(24),
                  child: Center(
                    child: Text('暂无 SP 异动记录（轮询触发后自动记录）'),
                  ),
                )
              else
                ConstrainedBox(
                  constraints: BoxConstraints(
                    maxHeight: MediaQuery.of(context).size.height * 0.5,
                  ),
                  child: ListView.separated(
                    shrinkWrap: true,
                    itemCount: _spChanges.length,
                    separatorBuilder: (_, index) =>
                        const Divider(height: 1),
                    itemBuilder: (context, index) {
                      final c = _spChanges[index];
                      return _SpChangeTile(
                        change: c,
                        playName: kJclqPlayNames[c.play] ?? (c.play ?? '-'),
                        optionLabel:
                            _jclqOptionLabel(c.play ?? '', c.option ?? ''),
                      );
                    },
                  ),
                ),
              const SizedBox(height: 8),
              const Text(
                '仅供分析研究，不构成投注建议。',
                style: TextStyle(color: AppColors.textMuted, fontSize: 11),
              ),
            ],
          ),
        ),
      ),
    ];
  }
}

class _DisclaimerBar extends StatelessWidget {
  const _DisclaimerBar();

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      color: AppColors.bgSecondary,
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
      child: const Text(
        '采集自 trade.500.com/jclq 全玩法（单关/混合过关/胜负/让分胜负/大小分/胜分差），'
        '赛果以全场比赛结果为准（包含加时赛），'
        '仅供分析研究，不构成投注建议。',
        style: TextStyle(color: AppColors.textMuted, fontSize: 11, height: 1.35),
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
          for (final t in kJclqPlayTabs)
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

class _FilterBar extends StatelessWidget {
  const _FilterBar({
    required this.filter,
    required this.leagueCtrl,
    required this.onDate,
    required this.onLeague,
  });

  final JclqFilter filter;
  final TextEditingController leagueCtrl;
  final ValueChanged<String> onDate;
  final VoidCallback onLeague;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(12, 0, 12, 8),
      child: Card(
        child: Padding(
          padding: const EdgeInsets.all(10),
          child: Column(
            children: [
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: leagueCtrl,
                      textInputAction: TextInputAction.search,
                      decoration: const InputDecoration(
                        labelText: '联赛名称',
                        isDense: true,
                      ),
                      onSubmitted: (_) => onLeague(),
                    ),
                  ),
                  const SizedBox(width: 8),
                  FilledButton(
                    onPressed: onLeague,
                    child: const Text('查询'),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _JclqCard extends StatelessWidget {
  const _JclqCard({
    required this.match,
    required this.play,
    required this.countdown,
  });

  final JclqMatch match;
  final String play;
  final String countdown;

  bool get _handicapHome => match.handicap != null && match.handicap! < 0;

  @override
  Widget build(BuildContext context) {
    final groups = _playGroups(match);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // 头部：场次 / 赛事 / 开赛 / 状态
            Row(
              children: [
                if (match.matchNum != null && match.matchNum!.isNotEmpty) ...[
                  Container(
                    padding:
                        const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                    decoration: BoxDecoration(
                      color: AppColors.bgSecondary,
                      borderRadius: BorderRadius.circular(4),
                      border: Border.all(color: AppColors.border),
                    ),
                    child: Text(
                      match.matchNum!,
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
                    match.leagueName ?? '-',
                    style: const TextStyle(
                      color: AppColors.textMuted,
                      fontSize: 12,
                    ),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
                Text(
                  match.kickoffText,
                  style: const TextStyle(
                    color: AppColors.textMuted,
                    fontSize: 12,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 10),
            // 主队 / 让分 / 客队
            Row(
              children: [
                Expanded(
                  child: Text(
                    match.homeName ?? '-',
                    style: const TextStyle(fontWeight: FontWeight.w600),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
                Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                  decoration: BoxDecoration(
                    color: _handicapHome
                        ? AppColors.green.withValues(alpha: 0.12)
                        : AppColors.red.withValues(alpha: 0.12),
                    borderRadius: BorderRadius.circular(6),
                  ),
                  child: Text(
                    match.handicapText,
                    style: TextStyle(
                      fontWeight: FontWeight.bold,
                      color: _handicapHome ? AppColors.green : AppColors.red,
                    ),
                  ),
                ),
                Expanded(
                  child: Text(
                    match.awayName ?? '-',
                    textAlign: TextAlign.right,
                    style: const TextStyle(fontWeight: FontWeight.w600),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 6),
            // 预设总分 + 状态徽标
            Row(
              children: [
                Text(
                  '预设总分 ${match.presetTotalText}',
                  style: const TextStyle(
                    color: AppColors.textSecondary,
                    fontSize: 12,
                  ),
                ),
                const Spacer(),
                _SaleBadge(
                  status: match.saleStatus,
                  label: match.saleStatusLabel,
                ),
                if (countdown.isNotEmpty) ...[
                  const SizedBox(width: 6),
                  Text(
                    countdown,
                    style: const TextStyle(
                      color: AppColors.orange,
                      fontSize: 12,
                      fontFeatures: [FontFeature.tabularFigures()],
                    ),
                  ),
                ],
              ],
            ),
            if (match.result != null &&
                match.homeGoals != null &&
                match.awayGoals != null) ...[
              const SizedBox(height: 6),
              Text(
                '赛果 ${match.homeGoals} - ${match.awayGoals}'
                '${match.result != null && match.result!.isNotEmpty ? '（${match.result}）' : ''}',
                style: const TextStyle(
                  color: AppColors.gold,
                  fontSize: 12,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
            // 玩法选项 SP（纯展示）
            if (groups.isNotEmpty) ...[
              const SizedBox(height: 10),
              for (final g in groups) ...[
                _OddsGroupRow(group: g),
                const SizedBox(height: 6),
              ],
            ],
          ],
        ),
      ),
    );
  }

  /// 当前玩法下的选项组。
  /// - dg：只看 subactive 中可单关（dg=true）且存在 odds 的玩法组
  /// - hhgg：全玩法（sf/rfsf/dxf/sfc）
  /// - 其余：单玩法
  List<_OddsGroup> _playGroups(JclqMatch m) {
    if (m.odds.isEmpty) return const [];
    final groups = <_OddsGroup>[];
    for (final p in _activePlays(m)) {
      final odds = m.odds[p];
      if (odds is! Map || odds.isEmpty) continue;
      final order = kJclqPlayOptionOrder[p] ??
          odds.keys.map((e) => e.toString()).toList();
      final options = <_OddsOption>[];
      for (final v in order) {
        final sp = odds[v];
        if (sp == null) continue;
        options.add(_OddsOption(
          value: v,
          label: _jclqOptionLabel(p, v),
          sp: (sp as num).toDouble(),
        ));
      }
      if (options.isEmpty) continue;
      if (p == 'sfc') {
        final away = options.where((o) => o.value.startsWith('1')).toList();
        final home = options.where((o) => o.value.startsWith('0')).toList();
        if (away.isNotEmpty) {
          groups.add(_OddsGroup(play: 'sfc-away', label: '胜分差·客胜', options: away));
        }
        if (home.isNotEmpty) {
          groups.add(_OddsGroup(play: 'sfc-home', label: '胜分差·主胜', options: home));
        }
      } else {
        groups.add(_OddsGroup(play: p, label: kJclqPlayNames[p] ?? p, options: options));
      }
    }
    return groups;
  }

  /// 依据当前页面玩法（play）确定展示哪些玩法组。
  List<String> _activePlays(JclqMatch m) {
    if (play == 'hhgg') return kJclqFullPlays;
    if (play == 'dg') {
      final result = <String>[];
      final sub = m.subactive;
      for (final key in sub.keys) {
        final v = sub[key];
        if (v is Map && v['dg'] == true && m.odds.containsKey(key)) {
          result.add(key.toString());
        }
      }
      if (result.isEmpty) {
        result.addAll(m.odds.keys.map((e) => e.toString()));
      }
      return result;
    }
    if (m.odds.containsKey(play)) return [play];
    return const [];
  }
}

class _OddsGroup {
  const _OddsGroup({required this.play, required this.label, required this.options});
  final String play;
  final String label;
  final List<_OddsOption> options;
}

class _OddsOption {
  const _OddsOption({required this.value, required this.label, required this.sp});
  final String value;
  final String label;
  final double sp;
}

class _OddsGroupRow extends StatelessWidget {
  const _OddsGroupRow({required this.group});

  final _OddsGroup group;

  @override
  Widget build(BuildContext context) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Container(
          width: 76,
          padding: const EdgeInsets.symmetric(vertical: 4),
          child: Text(
            group.label,
            style: const TextStyle(
              color: AppColors.textMuted,
              fontSize: 11,
            ),
          ),
        ),
        Expanded(
          child: Wrap(
            spacing: 6,
            runSpacing: 6,
            children: [
              for (final opt in group.options)
                Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                  decoration: BoxDecoration(
                    color: AppColors.bgSecondary,
                    borderRadius: BorderRadius.circular(6),
                    border: Border.all(color: AppColors.border),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(
                        opt.label,
                        style: const TextStyle(
                          fontSize: 11,
                          color: AppColors.textSecondary,
                        ),
                      ),
                      const SizedBox(width: 6),
                      Text(
                        opt.sp.toStringAsFixed(2),
                        style: const TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.bold,
                          color: AppColors.gold,
                          fontFeatures: [FontFeature.tabularFigures()],
                        ),
                      ),
                    ],
                  ),
                ),
            ],
          ),
        ),
      ],
    );
  }
}

class _SaleBadge extends StatelessWidget {
  const _SaleBadge({required this.status, required this.label});

  final String status;
  final String label;

  @override
  Widget build(BuildContext context) {
    final color = switch (status) {
      'open' => AppColors.green,
      'closing' => AppColors.orange,
      'closed' => AppColors.textMuted,
      'started' => AppColors.blue,
      'ended' => AppColors.textMuted,
      _ => AppColors.textMuted,
    };
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: color.withValues(alpha: 0.5)),
      ),
      child: Text(
        label,
        style: TextStyle(
          color: color,
          fontSize: 11,
          fontWeight: FontWeight.w600,
        ),
      ),
    );
  }
}

class _SpChangeTile extends StatelessWidget {
  const _SpChangeTile({
    required this.change,
    required this.playName,
    required this.optionLabel,
  });

  final JclqSpChange change;
  final String playName;
  final String optionLabel;

  @override
  Widget build(BuildContext context) {
    final pct = change.changePct;
    final pctText = pct == null
        ? '-'
        : '${(pct * 100).toStringAsFixed(2)}%';
    final color = pct == null
        ? AppColors.textMuted
        : pct >= 0
            ? AppColors.red
            : AppColors.green;
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${change.matchNum ?? '-'} · '
                  '${change.homeName ?? '-'} vs ${change.awayName ?? '-'}',
                  style: const TextStyle(fontSize: 12),
                  overflow: TextOverflow.ellipsis,
                ),
                Text(
                  '$playName · $optionLabel',
                  style: const TextStyle(
                    color: AppColors.textMuted,
                    fontSize: 11,
                  ),
                ),
              ],
            ),
          ),
          Text(
            '${change.oldSp?.toStringAsFixed(2) ?? '-'} → '
            '${change.newSp?.toStringAsFixed(2) ?? '-'}',
            style: const TextStyle(fontSize: 12),
          ),
          const SizedBox(width: 8),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
            decoration: BoxDecoration(
              color: color.withValues(alpha: 0.12),
              borderRadius: BorderRadius.circular(4),
            ),
            child: Text(
              pctText,
              style: TextStyle(color: color, fontSize: 11),
            ),
          ),
          if (change.alert) ...[
            const SizedBox(width: 4),
            const Icon(Icons.warning_amber, size: 14, color: AppColors.orange),
          ],
        ],
      ),
    );
  }
}

class _SheetPanel extends StatelessWidget {
  const _SheetPanel({
    required this.title,
    required this.onClose,
    required this.child,
  });

  final String title;
  final VoidCallback onClose;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return SafeArea(
      child: Container(
        margin: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
        decoration: BoxDecoration(
          color: AppColors.bgCard,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: AppColors.border),
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 8, 4),
              child: Row(
                children: [
                  Expanded(
                    child: Text(
                      title,
                      style: const TextStyle(
                        fontWeight: FontWeight.bold,
                        fontSize: 16,
                      ),
                    ),
                  ),
                  IconButton(
                    onPressed: onClose,
                    icon: const Icon(Icons.close),
                  ),
                ],
              ),
            ),
            Flexible(
              child: SingleChildScrollView(
                padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                child: child,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _SummaryBody extends StatelessWidget {
  const _SummaryBody({required this.summary});

  final JclqSummary summary;

  String _barWidth(int val, int total) {
    if (total <= 0) return '0%';
    return '${(val / total * 100).clamp(0, 100).round()}%';
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // 关键指标
        Row(
          children: [
            _summaryItem(context, '${summary.totalMatches}', '总场次'),
            _summaryItem(context, '${summary.endedMatches}', '已开赛/完赛'),
            _summaryItem(context, '${summary.endedWithResult}', '有赛果'),
            _summaryItem(
              context,
              summary.resultCoverage != null
                  ? '${(summary.resultCoverage! * 100).toStringAsFixed(1)}%'
                  : '-',
              '赛果覆盖率',
            ),
            _summaryItem(context, '${summary.kdgMatches}', '可单关'),
            _summaryItem(
              context,
              summary.avgHandicap?.toString() ?? '-',
              '平均让分',
            ),
          ],
        ),
        const SizedBox(height: 16),
        _SummarySection(
          title: '按玩法覆盖',
          rows: summary.playCoverage.entries
              .map((e) => _SummaryRowData(
                    key: kJclqPlayNames[e.key] ?? e.key,
                    value: e.value,
                  ))
              .toList(),
          total: summary.totalMatches,
          barWidth: _barWidth,
        ),
        const SizedBox(height: 12),
        _SummarySection(
          title: '按销售状态',
          rows: summary.byStatus.entries
              .map((e) => _SummaryRowData(key: e.key, value: e.value))
              .toList(),
          total: summary.totalMatches,
          barWidth: _barWidth,
        ),
        if (summary.byLeague.isNotEmpty) ...[
          const SizedBox(height: 12),
          _SummarySection(
            title: '按联赛 TOP8',
            rows: summary.byLeague
                .take(8)
                .where((e) => e.length >= 2)
                .map((e) => _SummaryRowData(
                      key: e[0].toString(),
                      value: (e[1] as num?)?.toInt() ?? 0,
                    ))
                .toList(),
            total: summary.totalMatches,
            barWidth: _barWidth,
          ),
        ],
      ],
    );
  }

  Widget _summaryItem(BuildContext context, String num, String label) {
    return Expanded(
      child: Column(
        children: [
          Text(
            num,
            style: const TextStyle(
              fontWeight: FontWeight.bold,
              fontSize: 16,
              color: AppColors.gold,
            ),
          ),
          const SizedBox(height: 2),
          Text(
            label,
            style: const TextStyle(color: AppColors.textMuted, fontSize: 10),
          ),
        ],
      ),
    );
  }
}

class _SummaryRowData {
  const _SummaryRowData({required this.key, required this.value});
  final String key;
  final int value;
}

class _SummarySection extends StatelessWidget {
  const _SummarySection({
    required this.title,
    required this.rows,
    required this.total,
    required this.barWidth,
  });

  final String title;
  final List<_SummaryRowData> rows;
  final int total;
  final String Function(int, int) barWidth;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          title,
          style: const TextStyle(
            fontWeight: FontWeight.w600,
            fontSize: 13,
          ),
        ),
        const SizedBox(height: 6),
        for (final r in rows)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 3),
            child: Row(
              children: [
                SizedBox(
                  width: 90,
                  child: Text(
                    r.key,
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
                      value: total <= 0 ? 0 : r.value / total,
                      minHeight: 6,
                      backgroundColor: AppColors.bgSecondary,
                      color: AppColors.blue,
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                SizedBox(
                  width: 44,
                  child: Text(
                    '${r.value} 场',
                    textAlign: TextAlign.right,
                    style: const TextStyle(
                      color: AppColors.textMuted,
                      fontSize: 11,
                    ),
                  ),
                ),
              ],
            ),
          ),
      ],
    );
  }
}
