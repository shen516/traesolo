"""Phase C 分场景 walk-forward 离线评估与策略选择（默认权重 vs 场景调制权重）。

设计依据：DOC/2026-12-11 数据场景自适应模型选择方案.md 第四节"自动选优闭环"。
只读离线评估，不改运行期预测路径；结果供 scripts/evaluate_scenario_weights.py
回写 config（effective 开关）或一键回滚。

离线近似说明（与运行期 prediction_scenario 的差异）：
- S5（采集降级）依赖运行期 RiskAlert 未处理告警，历史告警状态离线不可得，
  离线评估中 degraded 恒 False，S5 不会命中（其余五场景正常评估）；
- 队伍/联赛历史样本量：按比赛时间序只用该场之前的缓存条目计数（无前视）；
  缓存条目缺 home_team_id/away_team_id 时队伍历史视为满足门槛（S0 不命中）；
- 防过拟合第三道闸（权重变动 clamp）在评分前执行：场景调制权重先向默认权重
  截断到 ±max_shift 再算 RPS，报告指标即截断后策略的真实表现。
"""

from __future__ import annotations

from datetime import date
from typing import Dict, List, Optional

from services.prediction_scenario import (
    ScenarioTag,
    apply_scenario_weights,
    detect_scenario,
    load_scenario_cfg,
)

# 三道闸门默认参数（保守取值）：
# 闸门1 场景内最小样本：200 场，未达门槛锁定默认策略；
# 闸门2 RPS 相对改善门槛：1%（场景调制需优于默认至少 1% 才 enable）；
# 闸门3 权重变动 clamp：任一成员相对默认变动幅度 ≤±30%（评分前截断）。
MIN_SCENARIO_SAMPLES = 200
MIN_RPS_IMPROVEMENT = 0.01
MAX_WEIGHT_SHIFT = 0.30


def clamp_weight_shift(adjusted: dict, base: dict, max_shift: float = MAX_WEIGHT_SHIFT) -> dict:
    """将 adjusted 各成员相对 base 的变动截断到 ±max_shift，再重归一。

    base 中权重为 0 的成员不复活；adjusted 中权重为 0 的成员（被场景
    故意剔除，如 S5 置 market/xg=0）同样不复活，保持剔除语义。
    截断后总和可能不为 1，最后按截断值重归一（归一可能带来轻微二次漂移，幅度有界）。
    """
    base = {k: float(v or 0) for k, v in (base or {}).items()}
    adjusted = adjusted or {}
    shift = max(0.0, float(max_shift))
    out = {}
    for k, bv in base.items():
        if bv <= 0:
            continue
        av = float(adjusted.get(k, 0.0) or 0.0)
        if av <= 0:
            continue
        lo, hi = bv * (1.0 - shift), bv * (1.0 + shift)
        out[k] = min(hi, max(lo, av))
    total = sum(out.values())
    if total <= 0:
        return dict(base)
    return {k: v / total for k, v in out.items()}


def assign_scenario_tags(cache: List[dict], cfg: Optional[dict] = None) -> List[ScenarioTag]:
    """按时间序为评估缓存条目打场景标签（与 cache 等长、顺序一致）。

    历史计数只累计该场之前的条目，无前视；degraded 恒 False（S5 离线不命中）。
    """
    cfg = cfg if cfg is not None else load_scenario_cfg()
    th = (cfg or {}).get("thresholds") or {}
    min_team = int(th.get("min_team_history") or 10)
    min_league = int(th.get("min_league_samples") or 20)
    xg_th = float(th.get("xg_coverage_threshold") or 0.8)

    tags: List[Optional[ScenarioTag]] = [None] * len(cache)
    team_hist: Dict[str, int] = {}
    league_hist: Dict[str, int] = {}
    ordered = sorted(
        range(len(cache)),
        key=lambda i: cache[i].get("match_date") or date.min,
    )
    for i in ordered:
        comps = cache[i]
        hid, aid = comps.get("home_team_id"), comps.get("away_team_id")
        if hid and aid:
            hh, ah = team_hist.get(str(hid), 0), team_hist.get(str(aid), 0)
        else:
            hh = ah = min_team  # 无队伍 id：视为满足门槛，S0 离线不判
        lid = comps.get("league_id")
        ctx = {
            "has_market_odds": bool(comps.get("market")),
            "xg_coverage": float(comps.get("xg_coverage") or 0),
            "home_history": hh,
            "away_history": ah,
            "league_finished": league_hist.get(lid, 0),
            "degraded": False,  # 历史告警离线不可得，S5 近似不命中
            "min_team_history": min_team,
            "min_league_samples": min_league,
            "xg_coverage_threshold": xg_th,
        }
        tags[i] = detect_scenario(ctx)
        if hid:
            team_hist[str(hid)] = team_hist.get(str(hid), 0) + 1
        if aid:
            team_hist[str(aid)] = team_hist.get(str(aid), 0) + 1
        league_hist[lid] = league_hist.get(lid, 0) + 1
    return [t for t in tags]  # type: ignore[misc]


