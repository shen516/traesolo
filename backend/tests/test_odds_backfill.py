"""历史赔率回补（update-only）测试。

覆盖：
  1. days_back 回溯上限放宽（90 → 1000）
  2. _save_matches update_only：已有场次更新赔率、不建新行/不建壳/不写快照
  3. crawl_jingcai_odds_backfill_day：单日回补统计与入库

背景：市场赔率第五路融合（P0-1）受限于本地库赔率覆盖仅 9.7%，
历史回补（trade.500.com 历史页收盘 SP，开赛前已知，无前视）将覆盖扩大到
2024-07 起的库内已有场次。回补只更新已有行，避免新建比赛/壳球队膨胀数据。
"""

from datetime import date, datetime

import pytest

from db.database import SessionLocal
from db.models import League, Team, Match, OddsSnapshot, CrawlLog
from services.real_crawler import RealMatchCrawler

_TEST_LEAGUE = "EPL"
_TEST_HOME = "MCI"
_TEST_AWAY = "ARS"
_TEST_DATE = date(2026, 6, 1)
_BF_JSON = '{"1:0": 7.5, "0:0": 8.5, "0:1": 13.0}'


@pytest.fixture(scope="module", autouse=True)
def _ensure_tables():
    """本文件离线直连 DB（不经 client fixture / app 启动），需自建表。

    注意：db.models.Base 与 db.database.Base 是两个 metadata，必须用前者。
    """
    from db.database import engine
    from db.models import Base as ModelsBase

    ModelsBase.metadata.create_all(bind=engine)
    yield


def _seed_league_teams(db):
    """种子：联赛 + 两队（若无）。"""
    if not db.get(League, _TEST_LEAGUE):
        db.add(League(id=_TEST_LEAGUE, name="英超", category="club"))
    for tid, name in ((_TEST_HOME, "曼城"), (_TEST_AWAY, "阿森纳")):
        if not db.get(Team, tid):
            db.add(Team(id=tid, name=name, short_name=name, league_id=_TEST_LEAGUE))
    db.commit()


def _seed_existing_match(db, match_id=None):
    """种子：库中已有比赛行（ESPN 口径，无 fixture_id、无赔率）。"""
    mid = match_id or f"{_TEST_LEAGUE}-2026-06-01-{_TEST_HOME}-{_TEST_AWAY}"
    existing = db.get(Match, mid)
    if existing is None:
        existing = Match(
            id=mid,
            league_id=_TEST_LEAGUE,
            home_team_id=_TEST_HOME,
            away_team_id=_TEST_AWAY,
            match_date=_TEST_DATE,
            match_time=None,
            status="finished",
            home_goals=2,
            away_goals=1,
            result="H",
        )
        db.add(existing)
        db.commit()
    return existing


def _raw_row(fixture_id="", home=_TEST_HOME, away=_TEST_AWAY, league_id=_TEST_LEAGUE):
    """构造贴近竞彩采集结果的原始行。"""
    return {
        "id": f"{league_id}-2026-06-01-{home}-{away}",
        "league_id": league_id,
        "league_name": "英超",
        "home_team_id": home,
        "away_team_id": away,
        "home_team_name": "曼城",
        "away_team_name": "阿森纳",
        "match_date": _TEST_DATE,
        "match_time": None,
        "fixture_id": fixture_id,
        "status": "finished",
        "home_goals": 2,
        "away_goals": 1,
        "result": "H",
        "handicap": -1,
        "odds_nspf_win": 1.85,
        "odds_nspf_draw": 3.40,
        "odds_nspf_lose": 4.20,
        "odds_spf_win": 3.50,
        "odds_spf_draw": 3.20,
        "odds_spf_lose": 1.95,
        "odds_bf_json": _BF_JSON,
    }


def _cleanup(db, match_id=None):
    mid = match_id or f"{_TEST_LEAGUE}-2026-06-01-{_TEST_HOME}-{_TEST_AWAY}"
    db.query(OddsSnapshot).filter(OddsSnapshot.match_id == mid).delete(synchronize_session=False)
    m = db.get(Match, mid)
    if m:
        db.delete(m)
    db.commit()


# ── 1. days_back 上限放宽 ──

def test_days_back_cap_raised_to_1000():
    """days_back=95 不再被钳到 90：应请求默认页 + 今日 + 95 个历史日 = 97 次。"""
    crawler = RealMatchCrawler()
    calls = []
    orig = crawler._crawl_jczq_trade_url

    def _fake(url, ds=None, extract_bf=False):
        calls.append(url)
        return []

    crawler._crawl_jczq_trade_url = _fake
    try:
        crawler._crawl_jczq_trade(days_ahead=0, days_back=95)
    finally:
        crawler._crawl_jczq_trade_url = orig
    assert len(calls) == 1 + 1 + 95  # 旧上限 90 时只会发 92 次


