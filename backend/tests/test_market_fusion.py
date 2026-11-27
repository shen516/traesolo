"""市场赔率第五路融合（P0-1）测试。

覆盖：
- market_probs_from_match：nspf 优先、handicap=0 时 spf 回退、无赔率返回 None；
- blend_probs：市场分量参与加权；无市场分量时权重重归一（回退四路）；
- _normalize_weights：market 上限截断（超额并入泊松）、开关关闭时置 0；
- match_model_components：有赔率的场次产出 market 分量；
- grid_search_weights：市场信息量大时选出非零 market 权重；
- predict：无市场赔率回退并给出 warning；有市场赔率时 components.market 可用。
"""
from datetime import date

import pytest

from models.ensemble import EnsembleModel
from services.odds_analysis import market_probs_from_match
from services.eval_metrics import blend_probs
from services.train.hyperparam import (
    grid_search_weights,
    match_model_components,
)


class FakeMatch:
    """轻量比赛对象：训练/验证重放字段 + 可选赔率字段。"""

    def __init__(self, id, home_team_id, away_team_id, home_goals, away_goals,
                 league_id="EPL", match_date=None, odds_nspf=None, odds_spf=None,
                 handicap=None):
        self.id = id
        self.home_team_id = home_team_id
        self.away_team_id = away_team_id
        self.home_goals = home_goals
        self.away_goals = away_goals
        self.league_id = league_id
        self.match_date = match_date or date(2026, 1, 1)
        if odds_nspf:
            self.odds_nspf_win, self.odds_nspf_draw, self.odds_nspf_lose = odds_nspf
        if odds_spf:
            self.odds_spf_win, self.odds_spf_draw, self.odds_spf_lose = odds_spf
        if handicap is not None:
            self.handicap = handicap


@pytest.fixture
def ensemble():
    return EnsembleModel(config_path=None)


# ---------- market_probs_from_match ----------

def test_market_probs_from_match_prefers_nspf():
    """nspf（不让球）优先：2.00/3.20/3.80 → 去水归一。"""
    m = FakeMatch(1, "TA", "TB", 1, 0,
                  odds_nspf=(2.00, 3.20, 3.80), odds_spf=(5.00, 3.10, 1.60), handicap=1)
    probs = market_probs_from_match(m)
    assert probs is not None
    # 1/2 + 1/3.2 + 1/3.8 = 0.5 + 0.3125 + 0.263158 ≈ 1.075658（去水保留 4 位小数）
    s = 0.5 + 1 / 3.2 + 1 / 3.8
    assert probs["home"] == pytest.approx(0.5 / s, abs=1e-3)
    assert probs["draw"] == pytest.approx((1 / 3.2) / s, abs=1e-3)
    assert probs["away"] == pytest.approx((1 / 3.8) / s, abs=1e-3)
    assert probs["home"] + probs["draw"] + probs["away"] == pytest.approx(1.0, abs=1e-3)


def test_market_probs_from_match_spf_fallback():
    """nspf 缺失且让球盘口为 0 时退回 spf（等价盘）；盘口非 0 不回退。"""
    m_zero = FakeMatch(2, "TA", "TB", 1, 0,
                       odds_spf=(2.20, 3.10, 3.30), handicap=0)
    probs = market_probs_from_match(m_zero)
    assert probs is not None
    s = 1 / 2.2 + 1 / 3.1 + 1 / 3.3
    assert probs["home"] == pytest.approx((1 / 2.2) / s, abs=1e-3)

    m_hc = FakeMatch(3, "TA", "TB", 1, 0,
                     odds_spf=(5.00, 3.10, 1.60), handicap=1)
    assert market_probs_from_match(m_hc) is None


def test_market_probs_from_match_no_odds():
    m = FakeMatch(4, "TA", "TB", 1, 0)
    assert market_probs_from_match(m) is None


# ---------- blend_probs ----------

def _uniform_comp(home=1 / 3, draw=1 / 3, away=1 / 3):
    p = {"home": home, "draw": draw, "away": away}
    return p


def test_blend_probs_uses_market():
    comps = {
        "elo": _uniform_comp(0.4, 0.3, 0.3),
        "poisson": _uniform_comp(0.4, 0.3, 0.3),
        "xg": _uniform_comp(0.4, 0.3, 0.3),
        "monte_carlo": _uniform_comp(0.4, 0.3, 0.3),
        "xg_coverage": 0.5,
        "market": {"home": 0.6, "draw": 0.28, "away": 0.12},
    }
    weights = {"elo": 0.2, "poisson": 0.2, "xg": 0.2, "monte_carlo": 0.2, "market": 0.2}
    h, d, a = blend_probs(comps, weights)
    assert h == pytest.approx(0.2 * 0.6 + 0.8 * 0.4, rel=1e-6)
    assert d == pytest.approx(0.2 * 0.28 + 0.8 * 0.3, rel=1e-6)
    assert a == pytest.approx(0.2 * 0.12 + 0.8 * 0.3, rel=1e-6)


def test_blend_probs_market_fallback_renormalizes():
    """无市场分量：market 权重置 0，其余四路等比放大。"""
    comps = {
        "elo": _uniform_comp(0.4, 0.3, 0.3),
        "poisson": _uniform_comp(0.4, 0.3, 0.3),
        "xg": _uniform_comp(0.4, 0.3, 0.3),
        "monte_carlo": _uniform_comp(0.4, 0.3, 0.3),
        "xg_coverage": 0.5,
    }
    weights = {"elo": 0.2, "poisson": 0.2, "xg": 0.2, "monte_carlo": 0.2, "market": 0.2}
    h, d, a = blend_probs(comps, weights)
    # 回退后等于纯四路均值
    assert h == pytest.approx(0.4, rel=1e-6)
    assert d == pytest.approx(0.3, rel=1e-6)
    assert a == pytest.approx(0.3, rel=1e-6)