def evaluate_scenario_weights(
    cache: List[dict],
    default_weights: dict,
    *,
    cfg: Optional[dict] = None,
    max_shift: float = MAX_WEIGHT_SHIFT,
    folds: int = 3,
    calibration_bins: int = 5,
) -> Dict[str, dict]:
    """分场景 walk-forward 评估：默认权重 vs 场景调制（±max_shift 截断后）权重。

    返回 {场景值: {samples, weights, default, scenario}}；空缓存返回 {}。
    """
    from services.eval_metrics import average_metrics, score_cache, walk_forward_slices

    if not cache:
        return {}
    cfg = cfg if cfg is not None else load_scenario_cfg()
    per_all = (cfg or {}).get("scenarios") or {}
    tags = assign_scenario_tags(cache, cfg)

    buckets: Dict[ScenarioTag, List[dict]] = {}
    for comps, tag in zip(cache, tags):
        buckets.setdefault(tag, []).append(comps)

    result: Dict[str, dict] = {}
    for tag, rows in buckets.items():
        per_cfg = per_all.get(tag.value) or {}
        adjusted = apply_scenario_weights(default_weights, tag, per_cfg)
        if not adjusted:
            adjusted = dict(default_weights)
        scen_weights = clamp_weight_shift(adjusted, default_weights, max_shift)
        slices = walk_forward_slices(rows, folds=folds)
        d_metrics = average_metrics(
            [score_cache(s, default_weights, calibration_bins=calibration_bins) for s in slices]
        )
        s_metrics = average_metrics(
            [score_cache(s, scen_weights, calibration_bins=calibration_bins) for s in slices]
        )
        result[tag.value] = {
            "samples": len(rows),
            "weights": scen_weights,
            "default": d_metrics,
            "scenario": s_metrics,
        }
    return result


def select_strategies(
    eval_result: Dict[str, dict],
    *,
    min_samples: int = MIN_SCENARIO_SAMPLES,
    min_improvement: float = MIN_RPS_IMPROVEMENT,
) -> Dict[str, dict]:
    """纯函数：分场景指标 → 每场景决策（三道防过拟合闸门）。

    action: enable（样本足且 RPS 相对改善达标）| keep_shadow（改善不足）| insufficient（样本不足）。
    闸门3（权重变动 clamp）已在 evaluate_scenario_weights 评分前执行，此处不再重复。
    """
    decisions: Dict[str, dict] = {}
    for tag, r in (eval_result or {}).items():
        samples = int(r.get("samples") or 0)
        d_m = r.get("default") or {}
        s_m = r.get("scenario") or {}
        rps_d = float(d_m.get("rps") or 0)
        rps_s = float(s_m.get("rps") or 0)
        delta = (rps_d - rps_s) / rps_d if rps_d > 0 else 0.0
        entry = {
            "samples": samples,
            "rps_default": round(rps_d, 6),
            "rps_scenario": round(rps_s, 6),
            "delta": round(delta, 6),
        }
        if samples < int(min_samples) or int(d_m.get("n") or 0) <= 0:
            decisions[tag] = {
                **entry,
                "action": "insufficient",
                "reason": f"场景内样本 {samples} < 门槛 {min_samples}，锁定默认策略",
            }
        elif delta >= float(min_improvement):
            decisions[tag] = {
                **entry,
                "action": "enable",
                "reason": f"RPS 相对改善 {delta:.2%} ≥ {min_improvement:.0%}",
            }
        else:
            decisions[tag] = {
                **entry,
                "action": "keep_shadow",
                "reason": f"RPS 相对改善 {delta:.2%} 未达 {min_improvement:.0%}，保持影子",
            }
    return decisions
