/// 内容/营销/模拟选号数据模型（专家/资讯/领券/模拟选号）。
///
/// 仅供学习研究与数据分析，不构成投注建议。
library;

class ExpertItem {
  const ExpertItem({
    this.id,
    this.name = '',
    this.nickname,
    this.avatar,
    this.specialty = 'football',
    this.description,
    this.streak = 0,
    this.totalPicks = 0,
    this.hitRate,
  });

  final int? id;
  final String name;
  final String? nickname;
  final String? avatar;
  final String specialty;
  final String? description;
  final int streak;
  final int totalPicks;
  final double? hitRate;

  factory ExpertItem.fromJson(Map<String, dynamic> json) {
    return ExpertItem(
      id: (json['id'] as num?)?.toInt(),
      name: json['name'] as String? ?? '',
      nickname: json['nickname'] as String?,
      avatar: json['avatar'] as String?,
      specialty: json['specialty'] as String? ?? 'football',
      description: json['description'] as String?,
      streak: (json['streak'] as num?)?.toInt() ?? 0,
      totalPicks: (json['total_picks'] as num?)?.toInt() ?? 0,
      hitRate: (json['hit_rate'] as num?)?.toDouble(),
    );
  }
}

class ExpertRecommendationItem {
  const ExpertRecommendationItem({
    this.id,
    this.matchId,
    this.sport = 'football',
    this.matchDesc,
    this.leagueName,
    this.homeTeam,
    this.awayTeam,
    this.matchTime,
    this.pick,
    this.confidence,
    this.analysis,
    this.status = 'pending',
  });

  final int? id;
  final String? matchId;
  final String sport;
  final String? matchDesc;
  final String? leagueName;
  final String? homeTeam;
  final String? awayTeam;
  final String? matchTime;
  final String? pick;
  final double? confidence;
  final String? analysis;
  final String status;

  factory ExpertRecommendationItem.fromJson(Map<String, dynamic> json) {
    return ExpertRecommendationItem(
      id: (json['id'] as num?)?.toInt(),
      matchId: json['match_id'] as String?,
      sport: json['sport'] as String? ?? 'football',
      matchDesc: json['match_desc'] as String?,
      leagueName: json['league_name'] as String?,
      homeTeam: json['home_team'] as String?,
      awayTeam: json['away_team'] as String?,
      matchTime: json['match_time'] as String?,
      pick: json['pick'] as String?,
      confidence: (json['confidence'] as num?)?.toDouble(),
      analysis: json['analysis'] as String?,
      status: json['status'] as String? ?? 'pending',
    );
  }
}

class ExpertDetail {
  const ExpertDetail({
    this.id,
    this.name = '',
    this.nickname,
    this.avatar,
    this.specialty = 'football',
    this.description,
    this.streak = 0,
    this.totalPicks = 0,
    this.hitRate,
    this.recommendations = const [],
    this.note = '',
  });

  final int? id;
  final String name;
  final String? nickname;
  final String? avatar;
  final String specialty;
  final String? description;
  final int streak;
  final int totalPicks;
  final double? hitRate;
  final List<ExpertRecommendationItem> recommendations;
  final String note;

  factory ExpertDetail.fromJson(Map<String, dynamic> json) {
    final recs = json['recommendations'] as List? ?? [];
    return ExpertDetail(
      id: (json['id'] as num?)?.toInt(),
      name: json['name'] as String? ?? '',
      nickname: json['nickname'] as String?,
      avatar: json['avatar'] as String?,
      specialty: json['specialty'] as String? ?? 'football',
      description: json['description'] as String?,
      streak: (json['streak'] as num?)?.toInt() ?? 0,
      totalPicks: (json['total_picks'] as num?)?.toInt() ?? 0,
      hitRate: (json['hit_rate'] as num?)?.toDouble(),
      recommendations: recs
          .map((e) => ExpertRecommendationItem.fromJson(e as Map<String, dynamic>))
          .toList(),
      note: json['note'] as String? ?? '',
    );
  }
}

class NewsItem {
  const NewsItem({
    this.id,
    this.title = '',
    this.summary,
    this.category = '资讯',
    this.coverImage,
    this.author,
    this.source,
    this.tags = const [],
    this.viewCount = 0,
    this.publishedAt,
  });

  final int? id;
  final String title;
  final String? summary;
  final String category;
  final String? coverImage;
  final String? author;
  final String? source;
  final List<String> tags;
  final int viewCount;
  final String? publishedAt;

  factory NewsItem.fromJson(Map<String, dynamic> json) {
    return NewsItem(
      id: (json['id'] as num?)?.toInt(),
      title: json['title'] as String? ?? '',
      summary: json['summary'] as String?,
      category: json['category'] as String? ?? '资讯',
      coverImage: json['cover_image'] as String?,
      author: json['author'] as String?,
      source: json['source'] as String?,
      tags: (json['tags'] as List? ?? []).map((e) => e.toString()).toList(),
      viewCount: (json['view_count'] as num?)?.toInt() ?? 0,
      publishedAt: json['published_at'] as String?,
    );
  }
}

