"""P2 可观测性：慢 SQL 指标 / 队列深度 / SLA 违约巡检 / RiskAlert Gauge。"""
import pytest

from services.metrics_service import (
    SLOW_QUERY_THRESHOLD,
    metrics_payload,
    record_db_query,
    RISK_ALERTS_OPEN,
    update_risk_alert_gauge,
)


# ---- record_db_query ----

def test_record_db_query_fast():
    """低于阈值不计慢查询。"""
    was_slow = record_db_query(0.001)
    assert was_slow is False


def test_record_db_query_slow():
    """超过阈值计慢查询。"""
    was_slow = record_db_query(SLOW_QUERY_THRESHOLD + 0.1)
    assert was_slow is True


# ---- metrics /metrics 输出包含新指标 ----

def test_metrics_has_risk_alert_gauge():
    payload = metrics_payload().decode()
    assert "traesolo_risk_alerts_open" in payload


def test_metrics_has_slow_sql_metrics():
    payload = metrics_payload().decode()
    assert "traesolo_db_slow_queries_total" in payload
    assert "traesolo_db_query_duration_seconds" in payload


def test_metrics_endpoint_accessible(client, admin_token):
    """/metrics 端点可访问且包含新指标。"""
    res = client.get("/metrics", headers={"Authorization": f"Bearer {admin_token}"})
    assert res.status_code == 200
    body = res.text
    assert "traesolo_risk_alerts_open" in body
    assert "traesolo_db_slow_queries_total" in body


# ---- job_queue.status() ----

def test_job_queue_status_has_queue_depth():
    from services.job_queue import status

    info = status()
    assert "queue_depth" in info
    assert "pending_jobs" in info
    assert isinstance(info["pending_jobs"], int)


# ---- sla_breach_check 注册 ----

def test_sla_breach_task_registered():
    from services.task_registry import get_system_task_definitions

    task_ids = [t[0] for t in get_system_task_definitions()]
    assert "sla_breach_check" in task_ids


# ---- update_risk_alert_gauge ----

def test_update_risk_alert_gauge():
    from db.database import SessionLocal
    from db.models import RiskAlert

    db = SessionLocal()
    try:
        # 清理可能残留的同名测试告警
        db.query(RiskAlert).filter(
            RiskAlert.match_name == "quality:sla_breach:TESTL"
        ).delete(synchronize_session=False)
        db.commit()

        alert = RiskAlert(
            match_id=None,
            match_name="quality:sla_breach:TESTL",
            type="data_abnormal",
            level="mid",
            description="test gauge",
            recommended_action="test",
            is_processed=False,
        )
        db.add(alert)
        db.commit()

        update_risk_alert_gauge(db)
        payload = metrics_payload().decode()
        assert "traesolo_risk_alerts_open" in payload
    finally:
        db.query(RiskAlert).filter(
            RiskAlert.match_name == "quality:sla_breach:TESTL"
        ).delete(synchronize_session=False)
        db.commit()
        db.close()


# ---- sla_breach_check 去重 ----

def test_sla_breach_check_dedup(monkeypatch):
    """SLA 违约巡检：第一次写告警，第二次去重不写。"""
    import services.crawler_sla
    import services.real_team_crawler

    monkeypatch.setattr(
        services.real_team_crawler, "get_stats_leagues", lambda: ("TESTL",)
    )

    fake_plan = {
        "by_league": {
            "TESTL": {
                "sla_met": False,
                "sla_coverage_pct": 80.0,
                "sla_target_pct": 99.5,
                "sla_demand": 5,
                "sla_eligible": 10,
                "sla_limit": 20,
            }
        }
    }
    monkeypatch.setattr(
        services.crawler_sla, "allocate_for_leagues", lambda *a, **kw: fake_plan
    )

    from db.database import SessionLocal
    from db.models import RiskAlert
    from services.sla_alert_service import sla_breach_check

    db = SessionLocal()
    db.query(RiskAlert).filter(
        RiskAlert.match_name == "quality:sla_breach:TESTL"
    ).delete(synchronize_session=False)
    db.commit()
    db.close()

    # 第一次：应写 1 条
    r1 = sla_breach_check()
    assert r1["new_alerts"] == 1
    assert r1["breaches"] == 1

    # 第二次：去重，不写
    r2 = sla_breach_check()
    assert r2["new_alerts"] == 0

    # 清理
    db = SessionLocal()
    db.query(RiskAlert).filter(
        RiskAlert.match_name == "quality:sla_breach:TESTL"
    ).delete(synchronize_session=False)
    db.commit()
    db.close()
