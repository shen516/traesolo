"""Phase C 分场景离线评估与策略选择测试。

覆盖：场景分桶（assign_scenario_tags）、三道闸门选择器（select_strategies）、
权重变动截断（clamp_weight_shift）、config 回写/回滚（临时文件，不触碰真实 config.yaml）。
"""
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.evaluate_scenario_weights import (  # noqa: E402
    apply_decisions,
    rollback_config,
)
from services.scenario_eval import (  # noqa: E402
    assign_scenario_tags,
    clamp_weight_shift,
    evaluate_scenario_weights,
    select_strategies,
)

_CFG = {
    "enabled": True,
    "thresholds": {
        "min_team_history": 2,
        "min_league_samples": 3,
        "xg_coverage_threshold": 0.8,
    },
    "scenarios": {},
}


def _comps(hid, aid, league="L1", xg_coverage=0.5, market=True, day=0):
    p = {"home": 0.5, "draw": 0.25, "away": 0.25}
    entry = {
        "elo": dict(p),
        "poisson": dict(p),
        "xg": dict(p),
        "monte_carlo": dict(p),
        "xg_coverage": xg_coverage,
        "league_id": league,
        "home_team_id": hid,
        "away_team_id": aid,
        "actual": "home",
        "match_date": date(2026, 1, 1) + timedelta(days=day),
        "sample_weight": 1.0,
    }
    if market:
        entry["market"] = dict(p)
    return entry


def _build_history_cache():
    """4 场 L1 历史（T1/T2/T3/T4 各 2 场、联赛 4 场）+ 后续各场景探针场。"""
    cache = [
        _comps("T1", "T2", day=0),   # S0：两队无历史
        _comps("T3", "T4", day=1),   # S0
        _comps("T1", "T2", day=2),   # S0（历史仅 1 < 2）
        _comps("T3", "T4", day=3),   # S0
        _comps("T1", "T2", day=4),   # S2：有赔率、xG 覆盖低
        _comps("T1", "T2", day=5, xg_coverage=0.9),  # S3：xG 完备优先于 S2
        _comps("T1", "T2", day=6, market=False),     # S1：无赔率
        _comps("T1", "T2", league="L2", day=7),      # S4：L2 联赛样本 0 < 3
    ]
    return cache


class TestAssignScenarioTags:
    def test_grouping_by_scenario(self):
        tags = [t.value for t in assign_scenario_tags(_build_history_cache(), _CFG)]
        assert tags == ["S0", "S0", "S0", "S0", "S2", "S3", "S1", "S4"]

    def test_no_team_ids_skips_s0(self):
        cache = [_comps("T1", "T2", day=i) for i in range(5)]
        for c in cache:
            del c["home_team_id"], c["away_team_id"]
        tags = [t.value for t in assign_scenario_tags(cache, _CFG)]
        # 队伍历史视为达标；联赛累计 ≥3 后，有赔率 + xG 低 → S2
        assert tags[-1] == "S2"
        assert "S0" not in tags

    def test_empty_cache(self):
        assert assign_scenario_tags([], _CFG) == []


class TestClampWeightShift:
    def test_clamp_within_bounds(self):
        base = {"elo": 0.25, "poisson": 0.30, "xg": 0.20, "monte_carlo": 0.15, "market": 0.10}
        adjusted = {"elo": 0.40, "poisson": 0.30, "xg": 0.20, "monte_carlo": 0.05, "market": 0.05}
        out = clamp_weight_shift(adjusted, base, max_shift=0.30)
        # 截断后恰好总和 1：elo 上限 .325、mc 下限 .105、market 下限 .07
        assert out == pytest.approx(
            {"elo": 0.325, "poisson": 0.30, "xg": 0.20, "monte_carlo": 0.105, "market": 0.07}
        )

    def test_zero_base_member_not_revived(self):
        base = {"elo": 0.5, "poisson": 0.5, "market": 0.0}
        out = clamp_weight_shift({"elo": 0.4, "poisson": 0.3, "market": 0.3}, base, 0.30)
        assert "market" not in out
        assert sum(out.values()) == pytest.approx(1.0)

    def test_zero_adjusted_member_not_revived(self):
        """adjusted 中被场景剔除（=0）的成员不被 clamp 复活（S5 剔 market/xg）。"""
        base = {"elo": 0.25, "poisson": 0.30, "xg": 0.20, "monte_carlo": 0.15, "market": 0.10}
        adjusted = {"elo": 0.36, "poisson": 0.43, "xg": 0.0, "monte_carlo": 0.21, "market": 0.0}
        out = clamp_weight_shift(adjusted, base, max_shift=0.30)
        assert out.get("market", 0) == 0
        assert out.get("xg", 0) == 0
        assert sum(out.values()) == pytest.approx(1.0)

    def test_empty_adjusted_falls_back_to_base(self):
        base = {"elo": 1.0}
        assert clamp_weight_shift({}, base) == base


