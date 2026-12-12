"""数据场景自适应（Phase A 影子模式）：场景识别 + 影子权重对比。

设计依据：DOC/2026-12-11 数据场景自适应模型选择方案.md。
Phase A 只落库 predictions.scenario / predictions.shadow_weights，
不参与真实融合权重与概率输出（零行为变化）；
分场景生效（Phase B/C）前需用影子对比数据回测验证。

Phase A 近似说明（拿到真实信号前的替代判据）：
- S0 历史样本：两队历史完赛场次（matches 表 count，不分联赛）；
- S4 联赛样本：该联赛完赛场次（DB 实时 count，而非训练期 sample_n）；
- S5 采集降级：本场存在未处理的 data_abnormal 风险告警
  （真实 SLA 失败/数据超龄新鲜度信号待 Phase D 接入）；
- S3 双源命中：以 xg_coverage 覆盖率阈值近似（覆盖度由 ESPN/500 采集来源决定）。
"""

from __future__ import annotations

import logging
from enum import Enum
from typing import Optional

from sqlalchemy import func, or_

logger = logging.getLogger(__name__)

MODEL_KEYS = ("elo", "poisson", "xg", "monte_carlo", "market")


class ScenarioTag(str, Enum):
    """数据场景标签：一场比赛只命中一个主场景（优先级 S0 > S5 > S4 > S3 > S1 > S2）。"""

    S0 = "S0"  # 新队/小样本
    S1 = "S1"  # 无赔率常规场
    S2 = "S2"  # 有赔率常规场
    S3 = "S3"  # xG 数据完备
    S4 = "S4"  # 小联赛低样本
    S5 = "S5"  # 采集降级


SCENARIO_LABELS = {
    ScenarioTag.S0: "新队/小样本",
    ScenarioTag.S1: "无赔率常规场",
    ScenarioTag.S2: "有赔率常规场",
    ScenarioTag.S3: "xG 数据完备",
    ScenarioTag.S4: "小联赛低样本",
    ScenarioTag.S5: "采集降级",
}


def load_scenario_cfg() -> dict:
    """读取 ensemble.scenarios 配置（enabled / thresholds / per-scenario dict）。

    每个场景缺省补 monte_carlo clamp 上下限（复用 ensemble 段
    max/min_monte_carlo_weight 钳制先例）；场景显式配置 weight_bounds 时以场景为准。
    """
    try:
        from db.database import config as app_config

        ens = (app_config or {}).get("ensemble") or {}
        raw = ens.get("scenarios") or {}
    except Exception:
        return {}
    if not isinstance(raw, dict):
        return {}

    mc_max = float(ens.get("max_monte_carlo_weight") or 0.28)
    mc_min = float(ens.get("min_monte_carlo_weight") or 0.05)
    per_cfg = raw.get("scenarios")
    if isinstance(per_cfg, dict):
        for sc in per_cfg.values():
            if isinstance(sc, dict) and "weight_bounds" not in sc:
                sc["weight_bounds"] = {"monte_carlo": [mc_min, mc_max]}
    return raw


def scenario_enabled(cfg: Optional[dict] = None) -> bool:
    raw = cfg if cfg is not None else load_scenario_cfg()
    return bool((raw or {}).get("enabled", False))


def build_match_context(
    db,
    home_team_id: str,
    away_team_id: str,
    result: dict,
    *,
    match_id: Optional[str] = None,
) -> dict:
    """组装 detect_scenario 所需信号（DB 查询 + 预测 result 上下文）。"""
    from db.models import Match, RiskAlert

    cfg = load_scenario_cfg()
    thresholds = cfg.get("thresholds") or {}

    def _team_history(team_id: str) -> int:
        return int(
            db.query(func.count(Match.id))
            .filter(
                or_(Match.home_team_id == team_id, Match.away_team_id == team_id),
                Match.status == "finished",
            )
            .scalar()
            or 0
        )

    league_id = result.get("league_id")
    league_finished = 0
    if league_id:
        league_finished = int(
            db.query(func.count(Match.id))
            .filter(Match.league_id == league_id, Match.status == "finished")
            .scalar()
            or 0
        )

    # Phase A 近似：本场存在未处理 data_abnormal 告警即视为采集降级
    degraded = False
    if match_id:
        degraded = (
            db.query(RiskAlert.id)
            .filter(
                RiskAlert.match_id == match_id,
                RiskAlert.type == "data_abnormal",
                RiskAlert.is_processed == False,  # noqa: E712
            )
            .first()
            is not None
        )

    market_available = bool(
        ((result.get("components") or {}).get("market") or {}).get("available")
    )
    return {
        "has_market_odds": market_available,
        "xg_coverage": float(result.get("xg_coverage") or 0),
        "home_history": _team_history(home_team_id),
        "away_history": _team_history(away_team_id),
        "league_finished": league_finished,
        "degraded": degraded,
        "min_team_history": int(thresholds.get("min_team_history") or 10),
        "min_league_samples": int(thresholds.get("min_league_samples") or 20),
        "xg_coverage_threshold": float(thresholds.get("xg_coverage_threshold") or 0.8),
    }


