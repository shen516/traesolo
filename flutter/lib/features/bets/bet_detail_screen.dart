import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/providers.dart';
import '../../core/theme.dart';
import '../../data/models/simulation.dart';
import '../auth/auth_state.dart';

/// 模拟方案（投注单）详情，浅色主题，对齐 design/方案详情.png。
///
/// 单关展示单行；串关由列表页通过 `extra` 传入整组腿部，组内统计在前端汇总。
/// 回报率 = 派奖 / 投注额，无需后端新增字段。
class BetDetailScreen extends ConsumerStatefulWidget {
  const BetDetailScreen({
    super.key,
    required this.betId,
    this.initialLegs = const [],
  });

  final int betId;
  final List<SimulationBet> initialLegs;

  @override
  ConsumerState<BetDetailScreen> createState() => _BetDetailScreenState();
}

class _BetDetailScreenState extends ConsumerState<BetDetailScreen> {
  List<SimulationBet> _legs = const [];
  bool _loading = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _legs = widget.initialLegs;
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final bet =
          await ref.read(simulationRepositoryProvider).getBet(widget.betId);
      if (!mounted) return;
      setState(() {
        // 已有串关组时，仅用最新行覆盖组首，保留其余腿部
        if (_legs.length > 1) {
          final idx = _legs.indexWhere((e) => e.id == bet.id);
          if (idx >= 0) {
            final next = [..._legs];
            next[idx] = bet;
            _legs = next;
          } else {
            _legs = [..._legs, bet];
          }
        } else {
          _legs = [bet];
        }
      });
    } catch (e) {
      if (mounted) setState(() => _error = _describe(e));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  String _describe(Object e) {
    final text = e.toString();
    if (text.contains('404') || text.contains('不存在')) return '方案不存在或已删除';
    if (text.contains('401')) return '登录已失效，请重新登录';
    if (text.contains('403')) return '当前账号无权查看该方案';
    if (text.contains('SocketException') || text.contains('Connection')) {
      return '网络连接失败，请检查网络后重新加载';
    }
    return '加载失败，请稍后重试';
  }

  Future<void> _void() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('作废方案'),
        content: const Text('作废后不可恢复，且仅开赛前可作废。确认作废？'),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(c, false),
              child: const Text('取消')),
          FilledButton(
              onPressed: () => Navigator.pop(c, true),
              child: const Text('确认作废')),
        ],
      ),
    );
    if (confirmed != true) return;
    try {
      await ref.read(simulationRepositoryProvider).voidBet(widget.betId);
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('已作废')));
      await _load();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text('作废失败：$e')));
    }
  }

  @override
  Widget build(BuildContext context) {
    final canManage = ref.watch(authProvider).canManageModel;
    return Theme(
      data: buildLightPageTheme(),
      child: Scaffold(
        appBar: AppBar(title: const Text('方案详情')),
        body: RefreshIndicator(
          onRefresh: _load,
          child: _buildBody(canManage),
        ),
      ),
    );
  }

  Widget _buildBody(bool canManage) {
    if (_error != null) {
      return ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        children: [
          const SizedBox(height: 80),
          Center(
            child: Column(
              children: [
                const Icon(Icons.error_outline,
                    size: 40, color: LightColors.textSecondary),
                const SizedBox(height: 12),
                Text(_error!,
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                        color: LightColors.textSecondary, fontSize: 13)),
                const SizedBox(height: 14),
                FilledButton(onPressed: _load, child: const Text('重新加载')),
              ],
            ),
          ),
        ],
      );
    }
    if (_legs.isEmpty) {
      return ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        children: const [
          SizedBox(height: 120),
          Center(child: CircularProgressIndicator(strokeWidth: 2)),
        ],
      );
    }

    final first = _legs.first;
    final isParlay = _legs.length > 1;
    final total = _legs.length;
    final won = _legs.where((e) => e.status == 'won').length;
    final lost = _legs.where((e) => e.status == 'lost').length;
    final stake = (first.stake ?? 2.0) * first.multiple;
    final payout = first.payout;
    final roi = stake > 0 ? payout / stake * 100 : 0.0;
    final status = _groupStatus;

    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.all(12),
      children: [
        _HeaderCard(
          betId: first.id,
          createdAt: first.createdAt,
          status: status,
          isParlay: isParlay,
          legs: total,
        ),
        const SizedBox(height: 12),
        _StatsRow(
          total: total,
          won: won,
          lost: lost,
          stake: stake,
          payout: payout,
          roi: roi,
        ),
        const SizedBox(height: 12),
        const Padding(
          padding: EdgeInsets.only(left: 2, bottom: 6),
          child: Text('场次明细',
              style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
        ),
        for (final leg in _legs) ...[
          _LegCard(leg: leg),
          const SizedBox(height: 8),
        ],
        if (_loading) ...[
          const SizedBox(height: 4),
          const Center(
            child: SizedBox(
              width: 20,
              height: 20,
              child: CircularProgressIndicator(strokeWidth: 2),
            ),
          ),
        ],
        const SizedBox(height: 12),
        if (canManage && status == 'pending')
          OutlinedButton(
            onPressed: _void,
            style: OutlinedButton.styleFrom(
              foregroundColor: LightColors.red,
              side: const BorderSide(color: LightColors.red),
              minimumSize: const Size.fromHeight(46),
            ),
            child: const Text('作废方案'),
          ),
        const SizedBox(height: 12),
        const Text(
          '模拟方案仅用于学习研究与数据分析，不构成任何投注建议，不涉及真实资金。',
          textAlign: TextAlign.center,
          style: TextStyle(color: LightColors.textSecondary, fontSize: 11),
        ),
      ],
    );
  }

  String get _groupStatus {
    final st = _legs.map((e) => e.status).toSet();
    if (st.length == 1) return _legs.first.status;
    return st.contains('pending') ? 'pending' : 'lost';
  }
}

