"""Dixon-Coles 低分修正（P0-2）回归测试。

τ 修正仅作用于 0-0/0-1/1-0/1-1 四格：
τ(0,0)=1−λμρ  τ(0,1)=1+λρ  τ(1,0)=1+μρ  τ(1,1)=1−ρ，其余格 τ=1。
ρ<0 抬升 0-0/1-1（低分平局）、压低 1-0/0-1；修正后重归一；
rho=0 与独立泊松完全一致（向后兼容）。ρ 作为第四超参走
global/league hyperparams 管道，并在 walk-forward 缓存以
(home_advantage, rho) 元组选项接入。
"""
from datetime import date

import numpy as np
import pytest

from models.ensemble import EnsembleModel
from models.poisson_model import PoissonModel
from services.train.hyperparam import precompute_components_walk_forward


class FakeMatch:
    """轻量比赛对象：仅提供训练/验证重放所需字段。"""

    def __init__(self, id, home_team_id, away_team_id, home_goals, away_goals,
                 league_id="EPL", match_date=None):
        self.id = id
        self.home_team_id = home_team_id
        self.away_team_id = away_team_id
        self.home_goals = home_goals
        self.away_goals = away_goals
        self.league_id = league_id
        self.match_date = match_date or date(2026, 1, 1)


@pytest.fixture
def poisson():
    return PoissonModel(max_goals=8)


@pytest.fixture
def ensemble():
    return EnsembleModel(config_path=None)


# ---------- 泊松模型层 ----------

def test_rho_zero_identity(poisson):
    """rho=0 时与独立泊松完全一致（不触发修正与重归一）。"""
    base = poisson.predict_score_matrix(1.4, 1.1)
    zero = poisson.predict_score_matrix(1.4, 1.1, rho=0.0)
    assert np.allclose(base, zero)
    p_base = poisson.predict(1.4, 1.1)
    p_zero = poisson.predict(1.4, 1.1, rho=0.0)
    assert p_base["draw_prob"] == pytest.approx(p_zero["draw_prob"])


def test_tau_four_cells_direction(poisson):
    """ρ<0：0-0/1-1 抬升、1-0/0-1 压低。"""
    lh, la, rho = 1.3, 1.1, -0.10
    base = poisson.predict_score_matrix(lh, la)
    dc = poisson.predict_score_matrix(lh, la, rho=rho)
    assert dc[0, 0] > base[0, 0]
    assert dc[1, 1] > base[1, 1]
    assert dc[1, 0] < base[1, 0]
    assert dc[0, 1] < base[0, 1]


def test_renormalized_no_negative_cells(poisson):
    """修正后重归一：总和为 1，无负概率格。"""
    for lh, la in ((1.3, 1.1), (2.5, 0.4), (8.0, 8.0)):
        dc = poisson.predict_score_matrix(lh, la, rho=-0.15)
        assert (dc >= 0).all()
        assert float(dc.sum()) == pytest.approx(1.0)


def test_marginal_means_approx_preserved(poisson):
    """一阶近似：主客期望进球近似不变（DC 修正不移动边缘均值）。"""
    lh, la, rho = 1.3, 1.1, -0.10
    base = poisson.predict_score_matrix(lh, la)
    dc = poisson.predict_score_matrix(lh, la, rho=rho)
    goals = np.arange(poisson.max_goals)
    base_home = float((base.sum(axis=1) * goals).sum())
    dc_home = float((dc.sum(axis=1) * goals).sum())
    base_away = float((base.sum(axis=0) * goals).sum())
    dc_away = float((dc.sum(axis=0) * goals).sum())
    assert abs(dc_home - base_home) < 0.05
    assert abs(dc_away - base_away) < 0.05


def test_predict_draw_boosted(poisson):
    """ρ<0 提升平局概率，胜平负仍归一。"""
    base = poisson.predict(1.3, 1.1)
    dc = poisson.predict(1.3, 1.1, rho=-0.10)
    assert dc["draw_prob"] > base["draw_prob"]
    assert (
        dc["home_win_prob"] + dc["draw_prob"] + dc["away_win_prob"]
    ) == pytest.approx(1.0, abs=1e-6)


