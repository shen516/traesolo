import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/config.dart';
import '../../core/theme.dart';
import '../../data/models/home_models.dart';
import '../content/news_screen.dart';
import '../content/simulation_pick_screen.dart';
import 'home_providers.dart';
import 'today_matches.dart';

/// 首页：参考「500 体育」APP 首页布局。
///
/// 顶部 Tab（模拟选号/推荐/智能大数据/资讯/决策助）+ Banner + 宫格 + 热门赛事
/// + 热门专家 + 筛选 + 内容流；内置合规声明。
/// 产品边界：仅供学习/研究/数据分析，不构成投注建议。
class HomeScreen extends ConsumerWidget {
  const HomeScreen({super.key});

  static const _tabs = ['模拟选号', '推荐', '智能大数据', '资讯', '决策助'];

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final HomeBanner banner = ref.watch(homeBannerProvider).value ??
        ref.watch(homeBannerFallbackProvider);
    final grid = ref.watch(homeGridProvider);
    final List<HomeExpert> experts = ref.watch(hotExpertsProvider).value ??
        ref.watch(hotExpertsFallbackProvider);
    final List<HomeFeedItem> feed = ref.watch(homeFeedProvider).value ??
        ref.watch(homeFeedFallbackProvider);
    return DefaultTabController(
      length: _tabs.length,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('首页'),
          bottom: TabBar(
            isScrollable: true,
            tabAlignment: TabAlignment.start,
            tabs: _tabs.map((t) => Tab(text: t)).toList(),
          ),
        ),
        body: TabBarView(
          children: [
            // 模拟选号
            const SimulationPickScreen(embedInTab: true),
            // 推荐（默认内容流）
            RefreshIndicator(
              onRefresh: () async {
                ref.invalidate(todayMatchesProvider);
              },
              child: ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  // 合规声明（常驻）
                  const _ComplianceBar(),
                  const SizedBox(height: 12),
                  // 焦点赛事 Banner
                  _BannerCard(banner: banner),
                  const SizedBox(height: 12),
                  // 功能宫格
                  _GridSection(grid: grid),
                  const SizedBox(height: 12),
                  // 热门赛事（足篮切换 + 专家卡）
                  _HotMatchesSection(onMore: () => context.go('/score')),
                  const SizedBox(height: 12),
                  // 热门专家连中榜
                  _HotExpertsSection(experts: experts),
                  const SizedBox(height: 12),
                  // 赛事筛选栏
                  _FilterBar(),
                  const SizedBox(height: 12),
                  // 内容流卡片
                  ...feed.map((item) => Padding(
                        padding: const EdgeInsets.only(bottom: 10),
                        child: _FeedCard(item: item),
                      )),
                  const SizedBox(height: 8),
                  const Text(
                    AppConfig.disclaimer,
                    textAlign: TextAlign.center,
                    style: TextStyle(color: AppColors.textMuted, fontSize: 11),
                  ),
                ],
              ),
            ),
            // 智能大数据
            const _UnderConstructionTab(label: '智能大数据'),
            // 资讯
            const NewsScreen(embedInTab: true),
            // 决策助
            const _UnderConstructionTab(label: '决策助'),
          ],
        ),
      ),
    );
  }
}

/// 合规声明条（常驻，参考「500非购彩平台，仅提供官方信息展示」）
class _ComplianceBar extends StatelessWidget {
  const _ComplianceBar();

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(
        color: AppColors.red.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: AppColors.red.withValues(alpha: 0.35)),
      ),
      child: const Text(
        '${AppConfig.appName} 非购彩平台，仅提供官方信息展示',
        style: TextStyle(color: AppColors.red, fontSize: 12),
      ),
    );
  }
}

/// 焦点赛事 Banner
class _BannerCard extends StatelessWidget {
  const _BannerCard({required this.banner});

