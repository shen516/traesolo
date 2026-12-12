"""Phase D 分场景质量统计与 SLA 降级告警测试。

覆盖：统计函数分组/窗口正确性、告警触发与不触发、防重、看板端点。
使用 db.models.Base 自建表（离线 SQLite），不触碰真实 DB。
"""
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db.models import Base, Match, MatchPrediction, RiskAlert  # noqa: E402
from services.scenario_quality_service import (  # noqa: E402
    _rps_single,
    check_scenario_degradation,
    scenario_quality_stats,
)


def _make_match(db, mid, hg, ag, days_ago=0):
    m = Match(
        id=mid, home_team_id=1, away_team_id=2, league_id="L1",
        match_date=date.today() - timedelta(days=days_ago),
        status="finished", home_goals=hg, away_goals=ag,
    )
    db.add(m)
    return m


def _make_pred(db, mid, scenario, hp, dp, ap):
    db.add(MatchPrediction(
        match_id=mid, model_version="test",
        home_win_prob=hp, draw_prob=dp, away_win_prob=ap,
        scenario=scenario,
    ))


@pytest.fixture
def qdb():
    """离线 SQLite，用 db.models.Base 自建表。"""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    engine = create_engine("sqlite://", echo=False)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    yield db
    db.close()


class TestRpsSingle:
    def test_perfect_prediction(self):
        assert _rps_single(1.0, 0.0, 0.0, "home") == pytest.approx(0.0)

    def test_worst_prediction(self):
        # 预测全客胜，实际主胜
        rps = _rps_single(0.0, 0.0, 1.0, "home")
        assert rps == pytest.approx(0.5 * (1 + 1))  # = 1.0

    def test_uniform_prediction(self):
        # 均匀预测的 RPS 应介于 0 和 1
        rps = _rps_single(1/3, 1/3, 1/3, "home")
        assert 0.0 < rps < 1.0


class TestScenarioQualityStats:
    def test_grouping_and_window(self, qdb):
        # 3 场 S3（主胜，完美预测）+ 2 场 S1（客胜，最差预测）
        _make_match(qdb, 1, 2, 0, days_ago=5)
        _make_pred(qdb, 1, "S3", 1.0, 0.0, 0.0)
        _make_match(qdb, 2, 2, 0, days_ago=10)
        _make_pred(qdb, 2, "S3", 1.0, 0.0, 0.0)
        _make_match(qdb, 3, 2, 0, days_ago=40)  # 窗口外
        _make_pred(qdb, 3, "S3", 1.0, 0.0, 0.0)
        _make_match(qdb, 4, 0, 2, days_ago=3)
        _make_pred(qdb, 4, "S1", 0.0, 0.0, 1.0)  # 完美
        _make_match(qdb, 5, 0, 2, days_ago=7)
        _make_pred(qdb, 5, "S1", 1.0, 0.0, 0.0)  # 最差
        qdb.commit()

        stats = scenario_quality_stats(qdb, window_days=30)
        assert set(stats) == {"S1", "S3"}
        assert stats["S3"]["samples"] == 3
        assert stats["S3"]["recent_samples"] == 2  # 40 天前那场不在窗口内
        assert stats["S3"]["avg_rps"] == pytest.approx(0.0)
        assert stats["S3"]["recent_avg_rps"] == pytest.approx(0.0)
        assert stats["S1"]["samples"] == 2
        assert stats["S1"]["recent_samples"] == 2
        assert stats["S1"]["avg_rps"] == pytest.approx(0.5)  # 一场 0 一场 1.0

    def test_no_data(self, qdb):
        assert scenario_quality_stats(qdb) == {}

    def test_null_scenario_excluded(self, qdb):
        _make_match(qdb, 1, 1, 0, days_ago=1)
        _make_pred(qdb, 1, None, 0.5, 0.3, 0.2)
        qdb.commit()
        # scenario IS NOT NULL 过滤掉 NULL 场景
        assert scenario_quality_stats(qdb) == {}


class TestCheckScenarioDegradation:
    def _setup_degraded(self, qdb):
        """S3 场景 RPS 很好（0.0），S1 场景 RPS 很差（1.0），恶化超 20%。"""
        for i in range(1, 26):  # 25 场 S3 完美
            _make_match(qdb, i, 2, 0, days_ago=1)
            _make_pred(qdb, i, "S3", 1.0, 0.0, 0.0)
        for i in range(26, 49):  # 23 场 S1 最差
            _make_match(qdb, i, 0, 2, days_ago=1)
            _make_pred(qdb, i, "S1", 1.0, 0.0, 0.0)
        qdb.commit()

    def test_alert_triggered(self, qdb):
        self._setup_degraded(qdb)
        result = check_scenario_degradation(db=qdb)
        assert result["alerts"] >= 1
        alerts = qdb.query(RiskAlert).all()
        assert any("S1" in a.description for a in alerts)

    def test_no_alert_when_no_data(self, qdb):
        result = check_scenario_degradation(db=qdb)
        assert result["alerts"] == 0
        assert result["checked"] == 0

    def test_no_alert_when_samples_below_min(self, qdb):
        # 只有 5 场 S1（< min_samples=20），不告警
        for i in range(1, 6):
            _make_match(qdb, i, 0, 2, days_ago=1)
            _make_pred(qdb, i, "S1", 1.0, 0.0, 0.0)
        qdb.commit()
        result = check_scenario_degradation(db=qdb)
        assert result["alerts"] == 0

    def test_dedup_prevents_duplicate(self, qdb):
        self._setup_degraded(qdb)
        r1 = check_scenario_degradation(db=qdb)
        assert r1["alerts"] >= 1
        r2 = check_scenario_degradation(db=qdb)
        assert r2["alerts"] == 0  # 去重


class TestScenarioQualityEndpoint:
    def test_endpoint_returns_json(self, client, admin_token):
        resp = client.get(
            "/api/v1/crawler/data-quality/scenario-quality",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, dict)

    def test_endpoint_with_window_param(self, client, admin_token):
        resp = client.get(
            "/api/v1/crawler/data-quality/scenario-quality?window_days=7",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert resp.status_code == 200
