"""P2 第二统计源（500 stat 页）测试。

覆盖：
  1. stat 技术统计页解析：gbk 解码、away 值取最后一个 .stat-rebuild-stats-value、
     失败时回退 shuju/移动端（此前 shuju 页已改版为纯赔率页导致第二源零产出）
  2. upsert_for_match 按 (match_id, team_id, source) 覆盖写入：ESPN 与 500 双源行同场同队并存
  3. 回补候选 get_candidates / 交叉校验采样 get_cross_validate_candidates 过滤与均衡
  4. cross_source_consistency 双源射门一致率（观测级交叉校验）

背景：本地库 xG/射门覆盖率 62.3%，对无 ESPN 球员统计的 2554 场完赛从
odds.500.com/fenxi/stat-{fixture_id}.shtml 回补球队级技术统计（source='500_fenxi'），
xG 训练维持球员行优先、500 行兜底；双源行供交叉校验，不影响训练结果。
"""

from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from db.models import (
    Base as ModelsBase,
    League,
    Match,
    MatchPlayerStat,
    MatchTeamStat,
    Team,
)
from scripts.backfill_500_team_stats import (
    get_candidates,
    get_cross_validate_candidates,
)
from services.crud.match_team_stat import MatchTeamStatService
from services.data_quality_service import DataQualityService
from services.five00_fenxi_crawler import Five00FenxiCrawler

SRC_500 = "500_fenxi"

# 近似真实 stat 页结构：home span 双 class，away 为最后一个 .stat-rebuild-stats-value
_STAT_HTML = """
<html><body>
<div class="stat-rebuild-stats-row" data-stat="shoot">
<span class="stat-rebuild-stats-value stat-rebuild-stats-value-home">13</span>
<span class="stat-rebuild-stats-label">射门次数</span>
<span class="stat-rebuild-stats-value">9</span>
</div>
<div class="stat-rebuild-stats-row" data-stat="shootz">
<span class="stat-rebuild-stats-value stat-rebuild-stats-value-home">5</span>
<span class="stat-rebuild-stats-label">射正次数</span>
<span class="stat-rebuild-stats-value">3</span>
</div>
<div class="stat-rebuild-stats-row" data-stat="control">
<span class="stat-rebuild-stats-value stat-rebuild-stats-value-home">57.5%</span>
<span class="stat-rebuild-stats-label">控球率</span>
<span class="stat-rebuild-stats-value">42.5%</span>
</div>
<div class="stat-rebuild-stats-row" data-stat="corner">
<span class="stat-rebuild-stats-value stat-rebuild-stats-value-home">6</span>
<span class="stat-rebuild-stats-label">角球</span>
<span class="stat-rebuild-stats-value">4</span>
</div>
</body></html>
"""


class _Resp:
    def __init__(self, status_code=200, content=b""):
        self.status_code = status_code
        self.content = content


class _FakeSession:
    def __init__(self, resp):
        self.resp = resp
        self.urls = []

    def get(self, url, timeout=20):
        self.urls.append(url)
        return self.resp


@pytest.fixture()
def stat_crawler():
    crawler = Five00FenxiCrawler()
    crawler.session = _FakeSession(_Resp(200, _STAT_HTML.encode("gbk")))
    return crawler


@pytest.fixture(scope="module")
def db():
    """离线独立内存库（db.models.Base 自建表，与持久化测试库隔离）。"""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    ModelsBase.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


def _seed(db, league_id, home, away, mid, *, fixture_id, status="finished",
          goals=(2, 1), match_day=date(2026, 6, 1)):
    if not db.get(League, league_id):
        db.add(League(id=league_id, name=league_id, category="club"))
    for tid, name in ((home, f"{home}队"), (away, f"{away}队")):
        if not db.get(Team, tid):
            db.add(Team(id=tid, name=name, short_name=name, league_id=league_id))
    db.commit()
    if not db.get(Match, mid):
        db.add(Match(
            id=mid, league_id=league_id, home_team_id=home, away_team_id=away,
            match_date=match_day, match_time=None, status=status,
            home_goals=goals[0], away_goals=goals[1],
            result="H" if goals[0] > goals[1] else "A",
            fixture_id=fixture_id,
        ))
        db.commit()
    return db.get(Match, mid)


