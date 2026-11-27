"""F2 伤停因子：按 status 加权计数。"""
from db.database import SessionLocal
from db.models import RiskAlert
from models.ensemble import EnsembleModel


def test_injury_weighted_count():
    """验证按 status 加权的伤停计数：Out=1.0, Doubtful=0.5, Day-To-Day=0.3。"""
    db = SessionLocal()
    try:
        db.query(RiskAlert).filter(
            RiskAlert.match_id == "test_inj_weight",
            RiskAlert.type == "injury",
        ).delete(synchronize_session=False)
        db.commit()

        alert = RiskAlert(
            match_id="test_inj_weight",
            match_name="test",
            type="injury",
            level="mid",
            description="伤停提示：主队 A(Out)、B(Doubtful)、C(Day To Day)；客队 D(Out)",
            recommended_action="test",
            is_processed=False,
        )
        db.add(alert)
        db.commit()

        home, away = EnsembleModel._count_match_injuries(db, "test_inj_weight", "h1", "a1")
        # Out(1.0) + Doubtful(0.5) + Day To Day(0.3) = 1.8
        assert abs(home - 1.8) < 0.01
        # Out(1.0)
        assert abs(away - 1.0) < 0.01
    finally:
        db.query(RiskAlert).filter(
            RiskAlert.match_id == "test_inj_weight",
            RiskAlert.type == "injury",
        ).delete(synchronize_session=False)
        db.commit()
        db.close()


def test_injury_no_alert():
    """无伤停告警时返回 (0.0, 0.0)。"""
    db = SessionLocal()
    home, away = EnsembleModel._count_match_injuries(db, "nonexistent_match_id", "h", "a")
    assert home == 0.0
    assert away == 0.0