def test_positive_rho_reverses_direction(poisson):
    """ρ>0 反向：0-0/1-1 压低、1-0/0-1 抬升（对称性）。"""
    lh, la, rho = 1.3, 1.1, 0.10
    base = poisson.predict_score_matrix(lh, la)
    dc = poisson.predict_score_matrix(lh, la, rho=rho)
    assert dc[0, 0] < base[0, 0]
    assert dc[1, 1] < base[1, 1]
    assert dc[1, 0] > base[1, 0]
    assert dc[0, 1] > base[0, 1]


# ---------- 超参管道层 ----------

def test_hyperparams_pipeline_contains_rho(ensemble):
    """全局/联赛超参与选项网格均含 poisson_rho（config.yaml 驱动）。"""
    hp = ensemble.get_hyperparams_for_league("EPL")
    assert "poisson_rho" in hp
    assert float(hp["poisson_rho"]) == pytest.approx(0.0)
    opts = ensemble.hyperparam_options.get("poisson_rho") or []
    assert list(opts) == pytest.approx([-0.15, -0.10, -0.05, 0.0])


def test_league_hyperparams_rho_roundtrip(ensemble):
    """set_league_hyperparams → get_hyperparams_for_league 保留 ρ。"""
    ensemble.set_league_hyperparams({"EPL": {"poisson_rho": -0.10}})
    hp = ensemble.get_hyperparams_for_league("EPL")
    assert float(hp["poisson_rho"]) == pytest.approx(-0.10)


def test_ensemble_predict_rho_passthrough(ensemble):
    """predict 显式 poisson_rho 覆盖与 hyperparams_used 回显。"""
    base = ensemble.predict("MCI", "ARS", poisson_rho=0.0, simulations=200, seed=7)
    dc = ensemble.predict("MCI", "ARS", poisson_rho=-0.10, simulations=200, seed=7)
    assert (
        dc["components"]["poisson"]["draw_prob"]
        > base["components"]["poisson"]["draw_prob"]
    )
    assert float(dc["hyperparams_used"]["poisson_rho"]) == pytest.approx(-0.10)
    assert float(base["hyperparams_used"]["poisson_rho"]) == pytest.approx(0.0)


# ---------- walk-forward 缓存层 ----------

def test_wf_cache_tuple_options(ensemble):
    """(ha, rho) 元组选项接入 wf 缓存：ρ 生效且缓存键为选项下标。"""
    t1 = FakeMatch(1, "TA", "TB", 2, 2)
    m1 = FakeMatch(2, "TB", "TA", 1, 1, match_date=date(2026, 1, 2))
    caches = precompute_components_walk_forward(
        [t1, m1], [m1], ensemble, [(1.15, -0.10), (1.15, 0.0)],
    )
    assert set(caches.keys()) == {0, 1}
    dc = caches[0][m1.id]["poisson"]
    off = caches[1][m1.id]["poisson"]
    assert dc["draw"] > off["draw"]
    # ρ 只改泊松路：ELO 分量不受影响
    assert caches[0][m1.id]["elo"] == pytest.approx(
        caches[1][m1.id]["elo"]
    )


def test_wf_cache_float_equals_tuple_zero_rho(ensemble):
    """纯浮点选项与 (ha, 0.0) 元组结果一致（向后兼容）。"""
    t1 = FakeMatch(1, "TA", "TB", 2, 2)
    m1 = FakeMatch(2, "TB", "TA", 1, 1, match_date=date(2026, 1, 2))
    caches = precompute_components_walk_forward(
        [t1, m1], [m1], ensemble, [1.15, (1.15, 0.0)],
    )
    assert set(caches.keys()) == {0, 1}
    assert caches[0][m1.id]["poisson"] == pytest.approx(
        caches[1][m1.id]["poisson"]
    )
