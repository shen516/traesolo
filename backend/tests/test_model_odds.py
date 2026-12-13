"""模型隐含赔率（公平赔率 = 1/概率）服务测试。"""
import pytest

from services.model_odds_service import (
    compute_model_odds,
    get_by_match,
    save_from_result,
    to_api_dict,
)


def _sample_result(rho=0.0):
    return {
        "home_win_prob": 0.55,
        "draw_prob": 0.25,
        "away_win_prob": 0.20,
        "lambda_home": 1.8,
        "lambda_away": 1.1,
        "hyperparams_used": {"poisson_rho": rho},
    }


def test_wdl_fair_odds():
    odds = compute_model_odds(_sample_result())
    wdl = odds["wdl"]
    assert wdl["home"]["odds"] == round(1 / 0.55, 2)
    assert wdl["draw"]["odds"] == 4.0
    assert wdl["away"]["odds"] == 5.0
    assert wdl["home"]["prob"] == 0.55


def test_totals_prob_sum():
    odds = compute_model_odds(_sample_result())
    for key in ("0.5", "1.5", "2.5", "3.5", "4.5"):
        p_over = odds["totals"][f"over_{key}"]["prob"]
        p_under = odds["totals"][f"under_{key}"]["prob"]
        assert abs(p_over + p_under - 1.0) < 1e-6
        # 概率存 4 位小数，赔率按未取整概率换算，容差覆盖取整差
        assert abs(odds["totals"][f"over_{key}"]["odds"] - 1 / p_over) <= 0.02


def test_scores_top_matches_matrix_max():
    from models.poisson_model import PoissonModel

    result = _sample_result(rho=-0.10)
    odds = compute_model_odds(result)
    scores = odds["scores"]
    assert scores and len(scores) <= 8
    # 头名比分概率应等于全矩阵最大格
    matrix = PoissonModel(max_goals=10).predict_score_matrix(1.8, 1.1, rho=-0.10)
    # 概率存 4 位小数，容差覆盖取整差
    assert abs(scores[0]["prob"] - float(matrix.max())) < 1e-4
    # 概率降序
    probs = [s["prob"] for s in scores]
    assert probs == sorted(probs, reverse=True)


def test_rho_raises_draw_scores():
    base = compute_model_odds(_sample_result(rho=0.0))
    rho = compute_model_odds(_sample_result(rho=-0.10))
    base_map = {s["score"]: s["prob"] for s in base["scores"]}
    rho_map = {s["score"]: s["prob"] for s in rho["scores"]}
    # ρ<0 抬升 0-0/1-1
    assert rho_map["0-0"] > base_map["0-0"]
    assert rho_map["1-1"] > base_map["1-1"]


def test_missing_inputs():
    odds = compute_model_odds({})
    assert odds == {"wdl": None, "totals": None, "scores": None}
    # 仅概率无 λ：只有 wdl
    only_wdl = compute_model_odds({"home_win_prob": 0.5, "draw_prob": 0.3, "away_win_prob": 0.2})
    assert only_wdl["wdl"] and only_wdl["totals"] is None and only_wdl["scores"] is None


def test_save_and_read_roundtrip():
    """落库 → 读取 → 覆盖更新（每场一行）。"""
    from db.database import SessionLocal, engine
    from db.models import Base as ModelsBase, Match, Team
    from datetime import date

    # conftest 的 create_all 用 db.database.Base（与 db.models.Base 是两个
    # metadata），本测试未起 app，需自行幂等建新表
    ModelsBase.metadata.tables["match_model_odds"].create(bind=engine, checkfirst=True)
    db = SessionLocal()
    try:
        hid, aid = "T_ODDS_H", "T_ODDS_A"
        mid = "M_ODDS_TEST"
        for tid, name in ((hid, "odds主队"), (aid, "odds客队")):
            if not db.query(Team).get(tid):
                db.add(Team(id=tid, name=name, short_name=name, league_id="EPL"))
        if not db.query(Match).get(mid):
            db.add(Match(
                id=mid, home_team_id=hid, away_team_id=aid,
                match_date=date(2026, 12, 12),
            ))
        db.commit()

        row = save_from_result(db, mid, _sample_result(), "v5.0.3")
        assert row is not None
        got = get_by_match(db, mid)
        api = to_api_dict(got)
        assert api["model_version"] == "v5.0.3"
        wdl = api["wdl"]
        assert wdl["home"]["odds"] == round(1 / 0.55, 2)
        assert api["totals"]["over_2.5"]["prob"] + api["totals"]["under_2.5"]["prob"] == pytest.approx(1.0, abs=1e-6)
        assert isinstance(api["scores"], list) and api["scores"]

        # 覆盖更新：仍是同一行
        row2 = save_from_result(db, mid, _sample_result(rho=-0.05), "v5.0.4")
        assert row2.id == row.id
        assert get_by_match(db, mid).model_version == "v5.0.4"

        # 输入不足：不落库不报错
        assert save_from_result(db, mid, {}, "v5.0.5") is None
        assert get_by_match(db, mid).model_version == "v5.0.4"
    finally:
        # 清理测试数据（持久共享库）
        from db.models import MatchModelOdds
        db.rollback()
        db.query(MatchModelOdds).filter(MatchModelOdds.match_id == mid).delete()
        db.query(Match).filter(Match.id == mid).delete()
        db.query(Team).filter(Team.id.in_([hid, aid])).delete()
        db.commit()
        db.close()


