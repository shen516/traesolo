/// App 发版记录模型（历史版本查询）。
///
/// 仅供学习研究与数据分析，不构成投注建议。
library;

class AppRelease {
  const AppRelease({
    required this.id,
    required this.version,
    required this.versionName,
    required this.buildNumber,
    required this.platform,
    this.apkFilename,
    this.changelog,
    this.releasedAt,
  });

  final int id;
  final String version;
  final String versionName;
  final int buildNumber;
  final String platform;
  final String? apkFilename;
  final String? changelog;
  final DateTime? releasedAt;

  factory AppRelease.fromJson(Map<String, dynamic> json) => AppRelease(
        id: (json['id'] as num).toInt(),
        version: json['version'] as String? ?? '',
        versionName: json['version_name'] as String? ?? '',
        buildNumber: (json['build_number'] as num?)?.toInt() ?? 0,
        platform: json['platform'] as String? ?? 'android',
        apkFilename: json['apk_filename'] as String?,
        changelog: json['changelog'] as String?,
        releasedAt: json['released_at'] == null
            ? null
            : DateTime.tryParse(json['released_at'] as String),
      );
}

class ReleasePage {
  const ReleasePage({
    required this.items,
    required this.total,
    required this.hasMore,
  });

  final List<AppRelease> items;
  final int total;
  final bool hasMore;

  factory ReleasePage.fromJson(Map<String, dynamic> json) => ReleasePage(
        items: ((json['items'] as List?) ?? [])
            .map((e) => AppRelease.fromJson(e as Map<String, dynamic>))
            .toList(),
        total: (json['total'] as num?)?.toInt() ?? 0,
        hasMore: json['has_more'] as bool? ?? false,
      );
}
