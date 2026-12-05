/// 内容/营销/模拟选号仓库（专家/资讯/领券/模拟选号）。
///
/// 包装 `ContentApi`，供 provider 注入页面消费。
/// 仅供学习研究与数据分析，不构成投注建议。
library;

import '../api/content_api.dart';
import '../models/content_models.dart';

class ContentRepository {
  const ContentRepository(this._api);

  final ContentApi _api;

  Future<List<ExpertItem>> experts({String? specialty, int limit = 20}) =>
      _api.experts(specialty: specialty, limit: limit);

  Future<ExpertDetail> expertDetail(int id) => _api.expertDetail(id);

  Future<List<NewsItem>> news({String? category, int limit = 20}) =>
      _api.news(category: category, limit: limit);

  Future<NewsDetail> newsDetail(int id) => _api.newsDetail(id);

  Future<List<CouponItem>> coupons() => _api.coupons();

  Future<List<UserCouponItem>> myCoupons({String? status}) =>
      _api.myCoupons(status: status);

  Future<Map<String, dynamic>> claimCoupon(int couponId) =>
      _api.claimCoupon(couponId);

  Future<List<SimulationPickItem>> simulationPicks({int limit = 50}) =>
      _api.simulationPicks(limit: limit);

  Future<Map<String, dynamic>> createSimulationPick(Map<String, dynamic> body) =>
      _api.createSimulationPick(body);
}