def test_to_api_dict_empty():
    assert to_api_dict(None) == {}


def _make_prediction(db, match_id, version="v5.0.3"):
    """造一条预测记录（含 λ/ρ meta，供回补脚本换算）。"""
    import json
    from services.crud.prediction import PredictionService

    payload = {
        "home_win_prob": 0.55,
        "draw_prob": 0.25,
        "away_win_prob": 0.20,
        "score_matrix": "[]",
        "lambda_home": 1.8,
        "lambda_away": 1.1,
        "model_version": version,
        "meta_json": json.dumps({
            "lambda_home": 1.8,
            "lambda_away": 1.1,
            "hyperparams_used": {"poisson_rho": 0.0},
        }),
    }
    return PredictionService.create_or_update(db, match_id, payload)


def test_backfill_model_odds():
    """回补：缺失的补、已有的跳、--all 覆盖。"""
    import json
    from datetime import date

    from db.database import SessionLocal, engine
    from db.models import Base as ModelsBase, Match, MatchModelOdds, Team
    from scripts.backfill_model_odds import backfill

    ModelsBase.metadata.tables["match_model_odds"].create(bind=engine, checkfirst=True)
    db = SessionLocal()
    hid, aid = "T_BF_H", "T_BF_A"
    mid1, mid2 = "M_BF_1", "M_BF_2"
    try:
        for tid, name in ((hid, "bf主队"), (aid, "bf客队")):
            if not db.query(Team).get(tid):
                db.add(Team(id=tid, name=name, short_name=name, league_id="EPL"))
        for i, mid in enumerate((mid1, mid2)):
            if not db.query(Match).get(mid):
                db.add(Match(
                    id=mid, home_team_id=hid, away_team_id=aid,
                    match_date=date(2026, 12, 10 + i),
                ))
        db.commit()
        _make_prediction(db, mid1)
        _make_prediction(db, mid2)

        # 首次回补：两场都生成
        stats = backfill(db, match_ids=[mid1, mid2])
        assert stats["done"] == 2 and stats["failed"] == 0
        assert get_by_match(db, mid1) is not None

        # 幂等：only_missing 下全部跳过
        stats2 = backfill(db, match_ids=[mid1, mid2], only_missing=True)
        assert stats2["skipped"] == 2 and stats2["done"] == 0

        # --all 覆盖
        stats3 = backfill(db, match_ids=[mid1, mid2], only_missing=False)
        assert stats3["done"] == 2

        # limit 截断
        db.query(MatchModelOdds).filter(
            MatchModelOdds.match_id.in_([mid1, mid2])).delete()
        db.commit()
        stats4 = backfill(db, match_ids=[mid1, mid2], limit=1)
        assert stats4["done"] == 1
    finally:
        db.rollback()
        db.query(MatchModelOdds).filter(
            MatchModelOdds.match_id.in_([mid1, mid2])).delete(synchronize_session=False)
        from db.models import MatchPrediction
        db.query(MatchPrediction).filter(
            MatchPrediction.match_id.in_([mid1, mid2])).delete(synchronize_session=False)
        db.query(Match).filter(Match.id.in_([mid1, mid2])).delete(synchronize_session=False)
        db.query(Team).filter(Team.id.in_([hid, aid])).delete()
        db.commit()
        db.close()
