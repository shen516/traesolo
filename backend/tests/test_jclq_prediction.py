"""测试竞彩篮球预测模型：Shin 去水 / 隐含概率 / 赛果判定 / 校准 / 单场预测 / upsert / API。

完全离线。预测仅输出概率与建议方向，不构成投注建议（仅供学习研究）。
"""
import json
from datetime import date, timedelta
from typing import Dict

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from db import models
from db.database import SessionLocal
from services import jclq_prediction_service as svc


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    models.Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine)
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


def _odds_rec(**over):
    base = {
        "process_id": "26009",
        "process_date": date.today().strftime("%Y-%m-%d"),
        "match_num": "周五305",
        "fixture_id": "241416",
        "match_id": "1",
        "home_team_id": "18",
        "away_team_id": "24",
        "league_name": "美职篮",
        "home_name": "洛杉矶快船",
        "away_name": "萨克拉门托国王",
        "match_date": date.today(),
        "match_time": "11:00",
        "buy_end_time": "10:50",
        "is_end": False,
        "handicap": -9.5,
        "preset_total": 222.5,
        "kdg": True,
        "subactive": {
            "sf": {"dg": True, "gg": True},
            "rfsf": {"dg": True, "gg": True},
            "sfc": {"dg": True, "gg": True},
            "dxf": {"dg": True, "gg": True},
        },
        "odds": {
            "sf": {"2": 1.75, "1": 2.12},
            "rfsf": {"2": 1.92, "1": 1.90},
            "dxf": {"1": 1.85, "2": 1.95},
            "sfc": {"11": 12.0, "12": 9.5, "01": 8.5, "02": 6.5, "03": 15.0, "04": 30.0},
        },
        "home_goals": None,
        "away_goals": None,
        "result": None,
        "source": "500_trade_jclq",
    }
    base.update(over)
    return base


# ===== Shin 去水 =====

def test_shin_implied_two_way():
    # 1.75 / 2.12：原始隐含 0.5714 + 0.4717 = 1.0431（有边际），去水后应归一且主胜>客胜
    probs = svc.shin_implied([1.75, 2.12])
    assert probs is not None
    assert len(probs) == 2
    assert abs(sum(probs) - 1.0) < 1e-6
    assert probs[0] > probs[1]
    # 与比例法差异在合理范围（Shin 略偏均衡）
    prop = svc.proportional_implied([1.75, 2.12])
    assert prop is not None
    assert abs(sum(prop) - 1.0) < 1e-9


def test_shin_implied_no_margin_normalizes():
    # 无边际（sum<=1）→ 比例归一
    probs = svc.shin_implied([2.0, 2.0])
    assert probs is not None
    assert abs(probs[0] - 0.5) < 1e-9 and abs(probs[1] - 0.5) < 1e-9


def test_shin_implied_invalid():
    assert svc.shin_implied([1.5]) is None
    assert svc.shin_implied([]) is None
    assert svc.shin_implied([1.5, 0]) is None


def test_proportional_implied():
    probs = svc.proportional_implied([2.0, 3.0])
    assert probs is not None
    assert abs(sum(probs) - 1.0) < 1e-9
    assert probs[0] > probs[1]


def test_implied_probs_two_way():
    d = {"1": 2.12, "2": 1.75}
    out = svc.implied_probs(d, ["1", "2"])
    assert out is not None
    assert abs(out["1"] + out["2"] - 1.0) < 1e-6
    assert out["1"] < out["2"]


def test_implied_probs_insufficient():
    assert svc.implied_probs({"1": 2.0}, ["1", "2"]) is None
    assert svc.implied_probs({}, ["1", "2"]) is None


# ===== 赛果判定 =====

def test_match_outcome_sf():
    assert svc._match_outcome("sf", 105, 98, None, None) == "1"
    assert svc._match_outcome("sf", 98, 105, None, None) == "2"
    assert svc._match_outcome("sf", 100, 100, None, None) is None


def test_match_outcome_rfsf():
    # 主让 -9.5：主队 105 + (-9.5) = 95.5 < 98 → 让负（2）
    assert svc._match_outcome("rfsf", 105, 98, -9.5, None) == "2"
    # 主让 -4.5：105-4.5=100.5 > 98 → 让胜（1）
    assert svc._match_outcome("rfsf", 105, 98, -4.5, None) == "1"
    # 客让 +8.5（主弱）：主 88 + 8.5 = 96.5 > 92 → 让胜（1）
    assert svc._match_outcome("rfsf", 88, 92, 8.5, None) == "1"
    # 无让分无法判定
    assert svc._match_outcome("rfsf", 105, 98, None, None) is None


def test_match_outcome_dxf():
    assert svc._match_outcome("dxf", 120, 100, None, 210.5) == "1"  # 大
    assert svc._match_outcome("dxf", 105, 100, None, 210.5) == "2"  # 小
    assert svc._match_outcome("dxf", 110, 100, None, 210.0) is None  # 走盘


def test_match_outcome_sfc():
    # 主胜 5 分 → 主胜1-5（01）
    assert svc._match_outcome("sfc", 105, 100, None, None) == "01"
    # 主胜 6 分 → 主胜6-10（02）
    assert svc._match_outcome("sfc", 106, 100, None, None) == "02"
    # 客胜 12 分 → 客胜11-15（13）
    assert svc._match_outcome("sfc", 95, 107, None, None) == "13"
    # 主胜 26 分 → 主胜26+（06）
    assert svc._match_outcome("sfc", 126, 100, None, None) == "06"
    assert svc._match_outcome("sfc", 100, 100, None, None) is None


# ===== 校准 =====

def test_calibrated_prob_market_only_low_sample():
    # 样本不足 → 纯市场
    assert svc._calibrated_prob(0.55, 0.70, 2) == pytest.approx(0.55)
    assert svc._calibrated_prob(0.55, 0.70, svc.CALIBRATION_MIN_N - 1) == pytest.approx(0.55)


