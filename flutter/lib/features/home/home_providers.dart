import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/providers.dart';
import '../../data/models/home_models.dart';

/// 首页 Banner 静态兜底（后端无焦点赛事时展示）
final homeBannerFallbackProvider = Provider<HomeBanner>((ref) {
  return const HomeBanner(
    title: '圣詹迎枪手',
    subtitle: '喜鹊筑铜垒，枪手破重城',
    league: '2026/27 英超',
    issueNo: '周六 019',
    matchTime: '11-22 01:30',
    home: '纽卡斯尔',
    away: '阿森纳',
    matchId: null,
  );
});

/// 焦点赛事 Banner（对接 /matches/upcoming 首条；失败回退静态占位）
final homeBannerProvider = FutureProvider<HomeBanner>((ref) async {
  try {
    final repo = ref.watch(matchRepositoryProvider);
    final page = await repo.upcoming(page: 1, pageSize: 5);
    if (page.matches.isEmpty) return await ref.watch(homeBannerFallbackProvider);
    final m = page.matches.first;
    return HomeBanner(
      title: '${m.homeTeam.displayName} vs ${m.awayTeam.displayName}',
      subtitle: m.prediction?.analysis ?? '焦点赛事 · 数据驱动分析',
      league: m.league.name,
      issueNo: m.matchNo ?? '',
      matchTime: m.whenText,
      home: m.homeTeam.displayName,
      away: m.awayTeam.displayName,
      matchId: m.id,
    );
  } catch (_) {
    return await ref.watch(homeBannerFallbackProvider);
  }
});

/// 功能宫格入口（参考 APP 5 宫格；未建模块 route 为 null → SnackBar「建设中」）
final homeGridProvider = Provider<List<HomeGridItem>>((ref) {
  return const [
    HomeGridItem(
      icon: '🤖',
      title: '智能大数据',
      route: '/bigdata',
      color: 0xFF4DE0FF,
    ),
    HomeGridItem(
      icon: '💳',
      title: '领券中心',
      route: '/coupons',
      color: 0xFFFF6B78,
    ),
    HomeGridItem(
      icon: '10赔1',
      title: '天天500',
      route: '/daily500',
      color: 0xFFFFB14A,
    ),
    HomeGridItem(
      icon: '👤',
      title: '周卡专家',
      badge: '33连中',
      route: '/experts',
      color: 0xFF3DFF9A,
    ),
    HomeGridItem(
      icon: '📈',
      title: '竞足走势图',
      route: '/football-trend',
      color: 0xFFFFD700,
    ),
  ];
});

/// 热门专家连中榜静态兜底（后端无专家数据时展示）
final hotExpertsFallbackProvider = Provider<List<HomeExpert>>((ref) {
  return const [
    HomeExpert(id: null, name: '欧洲篮观察', streak: 12, desc: '竞篮连中'),
    HomeExpert(id: null, name: '胜负研判师', streak: 11, desc: '竞篮连中'),
    HomeExpert(id: null, name: '晚场篮球控', streak: 11, desc: '竞篮连中'),
    HomeExpert(id: null, name: '助攻观察者', streak: 10, desc: '竞篮连中'),
    HomeExpert(id: null, name: '南哥看NBA', streak: 9, desc: '竞篮连中'),
    HomeExpert(id: null, name: '伤停观察站', streak: 9, desc: '竞篮连中'),
    HomeExpert(id: null, name: '篮球老参谋', streak: 9, desc: '竞篮连中'),
    HomeExpert(id: null, name: '选秀研究员', streak: 8, desc: '竞篮连中'),
    HomeExpert(id: null, name: '篮球推荐君', streak: 8, desc: '竞篮连中'),
    HomeExpert(id: null, name: '三分线外', streak: 8, desc: '竞篮连中'),
  ];
});

/// 热门专家连中榜（对接 /experts；失败回退静态占位）
final hotExpertsProvider = FutureProvider<List<HomeExpert>>((ref) async {
  try {
    final repo = ref.watch(contentRepositoryProvider);
    final items = await repo.experts(limit: 10);
    if (items.isEmpty) return await ref.watch(hotExpertsFallbackProvider);
    return items
        .map((e) => HomeExpert(
              id: e.id?.toString(),
              name: e.nickname?.isNotEmpty == true ? e.nickname! : e.name,
              streak: e.streak,
              desc: e.specialty == 'basketball' ? '竞篮连中' : '竞足连中',
            ))
        .toList();
  } catch (_) {
    return await ref.watch(hotExpertsFallbackProvider);
  }
});

/// 内容流卡片静态兜底（后端无资讯时展示）
final homeFeedFallbackProvider = Provider<List<HomeFeedItem>>((ref) {
  return const [
    HomeFeedItem(
      expert: '暖阳姐球',
      tags: ['足球连中Top7', '竞足连中Top7', '足球命中Top8'],
      detail: '24 全部连中 · 近4单+482% · 全部近24中24',
      streak: 24,
    ),
    HomeFeedItem(
      expert: '亚欧建模哥',
      tags: ['竞足连中Top5', '足球命中Top6'],
      detail: '14 连中 · 近4单+310% · 全部近20中18',
      streak: 14,
    ),
    HomeFeedItem(
      expert: '冷门猎手',
      tags: ['北单连中Top4', '足球预测Top5'],
      detail: '9 连中 · 近4单+205% · 全部近16中13',
      streak: 9,
    ),
    HomeFeedItem(
      expert: '欧指解码员',
      tags: ['竞足命中Top6', '足球连中Top8'],
      detail: '7 连中 · 近4单+168% · 全部近12中9',
      streak: 7,
    ),
  ];
});

/// 内容流卡片（对接 /news；失败回退静态占位）
final homeFeedProvider = FutureProvider<List<HomeFeedItem>>((ref) async {
  try {
    final repo = ref.watch(contentRepositoryProvider);
    final items = await repo.news(limit: 8);
    if (items.isEmpty) return await ref.watch(homeFeedFallbackProvider);
    return items
        .map((n) => HomeFeedItem(
              expert: n.source?.isNotEmpty == true ? n.source! : (n.author ?? '官方资讯'),
              tags: n.tags.isEmpty
                  ? [n.category]
                  : (n.tags.length > 3 ? n.tags.sublist(0, 3) : n.tags),
              detail: n.summary ?? n.title,
              streak: n.viewCount,
            ))
        .toList();
  } catch (_) {
    return await ref.watch(homeFeedFallbackProvider);
  }
});

/// 赛事筛选标签（参考 APP 筛选栏）
final homeFilterProvider =
    NotifierProvider<HomeFilterNotifier, String>(HomeFilterNotifier.new);

class HomeFilterNotifier extends Notifier<String> {
  @override
  String build() => '全部';

  void set(String value) => state = value;
}