def detect_scenario(match_context: dict) -> ScenarioTag:
    """纯函数：按优先级 S0 > S5 > S4 > S3 > S1 > S2 返回唯一主场景。"""
    ctx = match_context or {}
    min_team = int(ctx.get("min_team_history") or 10)
    if min(int(ctx.get("home_history") or 0), int(ctx.get("away_history") or 0)) < min_team:
        return ScenarioTag.S0
    if ctx.get("degraded"):
        return ScenarioTag.S5
    if int(ctx.get("league_finished") or 0) < int(ctx.get("min_league_samples") or 20):
        return ScenarioTag.S4
    if float(ctx.get("xg_coverage") or 0) >= float(ctx.get("xg_coverage_threshold") or 0.8):
        return ScenarioTag.S3
    if not ctx.get("has_market_odds"):
        return ScenarioTag.S1
    return ScenarioTag.S2


def _clamp_and_renormalize(weights: dict, bounds: dict) -> dict:
    """water-filling 钳制：越界成员固定到界值，剩余质量按原比例重分给自由成员。

    相比"clamp 后简单重归一"，保证所有成员都在界内且总和为 1。
    """
    parsed = {}
    for key, span in (bounds or {}).items():
        if key not in weights:
            continue
        try:
            lo, hi = float(span[0]), float(span[1])
        except (TypeError, ValueError, IndexError):
            continue
        if lo <= hi:
            parsed[key] = (lo, hi)
    if not parsed:
        return weights

    fixed = {}
    free = dict(weights)
    result = dict(weights)
    for _ in range(len(weights) + 1):
        fixed_mass = sum(fixed.values())
        total_free = sum(free.values())
        if total_free <= 0:
            break
        share = (1.0 - fixed_mass) / total_free
        if share < 0:
            break
        result = {k: (fixed[k] if k in fixed else free[k] * share) for k in weights}
        overflow = {}
        for k in free:
            if k in parsed:
                lo, hi = parsed[k]
                if result[k] > hi:
                    overflow[k] = hi
                elif result[k] < lo:
                    overflow[k] = lo
        if not overflow:
            break
        for k, v in overflow.items():
            fixed[k] = v
            free.pop(k)
    return result


def _normalize(weights: dict) -> dict:
    total = sum(float(v) for v in weights.values())
    if total <= 0:
        return {}
    return {k: float(v) / total for k, v in weights.items()}


def apply_scenario_weights(
    base_weights: dict,
    scenario_tag: ScenarioTag,
    scenario_cfg: dict,
) -> dict:
    """纯函数：base_weights → 乘性调制 → 过滤 enabled_models → 重归一 → clamp → 重归一。

    返回影子权重 dict（仅用于落库对比，Phase A 不参与真实融合）。
    过滤后无有效成员时回退 scenario_cfg["fallback"]，仍无则原样返回 base_weights。
    """
    cfg = scenario_cfg or {}
    weights = {k: float(v or 0) for k, v in (base_weights or {}).items() if k in MODEL_KEYS}

    for key, factor in (cfg.get("weight_modifiers") or {}).items():
        if key in weights and weights[key] > 0:
            weights[key] = weights[key] * float(factor)

    enabled = cfg.get("enabled_models")
    if enabled is not None:  # 空列表视为全部禁用（走 fallback）
        allowed = set(enabled)
        weights = {k: v for k, v in weights.items() if k in allowed}

    weights = _normalize(weights)
    if not weights:
        fallback = cfg.get("fallback")
        if fallback:
            return {k: float(v) for k, v in fallback.items() if k in MODEL_KEYS}
        return {}  # 全部禁用且无回退：该场景无影子权重可比

    weights = _clamp_and_renormalize(weights, cfg.get("weight_bounds") or {})
    weights = _normalize(weights)
    if not weights:
        fallback = cfg.get("fallback")
        if fallback:
            return {k: float(v) for k, v in fallback.items() if k in MODEL_KEYS}
    return weights


def attach_shadow_scenario(
    db,
    home_team_id: str,
    away_team_id: str,
    result: dict,
    payload: dict,
    *,
    match_id: Optional[str] = None,
) -> None:
    """预测落库前附加 scenario / shadow_weights（Phase A 影子，只记录不生效）。

    任何失败只记日志，绝不影响主预测路径的落库与概率输出。
    """
    try:
        cfg = load_scenario_cfg()
        if not scenario_enabled(cfg):
            return
        ctx = build_match_context(
            db, home_team_id, away_team_id, result, match_id=match_id
        )
        tag = detect_scenario(ctx)
        per_cfg = (cfg.get("scenarios") or {}).get(tag.value) or {}
        # Phase B：场景生效时 predict 已按场景调整过 weights_used，
        # 影子 base 优先取调整前的 weights_base，避免场景调制双应用；
        # 未生效场景（无 weights_base）回退 weights_used，行为同 Phase A。
        ens_probs = result.get("ensemble_probs") or {}
        base_weights = ens_probs.get("weights_base") or ens_probs.get("weights_used") or {}
        shadow = apply_scenario_weights(base_weights, tag, per_cfg)
        payload["scenario"] = tag.value
        payload["shadow_weights"] = shadow
    except Exception as e:
        logger.warning("shadow scenario attach failed: %s", e)
