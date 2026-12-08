import 'package:flutter/material.dart';

void main() {
  runApp(const SportApp());
}

class SportApp extends StatelessWidget {
  const SportApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: '赛事数据App',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        primaryColor: const Color(0xFF1677FF),
        scaffoldBackgroundColor: const Color(0xFFF5F7FA),
        cardTheme: const CardTheme(
          elevation: 2,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.all(Radius.circular(12))),
        ),
      ),
      home: const MainPage(),
    );
  }
}

// ===================== 全局 Toast =====================
class Toast {
  static void show(BuildContext context, String msg, {Color color = Colors.green}) {
    final overlay = Overlay.of(context);
    final entry = OverlayEntry(
      builder: (ctx) => Positioned(
        top: 40,
        left: 20,
        right: 20,
        child: Material(
          color: Colors.transparent,
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
            decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(8)),
            child: Text(msg, style: const TextStyle(color: Colors.white)),
          ),
        ),
      ),
    );
    overlay.insert(entry);
    Future.delayed(const Duration(milliseconds: 2000), () => entry.remove());
  }

  static success(BuildContext context, String msg) => show(context, msg, color: Colors.green);
  static warn(BuildContext context, String msg) => show(context, msg, color: Colors.amber);
  static error(BuildContext context, String msg) => show(context, msg, color: Colors.red);
}

// ===================== 模拟数据 & 简易状态 =====================
class MatchItem {
  final String title;
  final String league;
  final String time;
  final String tag;
  bool star;
  MatchItem({
    required this.title,
    required this.league,
    required this.time,
    required this.tag,
    this.star = false,
  });
}

class AppState extends ChangeNotifier {
  List<MatchItem> matchList = [];
  List<MatchItem> planList = [];
  bool loading = false;
  bool noMore = false;
  bool netError = false;

  AppState() {
    loadInitial();
  }

  Future<void> loadInitial() async {
    loading = true;
    netError = false;
    notifyListeners();
    await Future.delayed(const Duration(milliseconds: 600));
    matchList = List.generate(8, (i) => MatchItem(
      title: "主队$i VS 客队$i",
      league: "英超",
      time: "22:00",
      tag: i % 2 == 0 ? "让球盘" : "平手盘",
    ));
    loading = false;
    noMore = false;
    notifyListeners();
  }

  Future<void> refresh() async {
    loading = true;
    netError = false;
    notifyListeners();
    await Future.delayed(const Duration(milliseconds: 700));
    matchList = List.generate(8, (i) => MatchItem(
      title: "主队$i VS 客队$i",
      league: "英超",
      time: "22:00",
      tag: i % 2 == 0 ? "让球盘" : "平手盘",
    ));
    loading = false;
    noMore = false;
    notifyListeners();
  }

  Future<void> loadMore() async {
    if (noMore) return;
    loading = true;
    notifyListeners();
    await Future.delayed(const Duration(milliseconds: 600));
    final newItems = List.generate(3, (i) => MatchItem(
      title: "新增主队${matchList.length + i} VS 客队${matchList.length + i}",
      league: "西甲",
      time: "23:00",
      tag: "今日预测",
    ));
    matchList.addAll(newItems);
    if (matchList.length >= 15) noMore = true;
    loading = false;
    notifyListeners();
  }

  void toggleStar(int index) {
    matchList[index].star = !matchList[index].star;
    notifyListeners();
  }

  void addToPlan(MatchItem m) {
    if (!planList.any((x) => x.title == m.title)) {
      planList.add(m);
    }
    notifyListeners();
  }
}

// ===================== 基础组件 =====================
class TapScale extends StatefulWidget {
  final Widget child;
  final VoidCallback onTap;
  const TapScale({super.key, required this.child, required this.onTap});

  @override
  State<TapScale> createState() => _TapScaleState();
}

class _TapScaleState extends State<TapScale> {
  double scale = 1.0;
  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTapDown: (_) => setState(() => scale = 0.97),
      onTapUp: (_) {
        setState(() => scale = 1.0);
        widget.onTap();
      },
      onTapCancel: () => setState(() => scale = 1.0),
      child: AnimatedScale(
        scale: scale,
        duration: const Duration(milliseconds: 100),
        child: widget.child,
      ),
    );
  }
}

class SkeletonCard extends StatelessWidget {
  const SkeletonCard({super.key});
  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(width: 120, height: 12, color: Colors.grey.shade200),
            const SizedBox(height: 8),
            Container(width: 200, height: 14, color: Colors.grey.shade200),
            const SizedBox(height: 8),
            Container(width: 160, height: 12, color: Colors.grey.shade200),
          ],
        ),
      ),
    );
  }
}

