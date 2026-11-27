"""SLA 违约巡检：各联赛逐场统计覆盖率低于目标时写入风险预警。"""

from __future__ import annotations

import logging
from typing import Dict, List

logger = logging.getLogger(__name__)


def _quality_cfg() -> dict:
    try:
        from services.quality_alert_service import quality_alert_cfg
        return quality_alert_cfg()
    except Exception:
        return {}


def sla_breach_check() -> Dict:
    """定时任务：检查各联赛 SLA 覆盖率，违约时写 RiskAlert（去重 48h）。

    复用 crawler_sla.allocate_for_leagues 获取各联赛覆盖率计划，
    对 sla_met=False 的联赛用 quality_alert_service 的模式写告警。
    """
    from db.database import SessionLocal
    from services.crawler_sla import allocate_for_leagues
    from services.real_team_crawler import get_stats_leagues
    from services.quality_alert_service import _exists_dedup, _insert_alert, alert_key

    cfg = _quality_cfg()
    dedup_hours = int(cfg.get("alert_dedup_hours") or 48)

    league_ids: List[str] = list(get_stats_leagues())
    if not league_ids:
        logger.info("SLA breach check: no leagues configured")
        return {"checked": 0, "breaches": 0, "new_alerts": 0}

    db = SessionLocal()
    try:
        plan = allocate_for_leagues(db, league_ids)
        by_league = plan.get("by_league") or {}

        breaches: List[dict] = []
        new_alerts = 0
        for lid, info in by_league.items():
            if info.get("sla_met", True):
                continue
            coverage = float(info.get("sla_coverage_pct") or 0)
            target = float(info.get("sla_target_pct") or 0)
            gap = round(target - coverage, 1)
            level = "high" if gap >= 10 else "mid"
            key = alert_key("sla_breach", lid)
            if _exists_dedup(db, key, dedup_hours):
                continue
            _insert_alert(db, {
                "match_name": key,
                "level": level,
                "description": (
                    f"{lid} 逐场统计覆盖率 {coverage}% 低于 SLA 目标 {target}%"
                    f"（缺口 {gap}pp，需补 {info.get('sla_demand', 0)} 场）"
                ),
                "recommended_action": (
                    "检查 ESPN 逐场统计源可用性与队名映射，"
                    "必要时在数据质量页修正别名后 backfill"
                ),
            })
            new_alerts += 1
            breaches.append({"league": lid, "coverage": coverage, "target": target, "gap": gap})

        if new_alerts:
            db.commit()
            logger.warning(
                "SLA breach check: %d new alerts (of %d breaches)", new_alerts, len(breaches)
            )
        else:
            logger.info(
                "SLA breach check: %d leagues checked, %d breaches (all deduped)",
                len(by_league),
                len(breaches),
            )

        # 刷新 RiskAlert 开放数 Gauge
        try:
            from services.metrics_service import update_risk_alert_gauge
            update_risk_alert_gauge(db)
        except Exception:
            pass

        return {"checked": len(by_league), "breaches": len(breaches), "new_alerts": new_alerts}
    except Exception as e:
        db.rollback()
        logger.error("SLA breach check failed: %s", e)
        return {"checked": 0, "breaches": 0, "new_alerts": 0, "error": str(e)}
    finally:
        db.close()
