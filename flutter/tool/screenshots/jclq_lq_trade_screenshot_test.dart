/// 竞篮列表页面 UI 截图生成（手动运行，非常规测试）。
///
/// 用真实 widget 树渲染 `JclqLqTradeScreen`，mock 数据经 Riverpod override 注入，
/// 加载 Windows 中文字体后导出 PNG 到 DOC/ 目录。
/// 仅供生成可视化截图；系统无中文字体时自动跳过（不破坏测试基线）。
library;

import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:traesolo/core/theme.dart';
import 'package:traesolo/data/models/jclq_match.dart';
import 'package:traesolo/features/auth/auth_state.dart';
import 'package:traesolo/features/jingcai/jclq_lq_trade_screen.dart';

/// 输出目录：项目 DOC 下（与前端文档同级）。
const _outDir = r'e:\fuye\traesolo\DOC';

bool _fontLoaded = false;

Future<bool> _loadChineseFont() async {
  if (_fontLoaded) return true;
  const candidates = [
    r'C:\Windows\Fonts\msyh.ttc', // 微软雅黑
    r'C:\Windows\Fonts\msyhl.ttc',
    r'C:\Windows\Fonts\simhei.ttf', // 黑体
    r'C:\Windows\Fonts\simsun.ttc', // 宋体
  ];
  for (final path in candidates) {
    try {
      final file = File(path);
      if (!file.existsSync()) continue;
      final bytes = file.readAsBytesSync();
      final loader = FontLoader('Roboto')
        ..addFont(Future.value(ByteData.sublistView(bytes)));
      await loader.load();
      _fontLoaded = true;
      return true;
    } catch (_) {
      // 尝试下一个候选
    }
  }
  return false;
}

class _FakeAuthNotifier extends AuthNotifier {
  @override
  AuthState build() => const AuthState(
        initialized: true,
        isLoading: false,
        token: 'test-token',
        permissions: ['match:jingcai_bf'],
      );
}

class _FakeFilterNotifier extends JclqFilterNotifier {
  _FakeFilterNotifier(this.initial);
  final JclqFilter initial;
  @override
  JclqFilter build() => initial;
}

class _FakeJclqListNotifier extends JclqListNotifier {
  _FakeJclqListNotifier(this.page);
  final JclqMatchListPage page;
  @override
  Future<JclqMatchListPage> build() async => page;
}

Map<String, dynamic> _oddsSf() => {'1': 1.85, '2': 1.95};
Map<String, dynamic> _oddsRfsf() => {'1': 1.92, '2': 1.88};
Map<String, dynamic> _oddsDxf() => {'1': 1.90, '2': 1.90};
Map<String, dynamic> _oddsSfc() => {
      '11': 12.0, '12': 18.0, '13': 26.0, '14': 40.0, '15': 60.0, '16': 90.0,
      '01': 4.5, '02': 5.5, '03': 7.5, '04': 11.0, '05': 18.0, '06': 30.0,
    };
Map<String, dynamic> _subAllDg() => {
      'sf': {'dg': true, 'gg': true},
      'rfsf': {'dg': true, 'gg': true},
      'dxf': {'dg': true, 'gg': true},
      'sfc': {'dg': true, 'gg': true},
    };

JclqMatch _match({
  required String processId,
  required String matchNum,
  required String league,
  required String home,
  required String away,
  String matchDate = '2026-11-14',
  String matchTime = '20:00',
  String buyEndTime = '19:30',
  required double handicap,
  required double presetTotal,
  bool kdg = true,
  Map<String, dynamic>? subactive,
  Map<String, dynamic>? odds,
  String? result,
  int? homeGoals,
  int? awayGoals,
  required String saleStatus,
  required String saleStatusLabel,
  int? remainingSeconds,
  required bool closed,
}) {
  return JclqMatch(
    processId: processId,
    processDate: '2026-11-14',
    matchNum: matchNum,
    fixtureId: processId,
    leagueName: league,
    homeName: home,
    awayName: away,
    matchDate: matchDate,
    matchTime: matchTime,
    buyEndTime: buyEndTime,
    isEnd: saleStatus == 'ended',
    handicap: handicap,
    presetTotal: presetTotal,
    kdg: kdg,
    subactive: subactive ?? _subAllDg(),
    odds: odds ?? {'sf': _oddsSf(), 'rfsf': _oddsRfsf(), 'dxf': _oddsDxf()},
    result: result,
    homeGoals: homeGoals,
    awayGoals: awayGoals,
    saleStatus: saleStatus,
    saleStatusLabel: saleStatusLabel,
    buyEndDt: '$matchDate $buyEndTime',
    kickoffDt: '$matchDate $matchTime',
    remainingSeconds: remainingSeconds,
    closed: closed,
  );
}

