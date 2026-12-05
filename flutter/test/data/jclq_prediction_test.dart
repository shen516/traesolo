import 'package:flutter_test/flutter_test.dart';
import 'package:traesolo/data/models/jclq_prediction.dart';

void main() {
  group('JclqPrediction.fromJson', () {
    test('parses full prediction payload', () {
      final p = JclqPrediction.fromJson({
        'process_id': 'P001',
        'process_date': '2026-11-15',
        'match_num': '周五301',
        'league_name': 'NBA',
        'home_name': '湖人',
        'away_name': '勇士',
        'match_date': '2026-11-16',
        'match_time': '09:00',
        'handicap': -5.5,
        'preset_total': 220.5,
        'is_end': false,
        'model_version': 'lq_v1.0.0',
        'method': 'market_calibrated',
        'home_win_prob': 0.62,
        'away_win_prob': 0.38,
        'handicap_home_prob': 0.55,
        'handicap_away_prob': 0.45,
        'over_prob': 0.58,
        'under_prob': 0.42,
        'score_diff': {'01': 0.18, '02': 0.15, '11': 0.14},
        'pick_sf': '1',
        'pick_rfsf': '1',
        'pick_dxf': '1',
        'pick_sfc': '01',
        'sample_size': 88,
        'calibration_note': '校准样本 88 场',
        'updated_at': '2026-11-15 08:00:00',
      });

      expect(p.processId, 'P001');
      expect(p.processDate, '2026-11-15');
      expect(p.matchNum, '周五301');
      expect(p.leagueName, 'NBA');
      expect(p.homeName, '湖人');
      expect(p.awayName, '勇士');
      expect(p.handicap, -5.5);
      expect(p.presetTotal, 220.5);
      expect(p.isEnd, false);
      expect(p.modelVersion, 'lq_v1.0.0');
      expect(p.method, 'market_calibrated');
      expect(p.homeWinProb, 0.62);
      expect(p.awayWinProb, 0.38);
      expect(p.handicapHomeProb, 0.55);
      expect(p.handicapAwayProb, 0.45);
      expect(p.overProb, 0.58);
      expect(p.underProb, 0.42);
      expect(p.scoreDiff['01'], 0.18);
      expect(p.scoreDiff['11'], 0.14);
      expect(p.pickSf, '1');
      expect(p.pickRfsf, '1');
      expect(p.pickDxf, '1');
      expect(p.pickSfc, '01');
      expect(p.sampleSize, 88);
      expect(p.calibrationNote, '校准样本 88 场');
      expect(p.updatedAt, '2026-11-15 08:00:00');
    });

    test('handles null and empty score_diff safely', () {
      final p = JclqPrediction.fromJson({
        'process_id': 'P002',
        'score_diff': null,
      });
      expect(p.processId, 'P002');
      expect(p.scoreDiff, isEmpty);
      expect(p.homeWinProb, isNull);
      expect(p.sampleSize, isNull);
    });

    test('parses numeric string probs as double', () {
      final p = JclqPrediction.fromJson({
        'process_id': 'P003',
        'home_win_prob': '0.51',
        'away_win_prob': 0.49,
        'sample_size': '42',
        'score_diff': {'01': '0.20'},
      });
      expect(p.homeWinProb, 0.51);
      expect(p.awayWinProb, 0.49);
      expect(p.sampleSize, 42);
      expect(p.scoreDiff['01'], 0.20);
    });
  });

  group('JclqPrediction helpers', () {
    final p = JclqPrediction.fromJson({
      'process_id': 'P100',
      'match_date': '2026-11-16',
      'match_time': '09:00',
      'handicap': 5.5,
      'preset_total': 220.0,
      'home_win_prob': 0.62,
      'away_win_prob': 0.38,
      'handicap_home_prob': 0.55,
      'handicap_away_prob': 0.45,
      'over_prob': 0.58,
      'under_prob': 0.42,
      'score_diff': {'01': 0.18, '02': 0.15, '11': 0.14},
      'pick_sf': '1',
      'pick_rfsf': '1',
      'pick_dxf': '1',
      'pick_sfc': '02',
    });

    test('handicapText positive with plus sign', () {
      expect(p.handicapText, '+5.5');
    });

    test('presetTotalText trims zero decimals', () {
      expect(p.presetTotalText, '220');
    });

    test('kickoffText is MM-DD HH:MM', () {
      expect(p.kickoffText, '11-16 09:00');
    });

    test('pickOf returns pick + prob per play', () {
      expect(p.pickOf('sf').pick, '1');
      expect(p.pickOf('sf').prob, 0.62);
      expect(p.pickOf('rfsf').prob, 0.55);
      expect(p.pickOf('dxf').prob, 0.58);
      expect(p.pickOf('sfc').pick, '02');
      expect(p.pickOf('sfc').prob, 0.15);
    });

    test('topScoreDiff returns descending top N', () {
      final top = p.topScoreDiff(2);
      expect(top.length, 2);
      expect(top.first.key, '01');
      expect(top.first.value, 0.18);
      expect(top.last.key, '02');
      expect(top.last.value, 0.15);
    });
  });

  group('JclqPredictionListPage.fromJson', () {
    test('parses list page with matches and dates', () {
      final page = JclqPredictionListPage.fromJson({
        'play': 'sf',
        'count': 2,
        'matches': [
          {
            'process_id': 'P001',
            'home_name': '湖人',
            'home_win_prob': 0.62,
          },
          {'process_id': 'P002', 'home_name': '勇士'},
        ],
        'model_version': 'lq_v1.0.0',
        'method': 'market_calibrated',
        'note': '测试',
        'dates': ['2026-11-15', '2026-11-16'],
      });

      expect(page.play, 'sf');
      expect(page.count, 2);
      expect(page.matches.length, 2);
      expect(page.matches.first.homeName, '湖人');
      expect(page.modelVersion, 'lq_v1.0.0');
      expect(page.method, 'market_calibrated');
      expect(page.note, '测试');
      expect(page.dates, ['2026-11-15', '2026-11-16']);
    });

    test('handles missing matches and dates', () {
      final page = JclqPredictionListPage.fromJson({'play': 'dxf'});
      expect(page.play, 'dxf');
      expect(page.count, 0);
      expect(page.matches, isEmpty);
      expect(page.dates, isEmpty);
    });
  });

  group('JclqPredictionHistory.fromJson', () {
    test('parses backtest payload with samples', () {
      final h = JclqPredictionHistory.fromJson({
        'play': 'sf',
        'total': 10,
        'valid': 8,
        'hits': 5,
        'hit_rate': 0.625,
        'avg_confidence': 0.58,
        'brier': 0.21,
        'samples': [
          {
            'process_id': 'S1',
            'actual': '1',
            'predicted': '1',
            'hit': true,
            'confidence': 0.62,
          },
          {'process_id': 'S2', 'actual': '2', 'predicted': '1', 'hit': false},
        ],
        'model_version': 'lq_v1.0.0',
        'note': '近7天',
      });

      expect(h.play, 'sf');
      expect(h.total, 10);
      expect(h.valid, 8);
      expect(h.hits, 5);
      expect(h.hitRate, 0.625);
      expect(h.avgConfidence, 0.58);
      expect(h.brier, 0.21);
      expect(h.samples.length, 2);
      expect(h.samples.first.hit, true);
      expect(h.samples.first.confidence, 0.62);
      expect(h.samples.last.hit, false);
      expect(h.samples.last.confidence, isNull);
      expect(h.modelVersion, 'lq_v1.0.0');
      expect(h.note, '近7天');
    });

    test('handles empty samples and null rates', () {
      final h = JclqPredictionHistory.fromJson({'play': 'rfsf', 'total': 0});
      expect(h.play, 'rfsf');
      expect(h.total, 0);
      expect(h.valid, 0);
      expect(h.hits, 0);
      expect(h.hitRate, isNull);
      expect(h.samples, isEmpty);
    });
  });

  group('JclqPredictionSummary.fromJson', () {
    test('parses summary payload', () {
      final s = JclqPredictionSummary.fromJson({
        'process_date': '2026-11-15',
        'total_matches': 30,
        'ended_matches': 18,
        'play_coverage': {'sf': 30, 'dxf': 30},
        'avg_confidence': 0.57,
        'calibrated_matches': 12,
        'model_version': 'lq_v1.0.0',
        'method': 'market_calibrated',
        'note': '测试',
      });

      expect(s.processDate, '2026-11-15');
      expect(s.totalMatches, 30);
      expect(s.endedMatches, 18);
      expect(s.playCoverage['sf'], 30);
      expect(s.playCoverage['dxf'], 30);
      expect(s.avgConfidence, 0.57);
      expect(s.calibratedMatches, 12);
      expect(s.modelVersion, 'lq_v1.0.0');
      expect(s.method, 'market_calibrated');
      expect(s.note, '测试');
    });

    test('handles missing coverage', () {
      final s = JclqPredictionSummary.fromJson({'total_matches': 0});
      expect(s.totalMatches, 0);
      expect(s.playCoverage, isEmpty);
      expect(s.avgConfidence, isNull);
    });
  });
}