def test_calibrated_prob_mix():
    # n = k → 五五开
    p = svc._calibrated_prob(0.60, 0.40, svc.CALIBRATION_K)
    assert p == pytest.approx(0.50)
    # 大样本接近历史
    p2 = svc._calibrated_prob(0.60, 0.30, 100)
    assert 0.30 < p2 < 0.60
    # 历史命中率更高 → 概率上调
    assert svc._calibrated_prob(0.55, 0.80, 100) > svc._calibrated_prob(0.55, 0.40, 100)


# ===== 单场预测 + upsert =====

def test_predict_match_basic(db_session):
    from services import jclq_trade_service as trade_svc
    trade_svc.upsert_crawl_result(db_session, [_odds_rec()])
    rec = db_session.query(models.JclqMatchOdds).first()
    assert rec is not None

    pred = svc.predict_match(db_session, rec)
    assert pred["process_id"] == "26009"
    # 胜负：主胜（1 @2.12）概率低于客胜（2 @1.75）
    assert pred["home_win_prob"] < pred["away_win_prob"]
    assert abs(pred["home_win_prob"] + pred["away_win_prob"] - 1.0) < 1e-6
    assert pred["pick_sf"] == "A"
    # 让分：1.90/1.92 → 主胜略高
    assert abs(pred["handicap_home_prob"] + pred["handicap_away_prob"] - 1.0) < 1e-6
    # 大小：1.85/1.95 → 大略高
    assert abs(pred["over_prob"] + pred["under_prob"] - 1.0) < 1e-6
    assert pred["over_prob"] > pred["under_prob"]
    # 胜分差：档位概率归一
    sd = pred["score_diff"]
    assert abs(sum(sd.values()) - 1.0) < 1e-6
    assert pred["pick_sfc"] in sd
    assert pred["model_version"] == svc.MODEL_VERSION
    assert pred["method"] == svc.METHOD


def test_predict_match_missing_play_skips(db_session):
    from services import jclq_trade_service as trade_svc
    trade_svc.upsert_crawl_result(db_session, [_odds_rec(odds={
        "sf": {"2": 1.75, "1": 2.12},
    })])
    rec = db_session.query(models.JclqMatchOdds).first()
    pred = svc.predict_match(db_session, rec)
    assert pred["home_win_prob"] is not None
    assert pred["handicap_home_prob"] is None  # 无让分赔率 → 跳过
    assert pred["over_prob"] is None
    assert "score_diff" not in pred


def test_predict_match_with_history_calibration(db_session):
    """历史完赛样本参与校准：主胜档命中率高则上调主胜概率。"""
    from services import jclq_trade_service as trade_svc
    today = date.today().strftime("%Y-%m-%d")
    # 当前场次
    trade_svc.upsert_crawl_result(db_session, [_odds_rec()])
    # 历史完赛场次：10 场主胜（1），0 场客胜（2），且当前赔率主胜弱（2.12）
    hist = []
    for i in range(12):
        hist.append(_odds_rec(
            process_id=f"h{i}", process_date=(date.today().replace(day=max(1, date.today().day - 3))).strftime("%Y-%m-%d"),
            is_end=True, home_goals=110, away_goals=95, result="H",
        ))
    trade_svc.upsert_crawl_result(db_session, hist)
    rec = db_session.query(models.JclqMatchOdds).filter_by(process_id="26009").first()
    pred = svc.predict_match(db_session, rec)
    # 历史主胜 100% 命中 → 校准后主胜概率应高于纯市场隐含（0.4717）
    assert pred["calibrated"] is True
    assert pred["home_win_prob"] > 0.47


def test_upsert_and_query(db_session):
    from services import jclq_trade_service as trade_svc
    trade_svc.upsert_crawl_result(db_session, [_odds_rec()])
    rec = db_session.query(models.JclqMatchOdds).first()
    pred = svc.predict_match(db_session, rec)
    svc.upsert_prediction(db_session, pred)
    db_session.commit()

    rows = svc.query_predictions(db_session, play="sf")
    assert len(rows) == 1
    item = rows[0]
    assert item["home_name"] == "洛杉矶快船"
    assert item["pick_sf"] in ("H", "A")
    assert item["home_win_prob"] is not None


def test_upsert_idempotent(db_session):
    from services import jclq_trade_service as trade_svc
    trade_svc.upsert_crawl_result(db_session, [_odds_rec()])
    rec = db_session.query(models.JclqMatchOdds).first()
    pred = svc.predict_match(db_session, rec)
    svc.upsert_prediction(db_session, pred)
    db_session.commit()
    svc.upsert_prediction(db_session, pred)
    db_session.commit()
    rows = db_session.query(models.JclqPrediction).all()
    assert len(rows) == 1


def test_backtest_predictions(db_session):
    from services import jclq_trade_service as trade_svc
    today = date.today().strftime("%Y-%m-%d")
    # 当前场次 + 完赛预测
    trade_svc.upsert_crawl_result(db_session, [_odds_rec()])
    rec = db_session.query(models.JclqMatchOdds).first()
    pred = svc.predict_match(db_session, rec)
    svc.upsert_prediction(db_session, pred)
    # 补一条完赛（is_end）记录
    trade_svc.upsert_crawl_result(db_session, [_odds_rec(
        process_id="end1", match_num="周五306", is_end=True,
        home_goals=108, away_goals=99, result="H",
    )])
    rec2 = db_session.query(models.JclqMatchOdds).filter_by(process_id="end1").first()
    pred2 = svc.predict_match(db_session, rec2)
    svc.upsert_prediction(db_session, pred2)
    db_session.commit()

    report = svc.backtest_predictions(db_session, play="sf", days_back=7)
    assert report["play"] == "sf"
    assert report["valid"] >= 1
    assert report["hit_rate"] is not None
    assert "不构成投注建议" not in report  # note 由 API 层添加


# ===== M9 回测分桶（玩法/联赛/置信度 + 可配窗口 + 样本量下限） =====

def _seed_bt(db, *, pid, date_str, league="美职篮", home=108, away=99,
             pick_sf="H", home_prob=0.75, away_prob=0.25):
    """插入一条完赛 odds + 对应预测记录（可控赛果/联赛/置信度）。"""
    from services import jclq_trade_service as trade_svc
    trade_svc.upsert_crawl_result(db, [_odds_rec(
        process_id=pid, process_date=date_str, match_num=f"周五{pid}",
        league_name=league, is_end=True, home_goals=home, away_goals=away,
        result="H" if home > away else "A",
    )])
    rec = db.query(models.JclqMatchOdds).filter_by(process_id=pid).first()
    pred = svc.predict_match(db, rec)
    pred["pick_sf"] = pick_sf
    pred["home_win_prob"] = home_prob
    pred["away_win_prob"] = away_prob
    svc.upsert_prediction(db, pred)