/// 单关视图数据：4 场覆盖在售/临场/完赛/停售。
List<JclqMatch> _dgMatches() => [
      _match(
        processId: '1001',
        matchNum: '周六301',
        league: 'NBA',
        home: '洛杉矶湖人',
        away: '波士顿凯尔特人',
        handicap: -3.5,
        presetTotal: 218.5,
        saleStatus: 'open',
        saleStatusLabel: '在售',
        remainingSeconds: 5400,
        closed: false,
      ),
      _match(
        processId: '1002',
        matchNum: '周六302',
        league: 'NBA',
        home: '金州勇士',
        away: '丹佛掘金',
        handicap: 6.5,
        presetTotal: 225.5,
        odds: {
          'sf': _oddsSf(),
          'rfsf': _oddsRfsf(),
          'dxf': _oddsDxf(),
          'sfc': _oddsSfc(),
        },
        saleStatus: 'closing',
        saleStatusLabel: '临场',
        remainingSeconds: 1200,
        closed: false,
      ),
      _match(
        processId: '1003',
        matchNum: '周六303',
        league: 'NBA',
        home: '密尔沃基雄鹿',
        away: '迈阿密热火',
        handicap: -1.5,
        presetTotal: 210.5,
        result: '主胜',
        homeGoals: 105,
        awayGoals: 98,
        saleStatus: 'ended',
        saleStatusLabel: '已完赛',
        closed: true,
      ),
      _match(
        processId: '1004',
        matchNum: '周六304',
        league: 'CBA',
        home: '达拉斯独行侠',
        away: '菲尼克斯太阳',
        handicap: 0,
        presetTotal: 215.0,
        saleStatus: 'closed',
        saleStatusLabel: '已停售',
        closed: true,
      ),
    ];

Future<void> _renderAndExport(
  WidgetTester tester,
  String play,
  List<JclqMatch> matches,
  String fileName,
) async {
  final page = JclqMatchListPage(
    play: play,
    count: matches.length,
    matches: matches,
    optionOrder: ['2', '1'],
    dates: ['2026-11-14', '2026-11-15'],
  );
  final repaintKey = GlobalKey();

  await tester.binding.setSurfaceSize(const Size(390, 844));
  tester.view.devicePixelRatio = 3.0;

  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        authProvider.overrideWith(_FakeAuthNotifier.new),
        jclqFilterProvider
            .overrideWith(() => _FakeFilterNotifier(JclqFilter(play: play))),
        jclqListProvider.overrideWith(() => _FakeJclqListNotifier(page)),
      ],
      child: MaterialApp(
        debugShowCheckedModeBanner: false,
        theme: buildAppTheme(),
        home: RepaintBoundary(
          key: repaintKey,
          child: const JclqLqTradeScreen(),
        ),
      ),
    ),
  );
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 50));

  final boundary = tester.firstRenderObject<RenderRepaintBoundary>(
    find.byKey(repaintKey),
  );
  final image = await tester.runAsync(() => boundary.toImage(pixelRatio: 3.0));
  final byteData = await tester.runAsync(
    () => image!.toByteData(format: ui.ImageByteFormat.png),
  );
  final dir = Directory(_outDir);
  dir.createSync(recursive: true);
  final file = File('$_outDir\\$fileName');
  file.writeAsBytesSync(byteData!.buffer.asUint8List());
  // 清理
  await tester.binding.setSurfaceSize(null);
  tester.view.resetDevicePixelRatio();
}

void main() {
  testWidgets('generate jclq lq trade screenshot (dg)', (tester) async {
    final ok = await tester.runAsync(_loadChineseFont);
    if (ok != true) {
      markTestSkipped('系统无中文字体，跳过截图生成');
      return;
    }
    await _renderAndExport(
      tester,
      'dg',
      _dgMatches(),
      '竞篮列表页面UI-单关.png',
    );
  });

  testWidgets('generate jclq lq trade screenshot (hhgg)', (tester) async {
    final ok = await tester.runAsync(_loadChineseFont);
    if (ok != true) {
      markTestSkipped('系统无中文字体，跳过截图生成');
      return;
    }
    await _renderAndExport(
      tester,
      'hhgg',
      _dgMatches(),
      '竞篮列表页面UI-混合过关.png',
    );
  });
}
