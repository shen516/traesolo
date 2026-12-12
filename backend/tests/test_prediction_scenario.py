"""数据场景自适应（Phase A 影子模式 + Phase B 生效）测试。

覆盖：6 场景识别与优先级互斥、apply_scenario_weights 归一/clamp/禁用成员/fallback、
预测落库后 predictions.scenario / predictions.shadow_weights 正确写入。
Phase B：S1/S5 生效场景在融合前实际调整权重（weights_used 记录调整后权重、
weights_base 记录调整前权重防双应用），S0/S2/S3/S4 保持影子不触碰权重。

注：现有 predict 链路每次都会把两队参数灌入 xG 子模型缓存（ensemble.predict
→ _hydrate_xg_from_params），因此落库路径 xg_coverage 恒为 1.0、S3 恒命中；
S1 的 DB 集成断言改由 attach 层（build_match_context 打桩）覆盖。
"""
import json
from datetime import date, time, timedelta

import pytest

from db.models import MatchPrediction
from models.ensemble import EnsembleModel
from services.prediction_scenario import (
    MODEL_KEYS,
    ScenarioTag,
    apply_scenario_weights,
    detect_scenario,
    load_scenario_cfg,
)


def _ctx(**over):
    ctx = {
        "has_market_odds": True,
        "xg_coverage": 0.0,
        "home_history": 30,
        "away_history": 28,
        "league_finished": 50,
        "degraded": False,
        "min_team_history": 10,
        "min_league_samples": 20,
        "xg_coverage_threshold": 0.8,
    }
    ctx.update(over)
    return ctx


def _base_weights(market=0.0):
    return {"elo": 0.30, "poisson": 0.30, "xg": 0.22,
            "monte_carlo": 0.18, "market": market}


# ---------- 场景识别：6 场景 + 优先级互斥 ----------


def test_detect_scenario_s0_low_team_history():
    assert detect_scenario(_ctx(home_history=5)) is ScenarioTag.S0
    assert detect_scenario(_ctx(away_history=2)) is ScenarioTag.S0


def test_detect_scenario_s5_degraded():
    assert detect_scenario(_ctx(degraded=True)) is ScenarioTag.S5


def test_detect_scenario_s4_minor_league():
    assert detect_scenario(_ctx(league_finished=15)) is ScenarioTag.S4


def test_detect_scenario_s3_xg_complete():
    assert detect_scenario(_ctx(xg_coverage=0.9)) is ScenarioTag.S3
    # 低于阈值不命中
    assert detect_scenario(_ctx(xg_coverage=0.5, has_market_odds=False)) is ScenarioTag.S1


def test_detect_scenario_s1_no_odds():
    assert detect_scenario(_ctx(has_market_odds=False)) is ScenarioTag.S1


def test_detect_scenario_s2_default():
    assert detect_scenario(_ctx()) is ScenarioTag.S2


def test_detect_scenario_priority_mutual_exclusive():
    """一场只命中一个主场景：优先级 S0 > S5 > S4 > S3 > S1 > S2。"""
    assert detect_scenario(_ctx(home_history=5, degraded=True, league_finished=5,
                                xg_coverage=0.9, has_market_odds=False)) is ScenarioTag.S0
    assert detect_scenario(_ctx(degraded=True, league_finished=5, xg_coverage=0.9)) is ScenarioTag.S5
    assert detect_scenario(_ctx(league_finished=5, xg_coverage=0.9)) is ScenarioTag.S4
    assert detect_scenario(_ctx(xg_coverage=0.9, has_market_odds=False)) is ScenarioTag.S3
    for tag in detect_scenario(_ctx(home_history=5, degraded=True, xg_coverage=0.9)), \
               detect_scenario(_ctx(league_finished=1, has_market_odds=False)):
        assert isinstance(tag, ScenarioTag)


def test_detect_scenario_threshold_boundary():
    assert detect_scenario(_ctx(home_history=10, min_team_history=10)) is not ScenarioTag.S0
    assert detect_scenario(_ctx(league_finished=20, min_league_samples=20)) is not ScenarioTag.S4
    assert detect_scenario(_ctx(xg_coverage=0.8, xg_coverage_threshold=0.8)) is ScenarioTag.S3


