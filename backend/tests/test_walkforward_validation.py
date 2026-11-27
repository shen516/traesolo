"""Walk-forward 验证前视偏差修复回归测试。

旧实现的两类前视：
1. ELO：全量重放后用终盘评级给验证场评分（验证场自身结果污染评级）；
2. 融合分量：用全量聚合的攻防力/xG 参数预测验证场（验证场自身进球/射门已入参）。

修复语义：
- replay_elo_scored：验证场"先预测（折前评级）、后更新"；
- precompute_components_walk_forward：单次时序遍历 + 增量状态，
  验证场分量仅依赖该场之前样本形成的状态。
"""
from datetime import date

import pytest

from models.ensemble import EnsembleModel
from services.train.executor import (
    replay_elo_scored,
    score_elo_predictions,
    simulate_elo_ratings,
)
from services.train.hyperparam import (
    grid_search_weights,
    precompute_components_walk_forward,
)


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
def ensemble():
    return EnsembleModel(config_path=None)


def test_replay_elo_scored_no_lookahead(ensemble):
    """ELO 验证场用折前评级评分：泄漏版判对、无前视版判错。

    构造：TA 先 3-0 大胜 TB，验证场 TA 0-10 惨败 TB。
    用大 K（200）+ ha=0 放大单场评级摆动，保证对照方向确定：
    - 泄漏（旧路径）：0-10 已进入终盘评级 → 预测 away → 判对；
    - 无前视（新路径）：评分时 TB 仍是弱队 → 预测 home → 判错。
    """
    m1 = FakeMatch(1, "TA", "TB", 3, 0, match_date=date(2026, 1, 1))
    m2 = FakeMatch(2, "TA", "TB", 0, 10, match_date=date(2026, 1, 2))
    matches = [m1, m2]

    # 旧路径（泄漏对照）：全量重放后用终盘评级评分
    final_ratings = simulate_elo_ratings(
        matches, ensemble, {}, {}, default_k=200.0, default_ha=0.0,
    )
    leaky_acc = score_elo_predictions([m2], final_ratings, ensemble, {}, default_ha=0.0)
    assert leaky_acc == 1.0

    # 新路径：验证场先预测后更新 → 折前评级仍偏 TA → 判错
    ratings, clean_acc = replay_elo_scored(
        matches, ensemble, {}, {},
        default_k=200.0, default_ha=0.0, val_ids={m2.id},
    )
    assert clean_acc == 0.0
    # 重放仍完整吸收所有场次（warm-start 语义保留）
    assert ratings == pytest.approx(final_ratings)


def test_replay_elo_scored_cold_start(ensemble):
    """重放初值取 initial_rating，不读可能被上轮训练污染的终盘评级。"""
    m1 = FakeMatch(1, "TA", "TB", 1, 0, match_date=date(2026, 1, 1))
    # 模拟上一轮训练把终盘评级写入 ensemble.elo.ratings（含验证场信息）
    ensemble.elo.ratings["TA"] = 2600
    ensemble.elo.ratings["TB"] = 1200
    ratings, _ = replay_elo_scored(
        [m1], ensemble, {}, {},
        default_k=32.0, default_ha=0.0, val_ids=set(),
    )
    # 冷启动：初值为 initial_rating，一场 1-0 小胜（k=32、ha=0）
    # → 期望 0.5、实际 1.0、摆幅 32*1.25*0.5=20，恰好 TA=1520 / TB=1480
    assert ratings["TA"] == pytest.approx(1520.0)
    assert ratings["TB"] == pytest.approx(1480.0)


def test_walk_forward_poisson_excludes_self(ensemble):
    """验证场泊松/ELO 分量只依赖折前状态（自身 0-9 不进入参数）。"""
    m1 = FakeMatch(1, "TA", "TB", 5, 0, match_date=date(2026, 1, 1))
    m2 = FakeMatch(2, "TA", "TB", 0, 9, match_date=date(2026, 1, 2))
    caches = precompute_components_walk_forward([m1, m2], [m2], ensemble, [1.15])
    comps = caches[0][m2.id]
    # 折前状态：TA attack 1.5 / TB attack 0.5（m1 的大胜）→ 应偏 home；
    # 若泄漏（0-9 已入参），λ 会强烈偏 away。
    assert comps["poisson"]["home"] > comps["poisson"]["away"]
    # 折前评级：TA 1528 > TB 1472 → ELO 也偏 home
    assert comps["elo"]["home"] > comps["elo"]["away"]


def test_walk_forward_cache_structure(ensemble):
    """wf 缓存结构与 precompute_components 条目同构，可被网格搜索消费。"""
    t1 = FakeMatch(1, "TA", "TB", 2, 2, match_date=date(2026, 1, 1))
    m1 = FakeMatch(2, "TB", "TA", 1, 1, match_date=date(2026, 1, 2))
    m2 = FakeMatch(3, "TB", "TA", 0, 3, match_date=date(2026, 1, 3))
    caches = precompute_components_walk_forward(
        [t1, m1, m2], [m1, m2], ensemble, [1.15, 1.35],
    )

    assert set(caches.keys()) == {0, 1}
    for opt in (0, 1):
        assert set(caches[opt].keys()) == {m1.id, m2.id}
        for comps in caches[opt].values():
            assert {"elo", "poisson", "xg", "monte_carlo", "xg_coverage",
                    "league_id", "actual", "match_date", "sample_weight"}.issubset(comps)
            # 衰减权重：ref_date=最后一场，历史场 < 1
            assert 0 < comps["sample_weight"] <= 1.0
    assert caches[0][m1.id]["actual"] == "draw"
    assert caches[0][m2.id]["actual"] == "away"
    # 不同泊松主场系数 → 分量概率不同
    assert abs(
        caches[0][m1.id]["poisson"]["home"] - caches[1][m1.id]["poisson"]["home"]
    ) > 1e-9


def test_grid_search_weights_consumes_wf_cache(ensemble):
    """grid_search_weights 直接消费 wf 缓存条目（小样本回退单折）。"""
    t1 = FakeMatch(1, "TA", "TB", 2, 2, match_date=date(2026, 1, 1))
    m1 = FakeMatch(2, "TB", "TA", 1, 1, match_date=date(2026, 1, 2))
    m2 = FakeMatch(3, "TB", "TA", 0, 3, match_date=date(2026, 1, 3))
    caches = precompute_components_walk_forward([t1, m1, m2], [m1, m2], ensemble, [1.15])
    cache = [caches[0][m1.id], caches[0][m2.id]]

    best_weights, accuracy, metrics = grid_search_weights(
        cache, [0.2, 0.3, 0.35], ensemble=ensemble,
    )
    assert abs(sum(best_weights.values()) - 1.0) < 1e-6
    assert 0.0 <= accuracy <= 1.0
    assert metrics["n"] == len(cache)
    assert metrics["folds"] >= 1
    assert metrics["primary_metric"]