def test_days_back_still_capped_at_1000():
    """days_back 超过 1000 仍被钳制（防误传超大值）。"""
    crawler = RealMatchCrawler()
    calls = []
    orig = crawler._crawl_jczq_trade_url

    def _fake(url, ds=None, extract_bf=False):
        calls.append(url)
        return []

    crawler._crawl_jczq_trade_url = _fake
    try:
        crawler._crawl_jczq_trade(days_ahead=0, days_back=1500)
    finally:
        crawler._crawl_jczq_trade_url = orig
    assert len(calls) == 1 + 1 + 1000


# ── 2. _save_matches update_only 行为 ──

def test_update_only_updates_existing_without_snapshot():
    """已有场次（canonical id 命中）更新赔率，且不写赔率快照。"""
    from services.crawler_service import crawler_service

    db = SessionLocal()
    try:
        _seed_league_teams(db)
        m = _seed_existing_match(db)
        db.query(OddsSnapshot).filter(OddsSnapshot.match_id == m.id).delete(synchronize_session=False)
        db.commit()
        before_matches = db.query(Match).count()
        before_snaps = db.query(OddsSnapshot).filter(OddsSnapshot.match_id == m.id).count()

        saved, updated = crawler_service._save_matches([_raw_row()], update_only=True)

        assert (saved, updated) == (0, 1)
        db.refresh(m)
        assert float(m.odds_nspf_win) == 1.85
        assert float(m.odds_spf_lose) == 1.95
        assert m.odds_bf_json
        # 不新建比赛、不写快照
        assert db.query(Match).count() == before_matches
        after_snaps = db.query(OddsSnapshot).filter(OddsSnapshot.match_id == m.id).count()
        assert after_snaps == before_snaps
    finally:
        _cleanup(db)


def test_update_only_updates_existing_by_fixture_id():
    """已有场次（fixture_id 命中）更新赔率，且不写赔率快照。"""
    from services.crawler_service import crawler_service

    db = SessionLocal()
    try:
        _seed_league_teams(db)
        # fixture_id 口径：行 id 与 canonical 不同，靠 fixture_id 命中
        m = _seed_existing_match(db, match_id="FIXTURE-BF-001")
        m.fixture_id = "fixture_bf_001"
        db.commit()
        db.query(OddsSnapshot).filter(OddsSnapshot.match_id == m.id).delete(synchronize_session=False)
        db.commit()
        before_matches = db.query(Match).count()

        saved, updated = crawler_service._save_matches(
            [_raw_row(fixture_id="fixture_bf_001")], update_only=True
        )

        assert (saved, updated) == (0, 1)
        db.refresh(m)
        assert float(m.odds_nspf_draw) == 3.40
        assert db.query(Match).count() == before_matches
        assert (
            db.query(OddsSnapshot).filter(OddsSnapshot.match_id == m.id).count() == 0
        )
    finally:
        _cleanup(db, match_id="FIXTURE-BF-001")


def test_update_only_skips_unknown_league_without_shell():
    """库中不存在的联赛：跳过且不建壳联赛/球队/比赛。"""
    from services.crawler_service import crawler_service

    db = SessionLocal()
    try:
        before_leagues = db.query(League).count()
        before_teams = db.query(Team).count()
        before_matches = db.query(Match).count()

        saved, updated = crawler_service._save_matches(
            [_raw_row(league_id="LS99999", home="T9001", away="T9002")],
            update_only=True,
        )

        assert (saved, updated) == (0, 0)
        assert db.query(League).count() == before_leagues
        assert db.query(Team).count() == before_teams
        assert db.query(Match).count() == before_matches
    finally:
        db.close()


def test_update_only_skips_known_league_unknown_teams():
    """联赛在库但球队不在库：不建壳球队、不新建比赛。"""
    from services.crawler_service import crawler_service

    db = SessionLocal()
    try:
        _seed_league_teams(db)
        before_teams = db.query(Team).count()
        before_matches = db.query(Match).count()

        saved, updated = crawler_service._save_matches(
            [_raw_row(home="NEWT1", away="NEWT2")], update_only=True
        )

        assert (saved, updated) == (0, 0)
        assert db.query(Team).count() == before_teams
        assert db.query(Match).count() == before_matches
    finally:
        _cleanup(db)


