"""P3 环境特征入训练回归测试。

训练侧 match_model_components 接入与预测侧 ensemble.predict 相同的环境 λ 修正：
- 泊松 λ 乘环境因子（雨雪/草坪差降低进球期望）；
- xG λ 同乘因子后按泊松重建，coverage 原样保留；
- 无环境数据时因子 1.0，训练行为与接入前一致（walk-forward 路径同口径）。
"""
from datetime import date

import pytest

from models.ensemble import EnsembleModel
from services.train.hyperparam import (
    _env_lambda_factor,
    match_model_components,
    precompute_components_walk_forward,
)


class EnvMatch:
    """带环境字段（weather / pitch_condition / temperature）的轻量比赛对象。"""

    def __init__(self, id, home_team_id, away_team_id, home_goals, away_goals,
                 league_id="EPL", match_date=None, weather=None,
                 pitch_condition=None, temperature=None):
        self.id = id
        self.home_team_id = home_team_id
        self.away_team_id = away_team_id
        self.home_goals = home_goals
        self.away_goals = away_goals
        self.league_id = league_id
        self.match_date = match_date or date(2026, 1, 1)
        self.weather = weather
        self.pitch_condition = pitch_condition
        self.temperature = temperature


@pytest.fixture
def ensemble():
    return EnsembleModel(config_path=None)


def test_env_lambda_factor_table(ensemble):
    """环境因子表与钳制：大雨 0.88；大雨+较差 0.792 钳至 0.80；晴/良好 1.0。"""
    m_rain = EnvMatch(1, "MCI", "MUN", 1, 1, weather="大雨")
    assert _env_lambda_factor(ensemble, m_rain) == pytest.approx(0.88)

    m_storm = EnvMatch(2, "MCI", "MUN", 1, 1, weather="大雨", pitch_condition="较差")
    assert _env_lambda_factor(ensemble, m_storm) == pytest.approx(0.80)

    m_plain = EnvMatch(3, "MCI", "MUN", 1, 1, weather="晴", pitch_condition="良好")
    assert _env_lambda_factor(ensemble, m_plain) == pytest.approx(1.0)


def test_env_lambda_factor_missing_fields(ensemble):
    """无环境字段（getattr 缺省 None）或显式 None → 因子 1.0，训练行为不变。"""
    m_none = EnvMatch(1, "MCI", "MUN", 1, 1)
    assert _env_lambda_factor(ensemble, m_none) == 1.0

    class Bare:
        """完全不定义环境属性的历史比赛对象（walk-forward 测试中的形态）。"""
        id = 9
        league_id = "EPL"
        home_team_id = "MCI"
        away_team_id = "MUN"

    assert _env_lambda_factor(ensemble, Bare()) == 1.0


def test_poisson_lambda_scaled_by_env(ensemble):
    """大雨场 λ×0.88：进球期望整体下降 → 平局概率升、主胜概率降。"""
    m_plain = EnvMatch(1, "MCI", "MUN", 1, 1)
    m_rain = EnvMatch(2, "MCI", "MUN", 1, 1, weather="大雨")
    plain = match_model_components(m_plain, ensemble)
    rain = match_model_components(m_rain, ensemble)
    assert rain["poisson"]["draw"] > plain["poisson"]["draw"]
    assert rain["poisson"]["home"] < plain["poisson"]["home"]


def test_xg_lambda_rebuilt_with_env(monkeypatch, ensemble):
    """xG λ 同乘环境因子后按泊松重建；无环境时 xG 原样、coverage 保留。"""
    fake_xg = {
        "home_win_prob": 0.50, "draw_prob": 0.28, "away_win_prob": 0.22,
        "lambda_home": 2.0, "lambda_away": 1.0, "coverage": 0.55,
    }
    monkeypatch.setattr(ensemble.xg, "predict_prob", lambda *a, **k: dict(fake_xg))

    # 无环境：xG 分量原样返回（不重建）
    plain = match_model_components(EnvMatch(1, "MCI", "MUN", 1, 1), ensemble)
    assert plain["xg"]["home"] == pytest.approx(0.50)
    assert plain["xg_coverage"] == pytest.approx(0.55)

    # 大雨：λ×0.88 后按泊松重建，coverage 原样保留
    rain = match_model_components(
        EnvMatch(2, "MCI", "MUN", 1, 1, weather="大雨"), ensemble
    )
    hp = ensemble.get_hyperparams_for_league("EPL")
    rho = float(hp.get("poisson_rho", 0.0) or 0.0)
    expected = ensemble.poisson.predict(2.0 * 0.88, 1.0 * 0.88, rho=rho)
    assert rain["xg"]["home"] == pytest.approx(expected["home_win_prob"])
    assert rain["xg"]["draw"] == pytest.approx(expected.get("draw_prob", 0.0))
    assert rain["xg_coverage"] == pytest.approx(0.55)
    assert rain["xg"]["home"] != pytest.approx(0.50)


def test_walk_forward_env_same_mechanism(ensemble):
    """walk-forward 路径同样消费环境修正（训练验证口径与预测侧一致）。"""
    t1 = EnvMatch(1, "MCI", "MUN", 2, 1, match_date=date(2026, 1, 1))
    plain_val = EnvMatch(2, "MUN", "MCI", 1, 2, match_date=date(2026, 1, 2))
    rain_val = EnvMatch(3, "MUN", "MCI", 1, 2, match_date=date(2026, 1, 2),
                        weather="大雨")

    plain_caches = precompute_components_walk_forward(
        [t1, plain_val], [plain_val], ensemble, [1.15],
    )
    rain_caches = precompute_components_walk_forward(
        [t1, rain_val], [rain_val], ensemble, [1.15],
    )
    plain_p = plain_caches[0][plain_val.id]["poisson"]
    rain_p = rain_caches[0][rain_val.id]["poisson"]
    assert rain_p["draw"] > plain_p["draw"]