def _team_row(team_id, is_home, shots, sot, source, possession=None, corners=None):
    return {
        "team_id": team_id, "is_home": is_home, "shots": shots,
        "shots_on_target": sot, "possession": possession, "corners": corners,
        "source": source,
    }


# ---- 1. stat 页解析 ----

def test_stat_page_rows_parse(stat_crawler):
    rows = stat_crawler.crawl_team_shots("1473930", "MCI", "ARS")
    assert [u for u in stat_crawler.session.urls if "stat-1473930" in u]
    assert len(rows) == 2
    home, away = rows
    assert home["team_id"] == "MCI" and home["is_home"] is True
    assert home["shots"] == 13 and home["shots_on_target"] == 5
    assert home["possession"] == 57.5 and home["corners"] == 6
    assert home["source"] == SRC_500
    assert away["team_id"] == "ARS" and away["is_home"] is False
    assert away["shots"] == 9 and away["shots_on_target"] == 3
    assert away["possession"] == 42.5 and away["corners"] == 4


def test_stat_page_missing_falls_back_and_returns_empty():
    crawler = Five00FenxiCrawler()
    crawler.session = _FakeSession(_Resp(200, b"<html>odds only</html>"))
    crawler._fetch_fenxi_shuju = lambda _fid: None
    crawler._fetch_mobile_analysis = lambda _fid: None
    assert crawler.crawl_team_shots("1", "H", "A") == []


def test_stat_page_http_error_returns_empty():
    crawler = Five00FenxiCrawler()
    crawler.session = _FakeSession(_Resp(404, b""))
    crawler._fetch_fenxi_shuju = lambda _fid: None
    crawler._fetch_mobile_analysis = lambda _fid: None
    assert crawler.crawl_team_shots("1", "H", "A") == []


def test_parse_stat_value():
    assert Five00FenxiCrawler._parse_stat_value("57%") == 57.0
    assert Five00FenxiCrawler._parse_stat_value("42.5%") == 42.5
    assert Five00FenxiCrawler._parse_stat_value("13") == 13.0
    assert Five00FenxiCrawler._parse_stat_value("") is None
    assert Five00FenxiCrawler._parse_stat_value("abc") is None


# ---- 2. 双源 upsert 并存 ----

def test_upsert_dual_source_coexists(db):
    m = _seed(db, "P2SS", "P2H", "P2A", "P2SS-m-upsert", fixture_id="9001")
    espn = [
        _team_row("P2H", True, 13, 5, "espn", 55.0, 6),
        _team_row("P2A", False, 9, 3, "espn", 45.0, 4),
    ]
    fenxi = [
        _team_row("P2H", True, 13, 5, SRC_500, 57.5, 6),
        _team_row("P2A", False, 10, 4, SRC_500, 42.5, 4),
    ]
    assert MatchTeamStatService.upsert_for_match(db, m.id, espn) == 2
    assert MatchTeamStatService.upsert_for_match(db, m.id, fenxi) == 2

    rows = db.query(MatchTeamStat).filter(MatchTeamStat.match_id == m.id).all()
    assert len(rows) == 4  # 双源同场同队并存（uq 含 source）
    assert {r.source for r in rows} == {"espn", SRC_500}

    # 同源重跑仍覆盖更新、不增行
    fenxi2 = [_team_row("P2H", True, 14, 6, SRC_500, 58.0, 7),
              _team_row("P2A", False, 10, 4, SRC_500, 42.0, 4)]
    assert MatchTeamStatService.upsert_for_match(db, m.id, fenxi2) == 2
    rows = db.query(MatchTeamStat).filter(MatchTeamStat.match_id == m.id).all()
    assert len(rows) == 4
    home_500 = next(r for r in rows if r.team_id == "P2H" and r.source == SRC_500)
    assert home_500.shots == 14 and home_500.shots_on_target == 6