class TestSelectStrategies:
    def _eval(self, samples, rps_d, rps_s):
        return {
            "S3": {
                "samples": samples,
                "weights": {},
                "default": {"n": samples, "rps": rps_d},
                "scenario": {"n": samples, "rps": rps_s},
            }
        }

    def test_insufficient_samples(self):
        d = select_strategies(self._eval(150, 0.20, 0.10), min_samples=200)
        assert d["S3"]["action"] == "insufficient"

    def test_improvement_below_threshold_keeps_shadow(self):
        d = select_strategies(self._eval(500, 0.200, 0.199), min_samples=200, min_improvement=0.01)
        assert d["S3"]["action"] == "keep_shadow"

    def test_improvement_meets_threshold_enables(self):
        d = select_strategies(self._eval(500, 0.200, 0.190), min_samples=200, min_improvement=0.01)
        assert d["S3"]["action"] == "enable"
        assert d["S3"]["delta"] == pytest.approx(0.05)

    def test_worse_scenario_keeps_shadow(self):
        d = select_strategies(self._eval(500, 0.200, 0.210), min_samples=200)
        assert d["S3"]["action"] == "keep_shadow"

    def test_zero_rps_default_no_crash(self):
        d = select_strategies(self._eval(500, 0.0, 0.0), min_samples=200)
        assert d["S3"]["action"] == "keep_shadow"


class TestEvaluateScenarioWeights:
    def test_buckets_and_metrics(self):
        cache = _build_history_cache()
        default_w = {"elo": 0.3, "poisson": 0.3, "xg": 0.2, "monte_carlo": 0.2, "market": 0.0}
        cfg = {
            **_CFG,
            "scenarios": {"S3": {"enabled_models": ["elo", "poisson", "xg", "monte_carlo", "market"],
                                  "weight_modifiers": {"xg": 1.3}}},
        }
        result = evaluate_scenario_weights(cache, default_w, cfg=cfg, folds=1)
        assert set(result) == {"S0", "S1", "S2", "S3", "S4"}
        assert result["S0"]["samples"] == 4
        for r in result.values():
            assert r["default"]["n"] == r["samples"]
            assert r["scenario"]["n"] == r["samples"]
            assert 0.0 <= r["scenario"]["rps"] <= 1.0

    def test_empty_cache_returns_empty(self):
        assert evaluate_scenario_weights([], {"elo": 1.0}) == {}


_YAML_SNIPPET = """ensemble:
  scenarios:
    enabled: true
    scenarios:
      S0:
        label: 新队/小样本
        effective: false
      S1:
        label: 无赔率常规场
        effective: true
      S3:
        label: xG 数据完备
        effective: false
other_key: 1
"""


class TestConfigApplyRollback:
    def test_apply_writes_backup_and_effective(self, tmp_path):
        cfg = tmp_path / "config.yaml"
        cfg.write_text(_YAML_SNIPPET, encoding="utf-8")
        decisions = {
            "S3": {"action": "enable"},
            "S1": {"action": "keep_shadow"},  # 已 true，不动
            "S0": {"action": "insufficient"},  # 不动
        }
        backup = apply_decisions(cfg, decisions)
        assert backup.exists()
        assert backup.read_text(encoding="utf-8") == _YAML_SNIPPET

        text = cfg.read_text(encoding="utf-8")
        assert "      S3:\n        label: xG 数据完备\n        effective: true" in text
        # 非 enable 场景保持原值
        assert "      S0:\n        label: 新队/小样本\n        effective: false" in text
        assert "      S1:\n        label: 无赔率常规场\n        effective: true" in text
        assert "other_key: 1" in text

    def test_rollback_restores_latest_backup(self, tmp_path):
        cfg = tmp_path / "config.yaml"
        cfg.write_text(_YAML_SNIPPET, encoding="utf-8")
        apply_decisions(cfg, {"S3": {"action": "enable"}})
        assert "effective: false" not in cfg.read_text(encoding="utf-8").split("      S3:")[1].split("\n")[2]

        restored = rollback_config(cfg)
        assert restored is not None
        assert restored.name.startswith("config.yaml.bak-")
        assert cfg.read_text(encoding="utf-8") == _YAML_SNIPPET

    def test_rollback_without_backup(self, tmp_path, capsys):
        cfg = tmp_path / "config.yaml"
        cfg.write_text(_YAML_SNIPPET, encoding="utf-8")
        assert rollback_config(cfg) is None