# ---------- apply_scenario_weights：调制 / 过滤 / 归一 / clamp / fallback ----------


S0_CFG = {
    "enabled_models": ["elo", "poisson", "monte_carlo"],
    "weight_modifiers": {"elo": 1.4, "poisson": 0.8, "monte_carlo": 0.8},
    "fallback": {"elo": 0.45, "poisson": 0.35, "monte_carlo": 0.20},
    "weight_bounds": {"monte_carlo": [0.05, 0.28]},
}
S1_CFG = {
    "enabled_models": ["elo", "poisson", "xg", "monte_carlo"],
    "weight_modifiers": {},
    "fallback": {},
    "weight_bounds": {"monte_carlo": [0.05, 0.28]},
}
S3_CFG = {
    "enabled_models": ["elo", "poisson", "xg", "monte_carlo", "market"],
    "weight_modifiers": {"xg": 1.3},
    "fallback": {},
    "weight_bounds": {"monte_carlo": [0.05, 0.28]},
}


def test_apply_filters_disabled_and_renormalizes():
    shadow = apply_scenario_weights(_base_weights(market=0.25), ScenarioTag.S1, S1_CFG)
    assert "market" not in shadow
    assert set(shadow) <= set(S1_CFG["enabled_models"])
    assert sum(shadow.values()) == pytest.approx(1.0)


def test_apply_weight_modifiers_upweights_xg():
    base = _base_weights(market=0.2)
    shadow = apply_scenario_weights(base, ScenarioTag.S3, S3_CFG)
    assert sum(shadow.values()) == pytest.approx(1.0)
    base_ratio = base["xg"] / sum(base.values())
    assert shadow["xg"] > base_ratio


def test_apply_clamps_monte_carlo():
    cfg = dict(S3_CFG)
    cfg["weight_modifiers"] = {"monte_carlo": 5.0}
    shadow = apply_scenario_weights(_base_weights(), ScenarioTag.S3, cfg)
    assert shadow["monte_carlo"] <= 0.28
    assert sum(shadow.values()) == pytest.approx(1.0)


def test_apply_fallback_when_all_disabled():
    cfg = {"enabled_models": [], "weight_modifiers": {},
           "fallback": {"elo": 0.55, "poisson": 0.45}}
    shadow = apply_scenario_weights(_base_weights(), ScenarioTag.S5, cfg)
    assert shadow == {"elo": 0.55, "poisson": 0.45}


def test_apply_fallback_missing_returns_empty():
    cfg = {"enabled_models": [], "weight_modifiers": {}, "fallback": None}
    assert apply_scenario_weights(_base_weights(), ScenarioTag.S5, cfg) == {}


def test_apply_keeps_zero_weight_member():
    """market 权重为 0 时保留键值（clamp 不复活 0 权重成员）。"""
    shadow = apply_scenario_weights(_base_weights(), ScenarioTag.S2, S3_CFG)
    assert shadow.get("market") == pytest.approx(0.0)
    assert sum(shadow.values()) == pytest.approx(1.0)


def test_load_scenario_cfg_supplies_mc_bounds():
    cfg = load_scenario_cfg()
    assert cfg.get("enabled") is True
    from db.database import config as app_config

    ens = app_config.get("ensemble") or {}
    lo = float(ens.get("min_monte_carlo_weight"))
    hi = float(ens.get("max_monte_carlo_weight"))
    for name, sc in (cfg.get("scenarios") or {}).items():
        bounds = sc.get("weight_bounds", {}).get("monte_carlo")
        assert bounds == [lo, hi], name


# ---------- 落库链路（client / admin_token fixture，走真实预测 API） ----------