def test_upsert_skips_rows_without_team_id(db):
    m = _seed(db, "P2SS", "P2H", "P2A", "P2SS-m-noteam", fixture_id="9002")
    rows = [_team_row("P2H", True, 1, 1, SRC_500), {"team_id": None, "is_home": False}]
    assert MatchTeamStatService.upsert_for_match(db, m.id, rows) == 1
    assert MatchTeamStatService.upsert_for_match(db, m.id, []) == 0


def test_upsert_dedupes_same_team_source_rows(db):
    """同调用内重复 (team_id, source) 行只落一行（脏数据主客同队场景防撞唯一键）。"""
    m = _seed(db, "P2SS", "P2H", "P2A", "P2SS-m-dup", fixture_id="9005")
    rows = [
        _team_row("P2H", True, 11, 4, SRC_500),
        _team_row("P2H", False, 9, 3, SRC_500),
    ]
    assert MatchTeamStatService.upsert_for_match(db, m.id, rows) == 1
    n = db.query(MatchTeamStat).filter(
        MatchTeamStat.match_id == m.id, MatchTeamStat.source == SRC_500
    ).count()
    assert n == 1


# ---- 3. 回补候选与交叉校验采样 ----

def test_get_candidates_filters(db):
    m_plain = _seed(db, "P2SL", "P2CH", "P2CA", "P2SL-cand-plain", fixture_id="9101")
    m_player = _seed(db, "P2SL", "P2CH", "P2CA", "P2SL-cand-player", fixture_id="9102")
    m_team = _seed(db, "P2SL", "P2CH", "P2CA", "P2SL-cand-team", fixture_id="9103")
    _seed(db, "P2SL", "P2CH", "P2CA", "P2SL-cand-nofid", fixture_id=None)
    _seed(db, "P2SL", "P2CH", "P2CA", "P2SL-cand-upcoming", fixture_id="9104", status="upcoming")
    # 脏数据：主客映射成同一队 → 不进候选（500 stat 页会产生同队两行）
    _seed(db, "P2SL", "P2CH", "P2CH", "P2SL-cand-sameteam", fixture_id="9105")
    db.add(MatchPlayerStat(match_id=m_player.id, player_id="p1", team_id="P2CH",
                          is_home=True, shots=1, shots_on_target=1))
    db.add(MatchTeamStat(match_id=m_team.id, team_id="P2CH", is_home=True,
                         shots=1, shots_on_target=1, source=SRC_500))
    db.commit()

    ids = {m.id for m in get_candidates(db, None)}
    assert m_plain.id in ids
    assert m_player.id not in ids and m_team.id not in ids
    assert "P2SL-cand-nofid" not in ids and "P2SL-cand-upcoming" not in ids
    assert "P2SL-cand-sameteam" not in ids

    league_ids = {m.id for m in get_candidates(db, ["P2SL"])}
    assert m_plain.id in league_ids
    assert all(m.id.startswith("P2SL") for m in get_candidates(db, ["P2SL"]))


