"""Phase D 分场景质量统计与 SLA 降级告警。

数据源：match_predictions（Phase A 已加 scenario 列）join matches（已完赛、有比分）。
概率来源：match_predictions.home_win_prob / draw_prob / away_win_prob（落库最终融合概率）。
RPS 复用 eval_metrics._probs_tuple / _one_hot 同式（r=3 有序三级累积分布差）。

告警：当某场景滚动窗口样本 ≥ min_samples 且场景均值相对全部场景加权均值恶化超过
threshold 时，写 RiskAlert（type=data_abnormal，复用 quality_alert_service 去重机制）。
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# 默认参数（可由 config.yaml ensemble.scenarios.quality 段覆盖）
DEFAULT_WINDOW_DAYS = 30
DEFAULT_MIN_SAMPLES = 20
DEFAULT_DEGRADATION_THRESHOLD = 0.20  # 场景 RPS 相对全局加权均值恶化 ≥20% 触发告警


def _quality_cfg() -> dict:
    """读取 ensemble.scenarios.quality 配置段。"""
    try:
        from services.prediction_scenario import load_scenario_cfg
        cfg = load_scenario_cfg()
        return (cfg or {}).get("quality") or {}
    except Exception:
        return {}


def _rps_single(home_prob: float, draw_prob: float, away_prob: float, actual: str) -> float:
    """单场 RPS（与 eval_metrics.score_cache 同式，r=3）。"""
    h = max(0.0, float(home_prob or 0))
    d = max(0.0, float(draw_prob or 0))
    a = max(0.0, float(away_prob or 0))
    s = h + d + a
    if s <= 0:
        h = d = a = 1 / 3
    else:
        h, d, a = h / s, d / s, a / s
    y_h = 1.0 if actual == "home" else 0.0
    y_d = 1.0 if actual == "draw" else 0.0
    return 0.5 * ((h - y_h) ** 2 + (h + d - y_h - y_d) ** 2)


def _actual_label(home_goals: int, away_goals: int) -> str:
    if home_goals > away_goals:
        return "home"
    if home_goals < away_goals:
        return "away"
    return "draw"


def scenario_quality_stats(
    db,
    *,
    window_days: int = DEFAULT_WINDOW_DAYS,
) -> Dict[str, dict]:
    """分场景质量统计：按 scenario 分组输出样本数、平均 RPS、近 N 天滚动统计。

    返回 {场景值: {samples, avg_rps, recent_samples, recent_avg_rps, recent_window_days}}。
    无数据场景不出现（调用方自行补零）；scenario 为 NULL 的预测归入 "unknown"。
    """
    from db.models import Match, MatchPrediction
    from sqlalchemy import func

    rows = (
        db.query(
            MatchPrediction.scenario,
            MatchPrediction.home_win_prob,
            MatchPrediction.draw_prob,
            MatchPrediction.away_win_prob,
            Match.home_goals,
            Match.away_goals,
            Match.match_date,
        )
        .join(Match, MatchPrediction.match_id == Match.id)
        .filter(
            Match.status == "finished",
            Match.home_goals.isnot(None),
            Match.away_goals.isnot(None),
            MatchPrediction.home_win_prob.isnot(None),
            MatchPrediction.scenario.isnot(None),
        )
        .all()
    )

    today = date.today()
    cutoff = today - timedelta(days=int(window_days or DEFAULT_WINDOW_DAYS))

    buckets: Dict[str, List[Tuple[float, bool]]] = {}
    for scenario, hp, dp, ap, hg, ag, md in rows:
        tag = scenario or "unknown"
        actual = _actual_label(int(hg or 0), int(ag or 0))
        rps = _rps_single(float(hp), float(dp), float(ap), actual)
        is_recent = bool(md and md >= cutoff)
        buckets.setdefault(tag, []).append((rps, is_recent))

    result: Dict[str, dict] = {}
    for tag, items in buckets.items():
        all_rps = [r for r, _ in items]
        recent_rps = [r for r, is_r in items if is_r]
        result[tag] = {
            "samples": len(all_rps),
            "avg_rps": round(sum(all_rps) / len(all_rps), 6) if all_rps else 0.0,
            "recent_samples": len(recent_rps),
            "recent_avg_rps": round(sum(recent_rps) / len(recent_rps), 6) if recent_rps else 0.0,
            "recent_window_days": int(window_days or DEFAULT_WINDOW_DAYS),
        }
    return result


def check_scenario_degradation(db=None) -> Dict:
    """SLA 降级巡检任务体：各场景滚动窗口 RPS 恶化时写 RiskAlert。

    触发条件：场景 recent_samples ≥ min_samples 且场景 recent_avg_rps 相对全局加权
    recent_avg_rps 恶化超过 threshold（相对恶化 = (场景RPS − 全局RPS) / 全局RPS）。
    防重复：复用 quality_alert_service._exists_dedup（同 key 未处理或 dedup 窗口内跳过）。
    db 参数仅供测试注入；默认从 SessionLocal 创建。
    """
    own_session = db is None
    if own_session:
        from db.database import SessionLocal
        db = SessionLocal()

    cfg = _quality_cfg()
    window_days = int(cfg.get("window_days") or DEFAULT_WINDOW_DAYS)
    min_samples = int(cfg.get("min_samples") or DEFAULT_MIN_SAMPLES)
    threshold = float(cfg.get("degradation_threshold") or DEFAULT_DEGRADATION_THRESHOLD)
    dedup_hours = int(cfg.get("alert_dedup_hours") or 48)

    try:
        stats = scenario_quality_stats(db, window_days=window_days)
        if not stats:
            logger.info("Scenario degradation check: no data")
            return {"checked": 0, "alerts": 0}

        # 全局加权 recent_avg_rps（按 recent_samples 加权）
        total_samples = sum(s["recent_samples"] for s in stats.values())
        if total_samples <= 0:
            logger.info("Scenario degradation check: no recent samples")
            return {"checked": len(stats), "alerts": 0}
        global_rps = sum(
            s["recent_avg_rps"] * s["recent_samples"] for s in stats.values()
        ) / total_samples

        from services.quality_alert_service import _exists_dedup, _insert_alert, alert_key

        new_alerts = 0
        for tag, s in stats.items():
            recent_n = int(s["recent_samples"])
            if recent_n < min_samples:
                continue
            scene_rps = float(s["recent_avg_rps"])
            if global_rps <= 0:
                continue
            degradation = (scene_rps - global_rps) / global_rps
            if degradation < threshold:
                continue
            key = alert_key("scenario_degradation", tag)
            if _exists_dedup(db, key, dedup_hours):
                continue
            level = "high" if degradation >= threshold * 2 else "mid"
            _insert_alert(db, {
                "match_name": key,
                "level": level,
                "description": (
                    f"场景 {tag} 近 {window_days} 天 RPS={scene_rps:.4f}，"
                    f"全局加权均值={global_rps:.4f}，恶化 {degradation:.1%}（阈值 {threshold:.0%}）"
                ),
                "recommended_action": (
                    f"检查场景 {tag} 数据质量与权重配置，"
                    "可用 scripts/evaluate_scenario_weights.py 重新评估"
                ),
            })
            new_alerts += 1

        if new_alerts:
            db.commit()
            logger.warning("Scenario degradation check: %d new alerts", new_alerts)
        else:
            logger.info("Scenario degradation check: %d scenarios, no alerts", len(stats))

        try:
            from services.metrics_service import update_risk_alert_gauge
            update_risk_alert_gauge(db)
        except Exception:
            pass

        return {"checked": len(stats), "alerts": new_alerts}
    except Exception as e:
        db.rollback()
        logger.error("Scenario degradation check failed: %s", e)
        return {"checked": 0, "alerts": 0, "error": str(e)}
    finally:
        if own_session:
            db.close()