class NewsDetail {
  const NewsDetail({
    this.id,
    this.title = '',
    this.summary,
    this.content,
    this.category = '资讯',
    this.coverImage,
    this.author,
    this.source,
    this.tags = const [],
    this.viewCount = 0,
    this.publishedAt,
    this.note = '',
  });

  final int? id;
  final String title;
  final String? summary;
  final String? content;
  final String category;
  final String? coverImage;
  final String? author;
  final String? source;
  final List<String> tags;
  final int viewCount;
  final String? publishedAt;
  final String note;

  factory NewsDetail.fromJson(Map<String, dynamic> json) {
    return NewsDetail(
      id: (json['id'] as num?)?.toInt(),
      title: json['title'] as String? ?? '',
      summary: json['summary'] as String?,
      content: json['content'] as String?,
      category: json['category'] as String? ?? '资讯',
      coverImage: json['cover_image'] as String?,
      author: json['author'] as String?,
      source: json['source'] as String?,
      tags: (json['tags'] as List? ?? []).map((e) => e.toString()).toList(),
      viewCount: (json['view_count'] as num?)?.toInt() ?? 0,
      publishedAt: json['published_at'] as String?,
      note: json['note'] as String? ?? '',
    );
  }
}

class CouponItem {
  const CouponItem({
    this.id,
    this.title = '',
    this.description,
    this.discountType = 'amount',
    this.discountValue = 0,
    this.minAmount = 0,
    this.validDays = 30,
    this.totalQuantity = 0,
    this.claimedQuantity = 0,
    this.expiresAt,
    this.claimed = false,
  });

  final int? id;
  final String title;
  final String? description;
  final String discountType;
  final double discountValue;
  final double minAmount;
  final int validDays;
  final int totalQuantity;
  final int claimedQuantity;
  final String? expiresAt;
  final bool claimed;

  factory CouponItem.fromJson(Map<String, dynamic> json) {
    return CouponItem(
      id: (json['id'] as num?)?.toInt(),
      title: json['title'] as String? ?? '',
      description: json['description'] as String?,
      discountType: json['discount_type'] as String? ?? 'amount',
      discountValue: (json['discount_value'] as num?)?.toDouble() ?? 0,
      minAmount: (json['min_amount'] as num?)?.toDouble() ?? 0,
      validDays: (json['valid_days'] as num?)?.toInt() ?? 30,
      totalQuantity: (json['total_quantity'] as num?)?.toInt() ?? 0,
      claimedQuantity: (json['claimed_quantity'] as num?)?.toInt() ?? 0,
      expiresAt: json['expires_at'] as String?,
      claimed: json['claimed'] as bool? ?? false,
    );
  }
}

class UserCouponItem {
  const UserCouponItem({
    this.id,
    this.couponId,
    this.title = '',
    this.status = 'unused',
    this.claimedAt,
    this.expiresAt,
  });

  final int? id;
  final int? couponId;
  final String title;
  final String status;
  final String? claimedAt;
  final String? expiresAt;

  factory UserCouponItem.fromJson(Map<String, dynamic> json) {
    return UserCouponItem(
      id: (json['id'] as num?)?.toInt(),
      couponId: (json['coupon_id'] as num?)?.toInt(),
      title: json['title'] as String? ?? '',
      status: json['status'] as String? ?? 'unused',
      claimedAt: json['claimed_at'] as String?,
      expiresAt: json['expires_at'] as String?,
    );
  }
}

class SimulationPickItem {
  const SimulationPickItem({
    this.id,
    this.matchId,
    this.sport = 'football',
    this.matchDesc,
    this.leagueName,
    this.homeTeam,
    this.awayTeam,
    this.matchTime,
    this.pick,
    this.confidence,
    this.odds,
    this.status = 'pending',
    this.note,
    this.createdAt,
  });

  final int? id;
  final String? matchId;
  final String sport;
  final String? matchDesc;
  final String? leagueName;
  final String? homeTeam;
  final String? awayTeam;
  final String? matchTime;
  final String? pick;
  final double? confidence;
  final double? odds;
  final String status;
  final String? note;
  final String? createdAt;

  factory SimulationPickItem.fromJson(Map<String, dynamic> json) {
    return SimulationPickItem(
      id: (json['id'] as num?)?.toInt(),
      matchId: json['match_id'] as String?,
      sport: json['sport'] as String? ?? 'football',
      matchDesc: json['match_desc'] as String?,
      leagueName: json['league_name'] as String?,
      homeTeam: json['home_team'] as String?,
      awayTeam: json['away_team'] as String?,
      matchTime: json['match_time'] as String?,
      pick: json['pick'] as String?,
      confidence: (json['confidence'] as num?)?.toDouble(),
      odds: (json['odds'] as num?)?.toDouble(),
      status: json['status'] as String? ?? 'pending',
      note: json['note'] as String?,
      createdAt: json['created_at'] as String?,
    );
  }
}