class EmptyState extends StatelessWidget {
  final String tip;
  final String? btnText;
  final VoidCallback? onTap;
  const EmptyState({super.key, required this.tip, this.btnText, this.onTap});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          const Icon(Icons.inbox_outlined, size: 48, color: Colors.grey),
          const SizedBox(height: 12),
          Text(tip, style: const TextStyle(color: Colors.grey)),
          if (btnText != null)
            Padding(
              padding: const EdgeInsets.only(top: 12),
              child: ElevatedButton(onPressed: onTap, child: Text(btnText!)),
            )
        ],
      ),
    );
  }
}

class NetErrorState extends StatelessWidget {
  final VoidCallback onRetry;
  const NetErrorState({super.key, required this.onRetry});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          const Icon(Icons.wifi_off, size: 48, color: Colors.grey),
          const SizedBox(height: 12),
          const Text("网络连接失败", style: TextStyle(color: Colors.grey)),
          const SizedBox(height: 12),
          ElevatedButton(onPressed: onRetry, child: const Text("重新加载")),
        ],
      ),
    );
  }
}

Widget tagWidget(String text) {
  return Container(
    padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
    decoration: BoxDecoration(
      border: Border.all(color: const Color(0xFF1677FF)),
      borderRadius: BorderRadius.circular(4),
    ),
    child: Text(text, style: const TextStyle(fontSize: 10, color: Color(0xFF1677FF))),
  );
}

class SectionTitle extends StatelessWidget {
  final String title;
  const SectionTitle({super.key, required this.title});

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(title, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
          const Text("更多", style: TextStyle(color: Color(0xFF1677FF), fontSize: 13)),
        ],
      ),
    );
  }
}

// ===================== 赛事卡片 =====================
class SportCard extends StatelessWidget {
  final MatchItem item;
  final int index;
  final AppState state;
  const SportCard({super.key, required this.item, required this.index, required this.state});

  void _openDetail(BuildContext context) {
    Navigator.push(context, MaterialPageRoute(builder: (_) => MatchDetailPage(item: item)));
  }

  @override
  Widget build(BuildContext context) {
    return Dismissible(
      key: ValueKey(item.title),
      direction: DismissDirection.startToEnd,
      background: Container(
        margin: const EdgeInsets.symmetric(vertical: 4),
        alignment: Alignment.centerLeft,
        color: const Color(0xFF1677FF),
        padding: const EdgeInsets.only(left: 16),
        child: const Text("添加到方案", style: TextStyle(color: Colors.white)),
      ),
      onDismissed: (_) {
        state.addToPlan(item);
        Toast.success(context, "已添加至方案");
      },
      child: TapScale(
        onTap: () => _openDetail(context),
        child: Card(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text("${item.league} | ${item.time}", style: const TextStyle(color: Colors.grey, fontSize: 12)),
                    TapScale(
                      onTap: () {
                        state.toggleStar(index);
                        Toast.success(context, item.star ? "取消收藏" : "收藏成功");
                      },
                      child: Icon(item.star ? Icons.star : Icons.star_border, size: 16, color: Colors.amber),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                Text(item.title, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w500)),
                const SizedBox(height: 6),
                Wrap(spacing: 6, children: [tagWidget(item.tag), tagWidget("信心：中")]),
                const SizedBox(height: 6),
                const Text("预测：胜平负 | 比分 | 半全场 | 进球数", style: TextStyle(fontSize: 12, color: Colors.grey)),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class PlanCard extends StatelessWidget {
  const PlanCard({super.key});

  @override
  Widget build(BuildContext context) {
    return TapScale(
      onTap: () {},
      child: Card(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: const [
              Text("方案名称", style: TextStyle(fontWeight: FontWeight.w500)),
              SizedBox(height: 4),
              Text("创建时间：2026-12-08 | 场次：3 | 命中率：--", style: TextStyle(fontSize: 12, color: Colors.grey)),
            ],
          ),
        ),
      ),
    );
  }
}

// ===================== 详情页 =====================
class MatchDetailPage extends StatelessWidget {
  final MatchItem item;
  const MatchDetailPage({super.key, required this.item});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(item.title)),
      body: ListView(
        padding: const EdgeInsets.all(12),
        children: const [
          Card(child: Padding(padding: EdgeInsets.all(12), child: Text("联赛、开赛时间、比赛状态"))),
          SizedBox(height: 12),
          Card(child: Padding(padding: EdgeInsets.all(12), child: Text("实时比分区域"))),
          SizedBox(height: 12),
          Card(child: Padding(padding: EdgeInsets.all(12), child: Text("盘口走势折线占位"))),
          SizedBox(height: 12),
          Card(child: Padding(padding: EdgeInsets.all(12), child: Text("双方历史对战记录"))),
          SizedBox(height: 12),
          Card(child: Padding(padding: EdgeInsets.all(12), child: Text("AI 预测分析"))),
        ],
      ),
      bottomNavigationBar: Padding(
        padding: const EdgeInsets.all(12),
        child: Row(
          children: [
            Expanded(child: ElevatedButton(onPressed: () => Toast.success(context, "收藏成功"), child: const Text("收藏"))),
            const SizedBox(width: 12),
            Expanded(child: ElevatedButton(onPressed: () => Toast.success(context, "加入模拟方案"), child: const Text("加入模拟方案"))),
          ],
        ),
      ),
    );
  }
}