class _HeaderCard extends StatelessWidget {
  const _HeaderCard({
    required this.betId,
    required this.createdAt,
    required this.status,
    required this.isParlay,
    required this.legs,
  });

  final int betId;
  final String? createdAt;
  final String status;
  final bool isParlay;
  final int legs;

  @override
  Widget build(BuildContext context) {
    final color = _statusColor(status);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Text(
                  '方案 #${betId.toString().padLeft(3, '0')}',
                  style: const TextStyle(
                      fontSize: 16, fontWeight: FontWeight.w700),
                ),
                if (isParlay) ...[
                  const SizedBox(width: 8),
                  _tag('$legs串1', LightColors.orange),
                ],
                const Spacer(),
                _tag(_statusText(status), color),
              ],
            ),
            const SizedBox(height: 8),
            Text(
              '创建时间 ${_fmtDate(createdAt)}',
              style: const TextStyle(
                  color: LightColors.textSecondary, fontSize: 12),
            ),
          ],
        ),
      ),
    );
  }

  Widget _tag(String text, Color color) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(6),
      ),
      child: Text(text,
          style: TextStyle(
              color: color, fontSize: 11, fontWeight: FontWeight.w600)),
    );
  }
}

class _StatsRow extends StatelessWidget {
  const _StatsRow({
    required this.total,
    required this.won,
    required this.lost,
    required this.stake,
    required this.payout,
    required this.roi,
  });

  final int total;
  final int won;
  final int lost;
  final double stake;
  final double payout;
  final double roi;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 8),
        child: Row(
          children: [
            _cell('总场次', '$total'),
            _cell('命中', '$won', color: LightColors.green),
            _cell('未中', '$lost', color: LightColors.red),
            _cell('回报率', '${roi.toStringAsFixed(0)}%',
                color: roi >= 100 ? LightColors.green : LightColors.orange),
          ],
        ),
      ),
    );
  }

  Widget _cell(String label, String value, {Color? color}) {
    return Expanded(
      child: Column(
        children: [
          Text(value,
              style: TextStyle(
                  fontSize: 17,
                  fontWeight: FontWeight.w700,
                  color: color ?? LightColors.textPrimary)),
          const SizedBox(height: 2),
          Text(label,
              style: const TextStyle(
                  color: LightColors.textSecondary, fontSize: 11)),
        ],
      ),
    );
  }
}

class _LegCard extends StatelessWidget {
  const _LegCard({required this.leg});

  final SimulationBet leg;

  @override
  Widget build(BuildContext context) {
    final color = _statusColor(leg.status);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    leg.matchName ?? '未知场次',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                        fontSize: 14, fontWeight: FontWeight.w600),
                  ),
                ),
                Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                  decoration: BoxDecoration(
                    color: color.withValues(alpha: 0.12),
                    borderRadius: BorderRadius.circular(4),
                  ),
                  child: Text(_statusText(leg.status),
                      style: TextStyle(color: color, fontSize: 11)),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Row(
              children: [
                _kv('玩法', _playLabel(leg.playType)),
                const SizedBox(width: 16),
                _kv('选项', _selectionLabel(leg)),
                const SizedBox(width: 16),
                _kv('SP', leg.spAtCreate?.toStringAsFixed(2) ?? '-'),
              ],
            ),
            if (leg.payout > 0) ...[
              const SizedBox(height: 6),
              Text('派奖 ${leg.payout.toStringAsFixed(2)} 元',
                  style: const TextStyle(
                      color: LightColors.green,
                      fontSize: 12,
                      fontWeight: FontWeight.w600)),
            ],
          ],
        ),
      ),
    );
  }

  Widget _kv(String k, String v) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Text('$k ',
            style: const TextStyle(
                color: LightColors.textSecondary, fontSize: 12)),
        Text(v,
            style: const TextStyle(
                color: LightColors.textPrimary, fontSize: 12)),
      ],
    );
  }
}

Color _statusColor(String status) {
  switch (status) {
    case 'won':
      return LightColors.green;
    case 'lost':
      return LightColors.red;
    case 'void':
      return LightColors.textSecondary;
    default:
      return LightColors.orange;
  }
}

String _statusText(String status) {
  switch (status) {
    case 'won':
      return '已中';
    case 'lost':
      return '未中';
    case 'void':
      return '作废';
    default:
      return '待开赛';
  }
}

String _playLabel(String playType) {
  switch (playType) {
    case 'spf':
      return '胜平负';
    case 'nspf':
      return '让球';
    case 'hspf':
      return '半场';
    case 'bf':
      return '比分';
    case 'tg':
      return '总进球';
    default:
      return playType;
  }
}

String _selectionLabel(SimulationBet b) {
  if (b.playType == 'bf') return b.selection;
  if (b.playType == 'tg') return '${b.selection}球';
  switch (b.selection) {
    case 'win':
      return '主胜';
    case 'draw':
      return '平';
    case 'lose':
      return '客胜';
    default:
      return b.selection;
  }
}

String _fmtDate(String? iso) {
  if (iso == null || iso.isEmpty) return '-';
  final dt = DateTime.tryParse(iso);
  if (dt == null) return iso;
  final local = dt.toLocal();
  final mm = local.month.toString().padLeft(2, '0');
  final dd = local.day.toString().padLeft(2, '0');
  final hh = local.hour.toString().padLeft(2, '0');
  final mi = local.minute.toString().padLeft(2, '0');
  return '${local.year}-$mm-$dd $hh:$mi';
}