  final HomeBanner banner;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: InkWell(
        borderRadius: BorderRadius.circular(10),
        onTap: () {
          if (banner.matchId != null) {
            context.push('/match/${banner.matchId}');
          } else {
            _toast(context, '焦点赛事详情建设中');
          }
        },
        child: Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(10),
            gradient: LinearGradient(
              colors: [
                AppColors.bgHover,
                AppColors.bgCard,
              ],
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
            ),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                banner.league,
                style: const TextStyle(
                  color: AppColors.blue,
                  fontWeight: FontWeight.w600,
                  fontSize: 13,
                ),
              ),
              const SizedBox(height: 8),
              Text(
                banner.title,
                style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 4),
              Text(
                banner.subtitle,
                style: const TextStyle(color: AppColors.textSecondary),
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  _BannerTeam(name: banner.home),
                  const Padding(
                    padding: EdgeInsets.symmetric(horizontal: 10),
                    child: Text('VS',
                        style: TextStyle(
                            color: AppColors.gold,
                            fontWeight: FontWeight.bold,
                            fontSize: 16)),
                  ),
                  _BannerTeam(name: banner.away),
                ],
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                    decoration: BoxDecoration(
                      color: AppColors.gold,
                      borderRadius: BorderRadius.circular(4),
                    ),
                    child: Text(
                      banner.issueNo,
                      style: const TextStyle(
                        color: AppColors.bgPrimary,
                        fontWeight: FontWeight.w700,
                        fontSize: 12,
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  Text(
                    banner.matchTime,
                    style: const TextStyle(color: AppColors.textMuted, fontSize: 12),
                  ),
                  const Spacer(),
                  const Text('查看详情 ›',
                      style: TextStyle(color: AppColors.blue, fontSize: 13)),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _BannerTeam extends StatelessWidget {
  const _BannerTeam({required this.name});

  final String name;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 10),
        decoration: BoxDecoration(
          color: AppColors.bgPrimary.withValues(alpha: 0.4),
          borderRadius: BorderRadius.circular(8),
        ),
        child: Text(
          name,
          textAlign: TextAlign.center,
          style: const TextStyle(fontWeight: FontWeight.w600),
        ),
      ),
    );
  }
}

/// 功能宫格（5 项）
class _GridSection extends StatelessWidget {
  const _GridSection({required this.grid});

  final List<HomeGridItem> grid;

  @override
  Widget build(BuildContext context) {
    return GridView.count(
      crossAxisCount: 5,
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      mainAxisSpacing: 8,
      crossAxisSpacing: 8,
      childAspectRatio: 0.8,
      children: grid.map((item) {
        return _GridTile(item: item);
      }).toList(),
    );
  }
}

class _GridTile extends StatelessWidget {
  const _GridTile({required this.item});

  final HomeGridItem item;

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(10),
      onTap: () {
        // 已注册路由（/coupons、/experts）push；未注册模块保持「建设中」
        if (item.route != null) {
          context.push(item.route!);
        } else {
          _toast(context, '${item.title} 建设中');
        }
      },
      child: Card(
        child: Stack(
          children: [
            Center(
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Text(item.icon,
                      style: const TextStyle(fontSize: 22)),
                  const SizedBox(height: 6),
                  Text(
                    item.title,
                    textAlign: TextAlign.center,
                    style: const TextStyle(fontSize: 11),
                  ),
                ],
              ),
            ),
            if (item.badge != null)
              Positioned(
                top: 4,
                right: 4,
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 2),
                  decoration: BoxDecoration(
                    color: AppColors.red,
                    borderRadius: BorderRadius.circular(4),
                  ),
                  child: Text(
                    item.badge!,
                    style: const TextStyle(
                        color: Colors.white, fontSize: 9, fontWeight: FontWeight.w600),
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

/// 热门赛事（足篮切换 + 今日赛事卡片）
class _HotMatchesSection extends ConsumerWidget {
  const _HotMatchesSection({required this.onMore});

  final VoidCallback onMore;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final sport = ref.watch(homeSportProvider);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            const Expanded(
              child: Text(
                '🔥 热门赛事',
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
              ),
            ),
            TextButton(
              onPressed: () => context.push('/predictions'),
              style: TextButton.styleFrom(
                visualDensity: VisualDensity.compact,
                padding: const EdgeInsets.symmetric(horizontal: 6),
                minimumSize: Size.zero,
                tapTargetSize: MaterialTapTargetSize.shrinkWrap,
              ),
              child: const Text('赛事预测 ›', style: TextStyle(fontSize: 12)),
            ),
            const SizedBox(width: 8),
            SegmentedButton<String>(
              segments: const [
                ButtonSegment(value: 'football', label: Text('足球')),
                ButtonSegment(value: 'basketball', label: Text('篮球')),
              ],
              selected: {sport},
              onSelectionChanged: (s) => ref.read(homeSportProvider.notifier).set(s.first),
              showSelectedIcon: false,
              style: const ButtonStyle(
                visualDensity: VisualDensity.compact,
                tapTargetSize: MaterialTapTargetSize.shrinkWrap,
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        if (sport == 'football')
          TodayMatchesCard(onMore: onMore)
        else
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text('竞篮赛事', style: TextStyle(fontWeight: FontWeight.w600)),
                  const SizedBox(height: 8),
                  const Text(
                    '篮球赛事数据建设中，阶段4 对接竞篮回测后开放。',
                    style: TextStyle(color: AppColors.textMuted),
                  ),
                  const SizedBox(height: 12),
                  TextButton(
                    onPressed: () => context.push('/jingcai-lq-prediction'),
                    child: const Text('去竞篮预测 ›'),
                  ),
                ],
              ),
            ),
          ),
      ],
    );
  }
}

