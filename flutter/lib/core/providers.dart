import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../data/api/auth_api.dart';
import '../data/api/content_api.dart';
import '../data/api/favorite_api.dart';
import '../data/api/follow_api.dart';
import '../data/api/jclq_lq_api.dart';
import '../data/api/jclq_lq_prediction_api.dart';
import '../data/api/jingcai_api.dart';
import '../data/api/league_api.dart';
import '../data/api/match_api.dart';
import '../data/api/push_api.dart';
import '../data/api/release_api.dart';
import '../data/api/scorer_api.dart';
import '../data/api/simulation_api.dart';
import '../data/api/standing_api.dart';
import '../data/api/team_api.dart';
import '../data/api/user_api.dart';
import '../data/repositories/auth_repository.dart';
import '../data/repositories/content_repository.dart';
import '../data/repositories/data_repository.dart';
import '../data/repositories/favorite_repository.dart';
import '../data/repositories/follow_repository.dart';
import '../data/repositories/jclq_lq_repository.dart';
import '../data/repositories/jclq_lq_prediction_repository.dart';
import '../data/repositories/jingcai_repository.dart';
import '../data/repositories/league_repository.dart';
import '../data/match_detail_cache.dart';
import '../data/repositories/match_repository.dart';
import '../data/repositories/push_repository.dart';
import '../data/repositories/release_repository.dart';
import '../data/models/release.dart';
import '../data/repositories/simulation_repository.dart';
import '../data/repositories/team_repository.dart';
import '../data/repositories/user_repository.dart';
import '../data/session_store.dart';
import '../features/auth/auth_state.dart';
import 'network/api_client.dart';
import 'notification/firebase_bootstrap.dart';
import 'notification/push_gateway.dart';

/// 401 时递增，供 AuthNotifier 清空内存会话。
final unauthorizedTickProvider = Provider<ValueNotifier<int>>((ref) {
  final tick = ValueNotifier<int>(0);
  ref.onDispose(tick.dispose);
  return tick;
});

final sessionStoreProvider = Provider<SessionStore>((ref) => SessionStore());

final apiClientProvider = Provider<ApiClient>((ref) {
  final store = ref.watch(sessionStoreProvider);
  final tick = ref.watch(unauthorizedTickProvider);
  return ApiClient(
    readToken: store.readToken,
    onUnauthorized: () async {
      await store.clear();
      tick.value++;
    },
  );
});

final authRepositoryProvider = Provider<AuthRepository>((ref) {
  return AuthRepository(
    api: AuthApi(ref.watch(apiClientProvider)),
    sessionStore: ref.watch(sessionStoreProvider),
  );
});

final matchRepositoryProvider = Provider<MatchRepository>((ref) {
  return MatchRepository(MatchApi(ref.watch(apiClientProvider)));
});

final contentRepositoryProvider = Provider<ContentRepository>((ref) {
  return ContentRepository(ContentApi(ref.watch(apiClientProvider)));
});

final releaseRepositoryProvider = Provider<ReleaseRepository>((ref) {
  return ReleaseRepository(ReleaseApi(ref.watch(apiClientProvider)));
});

/// 历史版本列表（内部分页，loadMore 追加）。
final releaseListProvider =
    AsyncNotifierProvider<ReleaseListNotifier, ReleasePage>(
        ReleaseListNotifier.new);

class ReleaseListNotifier extends AsyncNotifier<ReleasePage> {
  static const int _pageSize = 20;
  int _nextOffset = _pageSize;

  @override
  Future<ReleasePage> build() async {
    final repo = ref.watch(releaseRepositoryProvider);
    _nextOffset = _pageSize;
    return repo.list(limit: _pageSize, offset: 0);
  }

  Future<ReleasePage?> loadMore() async {
    final current = state.value;
    if (current == null || !current.hasMore) return null;
    final repo = ref.watch(releaseRepositoryProvider);
    final pageData =
        await repo.list(limit: _pageSize, offset: _nextOffset);
    state = AsyncData(ReleasePage(
      items: [...current.items, ...pageData.items],
      total: pageData.total,
      hasMore: pageData.hasMore,
    ));
    _nextOffset += _pageSize;
    return pageData;
  }
}

final matchDetailCacheProvider = Provider<MatchDetailCache>((ref) {
  return MatchDetailCache();
});

final leagueRepositoryProvider = Provider<LeagueRepository>((ref) {
  return LeagueRepository(LeagueApi(ref.watch(apiClientProvider)));
});

final teamRepositoryProvider = Provider<TeamRepository>((ref) {
  return TeamRepository(TeamApi(ref.watch(apiClientProvider)));
});

final dataRepositoryProvider = Provider<DataRepository>((ref) {
  final client = ref.watch(apiClientProvider);
  return DataRepository(
    StandingApi(client),
    ScorerApi(client),
    ref.watch(teamRepositoryProvider),
  );
});

final followRepositoryProvider = Provider<FollowRepository>((ref) {
  return FollowRepository(FollowApi(ref.watch(apiClientProvider)));
});

final favoriteRepositoryProvider = Provider<FavoriteRepository>((ref) {
  return FavoriteRepository(FavoriteApi(ref.watch(apiClientProvider)));
});

final simulationRepositoryProvider = Provider<SimulationRepository>((ref) {
  return SimulationRepository(SimulationApi(ref.watch(apiClientProvider)));
});

final jingcaiRepositoryProvider = Provider<JingcaiRepository>((ref) {
  return JingcaiRepository(JingcaiApi(ref.watch(apiClientProvider)));
});

final jclqLqRepositoryProvider = Provider<JclqLqRepository>((ref) {
  return JclqLqRepository(JclqLqApi(ref.watch(apiClientProvider)));
});

final jclqLqPredictionApiProvider = Provider<JclqLqPredictionApi>((ref) {
  return JclqLqPredictionApi(ref.watch(apiClientProvider));
});

final jclqLqPredictionRepositoryProvider =
    Provider<JclqLqPredictionRepository>((ref) {
  return JclqLqPredictionRepository(ref.watch(jclqLqPredictionApiProvider));
});

final pushGatewayProvider = Provider<PushGateway>(
  // remoteAvailable 由 main() 中 FirebaseBootstrap.initialize 的结果决定（A1 Phase 5.4）
  (ref) => PushGateway(remoteAvailable: FirebaseBootstrap.available),
);

final pushRepositoryProvider = Provider<PushRepository>((ref) {
  return PushRepository(
    PushApi(ref.watch(apiClientProvider)),
    ref.watch(pushGatewayProvider),
  );
});

final userRepositoryProvider = Provider<UserRepository>((ref) {
  return UserRepository(UserApi(ref.watch(apiClientProvider)));
});

/// 当前登录用户偏好（保存后 invalidate 刷新）。
final userPreferencesProvider = FutureProvider.autoDispose((ref) async {
  final auth = ref.watch(authProvider);
  final userId = auth.user?.id;
  if (userId is int) {
    return ref.watch(userRepositoryProvider).getPreferences(userId);
  }
  throw StateError('未登录');
});
