import '../../core/network/api_client.dart';
import '../models/content_models.dart';

/// 内容/营销/模拟选号 API（专家/资讯/领券/模拟选号）。
///
/// 仅供学习研究与数据分析，不构成投注建议；note 字段常驻合规声明。
class ContentApi {
  ContentApi(this._client);

  final ApiClient _client;

  // --- 专家 ---
  Future<List<ExpertItem>> experts({String? specialty, int limit = 20}) async {
    final data = await _client.get<dynamic>(
      '/experts',
      queryParameters: {
        if (specialty != null && specialty.isNotEmpty) 'specialty': specialty,
        'limit': limit,
      },
    );
    final items = (data as Map<String, dynamic>)['items'] as List? ?? [];
    return items.map((e) => ExpertItem.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<ExpertDetail> expertDetail(int id) async {
    final data = await _client.get<dynamic>('/experts/$id');
    return ExpertDetail.fromJson(data as Map<String, dynamic>);
  }

  // --- 资讯 ---
  Future<List<NewsItem>> news({String? category, int limit = 20}) async {
    final data = await _client.get<dynamic>(
      '/news',
      queryParameters: {
        if (category != null && category.isNotEmpty) 'category': category,
        'limit': limit,
      },
    );
    final items = (data as Map<String, dynamic>)['items'] as List? ?? [];
    return items.map((e) => NewsItem.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<NewsDetail> newsDetail(int id) async {
    final data = await _client.get<dynamic>('/news/$id');
    return NewsDetail.fromJson(data as Map<String, dynamic>);
  }

  // --- 优惠券 ---
  Future<List<CouponItem>> coupons() async {
    final data = await _client.get<dynamic>('/coupons');
    final items = (data as Map<String, dynamic>)['items'] as List? ?? [];
    return items.map((e) => CouponItem.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<List<UserCouponItem>> myCoupons({String? status}) async {
    final data = await _client.get<dynamic>(
      '/coupons/mine',
      queryParameters: {if (status != null && status.isNotEmpty) 'status': status},
    );
    final items = (data as Map<String, dynamic>)['items'] as List? ?? [];
    return items.map((e) => UserCouponItem.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<Map<String, dynamic>> claimCoupon(int couponId) async {
    final data = await _client.post<dynamic>('/coupons/$couponId/claim');
    return Map<String, dynamic>.from(data as Map);
  }

  // --- 模拟选号 ---
  Future<List<SimulationPickItem>> simulationPicks({int limit = 50}) async {
    final data = await _client.get<dynamic>(
      '/simulation-picks',
      queryParameters: {'limit': limit},
    );
    final items = (data as Map<String, dynamic>)['items'] as List? ?? [];
    return items.map((e) => SimulationPickItem.fromJson(e as Map<String, dynamic>)).toList();
  }

  Future<Map<String, dynamic>> createSimulationPick(Map<String, dynamic> body) async {
    final data = await _client.post<dynamic>('/simulation-picks', data: body);
    return Map<String, dynamic>.from(data as Map);
  }
}
