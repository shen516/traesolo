import '../../core/network/api_client.dart';
import '../models/release.dart';

/// App 发版记录 API（历史版本查询）。
class ReleaseApi {
  ReleaseApi(this._client);

  final ApiClient _client;

  Future<ReleasePage> list({int limit = 20, int offset = 0, String? platform}) async {
    final data = await _client.get<dynamic>(
      '/app-releases',
      queryParameters: {
        'limit': limit,
        'offset': offset,
        if (platform != null && platform.isNotEmpty) 'platform': platform,
      },
    );
    return ReleasePage.fromJson(data as Map<String, dynamic>);
  }
}
