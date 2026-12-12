"""Understat 可达性哨兵测试：四态判定、crawl_logs 落库、任务注册完整性。"""
import json

import pytest
import requests

import services.understat_sentinel as sentinel_mod
from db.models import Base as ModelsBase, CrawlLog
from services.task_registry import (
    DEFAULT_ENABLED_TASK_IDS,
    get_system_task_definitions,
    get_task_definitions,
)
from services.understat_sentinel import probe_understat_availability


@pytest.fixture()
def db_session():
    """离线 sqlite：用 db.models 的 metadata 自建表（与直连测试约定一致）。"""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    engine = create_engine("sqlite://")
    ModelsBase.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


class _FakeResp:
    def __init__(self, status_code, text):
        self.status_code = status_code
        self.text = text


def _run_probe(db_session, monkeypatch, status_code=200, text="", exc=None):
    calls = {}

    def fake_get(url, timeout=None, headers=None):
        calls["url"] = url
        if exc is not None:
            raise exc
        return _FakeResp(status_code, text)

    monkeypatch.setattr(sentinel_mod.requests, "get", fake_get)
    result = probe_understat_availability(session_factory=lambda: db_session)
    log = (
        db_session.query(CrawlLog)
        .filter(CrawlLog.crawl_type == sentinel_mod.CRAWL_TYPE)
        .order_by(CrawlLog.id.desc())
        .first()
    )
    return result, calls, log


def test_probe_reachable(db_session, monkeypatch):
    result, calls, log = _run_probe(
        db_session, monkeypatch,
        text="<html><script>var datesData = JSON.parse('[\"x\"]')</script></html>",
    )
    assert calls["url"] == sentinel_mod.PROBE_URL
    assert result["verdict"] == "reachable"
    assert result["status"] == "success"
    assert log.status == "success"
    assert log.saved_count == 1
    assert log.crawl_category == "sentinel"
    assert json.loads(log.crawled_data)["verdict"] == "reachable"


def test_probe_maintenance(db_session, monkeypatch):
    # 实测 2026-11-14：HTTP 200 壳页 "We will come back soon"（errors.css）
    result, _, log = _run_probe(
        db_session, monkeypatch,
        text="<html><head><title>Understat.com</title>"
             "<link href='/css/errors.css'></head>"
             "<body>Understat.com We will come back soon</body></html>",
    )
    assert result["verdict"] == "maintenance"
    assert result["http_status"] == 200
    assert log.status == "success"  # 探测执行成功 ≠ 数据源可达
    assert log.saved_count == 0


def test_probe_degraded_and_blocked(db_session, monkeypatch):
    # 200 但既无特征又非维护文案 → degraded（页面改版）
    result, _, _ = _run_probe(db_session, monkeypatch, text="<html>SPA shell</html>")
    assert result["verdict"] == "degraded"
    # 403 → blocked（IP 屏蔽）
    result, _, _ = _run_probe(db_session, monkeypatch, status_code=403, text="forbidden")
    assert result["verdict"] == "blocked"
    assert result["http_status"] == 403


def test_probe_network_error_never_raises(db_session, monkeypatch):
    result, _, log = _run_probe(
        db_session, monkeypatch,
        exc=requests.exceptions.ConnectTimeout("timed out"),
    )
    assert result["verdict"] == "blocked"
    assert result["error"]
    assert result["status"] == "success"  # 网络异常也被吞掉，调度安全
    assert log.status == "success"


def test_task_registry_contains_sentinel():
    sys_defs = get_system_task_definitions()
    row = next(t for t in sys_defs if t[0] == "understat_sentinel")
    assert row[2] == 1440  # 每日
    assert row[4] == "sentinel"
    assert "understat_sentinel" in DEFAULT_ENABLED_TASK_IDS  # 首次注册默认启用


def test_task_total_count_grows():
    # 38 → 39：新增 content_sync（内容数据生产，专家/资讯/券衍生）后注册表任务总数
    from unittest.mock import MagicMock

    from services.task_registry import RETIRED_TASK_IDS

    defs = get_task_definitions(MagicMock()) + get_system_task_definitions()
    assert len(defs) == 40
    ids = {t[0] for t in defs}
    assert "understat_sentinel" in ids
    assert "understat_team_xg_crawl" in ids
    assert "jclq_prediction_calc" in ids
    assert "scenario_quality_check" in ids
    assert "jclq_team_stats_crawl" in ids
    assert "content_sync" in ids
    assert not (ids & RETIRED_TASK_IDS)
