"""RPS（Ranked Probability Score）评测指标测试（P1 项）。

覆盖：手算值 / 接近完美预测趋零 / 顺序惩罚方向 / 空默认 1.0 /
样本加权 / 折合并按 n 加权 / is_better 以 rps 为主指标。

注意：blend_probs 对平局概率有下限平滑（d<=0 时抬到 0.01），
测试分布均取 d>0 的非退化概率以获得精确期望值。
"""

from services.eval_metrics import average_metrics, is_better, score_cache

# 融合权重：仅 ELO 一路（组件缓存即该路概率）
_W = {"elo": 1.0, "poisson": 0.0, "xg": 0.0, "monte_carlo": 0.0, "market": 0.0}


def _cache_item(probs, actual, sw=1.0):
    h, d, a = probs
    return {
        "elo": {"home": h, "draw": d, "away": a},
        "poisson": {"home": 0.0, "draw": 0.0, "away": 0.0},
        "monte_carlo": {"home": 0.0, "draw": 0.0, "away": 0.0},
        "actual": actual,
        "sample_weight": sw,
    }


def test_rps_near_perfect_prediction():
    # (0.98, 0.02, 0.0) vs 主胜：0.5 * ((0.98-1)^2 + (1.0-1)^2) = 0.0002
    m = score_cache([_cache_item((0.98, 0.02, 0.0), "home")], _W)
    assert abs(m["rps"] - 0.0002) < 1e-9
    assert m["rps"] < m["brier"]


def test_rps_hand_computed_value():
    # (0.5, 0.3, 0.2) vs 主胜：0.5 * ((0.5-1)^2 + (0.8-1)^2) = 0.5 * 0.29 = 0.145
    m = score_cache([_cache_item((0.5, 0.3, 0.2), "home")], _W)
    assert abs(m["rps"] - 0.145) < 1e-9


def test_rps_ordering_penalty():
    # 均匀分布 vs 主胜：0.5 * ((2/3)^2 + (1/3)^2) = 5/18
    uniform = score_cache([_cache_item((1 / 3, 1 / 3, 1 / 3), "home")], _W)
    assert abs(uniform["rps"] - 5 / 18) < 1e-9
    # 同为高置信押错方向：押客胜（顺序完全反向）比押平局（离主胜更近）受罚更重
    away_pred = score_cache([_cache_item((0.01, 0.01, 0.98), "home")], _W)
    # 0.5 * ((0.01-1)^2 + (0.02-1)^2) = 0.5 * (0.9801 + 0.9604) = 0.97025
    draw_pred = score_cache([_cache_item((0.01, 0.98, 0.01), "home")], _W)
    # 0.5 * ((0.01-1)^2 + (0.99-1)^2) = 0.5 * (0.9801 + 0.0001) = 0.4901
    assert abs(away_pred["rps"] - 0.97025) < 1e-9
    assert abs(draw_pred["rps"] - 0.4901) < 1e-9
    assert away_pred["rps"] > draw_pred["rps"] > uniform["rps"]


def test_rps_empty_defaults():
    assert score_cache([], _W)["rps"] == 1.0
    assert average_metrics([])["rps"] == 1.0
    # 全部样本权重无效（sw<=0 被跳过）时的哨兵值
    assert score_cache([_cache_item((0.5, 0.3, 0.2), "home", sw=-1.0)], _W)["rps"] == 1.0


def test_rps_sample_weighted_average():
    # (3*0.0002 + 1*0.97025) / 4 = 0.2427125
    m = score_cache(
        [
            _cache_item((0.98, 0.02, 0.0), "home", sw=3.0),
            _cache_item((0.01, 0.01, 0.98), "home", sw=1.0),
        ],
        _W,
    )
    assert abs(m["rps"] - 0.2427125) < 1e-9


def test_average_metrics_rps_weighted_by_n():
    merged = average_metrics(
        [
            {"n": 2, "accuracy": 0.5, "brier": 0.1, "log_loss": 0.5, "rps": 0.2, "ece": 0.05, "weighted_n": 2},
            {"n": 6, "accuracy": 0.5, "brier": 0.1, "log_loss": 0.5, "rps": 0.6, "ece": 0.05, "weighted_n": 6},
        ]
    )
    # (2*0.2 + 6*0.6) / 8 = 0.5
    assert abs(merged["rps"] - 0.5) < 1e-9


def test_is_better_rps_smaller_wins_and_tie_by_accuracy():
    best = {"n": 10, "accuracy": 0.5, "rps": 0.30}
    assert is_better({"n": 10, "accuracy": 0.4, "rps": 0.29}, best, primary="rps")
    assert not is_better({"n": 10, "accuracy": 0.6, "rps": 0.31}, best, primary="rps")
    # 同 RPS 时准确率高者优先
    assert is_better({"n": 10, "accuracy": 0.6, "rps": 0.30}, best, primary="rps")