def _seed_scenario_match(match_id, *, league_id="SCN", home_team_id="SCNH",
                         away_team_id="SCNA", with_odds=True, finished=20):
    """种子：联赛 + 两队 + 未来比赛（可选赔率）+ 指定数量历史完赛。

    finished=20 时两队历史与联赛完赛均越过阈值（S0/S4 不触发）；
    finished=10 时联赛低于 min_league_samples（S4）；finished=0 时两队
    历史为 0（S0）。xG 覆盖在 predict 链路恒为 1.0（S3 兜底命中）。
    """
    from db.database import SessionLocal
    from db.models import League, Match, Team

    today = date.today()
    short = league_id[:4]
    db = SessionLocal()
    try:
        if not db.query(League).filter(League.id == league_id).first():
            db.add(League(id=league_id, name=f"{short}场景联赛", country="测试"))
        for tid, name in ((home_team_id, f"{short}场景主队"), (away_team_id, f"{short}场景客队")):
            if not db.query(Team).filter(Team.id == tid).first():
                db.add(Team(id=tid, short_name="SCN", league_id=league_id, name=name,
                            elo_rating=1500))
        if not db.query(Match).filter(Match.id == match_id).first():
            odds = {"odds_nspf_win": 2.10, "odds_nspf_draw": 3.30, "odds_nspf_lose": 3.40} \
                if with_odds else {}
            db.add(Match(id=match_id, league_id=league_id, home_team_id=home_team_id,
                         away_team_id=away_team_id, match_date=today + timedelta(days=3),
                         match_time=time(20, 0), status="upcoming", **odds))
        existing = db.query(Match).filter(
            Match.league_id == league_id, Match.status == "finished"
        ).count()
        for i in range(finished - existing):
            home = home_team_id if i % 2 == 0 else away_team_id
            away = away_team_id if i % 2 == 0 else home_team_id
            db.add(Match(id=f"{match_id}-H{i:02d}", league_id=league_id, home_team_id=home,
                         away_team_id=away, match_date=today - timedelta(days=7 * (i + 1)),
                         match_time=time(20, 0), status="finished",
                         home_goals=1, away_goals=1, result="D"))
        db.commit()
    finally:
        db.close()


def _latest_prediction_row(match_id):
    from db.database import SessionLocal

    db = SessionLocal()
    try:
        return db.query(MatchPrediction).filter(
            MatchPrediction.match_id == match_id
        ).order_by(MatchPrediction.id.desc()).first()
    finally:
        db.close()


def test_prediction_persists_s3_scenario_and_shadow(client, admin_token):
    """默认种子（xG 覆盖恒完备 + 有赔率）→ S3，影子权重保留五路且 xG 上调。"""
    headers = {"Authorization": f"Bearer {admin_token}"}
    _seed_scenario_match("SCN-M2", with_odds=True)
    res = client.get("/api/v1/matches/SCN-M2/prediction",
                     params={"recalculate": True}, headers=headers)
    assert res.status_code == 200, res.text

    row = _latest_prediction_row("SCN-M2")
    assert row is not None
    assert row.scenario == ScenarioTag.S3.value
    shadow = json.loads(row.shadow_weights)
    assert set(shadow) <= set(MODEL_KEYS)
    assert "market" in shadow
    assert sum(shadow.values()) == pytest.approx(1.0)


