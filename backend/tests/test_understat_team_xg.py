"""Understat 位置级 xG 抓取器骨架测试：datesData 解析、球队对齐、哨兵守卫、写库。

核心验证点（P3-1 骨架）：
1. parse_dates_data 正确提取 JSON.parse('...') 内嵌数组（含转义还原）。
2. 哨兵非 reachable 时 early-return，不抓取、不写库（maintenance 期保障）。
3. 哨兵 reachable 时按 (match_id, team_id, source='understat') upsert xg。
4. 任务注册完整性（注册表含 understat_team_xg_crawl、默认启用、interval=1440）。

离线 sqlite：用 db.models 的 metadata 自建表（与 test_understat_sentinel 一致）。
"""
import json
from datetime import datetime

import pytest

import services.understat_team_xg_crawler as xg_mod
from db.models import Base as ModelsBase, Match, MatchTeamStat, Team
from services.task_registry import (
    DEFAULT_ENABLED_TASK_IDS,
    get_system_task_definitions,
)


@pytest.fixture()
def db_session():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    engine = create_engine("sqlite://")
    ModelsBase.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


def _seed_team(session, tid, name):
    session.add(Team(id=tid, name=name, short_name=name[:3]))
    session.commit()


def _seed_match(session, mid, league_id, home_id, away_id, day):
    session.add(Match(
        id=mid,
        league_id=league_id,
        home_team_id=home_id,
        away_team_id=away_id,
        match_date=datetime.strptime(day, "%Y-%m-%d").date(),
        status="finished",
    ))
    session.commit()


def _dates_data_sample():
    return json.dumps([
        {
            "id": "12345",
            "h_team": "Arsenal",
            "a_team": "Chelsea",
            "h_goals": 2,
            "a_goals": 1,
            "h_xg": 2.1,
            "a_xg": 0.8,
            "datetime": "2026-08-15 12:30:00",
            "season": "2026",
        },
    ])


# ---- 1. datesData 解析 ----

def test_parse_dates_data_extracts_array():
    raw = f"var datesData = JSON.parse('{_dates_data_sample()}');"
    data = xg_mod.parse_dates_data(raw)
    assert len(data) == 1
    assert data[0]["h_team"] == "Arsenal"
    assert data[0]["h_xg"] == 2.1
    assert data[0]["a_xg"] == 0.8


def test_parse_dates_data_escaped_quotes():
    # JSON.parse 字符串内的转义单引号应还原（json.loads 前 .replace("\\'", "'")）
    # 页面文本：JS 单引号字符串包裹 JSON，JSON 内字符串值含单引号转义为 \'
    raw = "var datesData = JSON.parse('[{\"h_team\":\"O\\'Brien FC\"}]');"
    data = xg_mod.parse_dates_data(raw)
    assert data and data[0]["h_team"] == "O'Brien FC"


def test_parse_dates_data_missing_feature_returns_empty():
    assert xg_mod.parse_dates_data("<html>no data</html>") == []
    assert xg_mod.parse_dates_data("") == []
    assert xg_mod.parse_dates_data("datesData = JSON.parse('not json')") == []


# ---- 2. 球队对齐 ----

def test_build_rows_maps_teams(db_session, monkeypatch):
    _seed_team(db_session, "ars", "Arsenal")
    _seed_team(db_session, "che", "Chelsea")
    # lookup_confirmed_team_id 走全局 DB 别名缓存（内存测试库不可见），mock 固定映射
    monkeypatch.setattr(
        xg_mod, "lookup_confirmed_team_id",
        lambda name: {"arsenal": "ars", "chelsea": "che"}.get(name.strip().lower()),
    )

    rows = xg_mod.build_rows(json.loads(_dates_data_sample()), "EPL")
    assert len(rows) == 2
    assert rows[0]["team_id"] == "ars" and rows[0]["is_home"] is True
    assert rows[0]["xg"] == 2.1
    assert rows[1]["team_id"] == "che" and rows[1]["is_home"] is False
    assert rows[1]["xg"] == 0.8


def test_build_rows_skips_unmapped_team(monkeypatch):
    monkeypatch.setattr(xg_mod, "lookup_confirmed_team_id", lambda name: None)
    rows = xg_mod.build_rows(json.loads(_dates_data_sample()), "EPL")
    assert rows == []  # 无映射 → 不产出（跳过并记日志）


# ---- 3. 哨兵守卫（maintenance 期 early-return）----

def test_crawl_skipped_when_sentinel_maintenance(db_session, monkeypatch):
    monkeypatch.setattr(xg_mod, "_probe_verdict", lambda: "maintenance")

    def _no_fetch(*a, **k):
        raise AssertionError("must not fetch when sentinel not reachable")

    monkeypatch.setattr(xg_mod, "fetch_dates_data", _no_fetch)
    result = xg_mod.crawl_understat_team_xg(
        league_ids=["EPL"], session_factory=lambda: db_session,
    )
    assert result["status"] == "skipped"
    assert result["sentinel_verdict"] == "maintenance"
    assert result["saved_count"] == 0
    assert db_session.query(MatchTeamStat).count() == 0  # 未写库


# ---- 4. reachable 时写库 upsert ----

def test_crawl_writes_and_upserts(db_session, monkeypatch):
    _seed_team(db_session, "ars", "Arsenal")
    _seed_team(db_session, "che", "Chelsea")
    _seed_match(db_session, "m1", "EPL", "ars", "che", "2026-08-15")
    monkeypatch.setattr(
        xg_mod, "lookup_confirmed_team_id",
        lambda name: {"arsenal": "ars", "chelsea": "che"}.get(name.strip().lower()),
    )

    monkeypatch.setattr(xg_mod, "_probe_verdict", lambda: "reachable")
    monkeypatch.setattr(
        xg_mod, "fetch_dates_data",
        lambda lid: json.loads(_dates_data_sample()),
    )
    result = xg_mod.crawl_understat_team_xg(
        league_ids=["EPL"], session_factory=lambda: db_session,
    )
    assert result["status"] == "success"
    assert result["saved_count"] == 2
    rows = db_session.query(MatchTeamStat).all()
    assert len(rows) == 2
    home_row = next(r for r in rows if r.is_home)
    assert float(home_row.xg) == 2.1 and home_row.source == "understat"

    # upsert：再次运行不重复
    result2 = xg_mod.crawl_understat_team_xg(
        league_ids=["EPL"], session_factory=lambda: db_session,
    )
    assert result2["saved_count"] == 2
    assert db_session.query(MatchTeamStat).count() == 2


# ---- 5. 任务注册完整性 ----

def test_task_registry_contains_xg_crawl():
    sys_defs = get_system_task_definitions()
    row = next(t for t in sys_defs if t[0] == "understat_team_xg_crawl")
    assert row[2] == 1440  # 每日
    assert row[4] == "match"
    assert "understat_team_xg_crawl" in DEFAULT_ENABLED_TASK_IDS