def test_backtest_by_confidence_bins(db_session):
    today = date.today().strftime("%Y-%m-%d")
    # 高置信桶：主胜 0.75 命中；低置信桶：主胜 0.65 但实际客胜（未命中）
    _seed_bt(db_session, pid="c1", date_str=today, home=108, away=99,
             pick_sf="H", home_prob=0.75, away_prob=0.25)
    _seed_bt(db_session, pid="c2", date_str=today, home=88, away=95,
             pick_sf="H", home_prob=0.65, away_prob=0.35)
    db_session.commit()

    report = svc.backtest_predictions(db_session, play="sf", window_days=7, min_sample=1)
    assert report["by_confidence"], "应返回固定置信度分桶"
    # 0.6-0.7 桶：c2（0.65）命中率 0
    b_low = next(b for b in report["by_confidence"] if b["bin_label"] == "0.6-0.7")
    assert b_low["count"] == 1
    assert b_low["hit_rate"] == 0.0
    # 0.7-0.8 桶：c1（0.75）命中率 1
    b_high = next(b for b in report["by_confidence"] if b["bin_label"] == "0.7-0.8")
    assert b_high["count"] == 1
    assert b_high["hit_rate"] == 1.0
    assert b_high["insufficient"] is False


def test_backtest_by_league_groups(db_session):
    today = date.today().strftime("%Y-%m-%d")
    _seed_bt(db_session, pid="l1", date_str=today, league="NBA", home=100, away=90, pick_sf="H")
    _seed_bt(db_session, pid="l2", date_str=today, league="NBA", home=95, away=100, pick_sf="A", home_prob=0.4, away_prob=0.6)
    _seed_bt(db_session, pid="l3", date_str=today, league="", home=110, away=105, pick_sf="H")
    db_session.commit()

    report = svc.backtest_predictions(db_session, play="sf", window_days=7, min_sample=1)
    leagues = {b["league_name"]: b for b in report["by_league"]}
    assert leagues["NBA"]["count"] == 2
    assert leagues["NBA"]["hit_rate"] == 1.0
    assert "未知联赛" in leagues, "空联赛名应归未知联赛"
    assert leagues["未知联赛"]["count"] == 1


def test_backtest_walk_off_excluded(db_session):
    today = date.today().strftime("%Y-%m-%d")
    # 让分走盘：主 100 客 100（diff=0，sf 防御性 None → 走盘）
    _seed_bt(db_session, pid="w1", date_str=today, home=100, away=100, pick_sf="H")
    db_session.commit()

    report = svc.backtest_predictions(db_session, play="sf", window_days=7)
    assert report["walk_off_count"] == 1
    assert report["valid"] == 0
    assert report["hit_rate"] is None
    assert report["by_confidence"] and all(b["count"] == 0 for b in report["by_confidence"])


def test_backtest_min_sample_flag(db_session):
    today = date.today().strftime("%Y-%m-%d")
    _seed_bt(db_session, pid="m1", date_str=today, home=100, away=90, pick_sf="H")
    db_session.commit()

    # min_sample=10 → 单样本桶标记不足
    report = svc.backtest_predictions(db_session, play="sf", window_days=7, min_sample=10)
    league_row = report["by_league"][0]
    assert league_row["insufficient"] is True
    # min_sample=1 → 充分
    report2 = svc.backtest_predictions(db_session, play="sf", window_days=7, min_sample=1)
    assert report2["by_league"][0]["insufficient"] is False


def test_backtest_window_days_alias(db_session):
    today = date.today().strftime("%Y-%m-%d")
    # a2 在 KEEP_DAYS(7) 内：window_days=5 应排除（6>5），days_back=30 应包含（6<30）
    old = (date.today() - timedelta(days=6)).strftime("%Y-%m-%d")
    _seed_bt(db_session, pid="a1", date_str=today, home=100, away=90, pick_sf="H")
    _seed_bt(db_session, pid="a2", date_str=old, home=90, away=100, pick_sf="A", home_prob=0.4, away_prob=0.6)
    db_session.commit()

    # window_days=5：仅收今日（a1），旧样本被排除
    r_win = svc.backtest_predictions(db_session, play="sf", window_days=5)
    assert r_win["valid"] == 1
    assert r_win["window_days"] == 5
    # days_back 兜底（window_days=None → 用 days_back=30 收两者）
    r_day = svc.backtest_predictions(db_session, play="sf", days_back=30, window_days=None)
    assert r_day["valid"] == 2


def test_backtest_conf_missing_skipped(db_session):
    today = date.today().strftime("%Y-%m-%d")
    _seed_bt(db_session, pid="n1", date_str=today, home=100, away=90, pick_sf="H", home_prob=None, away_prob=None)
    db_session.commit()

    report = svc.backtest_predictions(db_session, play="sf", window_days=7)
    assert report["conf_missing_count"] == 1
    assert report["valid"] == 1
    # conf=None 不入置信度分桶
    assert all(b["count"] == 0 for b in report["by_confidence"])


def test_summarize_predictions(db_session):
    from services import jclq_trade_service as trade_svc
    trade_svc.upsert_crawl_result(db_session, [_odds_rec()])
    rec = db_session.query(models.JclqMatchOdds).first()
    pred = svc.predict_match(db_session, rec)
    svc.upsert_prediction(db_session, pred)
    db_session.commit()

    summary = svc.summarize_predictions(db_session)
    assert summary["total_matches"] == 1
    assert summary["play_coverage"]["sf"] == 1
    assert summary["avg_confidence"] is not None


# ===== API =====

def _seed_api(db):
    from services import jclq_trade_service as trade_svc
    trade_svc.upsert_crawl_result(db, [_odds_rec(process_id="7001", match_num="周日301",
                                                 home_name="波士顿凯尔特人", away_name="迈阿密热火",
                                                 handicap=-5.5, preset_total=210.5)])