// ===================== 弹窗 =====================
void showSavePlanDialog(BuildContext context) {
  showModalBottomSheet(
    context: context,
    shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(16))),
    builder: (ctx) {
      final nameCtrl = TextEditingController();
      return Padding(
        padding: EdgeInsets.only(bottom: MediaQuery.of(ctx).viewInsets.bottom),
        child: Container(
          padding: const EdgeInsets.all(16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Text("新建方案", style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold)),
              const SizedBox(height: 12),
              TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: "方案名称")),
              const SizedBox(height: 12),
              TextField(maxLines: 2, decoration: const InputDecoration(labelText: "备注（可选）")),
              const SizedBox(height: 16),
              Row(
                children: [
                  Expanded(child: TextButton(onPressed: () => Navigator.pop(ctx), child: const Text("取消"))),
                  Expanded(child: ElevatedButton(onPressed: () {
                    Navigator.pop(ctx);
                    Toast.success(context, "方案保存成功");
                  }, child: const Text("保存"))),
                ],
              )
            ],
          ),
        ),
      );
    },
  );
}

void showFilterSheet(BuildContext context) {
  showModalBottomSheet(
    context: context,
    shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(16))),
    builder: (ctx) => Container(
      padding: const EdgeInsets.all(16),
      child: const Column(mainAxisSize: MainAxisSize.min, children: [Text("筛选面板占位")]),
    ),
  );
}

// ===================== 主页面 =====================
class MainPage extends StatefulWidget {
  const MainPage({super.key});

  @override
  State<MainPage> createState() => _MainPageState();
}

class _MainPageState extends State<MainPage> {
  int currentTabIndex = 0;
  int topTabIndex = 0;
  bool showBottomTab = true;
  final ScrollController _scrollController = ScrollController();
  final List<String> topTabs = ["竞足", "竞蓝", "北单"];
  final List<String> bottomTabs = ["首页", "比分", "预测", "模拟", "竞足", "竞蓝", "我的方案"];
  late AppState state;

  @override
  void initState() {
    super.initState();
    state = AppState();
    state.addListener(() => setState(() {}));
    _scrollController.addListener(() {
      if (_scrollController.position.pixels > 100) {
        if (showBottomTab) setState(() => showBottomTab = false);
      } else {
        if (!showBottomTab) setState(() => showBottomTab = true);
      }
      // 上拉加载触发
      if (_scrollController.position.pixels >= _scrollController.position.maxScrollExtent - 200) {
        state.loadMore();
      }
    });
  }

  @override
  void dispose() {
    _scrollController.dispose();
    state.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Column(
        children: [
          Container(
            color: Colors.white,
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: Row(
              children: List.generate(topTabs.length, (index) {
                final active = index == topTabIndex;
                return Expanded(
                  child: GestureDetector(
                    onTap: () => setState(() => topTabIndex = index),
                    child: Column(
                      children: [
                        Text(
                          topTabs[index],
                          style: TextStyle(
                            color: active ? const Color(0xFF1677FF) : Colors.grey,
                            fontWeight: active ? FontWeight.bold : FontWeight.normal,
                          ),
                        ),
                        const SizedBox(height: 4),
                        AnimatedContainer(
                          duration: const Duration(milliseconds: 200),
                          width: 30,
                          height: 3,
                          decoration: BoxDecoration(
                            color: active ? const Color(0xFF1677FF) : Colors.transparent,
                            borderRadius: BorderRadius.circular(2),
                          ),
                        ),
                      ],
                    ),
                  ),
                );
              }),
            ),
          ),
          Expanded(child: _buildPageContent()),
        ],
      ),
      bottomNavigationBar: AnimatedContainer(
        duration: const Duration(milliseconds: 250),
        height: showBottomTab ? kBottomNavigationBarHeight : 0,
        child: BottomNavigationBar(
          currentIndex: currentTabIndex,
          selectedItemColor: const Color(0xFF1677FF),
          unselectedItemColor: Colors.grey,
          type: BottomNavigationBarType.fixed,
          items: bottomTabs.map((name) => BottomNavigationBarItem(icon: const Icon(Icons.circle), label: name)).toList(),
          onTap: (idx) => setState(() => currentTabIndex = idx),
        ),
      ),
    );
  }

  Widget _buildPageContent() {
    switch (currentTabIndex) {
      case 0:
        return HomePage(scrollController: _scrollController, state: state);
      case 1:
        return ScorePage(scrollController: _scrollController, state: state);
      case 2:
        return PredictPage(scrollController: _scrollController, state: state);
      case 3:
        return SimPage(state: state);
      case 6:
        return MyPlanPage(state: state);
      default:
        return const Center(child: Text("对应品类页面，结构同首页"));
    }
  }
}

