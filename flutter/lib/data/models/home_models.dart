import 'package:flutter/foundation.dart';

/// 首页 Banner（焦点赛事）
@immutable
class HomeBanner {
  const HomeBanner({
    required this.title,
    required this.subtitle,
    required this.league,
    required this.issueNo,
    required this.matchTime,
    required this.home,
    required this.away,
    required this.matchId,
  });

  final String title;
  final String subtitle;
  final String league;
  final String issueNo;
  final String matchTime;
  final String home;
  final String away;
  final String? matchId;

  String get fixture => '$home VS $away';
}

/// 首页功能宫格入口
@immutable
class HomeGridItem {
  const HomeGridItem({
    required this.icon,
    required this.title,
    this.badge,
    this.route,
    this.color = 0xFF4DE0FF,
  });

  final String icon;
  final String title;
  final String? badge;
  final String? route;
  final int color;
}

/// 热门专家卡（连中榜）
@immutable
class HomeExpert {
  const HomeExpert({
    required this.name,
    required this.streak,
    required this.desc,
    this.id,
  });

  final String name;
  final int streak;
  final String desc;
  final String? id;
}

/// 内容流卡片（专家推荐 + 命中/连中）
@immutable
class HomeFeedItem {
  const HomeFeedItem({
    required this.expert,
    required this.tags,
    required this.detail,
    required this.streak,
  });

  final String expert;
  final List<String> tags;
  final String detail;
  final int streak;
}