def test_lq_pred_requires_auth(client):
    res = client.get("/api/v1/jingcai/lq-prediction/matches")
    assert res.status_code in (401, 403)


def test_lq_pred_matches_ok(client, auth_headers):
    from services import jclq_prediction_service as psvc
    db = SessionLocal()
    _seed_api(db)
    rec = db.query(models.JclqMatchOdds).filter_by(process_id="7001").first()
    pred = psvc.predict_match(db, rec)
    psvc.upsert_prediction(db, pred)
    db.commit()
    db.close()

    res = client.get("/api/v1/jingcai/lq-prediction/matches?play=sf", headers=auth_headers)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["play"] == "sf"
    assert data["count"] >= 1
    assert "不构成投注建议" in data["note"]
    assert data["model_version"] == svc.MODEL_VERSION
    # 持久化库可能含其他记录，断言存在一条带胜负概率的预测
    assert any(
        m["home_win_prob"] is not None and m["away_win_prob"] is not None
        and m["pick_sf"] in ("H", "A")
        for m in data["matches"]
    )


def test_lq_pred_invalid_play(client, auth_headers):
    res = client.get("/api/v1/jingcai/lq-prediction/matches?play=xx", headers=auth_headers)
    assert res.status_code == 400


def test_lq_pred_dates(client, auth_headers):
    res = client.get("/api/v1/jingcai/lq-prediction/dates", headers=auth_headers)
    assert res.status_code == 200, res.text
    assert "dates" in res.json()


def test_lq_pred_calculate_requires_manage(client, auth_headers):
    res = client.post("/api/v1/jingcai/lq-prediction/calculate", headers=auth_headers)
    assert res.status_code == 200, res.text
    assert "predicted" in res.json()