def test_default_mode_still_creates_new_match():
    """回归守卫：默认模式（update_only=False）行为不变，未知球队仍可建壳入库。"""
    from services.crawler_service import crawler_service

    db = SessionLocal()
    try:
        before_matches = db.query(Match).count()
        row = _raw_row(league_id="LS99998", home="T9101", away="T9102")
        mid = row["id"]
        saved, updated = crawler_service._save_matches([row], update_only=False)

        assert saved == 1 and updated == 0
        assert db.query(Match).count() == before_matches + 1
    finally:
        # 清理新建行
        db.query(OddsSnapshot).filter(OddsSnapshot.match_id.like("LS99998%")).delete(synchronize_session=False)
        for m in db.query(Match).filter(Match.league_id == "LS99998").all():
            db.delete(m)
        for t in db.query(Team).filter(Team.id.in_(["T9101", "T9102"])).all():
            db.delete(t)
        lg = db.get(League, "LS99998")
        if lg:
            db.delete(lg)
        db.commit()
        db.close()


# ── 3. 单日回补入口 ──

class _StubRealCrawler:
    """离线替身：返回固定采集行，不走网络。"""

    trade_url = "https://trade.500.com/jczq/"

    def __init__(self, bf_rows, spf_rows):
        self._bf_rows = bf_rows
        self._spf_rows = spf_rows

    def _crawl_jczq_trade_url(self, url, ds=None, extract_bf=False):
        return list(self._bf_rows if extract_bf else self._spf_rows)

    _merge_spf_into_bf = staticmethod(RealMatchCrawler._merge_spf_into_bf)


def test_backfill_day_updates_and_logs():
    """单日回补：mock 爬虫返回 → 更新已有场次、跳过库外场次、写 crawl_log。"""
    from services.crawler_service import crawler_service

    db = SessionLocal()
    orig_rc = crawler_service._real_crawler
    try:
        _seed_league_teams(db)
        m = _seed_existing_match(db)
        db.query(OddsSnapshot).filter(OddsSnapshot.match_id == m.id).delete(synchronize_session=False)
        db.query(CrawlLog).filter(CrawlLog.crawl_type == "jczq_odds_bf_test").delete(synchronize_session=False)
        db.commit()

        known = _raw_row()
        unknown = _raw_row(league_id="LS99997", home="T9201", away="T9202")
        crawler_service._real_crawler = _StubRealCrawler(
            [dict(known, odds_bf_json=_BF_JSON), dict(unknown, odds_bf_json=_BF_JSON)],
            [known, unknown],
        )

        result = crawler_service.crawl_jingcai_odds_backfill_day(
            _TEST_DATE, crawl_type="jczq_odds_bf_test"
        )

        assert result["status"] == "success"
        assert result["date"] == "2026-06-01"
        assert result["found_count"] == 2
        assert result["nspf_count"] == 2
        assert result["saved_count"] == 0
        assert result["updated_count"] == 1
        assert result["skipped_count"] == 1
        db.refresh(m)
        assert float(m.odds_nspf_win) == 1.85
        # 库外场次未入库、无快照
        assert db.query(Match).filter(Match.league_id == "LS99997").count() == 0
        assert db.query(OddsSnapshot).filter(OddsSnapshot.match_id == m.id).count() == 0
        # crawl_log 已记录
        logs = (
            db.query(CrawlLog)
            .filter(CrawlLog.crawl_type == "jczq_odds_bf_test")
            .all()
        )
        assert len(logs) == 1 and logs[0].status == "success"
    finally:
        crawler_service._real_crawler = orig_rc
        db.query(CrawlLog).filter(CrawlLog.crawl_type == "jczq_odds_bf_test").delete(synchronize_session=False)
        _cleanup(db)
        db.close()


def test_backfill_day_handles_fetch_failure():
    """单日回补：抓取异常时返回 failed 且写失败日志（不抛出）。"""
    from services.crawler_service import crawler_service

    db = SessionLocal()
    orig_rc = crawler_service._real_crawler

    class _Boom:
        trade_url = "https://trade.500.com/jczq/"

        def _crawl_jczq_trade_url(self, url, ds=None, extract_bf=False):
            raise RuntimeError("network down")

    try:
        db.query(CrawlLog).filter(CrawlLog.crawl_type == "jczq_odds_bf_test").delete(synchronize_session=False)
        db.commit()
        crawler_service._real_crawler = _Boom()

        result = crawler_service.crawl_jingcai_odds_backfill_day(
            _TEST_DATE, crawl_type="jczq_odds_bf_test"
        )

        assert result["status"] == "failed"
        assert "network down" in result["error"]
        logs = (
            db.query(CrawlLog)
            .filter(CrawlLog.crawl_type == "jczq_odds_bf_test")
            .all()
        )
        assert len(logs) == 1 and logs[0].status == "failed"
    finally:
        crawler_service._real_crawler = orig_rc
        db.query(CrawlLog).filter(CrawlLog.crawl_type == "jczq_odds_bf_test").delete(synchronize_session=False)
        db.commit()
        db.close()