def test_cross_validate_candidates_balanced(db):
    # 用更晚的 match_date，保证采样优先命中（limit 截断按日期倒序后的均衡结果）
    m_a = _seed(db, "P2VL1", "P2VH1", "P2VA1", "P2VL1-cv-a", fixture_id="9201",
                match_day=date(2026, 7, 1))
    m_b = _seed(db, "P2VL2", "P2VH2", "P2VA2", "P2VL2-cv-b", fixture_id="9202",
                match_day=date(2026, 7, 1))
    m_has500 = _seed(db, "P2VL1", "P2VH1", "P2VA1", "P2VL1-cv-has500", fixture_id="9203",
                     match_day=date(2026, 7, 1))
    m_no_player = _seed(db, "P2VL1", "P2VH1", "P2VA1", "P2VL1-cv-noplayer", fixture_id="9204",
                        match_day=date(2026, 7, 1))
    for m in (m_a, m_b, m_has500):
        db.add(MatchPlayerStat(match_id=m.id, player_id=f"cv-{m.id}", team_id=m.home_team_id,
                              is_home=True, shots=2, shots_on_target=1))
    db.add(MatchTeamStat(match_id=m_has500.id, team_id=m_a.home_team_id, is_home=True,
                         shots=2, shots_on_target=1, source=SRC_500))
    db.commit()

    both = {m.id for m in get_cross_validate_candidates(db, 2, None)}
    assert both == {m_a.id, m_b.id}
    assert m_has500.id not in both and m_no_player.id not in both

    one = get_cross_validate_candidates(db, 1, None)
    assert len(one) == 1  # 按联赛均衡：每联赛先各取 1，再截断到 n


# ---- 4. 双源射门一致率 ----

def test_cross_source_consistency(db):
    m = _seed(db, "P2XV", "P2XH", "P2XA", "P2XV-m-consist", fixture_id="9301")
    # ESPN 球员行聚合：主 7+6=13 射 / 2+3=5 正；客 9 射 / 3 正
    for pid, tid, is_home, shots, sot in (
        ("x1", "P2XH", True, 7, 2), ("x2", "P2XH", True, 6, 3),
        ("x3", "P2XA", False, 9, 3),
    ):
        db.add(MatchPlayerStat(match_id=m.id, player_id=pid, team_id=tid,
                              is_home=is_home, shots=shots, shots_on_target=sot))
    # 500 行：主 13/5（全一致）；客 10/4（均差 1）
    MatchTeamStatService.upsert_for_match(db, m.id, [
        _team_row("P2XH", True, 13, 5, SRC_500),
        _team_row("P2XA", False, 10, 4, SRC_500),
    ])

    result = DataQualityService().cross_source_consistency(db, limit=50)
    assert result["compared_matches"] >= 1
    assert result["compared_teams"] >= 2
    # 种子行：主队一致、客队差 1 → 一致率非满分且平均差为正
    assert 0 < result["shots_exact_pct"] < 100
    assert result["avg_shots_diff"] > 0
    assert result["sot_exact_pct"] is not None

    exact = DataQualityService().cross_source_consistency(db, limit=2000)
    assert exact["compared_teams"] >= 2  # limit 覆盖到种子场次


def test_load_shot_stats_prefers_espn_team_rows(db):
    """训练读取兜底：球队行双源并存时 ESPN 聚合行优先，500 行仅补缺口。"""
    from services.train.executor import load_match_shot_stats

    m = _seed(db, "P2LT", "P2LH", "P2LA", "P2LT-m-mixed", fixture_id="9401")
    MatchTeamStatService.upsert_for_match(db, m.id, [
        _team_row("P2LH", True, 15, 6, "espn_agg"),
        _team_row("P2LH", True, 13, 5, SRC_500),  # 双源同场同队
        _team_row("P2LA", False, 8, 2, SRC_500),  # 仅 500（缺口兜底）
    ])
    per = load_match_shot_stats(db, [m])
    assert per[(m.id, "P2LH")]["shots"] == 15
    assert per[(m.id, "P2LH")]["sot"] == 6
    assert per[(m.id, "P2LA")]["shots"] == 8


def test_cross_source_consistency_empty():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    ModelsBase.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        result = DataQualityService().cross_source_consistency(session)
        assert result["compared_matches"] == 0 and result["compared_teams"] == 0
        assert result["shots_exact_pct"] is None and result["avg_shots_diff"] is None
    finally:
        session.close()
        engine.dispose()