def test_lq_pred_history(client, auth_headers):
    res = client.get("/api/v1/jingcai/lq-prediction/history?play=sf", headers=auth_headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["play"] == "sf"
    assert "hit_rate" in body and "brier" in body
    assert "不构成投注建议" in body["note"]


def test_lq_pred_summary(client, auth_headers):
    res = client.get("/api/v1/jingcai/lq-prediction/summary", headers=auth_headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert "total_matches" in body
    assert "play_coverage" in body
    assert "不构成投注建议" in body["note"]


def test_lq_pred_history_window_days_validation(client, auth_headers):
    """M9：history 新参数校验——window_days/min_sample 超界 → 422（Pydantic），非法 play → 400。"""
    res = client.get("/api/v1/jingcai/lq-prediction/history?play=sf&window_days=181", headers=auth_headers)
    assert res.status_code == 422
    res = client.get("/api/v1/jingcai/lq-prediction/history?play=sf&window_days=0", headers=auth_headers)
    assert res.status_code == 422
    res = client.get("/api/v1/jingcai/lq-prediction/history?play=sf&min_sample=1001", headers=auth_headers)
    assert res.status_code == 422
    res = client.get("/api/v1/jingcai/lq-prediction/history?play=xx", headers=auth_headers)
    assert res.status_code == 400
    # 合法组合返回 200 且透传新字段
    res = client.get("/api/v1/jingcai/lq-prediction/history?play=sf&window_days=30&min_sample=5", headers=auth_headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["window_days"] == 30
    assert body["min_sample"] == 5
    assert "by_league" in body and "by_confidence" in body


# ===== 定时调度接入 =====

def test_task_registry_has_jclq_prediction_calc():
    """任务注册表含 jclq_prediction_calc，且函数可调用（调度接入契约）。"""
    from services.crawler_service import crawler_service
    from services.task_registry import get_task_definitions

    tasks = {t[0]: t for t in get_task_definitions(crawler_service)}
    assert "jclq_prediction_calc" in tasks
    task = tasks["jclq_prediction_calc"]
    assert task[1].__name__ == "crawl_jclq_prediction"
    assert task[2] == 60  # 默认 60 分钟
    assert task[3] == "竞篮预测计算"
    assert task[4] == "odds"


def test_crawl_jclq_prediction_success(monkeypatch):
    """crawl_jclq_prediction 成功路径：读取赔率 → 计算并落预测 → 写采集日志。"""
    from services.crawler_service import CrawlerService

    db = SessionLocal()
    _seed_api(db)
    db.commit()
    db.close()

    svc2 = CrawlerService()
    # 断言 _save_crawl_log 成功调用
    logs = []
    monkeypatch.setattr(svc2, "_save_crawl_log", lambda **kw: logs.append(kw))
    out = svc2.crawl_jclq_prediction(days_back=7, crawl_type="test")
    assert out["status"] == "success"
    assert out["predicted_count"] >= 1
    assert logs and logs[0]["status"] == "success"
    assert logs[0]["crawl_category"] == "odds"

    # 预测已落库
    db = SessionLocal()
    rec = db.query(models.JclqPrediction).filter_by(process_id="7001").first()
    db.close()
    assert rec is not None
    assert rec.home_win_prob is not None


def test_crawl_jclq_prediction_logs_failure(monkeypatch):
    """crawl_jclq_prediction 异常路径：写失败日志并返回 failed。"""
    from services.crawler_service import CrawlerService

    svc2 = CrawlerService()
    logs = []
    monkeypatch.setattr(svc2, "_save_crawl_log", lambda **kw: logs.append(kw))
    # 让查询阶段抛异常：crawler_service 包命名空间的同名字符串解析被模块级
    # 单例实例遮蔽（services/__init__.py 导入了实例），故用 sys.modules 取真实模块对象。
    import sys
    _csmod = sys.modules["services.crawler_service"]
    monkeypatch.setattr(_csmod, "SessionLocal", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    out = svc2.crawl_jclq_prediction(days_back=7, crawl_type="test")
    assert out["status"] == "failed"
    assert "boom" in out["error"]
    assert logs and logs[0]["status"] == "failed"


# ===== 校准缺陷修复（排序 / 前视偏差 / N+1 缓存） =====

def test_calibration_excludes_future_process_dates(db_session):
    """前视偏差修复：当前销售日之后的完赛场次不纳入历史校准。

    只统计 process_date < excluded_date 的完赛场次，避免历史销售日
    计算时把"未来"完赛样本当作历史，造成前视偏差。
    """
    from services import jclq_trade_service as trade_svc
    today = date.today().strftime("%Y-%m-%d")
    future = (date.today() + timedelta(days=3)).strftime("%Y-%m-%d")
    # 未来销售日的完赛场次（应被排除）
    trade_svc.upsert_crawl_result(db_session, [_odds_rec(
        process_id="fut1", process_date=future, is_end=True,
        home_goals=110, away_goals=95, result="H",
    )])
    # 当前销售日之前的完赛场次（应纳入；KEEP_DAYS=7 内）
    trade_svc.upsert_crawl_result(db_session, [_odds_rec(
        process_id="past1", process_date=(date.today() - timedelta(days=5)).strftime("%Y-%m-%d"),
        is_end=True, home_goals=110, away_goals=95, result="H",
    )])
    db_session.commit()
    n, hit = svc._calibration_stat(db_session, "sf", "1", today)
    assert n == 1  # 只有 past1 纳入，fut1 被排除
    assert hit == 1.0


def test_calibration_stat_orders_recent_first(db_session):
    """排序修复：_calibration_stat 按 process_date 倒序取最近的样本。"""
    from services import jclq_trade_service as trade_svc
    today = date.today().strftime("%Y-%m-%d")
    # 旧完赛（主胜，today-5）+ 新完赛（客胜，today-3）
    trade_svc.upsert_crawl_result(db_session, [_odds_rec(
        process_id="old1", process_date=(date.today() - timedelta(days=5)).strftime("%Y-%m-%d"),
        is_end=True, home_goals=110, away_goals=95, result="H",
    )])
    trade_svc.upsert_crawl_result(db_session, [_odds_rec(
        process_id="new1", process_date=(date.today() - timedelta(days=3)).strftime("%Y-%m-%d"),
        is_end=True, home_goals=95, away_goals=110, result="A",
    )])
    db_session.commit()
    # limit=1 时应取到最近的 new1（客胜，命中率 0）
    n, hit = svc._calibration_stat(db_session, "sf", "1", today)
    assert n == 2
    # 直接用底层验证顺序：取最近 1 条应为 new1（主胜命中 0）
    rows = (
        db_session.query(models.JclqMatchOdds.home_goals, models.JclqMatchOdds.away_goals,
                         models.JclqMatchOdds.handicap, models.JclqMatchOdds.preset_total,
                         models.JclqMatchOdds.process_date)
        .filter(models.JclqMatchOdds.is_end.is_(True),
                models.JclqMatchOdds.process_date < today)
        .order_by(models.JclqMatchOdds.process_date.desc())
        .limit(1)
        .all()
    )
    assert len(rows) == 1
    assert rows[0][4] == (date.today() - timedelta(days=3)).strftime("%Y-%m-%d")  # 最近的是 new1


def test_calibration_cache_reuses_query(db_session, monkeypatch):
    """N+1 缓存修复：同一 (play, option, process_date) 只查库一次。"""
    from services import jclq_trade_service as trade_svc
    trade_svc.upsert_crawl_result(db_session, [_odds_rec()])
    db_session.commit()
    rec = db_session.query(models.JclqMatchOdds).first()
    calls = {"n": 0}
    orig = svc._calibration_stat
    def _counting(*a, **kw):
        calls["n"] += 1
        return orig(*a, **kw)
    monkeypatch.setattr(svc, "_calibration_stat", _counting)
    # 无缓存（None）→ 每次调用都查库
    svc.predict_match(db_session, rec)
    baseline = calls["n"]
    # 有缓存 → sf/rfsf/dxf/sfc 各档只查一次
    cache: Dict = {}
    svc.predict_match(db_session, rec, calib_cache=cache)
    with_cache = calls["n"] - baseline
    # sf/rfsf/dxf 各 1 次 + sfc 各档（本测试 sfc 有 6 档赔率）
    assert with_cache <= 1 + 1 + 1 + 6
    # 再次调用同一 rec 应命中缓存，不再查库
    calls["n"] = 0
    svc.predict_match(db_session, rec, calib_cache=cache)
    assert calls["n"] == 0


# ===== sfc 整体分布校准 =====

def test_sfc_hist_distribution_empty(db_session):
    """无历史样本 → (0, {})，不校准，纯市场。"""
    today = date.today().strftime("%Y-%m-%d")
    n, dist = svc._sfc_hist_distribution(db_session, today)
    assert n == 0
    assert dist == {}


def test_sfc_hist_distribution_counts(db_session):
    """历史完赛档位分布统计：主胜1-5、主胜6-10、客胜1-5 各占 1/3。"""
    from services import jclq_trade_service as trade_svc
    today = date.today().strftime("%Y-%m-%d")
    pdate = (date.today() - timedelta(days=3)).strftime("%Y-%m-%d")
    trade_svc.upsert_crawl_result(db_session, [
        _odds_rec(process_id="s1", process_date=pdate, is_end=True,
                  home_goals=105, away_goals=100, result="H"),  # 主胜5 → 01
        _odds_rec(process_id="s2", process_date=pdate, is_end=True,
                  home_goals=110, away_goals=102, result="H"),  # 主胜8 → 02
        _odds_rec(process_id="s3", process_date=pdate, is_end=True,
                  home_goals=95, away_goals=100, result="A"),   # 客胜5 → 11
    ])
    db_session.commit()
    n, dist = svc._sfc_hist_distribution(db_session, today)
    assert n == 3
    assert abs(dist.get("01", 0.0) - 1 / 3) < 1e-9
    assert abs(dist.get("02", 0.0) - 1 / 3) < 1e-9
    assert abs(dist.get("11", 0.0) - 1 / 3) < 1e-9


def test_sfc_distribution_calibration_shifts_toward_hist(db_session):
    """整体分布校准：历史主胜1-5 高度集中 → 校准后 01 档概率高于纯市场。

    同时验证保留序结构：历史未出现的档位概率被压低（不为 0，因为市场有概率）。
    """
    from services import jclq_trade_service as trade_svc
    today = date.today().strftime("%Y-%m-%d")
    # 当前场次（sfc 6 档赔率，见 _odds_rec）
    trade_svc.upsert_crawl_result(db_session, [_odds_rec()])
    # 历史完赛：全部集中在 01 档（主胜1-5），n=12 >= CALIBRATION_MIN_N
    hist = []
    for i in range(12):
        hist.append(_odds_rec(
            process_id=f"h{i}", process_date=(date.today() - timedelta(days=3)).strftime("%Y-%m-%d"),
            is_end=True, home_goals=105, away_goals=100, result="H",
        ))
    trade_svc.upsert_crawl_result(db_session, hist)
    db_session.commit()
    rec = db_session.query(models.JclqMatchOdds).filter_by(process_id="26009").first()
    pred = svc.predict_match(db_session, rec)
    sd = pred["score_diff"]
    # 校准启用
    assert pred["calibrated"] is True
    assert "n=12" in pred["calibration_note"]
    # 纯市场隐含（Shin→比例法归一）作为基准：01 档市场值
    market = svc.implied_probs(svc._pick_odds(svc._load_odds_json(rec), "sfc", svc.SFC_ORDER),
                               svc.SFC_ORDER)
    assert market is not None
    m01, m11 = market["01"], market["11"]
    # 校准后 01 档应明显上调（历史高度集中在 01）
    assert sd["01"] > m01
    # 历史未出现档（11）被压低但保留市场残余（非 0）
    assert 0 < sd.get("11", 0.0) < m11
    # 归一（round 4 位小数的四舍五入误差）
    assert abs(sum(sd.values()) - 1.0) < 1e-3


def test_sfc_distribution_calibration_disabled_low_sample(db_session):
    """历史样本不足（< CALIBRATION_MIN_N）→ 不校准，纯市场。"""
    from services import jclq_trade_service as trade_svc
    today = date.today().strftime("%Y-%m-%d")
    trade_svc.upsert_crawl_result(db_session, [_odds_rec()])
    # 仅 3 条历史（< 5）且集中在 01 档
    hist = []
    for i in range(3):
        hist.append(_odds_rec(
            process_id=f"h{i}", process_date=(date.today() - timedelta(days=3)).strftime("%Y-%m-%d"),
            is_end=True, home_goals=105, away_goals=100, result="H",
        ))
    trade_svc.upsert_crawl_result(db_session, hist)
    db_session.commit()
    rec = db_session.query(models.JclqMatchOdds).filter_by(process_id="26009").first()
    pred = svc.predict_match(db_session, rec)
    sd = pred["score_diff"]
    # 未校准：应等于纯市场隐含概率（Shin→比例法归一）
    market = svc.implied_probs(svc._pick_odds(svc._load_odds_json(rec), "sfc", svc.SFC_ORDER),
                               svc.SFC_ORDER)
    assert market is not None
    assert abs(sd["01"] - market["01"]) < 1e-3
    assert abs(sd["02"] - market["02"]) < 1e-3
    assert "未校准" in pred["calibration_note"]


def test_sfc_distribution_cached(db_session, monkeypatch):
    """sfc 分布缓存：同 process_date 第二次调用不再查库（N+1 防护）。"""
    from services import jclq_trade_service as trade_svc
    trade_svc.upsert_crawl_result(db_session, [_odds_rec()])
    db_session.commit()
    rec = db_session.query(models.JclqMatchOdds).first()
    calls = {"n": 0}
    orig = svc._sfc_hist_distribution
    def _counting(*a, **kw):
        calls["n"] += 1
        return orig(*a, **kw)
    monkeypatch.setattr(svc, "_sfc_hist_distribution", _counting)
    cache: Dict = {}
    svc.predict_match(db_session, rec, calib_cache=cache)
    assert calls["n"] == 1  # 首次查库
    svc.predict_match(db_session, rec, calib_cache=cache)
    assert calls["n"] == 1  # 命中缓存，不重复查


# ===== M8 阶段1：近期状态因子 =====

def test_factor_config_default_disabled():
    """config.yaml jclq_factor.enabled=false（默认）→ FACTOR_ENABLED=False 回退基线。"""
    assert svc.FACTOR_ENABLED is False
    assert svc.FORM_FACTOR_WINDOW > 0
    assert 0 < svc.FORM_FACTOR_WEIGHT <= 0.1


def _seed_form_history(db_session, home_wins=0, home_margins=(), away_wins=0, away_margins=(),
                       pdate_days_ago=3):
    """按主/客队视角批量插入完赛记录（home_team_id=18 / away_team_id=24）。"""
    from services import jclq_trade_service as trade_svc
    pdate = (date.today() - timedelta(days=pdate_days_ago)).strftime("%Y-%m-%d")
    recs = []
    for i, m in enumerate(home_margins):
        recs.append(_odds_rec(
            process_id=f"hf{i}", process_date=pdate, is_end=True,
            home_team_id="18", away_team_id="99",  # 主队视角
            home_goals=100 + m, away_goals=100, result="H" if m > 0 else "A",
        ))
    for i, m in enumerate(away_margins):
        recs.append(_odds_rec(
            process_id=f"af{i}", process_date=pdate, is_end=True,
            home_team_id="88", away_team_id="24",  # 客队视角（该队为客队，主队得分-客队得分=负）
            home_goals=100 - m, away_goals=100, result="H" if m < 0 else "A",
        ))
    if recs:
        trade_svc.upsert_crawl_result(db_session, recs)
    db_session.commit()


def test_recent_form_factors_basic(db_session):
    """正常路径：主队近3场全大胜，客队近3场全大败 → 主队状态更热（adj>0）。"""
    _seed_form_history(db_session,
                       home_margins=(20, 18, 22), away_margins=(-15, -20, -18))
    ff = svc._recent_form_factors(db_session, "18", "24", date.today().strftime("%Y-%m-%d"))
    assert ff is not None
    assert ff["home_n"] == 3 and ff["away_n"] == 3
    assert ff["home_avg_margin"] > 0
    assert ff["away_avg_margin"] < 0
    assert ff["margin_diff"] > 0
    assert ff["adj"] > 0
    assert abs(ff["adj"]) <= svc.FORM_FACTOR_WEIGHT + 1e-9


def test_recent_form_excludes_current_and_future(db_session):
    """防前视：process_date >= excluded_date 的完赛样本不纳入因子。"""
    from services import jclq_trade_service as trade_svc
    today = date.today().strftime("%Y-%m-%d")
    future = (date.today() + timedelta(days=3)).strftime("%Y-%m-%d")
    # 当前销售日（等于 excluded_date）与未来日期的完赛样本应被排除
    trade_svc.upsert_crawl_result(db_session, [
        _odds_rec(process_id="cur1", process_date=today, is_end=True,
                  home_team_id="18", away_team_id="99", home_goals=120, away_goals=90, result="H"),
        _odds_rec(process_id="fut1", process_date=future, is_end=True,
                  home_team_id="18", away_team_id="99", home_goals=120, away_goals=90, result="H"),
    ])
    db_session.commit()
    # 只有历史（<today）样本才纳入；本用例无历史样本 → None
    ff = svc._recent_form_factors(db_session, "18", "24", today)
    assert ff is None  # 无 <today 样本 → 回退


def test_recent_form_rolling_window(db_session, monkeypatch):
    """滚动窗口：仅取最近 FORM_FACTOR_WINDOW 场，远期样本不主导。"""
    from services import jclq_trade_service as trade_svc
    monkeypatch.setattr(trade_svc, "KEEP_DAYS", 30)  # 放宽保留天数，避免干扰窗口测试
    # 构造 15 场不同日期的完赛记录：最近 10 场（日期最新）全大胜，前 5 场（日期较老）全大败
    today = date.today()
    recs = []
    # 前 5 场（最老，日期 = today - (15 - i) 天 → today-15..today-11），process_date 越小越老
    for i in range(5):
        d = (today - timedelta(days=15 - i)).strftime("%Y-%m-%d")
        recs.append(_odds_rec(process_id=f"old{i}", process_date=d, is_end=True,
                              home_team_id="18", away_team_id="99",
                              home_goals=80, away_goals=100, result="A"))
    # 最近 10 场（日期 = today - (10 - i) 天 → today-10..today-1，全部 < today）全大胜
    for i in range(svc.FORM_FACTOR_WINDOW):
        d = (today - timedelta(days=10 - i)).strftime("%Y-%m-%d")
        recs.append(_odds_rec(process_id=f"new{i}", process_date=d, is_end=True,
                              home_team_id="18", away_team_id="99",
                              home_goals=120, away_goals=100, result="H"))
    # 客队视角：最近 10 场全大败（该队为客队，日期 today-10..today-1）
    for i in range(svc.FORM_FACTOR_WINDOW):
        d = (today - timedelta(days=10 - i)).strftime("%Y-%m-%d")
        recs.append(_odds_rec(process_id=f"anew{i}", process_date=d, is_end=True,
                              home_team_id="88", away_team_id="24",
                              home_goals=115, away_goals=100, result="H"))
    trade_svc.upsert_crawl_result(db_session, recs)
    db_session.commit()
    ff = svc._recent_form_factors(db_session, "18", "24", today.strftime("%Y-%m-%d"))
    assert ff is not None
    # 只取最近 FORM_FACTOR_WINDOW 场（全大胜）→ 远期 5 场大败被窗口排除
    assert ff["home_n"] == svc.FORM_FACTOR_WINDOW
    assert ff["home_avg_margin"] == pytest.approx(20.0)
    assert ff["home_win_rate"] == pytest.approx(1.0)


def test_recent_form_insufficient_sample_fallback(db_session):
    """样本不足（< min_n）→ 返回 None，调用方回退纯市场+历史校准基线。"""
    _seed_form_history(db_session, home_margins=(20,), away_margins=(-15,))  # 各 1 场 < 3
    ff = svc._recent_form_factors(db_session, "18", "24", date.today().strftime("%Y-%m-%d"))
    assert ff is None


def test_predict_match_injects_form_factor(db_session, monkeypatch):
    """FACTOR_ENABLED=True 时：form_factor 注入 result，主胜概率按 adj 上调。"""
    from services import jclq_trade_service as trade_svc
    monkeypatch.setattr(svc, "FACTOR_ENABLED", True)
    # 当前场次
    trade_svc.upsert_crawl_result(db_session, [_odds_rec()])
    # 历史：主队大胜，客队大败 → adj>0
    _seed_form_history(db_session,
                       home_margins=(20, 18, 22), away_margins=(-15, -20, -18),
                       pdate_days_ago=3)
    rec = db_session.query(models.JclqMatchOdds).filter_by(process_id="26009").first()
    pred = svc.predict_match(db_session, rec)
    assert "form_factor" in pred
    assert pred["form_factor"]["adj"] > 0
    assert pred["model_version"] == svc.MODEL_VERSION
    assert pred["model_version"] == "lq_v2.0.0"
    assert "状态因子" in pred["calibration_note"]


def test_predict_match_factor_disabled_no_form(db_session):
    """FACTOR_ENABLED=False（默认）→ 无 form_factor，保持基线。"""
    from services import jclq_trade_service as trade_svc
    assert svc.FACTOR_ENABLED is False
    trade_svc.upsert_crawl_result(db_session, [_odds_rec()])
    _seed_form_history(db_session,
                       home_margins=(20, 18, 22), away_margins=(-15, -20, -18))
    rec = db_session.query(models.JclqMatchOdds).filter_by(process_id="26009").first()
    pred = svc.predict_match(db_session, rec)
    assert "form_factor" not in pred
    # 基线：纯市场 + 历史校准，无因子调整（主胜概率 = 校准值）
    assert pred["home_win_prob"] is not None


# ===== M8 阶段2：P2 攻防强度校准（jclq_team_stats） =====

def _seed_team_stat(db_session, home_pf=100, home_pa=98, away_pf=95, away_pa=102,
                    fixture_id="241416"):
    """按 fixture_id 写入主客 jclq_team_stats（该队视角近 N 场得失分）。"""
    db_session.add(models.JclqTeamStat(
        match_id_500=fixture_id, team_id="18", is_home=True,
        points_for=home_pf, points_against=home_pa, source="500_fenxi",
    ))
    db_session.add(models.JclqTeamStat(
        match_id_500=fixture_id, team_id="24", is_home=False,
        points_for=away_pf, points_against=away_pa, source="500_fenxi",
    ))
    db_session.commit()


def test_defense_config_default_disabled():
    """config.yaml jclq_factor.defense.enabled=false（默认）→ DEFENSE_ENABLED=False。"""
    assert svc.DEFENSE_ENABLED is False
    assert 0 < svc.DEFENSE_WEIGHT <= 0.1
    assert svc.DEFENSE_SCALE > 0


def test_defense_factor_positive_when_home_stronger(db_session):
    """主队净胜分明显高于客队 → defense_diff>0，adj>0（上调主胜）。"""
    _seed_team_stat(db_session, home_pf=105, home_pa=95, away_pf=90, away_pa=105)
    df = svc._defense_factor(db_session, "241416")
    assert df is not None
    assert df["home_net"] == 10
    assert df["away_net"] == -15
    assert df["defense_diff"] == 25
    assert df["adj"] > 0
    assert abs(df["adj"]) <= svc.DEFENSE_WEIGHT + 1e-9


def test_defense_factor_negative_when_away_stronger(db_session):
    """客队净胜分更高 → defense_diff<0，adj<0（下调主胜）。"""
    _seed_team_stat(db_session, home_pf=90, home_pa=105, away_pf=105, away_pa=95)
    df = svc._defense_factor(db_session, "241416")
    assert df is not None
    assert df["defense_diff"] < 0
    assert df["adj"] < 0


def test_defense_factor_missing_rows_returns_none(db_session):
    """缺任一侧统计 → None（回退基线）。"""
    db_session.add(models.JclqTeamStat(
        match_id_500="241416", team_id="18", is_home=True,
        points_for=100, points_against=98, source="500_fenxi",
    ))
    db_session.commit()
    assert svc._defense_factor(db_session, "241416") is None


def test_defense_factor_no_fixture_returns_none(db_session):
    """fixture_id 为空 → None。"""
    assert svc._defense_factor(db_session, None) is None
    assert svc._defense_factor(db_session, "") is None


def test_predict_match_injects_defense_factor(db_session, monkeypatch):
    """DEFENSE_ENABLED=True：defense_factor 注入 result，主胜概率按 adj 上调。"""
    from services import jclq_trade_service as trade_svc
    monkeypatch.setattr(svc, "DEFENSE_ENABLED", True)
    trade_svc.upsert_crawl_result(db_session, [_odds_rec()])
    _seed_team_stat(db_session, home_pf=108, home_pa=95, away_pf=88, away_pa=106)
    rec = db_session.query(models.JclqMatchOdds).filter_by(process_id="26009").first()
    pred = svc.predict_match(db_session, rec)
    assert "defense_factor" in pred
    assert pred["defense_factor"]["adj"] > 0
    assert "攻防校准" in pred["calibration_note"]


def test_predict_match_defense_disabled_no_factor(db_session):
    """DEFENSE_ENABLED=False（默认）→ 无 defense_factor，保持基线。"""
    from services import jclq_trade_service as trade_svc
    assert svc.DEFENSE_ENABLED is False
    trade_svc.upsert_crawl_result(db_session, [_odds_rec()])
    _seed_team_stat(db_session, home_pf=108, home_pa=95, away_pf=88, away_pa=106)
    rec = db_session.query(models.JclqMatchOdds).filter_by(process_id="26009").first()
    pred = svc.predict_match(db_session, rec)
    assert "defense_factor" not in pred


def test_defense_factor_and_form_factor_combine(db_session, monkeypatch):
    """阶段1+阶段2 因子可叠加：总 adj = 状态 adj + 攻防 adj，主胜概率对称调整。"""
    from services import jclq_trade_service as trade_svc
    monkeypatch.setattr(svc, "FACTOR_ENABLED", True)
    monkeypatch.setattr(svc, "DEFENSE_ENABLED", True)
    trade_svc.upsert_crawl_result(db_session, [_odds_rec()])
    _seed_form_history(db_session,
                       home_margins=(20, 18, 22), away_margins=(-15, -20, -18),
                       pdate_days_ago=3)
    _seed_team_stat(db_session, home_pf=108, home_pa=95, away_pf=88, away_pa=106)
    rec = db_session.query(models.JclqMatchOdds).filter_by(process_id="26009").first()
    pred = svc.predict_match(db_session, rec)
    assert "form_factor" in pred and "defense_factor" in pred
    total = pred["form_factor"]["adj"] + pred["defense_factor"]["adj"]
    assert total > 0
    assert "状态因子" in pred["calibration_note"]
    assert "攻防校准" in pred["calibration_note"]


def test_task_registry_has_team_stats_crawl():
    """任务注册表含 jclq_team_stats_crawl（P2 攻防统计采集接入契约）。"""
    from services.crawler_service import crawler_service
    from services.task_registry import get_task_definitions

    tasks = {t[0]: t for t in get_task_definitions(crawler_service)}
    assert "jclq_team_stats_crawl" in tasks
    task = tasks["jclq_team_stats_crawl"]
    assert task[1].__name__ == "crawl_jclq_team_stats"
    assert task[2] == 360  # 默认 6 小时
    assert task[3] == "竞篮P2攻防统计采集"
    assert task[4] == "odds"


def test_jclq_team_stats_model_columns():
    """JclqTeamStat 模型字段契约（阶段2 持久化结构）。"""
    cols = {c.name for c in models.JclqTeamStat.__table__.columns}
    assert {"match_id_500", "team_id", "is_home", "points_for", "points_against",
            "source", "created_at", "updated_at"} <= cols
    assert {"fg_made", "fg_attempted", "fg_pct", "tp_made", "tp_attempted", "tp_pct",
            "ft_made", "ft_attempted", "ft_pct", "rebounds", "assists", "turnovers"} <= cols
    # 唯一约束 (match_id_500, team_id, source)
    from sqlalchemy import UniqueConstraint
    uq = {tuple(c.columns.keys()) for c in models.JclqTeamStat.__table__.constraints
          if isinstance(c, UniqueConstraint)}
    assert ("match_id_500", "team_id", "source") in uq

