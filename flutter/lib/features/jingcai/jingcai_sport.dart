/// 体育竞彩运动类型。
///
/// 用于体育竞彩入口页（`JingcaiScreen`）的足球/篮球双运动切换。
/// 运动切换为前端本地状态，不请求后端；两运动共用权限码（`canJingcai`）。
/// 仅供学习研究与数据分析，不构成投注建议。
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';

enum Sport { football, basketball }

extension SportLabel on Sport {
  /// 中文标签（用户可见文案）。
  String get label => switch (this) {
        Sport.football => '足球',
        Sport.basketball => '篮球',
      };
}

class JingcaiSportNotifier extends Notifier<Sport> {
  @override
  Sport build() => Sport.football;

  void setSport(Sport sport) => state = sport;
}

final jingcaiSportProvider =
    NotifierProvider<JingcaiSportNotifier, Sport>(JingcaiSportNotifier.new);