class HomePage extends StatelessWidget {
  final ScrollController scrollController;
  final AppState state;
  const HomePage({super.key, required this.scrollController, required this.state});

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: state.refresh,
      child: ListView(
        controller: scrollController,
        padding: const EdgeInsets.all(12),
        children: [
          const SectionTitle(title: "让球盘推荐"),
          ..._buildList(context),
          const SizedBox(height: 12),
          const SectionTitle(title: "平手盘推荐"),
          ..._buildList(context),
          const SizedBox(height: 12),
          const SectionTitle(title: "今日比赛预测"),
          ..._buildList(context),
          if (state.loading) const Padding(padding: EdgeInsets.all(12), child: Center(child: CircularProgressIndicator())),
          if (state.noMore) const Padding(padding: EdgeInsets.all(12), child: Center(child: Text("没有更多赛事"))),
        ],
      ),
    );
  }

  List<Widget> _buildList(BuildContext context) {
    if (state.loading && state.matchList.isEmpty) {
      return [const SkeletonCard(), const SkeletonCard()];
    }
    if (state.netError) {
      return [NetErrorState(onRetry: state.refresh)];
    }
    if (state.matchList.isEmpty) {
      return [const EmptyState(tip: "暂无赛事数据")];
    }
    return List.generate(state.matchList.length, (i) => SportCard(item: state.matchList[i], index: i, state: state));
  }
}

class ScorePage extends StatelessWidget {
  final ScrollController scrollController;
  final AppState state;
  const ScorePage({super.key, required this.scrollController, required this.state});

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: state.refresh,
      child: ListView(
        controller: scrollController,
        padding: const EdgeInsets.all(12),
        children: [
          const Text("日期选择：今天", style: TextStyle(fontWeight: FontWeight.w500)),
          const SizedBox(height: 10),
          ..._buildList(context),
        ],
      ),
    );
  }

  List<Widget> _buildList(BuildContext context) {
    if (state.loading && state.matchList.isEmpty) return [const SkeletonCard()];
    if (state.matchList.isEmpty) return [const EmptyState(tip: "暂无比分")];
    return List.generate(state.matchList.length, (i) => SportCard(item: state.matchList[i], index: i, state: state));
  }
}

class PredictPage extends StatelessWidget {
  final ScrollController scrollController;
  final AppState state;
  const PredictPage({super.key, required this.scrollController, required this.state});

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: state.refresh,
      child: ListView(
        controller: scrollController,
        padding: const EdgeInsets.all(12),
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text("全部预测列表", style: TextStyle(fontWeight: FontWeight.w500)),
              TapScale(onTap: () => showFilterSheet(context), child: const Icon(Icons.filter_alt)),
            ],
          ),
          const SizedBox(height: 10),
          ..._buildList(context),
          if (state.loading) const Padding(padding: EdgeInsets.all(12), child: Center(child: CircularProgressIndicator())),
          if (state.noMore) const Padding(padding: EdgeInsets.all(12), child: Center(child: Text("没有更多赛事"))),
        ],
      ),
    );
  }

  List<Widget> _buildList(BuildContext context) {
    if (state.loading && state.matchList.isEmpty) return [const SkeletonCard()];
    if (state.matchList.isEmpty) return [const EmptyState(tip: "暂无预测数据")];
    return List.generate(state.matchList.length, (i) => SportCard(item: state.matchList[i], index: i, state: state));
  }
}

class SimPage extends StatelessWidget {
  final AppState state;
  const SimPage({super.key, required this.state});

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        ElevatedButton(onPressed: () => showSavePlanDialog(context), child: const Text("新建模拟方案")),
        const SizedBox(height: 12),
        if (state.planList.isEmpty)
          const EmptyState(tip: "暂无模拟方案", btnText: "去添加", onTap: null)
        else
          const PlanCard(),
      ],
    );
  }
}

class MyPlanPage extends StatelessWidget {
  final AppState state;
  const MyPlanPage({super.key, required this.state});

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(12),
      children: [
        if (state.planList.isEmpty)
          const EmptyState(tip: "暂无保存方案")
        else
          const PlanCard(),
      ],
    );
  }
}