final homeSportProvider =
    NotifierProvider<HomeSportNotifier, String>(HomeSportNotifier.new);

class HomeSportNotifier extends Notifier<String> {
  @override
  String build() => 'football';

  void set(String value) => state = value;
}

/// 热门专家连中榜
class _HotExpertsSection extends StatelessWidget {
  const _HotExpertsSection({required this.experts});

  final List<HomeExpert> experts;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            const Expanded(
              child: Text(
                '热门专家',
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
              ),
            ),
            TextButton(
              onPressed: () => context.push('/experts'),
              child: const Text('排行 ›'),
            ),
          ],
        ),
        const SizedBox(height: 8),
        SizedBox(
          height: 120,
          child: ListView.separated(
            scrollDirection: Axis.horizontal,
            itemCount: experts.length,
            separatorBuilder: (_, _) => const SizedBox(width: 8),
            itemBuilder: (context, i) {
              final e = experts[i];
              return SizedBox(
                width: 92,
                child: Card(
                  child: InkWell(
                    borderRadius: BorderRadius.circular(10),
                    onTap: () => context.push('/experts'),
                    child: Padding(
                      padding: const EdgeInsets.all(8),
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          CircleAvatar(
                            radius: 20,
                            backgroundColor: AppColors.bgHover,
                            child: Text(e.name.substring(0, 1),
                                style: const TextStyle(color: AppColors.gold)),
                          ),
                          const SizedBox(height: 6),
                          Text(e.name,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(fontSize: 12)),
                          const SizedBox(height: 2),
                          Text(
                            '${e.streak} ${e.desc}',
                            style: const TextStyle(
                                color: AppColors.gold, fontSize: 11),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              );
            },
          ),
        ),
      ],
    );
  }
}

/// 赛事筛选栏
class _FilterBar extends ConsumerWidget {
  const _FilterBar();

  static const _labels = ['关注 1', '全部', '竞足', '足球预测', '北单', '足彩', '筛选'];

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final current = ref.watch(homeFilterProvider);
    return SizedBox(
      height: 40,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        itemCount: _labels.length,
        separatorBuilder: (_, _) => const SizedBox(width: 8),
        itemBuilder: (context, i) {
          final label = _labels[i];
          final selected = current == label;
          return ChoiceChip(
            label: Text(label),
            selected: selected,
            onSelected: (_) => ref.read(homeFilterProvider.notifier).set(label),
          );
        },
      ),
    );
  }
}

/// 内容流卡片
class _FeedCard extends StatelessWidget {
  const _FeedCard({required this.item});

  final HomeFeedItem item;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: InkWell(
        borderRadius: BorderRadius.circular(10),
        onTap: () => context.push('/experts'),
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Row(
            children: [
              CircleAvatar(
                radius: 22,
                backgroundColor: AppColors.bgHover,
                child: Text(item.expert.substring(0, 1),
                    style: const TextStyle(color: AppColors.gold)),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(item.expert,
                        style: const TextStyle(fontWeight: FontWeight.w600)),
                    const SizedBox(height: 4),
                    Wrap(
                      spacing: 6,
                      runSpacing: 4,
                      children: item.tags
                          .map((t) => Container(
                                padding: const EdgeInsets.symmetric(
                                    horizontal: 6, vertical: 2),
                                decoration: BoxDecoration(
                                  color: AppColors.blue.withValues(alpha: 0.15),
                                  borderRadius: BorderRadius.circular(4),
                                ),
                                child: Text(t,
                                    style: const TextStyle(
                                        color: AppColors.blue, fontSize: 10)),
                              ))
                          .toList(),
                    ),
                    const SizedBox(height: 6),
                    Text(item.detail,
                        style: const TextStyle(
                            color: AppColors.textMuted, fontSize: 12)),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
                decoration: BoxDecoration(
                  color: AppColors.red,
                  borderRadius: BorderRadius.circular(6),
                ),
                child: Text(
                  '${item.streak}',
                  style: const TextStyle(
                      color: Colors.white,
                      fontSize: 18,
                      fontWeight: FontWeight.w800),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// 建设中占位 Tab
class _UnderConstructionTab extends StatelessWidget {
  const _UnderConstructionTab({required this.label});

  final String label;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.construction, size: 40, color: AppColors.textMuted),
            const SizedBox(height: 12),
            Text('$label 模块建设中',
                style: const TextStyle(color: AppColors.textSecondary)),
            const SizedBox(height: 8),
            const Text(
              AppConfig.disclaimer,
              textAlign: TextAlign.center,
              style: TextStyle(color: AppColors.textMuted, fontSize: 11),
            ),
          ],
        ),
      ),
    );
  }
}

void _toast(BuildContext context, String msg) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(msg)));
}
