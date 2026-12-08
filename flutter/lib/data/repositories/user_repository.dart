import '../api/user_api.dart';
import '../models/user.dart';

class UserRepository {
  UserRepository(this._api);

  final UserApi _api;

  Future<UserPreferences> getPreferences(int userId) =>
      _api.getPreferences(userId);

  Future<UserPreferences> updatePreferences(
    int userId, {
    bool? pushNotification,
    String? refreshRate,
    String? defaultLeagueId,
  }) =>
      _api.updatePreferences(
        userId,
        pushNotification: pushNotification,
        refreshRate: refreshRate,
        defaultLeagueId: defaultLeagueId,
      );
}