def test_prediction_persists_s0_scenario(client, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    _seed_scenario_match("SCN0-M1", league_id="SCN0", home_team_id="SC0H",
                         away_team_id="SC0A", with_odds=True, finished=0)
    res = client.get("/api/v1/matches/SCN0-M1/prediction",
                     params={"recalculate": True}, headers=headers)
    assert res.status_code == 200, res.text

    row = _latest_prediction_row("SCN0-M1")
    assert row.scenario == ScenarioTag.S0.value
    shadow = json.loads(row.shadow_weights)
    assert set(shadow) <= {"elo", "poisson", "monte_carlo"}
    assert sum(shadow.values()) == pytest.approx(1.0)


def test_prediction_persists_s4_scenario(client, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    _seed_scenario_match("SCN4-M1", league_id="SCN4", home_team_id="SC4H",
                         away_team_id="SC4A", with_odds=True, finished=10)
    res = client.get("/api/v1/matches/SCN4-M1/prediction",
                     params={"recalculate": True}, headers=headers)
    assert res.status_code == 200, res.text

    row = _latest_prediction_row("SCN4-M1")
    assert row.scenario == ScenarioTag.S4.value
    shadow = json.loads(row.shadow_weights)
    assert set(shadow) <= set(MODEL_KEYS)
    assert sum(shadow.values()) == pytest.approx(1.0)


def test_prediction_persists_s5_scenario_on_degraded(client, admin_token):
    """S5 生效（Phase B）：采集降级剔除 market/xG 两路，影子以调整前权重为基。"""
    from db.database import SessionLocal
    from db.models import RiskAlert
    from services import PredictionService

    headers = {"Authorization": f"Bearer {admin_token}"}
    _seed_scenario_match("SCN-M5", with_odds=True)
    db = SessionLocal()
    try:
        db.add(RiskAlert(match_id="SCN-M5", match_name="场景主队vs场景客队",
                         type="data_abnormal", level="high",
                         description="采集降级（测试）", is_processed=False))
        db.commit()
    finally:
        db.close()

    res = client.get("/api/v1/matches/SCN-M5/prediction",
                     params={"recalculate": True}, headers=headers)
    assert res.status_code == 200, res.text

    row = _latest_prediction_row("SCN-M5")
    assert row.scenario == ScenarioTag.S5.value
    shadow = json.loads(row.shadow_weights)
    assert set(shadow) <= set(MODEL_KEYS)
    # 剔除语义：market/xG 权重归 0，elo/poisson/mc 重归一
    assert shadow.get("xg", 0) == pytest.approx(0.0, abs=1e-6)
    assert shadow.get("market", 0) == pytest.approx(0.0, abs=1e-6)
    assert shadow["elo"] > 0 and shadow["poisson"] > 0 and shadow["monte_carlo"] > 0
    assert sum(shadow.values()) == pytest.approx(1.0)
    assert shadow["monte_carlo"] <= 0.28
    # 防双应用：影子（按 weights_base 调制一次）== 融合侧调整后权重 weights_used
    meta = PredictionService.meta_dict(row)
    used = ((meta.get("ensemble_probs") or {}).get("weights_used")) or {}
    assert used, "ensemble_probs 应随 meta_json 落库"
    assert (meta.get("ensemble_probs") or {}).get("weights_base"), "S5 生效应记录 weights_base"
    for key, val in shadow.items():
        assert used.get(key) == pytest.approx(val, abs=1e-4), key


def test_prediction_persists_s1_scenario_with_stubbed_context(client, admin_token, monkeypatch):
    """S1 无法经 DB 种子命中（xG 覆盖恒 1.0），打桩 build_match_context 验证落库。"""
    from services import prediction_scenario

    headers = {"Authorization": f"Bearer {admin_token}"}
    _seed_scenario_match("SCN-M1", with_odds=False)

    stub = _ctx(has_market_odds=False, xg_coverage=0.0)
    monkeypatch.setattr(prediction_scenario, "build_match_context", lambda *a, **k: stub)
    res = client.get("/api/v1/matches/SCN-M1/prediction",
                     params={"recalculate": True}, headers=headers)
    assert res.status_code == 200, res.text

    row = _latest_prediction_row("SCN-M1")
    assert row.scenario == ScenarioTag.S1.value
    shadow = json.loads(row.shadow_weights)
    assert "market" not in shadow
    assert set(shadow) <= {"elo", "poisson", "xg", "monte_carlo"}
    assert sum(shadow.values()) == pytest.approx(1.0)


def test_scenario_attach_failure_never_breaks_prediction(client, admin_token, monkeypatch):
    """影子观测异常只吞掉，不影响主预测落库与概率输出。"""
    from services import prediction_scenario

    headers = {"Authorization": f"Bearer {admin_token}"}
    _seed_scenario_match("SCN-M3", with_odds=True)

    def _boom(*args, **kwargs):
        raise RuntimeError("shadow boom")

    monkeypatch.setattr(prediction_scenario, "build_match_context", _boom)
    res = client.get("/api/v1/matches/SCN-M3/prediction",
                     params={"recalculate": True}, headers=headers)
    assert res.status_code == 200, res.text
    row = _latest_prediction_row("SCN-M3")
    assert row is not None
    assert row.scenario is None
    assert row.shadow_weights is None


# ---------- Phase B：S1/S5 生效（融合前实际调整权重） ----------


# 显式五路权重（mc .15 ≤ .28、market .10 ≤ .40，归一后数值不变）
_EFF_WEIGHTS = {"elo": 0.25, "poisson": 0.30, "xg": 0.20,
                "monte_carlo": 0.15, "market": 0.10}
# 固定 xG λ 覆盖 → coverage=1.0，避免 xG 样本不足触发权重并入泊松
_XG_OVERRIDE = {"home": 1.4, "away": 1.1}


def _legacy_predict(ensemble, **extra):
    """无 db 调用（钩子跳过）= 改造前路径基准。"""
    kw = dict(weights=dict(_EFF_WEIGHTS), league_id="EPL",
              simulations=200, seed=7, xg_lambda_override=_XG_OVERRIDE)
    kw.update(extra)
    return ensemble.predict("TA", "TB", **kw)


def _effective_predict(ensemble, monkeypatch, stub_ctx, **extra):
    """打桩 build_match_context 并传 db=object() 触发生效钩子。"""
    from services import prediction_scenario

    monkeypatch.setattr(prediction_scenario, "build_match_context",
                        lambda *a, **k: dict(stub_ctx))
    kw = dict(weights=dict(_EFF_WEIGHTS), league_id="EPL",
              simulations=200, seed=7, xg_lambda_override=_XG_OVERRIDE)
    kw.update(extra)
    return ensemble.predict("TA", "TB", db=object(), **kw)


def test_s1_effective_output_identical_to_legacy(monkeypatch):
    """S1 生效：无赔率场与改造前逐位一致（除 weights_used 不含 market:0 键外）。

    旧数学：market 权重 .10 并入四路重归一（total=.90），融合输出不变；
    S1 路由仅删除 0 值 market 键再归一，四路权重数值与融合概率逐位相同。
    """
    ens = EnsembleModel(config_path=None)
    legacy = _legacy_predict(ens)
    s1 = _effective_predict(ens, monkeypatch, _ctx(has_market_odds=False, xg_coverage=0.0))

    eb, es = legacy["ensemble_probs"], s1["ensemble_probs"]
    assert "weights_base" in es, "S1 生效应记录 weights_base"
    assert "weights_base" not in eb
    total = 0.25 + 0.30 + 0.20 + 0.15
    for key, raw in (("elo", 0.25), ("poisson", 0.30), ("xg", 0.20), ("monte_carlo", 0.15)):
        assert es["weights_used"][key] == pytest.approx(raw / total, abs=1e-3)
        assert es["weights_used"][key] == pytest.approx(eb["weights_used"][key], abs=1e-9)
    assert es["weights_used"].get("market", 0) == 0.0
    # 调整前权重 = 回退重归一后的五键（旧路径 weights_used）
    assert es["weights_base"]["market"] == pytest.approx(0.0, abs=1e-6)
    assert es["weights_base"]["elo"] == pytest.approx(0.25 / total, abs=1e-3)
    # 融合概率/比分/告警与改造前逐位一致
    assert (eb["home_win_prob"], eb["draw_prob"], eb["away_win_prob"]) == \
           (es["home_win_prob"], es["draw_prob"], es["away_win_prob"])
    assert legacy["score_matrix"] == s1["score_matrix"]
    assert legacy["main_score"] == s1["main_score"]
    assert legacy["warnings"] == s1["warnings"]


def test_s5_effective_drops_xg_and_market(monkeypatch):
    """S5 生效：xG 与市场路权重剔除归零，其余三路重归一，融合概率随之改变。"""
    ens = EnsembleModel(config_path=None)
    market_probs = {"home": 0.60, "draw": 0.25, "away": 0.15}
    legacy = _legacy_predict(ens, market_probs=market_probs)
    s5 = _effective_predict(ens, monkeypatch, _ctx(degraded=True), market_probs=market_probs)

    es = s5["ensemble_probs"]
    used = es["weights_used"]
    assert used["xg"] == pytest.approx(0.0, abs=1e-6)
    assert used["market"] == pytest.approx(0.0, abs=1e-6)
    total = 0.25 + 0.30 + 0.15
    assert used["elo"] == pytest.approx(0.25 / total, abs=1e-3)
    assert used["poisson"] == pytest.approx(0.30 / total, abs=1e-3)
    assert used["monte_carlo"] == pytest.approx(0.15 / total, abs=1e-3)
    assert used["monte_carlo"] <= 0.28
    # weights_base 保留调整前五路（含 xG/market），影子对比可复现旧权重
    base = es["weights_base"]
    assert base["xg"] == pytest.approx(0.20, abs=1e-3)
    assert base["market"] == pytest.approx(0.10, abs=1e-3)
    # 概率确实改变（生效有实际语义）
    lb = legacy["ensemble_probs"]
    assert (lb["home_win_prob"], lb["draw_prob"], lb["away_win_prob"]) != \
           (es["home_win_prob"], es["draw_prob"], es["away_win_prob"])
    # 融合值手算：market/xG 权重 0 不参与，等于三路加权
    comps = s5["components"]
    exp_home = (used["elo"] * comps["elo"]["home_win_prob"]
                + used["poisson"] * comps["poisson"]["home_win_prob"]
                + used["monte_carlo"] * comps["monte_carlo"]["home_win_prob"])
    assert es["home_win_prob"] == pytest.approx(exp_home, abs=1e-3)
    exp_draw = (used["elo"] * comps["elo"]["draw_prob"]
                + used["poisson"] * comps["poisson"]["draw_prob"]
                + used["monte_carlo"] * comps["monte_carlo"]["draw_prob"])
    assert es["draw_prob"] == pytest.approx(exp_draw, abs=1e-3)


def test_non_effective_scenario_keeps_weights_untouched(monkeypatch):
    """S3 未生效（Phase B 仅 S1/S5）：权重与概率与无 db 路径完全一致，不记 weights_base。"""
    ens = EnsembleModel(config_path=None)
    market_probs = {"home": 0.60, "draw": 0.25, "away": 0.15}
    legacy = _legacy_predict(ens, market_probs=market_probs)
    s3 = _effective_predict(ens, monkeypatch, _ctx(xg_coverage=0.9), market_probs=market_probs)

    assert "weights_base" not in s3["ensemble_probs"]
    assert s3["ensemble_probs"] == legacy["ensemble_probs"]


def test_predict_without_db_skips_scenario_hook(monkeypatch):
    """db=None（模拟/训练重放路径）不触发场景钩子——模拟预测只读约束天然保持。"""
    from services import prediction_scenario

    calls = []

    def _spy(*args, **kwargs):
        calls.append(1)
        return _ctx()

    monkeypatch.setattr(prediction_scenario, "build_match_context", _spy)
    ens = EnsembleModel(config_path=None)
    ens.predict("TA", "TB", weights=dict(_EFF_WEIGHTS), league_id="EPL",
                simulations=50, seed=7, xg_lambda_override=_XG_OVERRIDE)
    assert not calls


def test_attach_prefers_weights_base_over_weights_used(monkeypatch):
    """生效场景的影子对比以 weights_base（调整前）为基，避免场景调制双应用。"""
    from services import prediction_scenario

    base = {"elo": 0.25, "poisson": 0.30, "xg": 0.20,
            "monte_carlo": 0.15, "market": 0.10}
    cfg = load_scenario_cfg()
    adjusted = apply_scenario_weights(base, ScenarioTag.S3, cfg["scenarios"]["S3"])
    result = {
        "ensemble_probs": {
            "weights_used": adjusted,     # 已按 S3 调制一次（模拟生效链路输出）
            "weights_base": dict(base),   # 调整前权重
        },
        "components": {"market": {"available": True}},
        "xg_coverage": 0.9,
        "league_id": "EPL",
    }
    payload = {}
    stub = _ctx(xg_coverage=0.9)
    monkeypatch.setattr(prediction_scenario, "build_match_context",
                        lambda *a, **k: dict(stub))
    prediction_scenario.attach_shadow_scenario(object(), "TH", "TA", result, payload)

    assert payload["scenario"] == ScenarioTag.S3.value
    # 若误用已调制的 weights_used 为基，xg 会被 1.3 二次放大；
    # 以 weights_base 为基时影子与一次调制结果一致
    assert payload["shadow_weights"]["xg"] == pytest.approx(adjusted["xg"], abs=1e-6)
    assert sum(payload["shadow_weights"].values()) == pytest.approx(1.0)