# ---------- _normalize_weights ----------

def test_normalize_weights_market_cap(ensemble):
    """market 超上限截断，超额并入泊松，总和仍为 1。"""
    w = ensemble._normalize_weights(
        {"elo": 0.20, "poisson": 0.20, "xg": 0.05, "monte_carlo": 0.05, "market": 0.50}
    )
    assert w["market"] == pytest.approx(0.40, rel=1e-6)
    assert abs(sum(w.values()) - 1.0) < 1e-6
    # 超额 0.1 并入泊松：0.2 + 0.1 = 0.3
    assert w["poisson"] == pytest.approx(0.30, rel=1e-6)


def test_normalize_weights_market_disabled(ensemble):
    ensemble.market_odds_enabled = False
    w = ensemble._normalize_weights(
        {"elo": 0.3, "poisson": 0.3, "xg": 0.22, "monte_carlo": 0.18, "market": 0.3}
    )
    assert w["market"] == 0.0
    assert abs(sum(w.values()) - 1.0) < 1e-6
    ensemble.market_odds_enabled = True


# ---------- match_model_components ----------

def test_match_model_components_includes_market(ensemble):
    m = FakeMatch(10, "TA", "TB", 2, 1, odds_nspf=(1.80, 3.40, 4.20))
    comps = match_model_components(m, ensemble)
    assert "market" in comps
    assert comps["market"]["home"] > comps["market"]["away"]
    assert comps["market"]["home"] + comps["market"]["draw"] + comps["market"]["away"] == pytest.approx(1.0)


def test_match_model_components_without_market(ensemble):
    m = FakeMatch(11, "TA", "TB", 2, 1)
    comps = match_model_components(m, ensemble)
    assert "market" not in comps


# ---------- grid_search_weights ----------

def _mk_cache_entry(actual, market_probs, match_day):
    """四路给均匀概率，市场路给真值方向 → 市场信息量最大。"""
    uniform = _uniform_comp()
    return {
        "elo": dict(uniform),
        "poisson": dict(uniform),
        "xg": dict(uniform),
        "monte_carlo": dict(uniform),
        "xg_coverage": 0.0,
        "market": dict(market_probs),
        "actual": actual,
        "match_date": match_day,
        "sample_weight": 1.0,
        "league_id": "EPL",
    }


def test_grid_search_weights_picks_market(ensemble):
    """市场路完全指向真值时，最优权重应给 market 非零高权重。"""
    from datetime import timedelta
    base = date(2026, 1, 1)
    cache = []
    for i in range(24):
        if i % 3 == 0:
            cache.append(_mk_cache_entry(
                "home", {"home": 0.85, "draw": 0.10, "away": 0.05}, base + timedelta(days=i)))
        elif i % 3 == 1:
            cache.append(_mk_cache_entry(
                "draw", {"home": 0.10, "draw": 0.80, "away": 0.10}, base + timedelta(days=i)))
        else:
            cache.append(_mk_cache_entry(
                "away", {"home": 0.05, "draw": 0.10, "away": 0.85}, base + timedelta(days=i)))

    best_weights, accuracy, metrics = grid_search_weights(
        cache, [0.1, 0.2, 0.3], ensemble=ensemble,
    )
    assert abs(sum(best_weights.values()) - 1.0) < 1e-6
    assert best_weights["market"] >= 0.30
    assert metrics["n"] == len(cache)
    # 市场真值方向 → 命中率应接近 1
    assert accuracy > 0.9


def test_grid_search_weights_ignores_market_when_absent(ensemble):
    """缓存无 market 分量时仅搜四路（market 恒 0）。"""
    from datetime import timedelta
    base = date(2026, 1, 1)
    uniform = _uniform_comp()
    cache = []
    for i in range(12):
        entry = _mk_cache_entry("home", {"home": 0.6, "draw": 0.2, "away": 0.2},
                                base + timedelta(days=i))
        entry.pop("market")
        entry["elo"] = dict(uniform)
        cache.append(entry)
    best_weights, _, _ = grid_search_weights(cache, [0.2, 0.3], ensemble=ensemble)
    assert best_weights.get("market", 0) == 0.0
    assert abs(sum(best_weights.values()) - 1.0) < 1e-6


# ---------- predict ----------

def test_predict_market_fallback_and_usage(ensemble):
    weights = {"elo": 0.25, "poisson": 0.35, "xg": 0.15, "monte_carlo": 0.10, "market": 0.15}
    # 无市场赔率：回退 + warning
    r_no = ensemble.predict(
        "TA", "TB", weights=weights, league_id="EPL", simulations=200, seed=7,
    )
    assert any("无市场赔率" in w for w in r_no["warnings"])
    assert r_no["components"]["market"]["available"] is False
    assert r_no["ensemble_probs"]["weights_used"].get("market", 0) == 0.0

    # 有市场赔率：分量可用且权重生效
    r_mkt = ensemble.predict(
        "TA", "TB", weights=weights, league_id="EPL", simulations=200, seed=7,
        market_probs={"home": 0.70, "draw": 0.20, "away": 0.10},
    )
    assert r_mkt["components"]["market"]["available"] is True
    assert r_mkt["components"]["market"]["home_win_prob"] == pytest.approx(0.70, abs=1e-4)
    assert r_mkt["ensemble_probs"]["weights_used"].get("market", 0) > 0
    assert not any("无市场赔率" in w for w in r_mkt["warnings"])
    # 强主胜市场概率应拉高融合主胜概率（ensemble_probs 为最终融合值，不受场景切换影响）
    assert r_mkt["ensemble_probs"]["home_win_prob"] > r_no["ensemble_probs"]["home_win_prob"]
