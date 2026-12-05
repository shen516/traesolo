import '../api/release_api.dart';
import '../models/release.dart';

class ReleaseRepository {
  const ReleaseRepository(this._api);

  final ReleaseApi _api;

  Future<ReleasePage> list({int limit = 20, int offset = 0, String? platform}) =>
      _api.list(limit: limit, offset: offset, platform: platform);
}
