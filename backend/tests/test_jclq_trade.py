"""测试竞彩篮球全玩法链路：行解析 / sfc 零填充键 / upsert / 查询 / 销售状态 / SP 异动 / API。

完全离线（mock HTML），仅供学习研究；接口不构成投注建议。
"""
import json
from datetime import date, datetime, timedelta

import pytest
from bs4 import BeautifulSoup
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from db import models
from services import jclq_trade_service as svc
from services.jclq_trade_crawler import JclqTradeCrawler, PLAY_OPTION_ORDER
from db.database import SessionLocal


# ===== 离线 HTML fixture（依据 trade.500.com/jclq 页面真实结构摘取） =====

# 混合过关页（playid=313）：主行胜负/让分胜负/大小分 + 展开区胜分差
MIX_HTML = """
<html><body>
<div class="bet-date-wrap">
<table class="bet-tb bet-tb-gg">
<tr class="bet-tb-tr" data-id="2042742" data-homesxname="洛杉矶快船" data-awaysxname="萨克拉门托国王"
 data-matchdate="2026-11-14" data-matchtime="11:00" data-rangfen="-9.5" data-yszf="222.5"
 data-simpleleague="美职篮" data-id2="x" data-processid="26009" data-processdate="2026-11-13"
 data-buyendtime="2026-11-13 22:00:00" data-isend="0" data-isshow="1"
 data-subactive="sfdg:1,sfgg:1,rfsfdg:1,rfsfgg:1,sfcdg:1,sfcgg:1,dxfdg:1,dxfgg:1,hcdg:1,hcgg:0"
 data-matchnum="周五305" data-kdg="0">
  <td class="td-betbtn">
    <p class="betbtn" data-type="sf" data-value="2" data-sp="1.75">主负 1.75</p>
    <p class="betbtn" data-type="sf" data-value="1" data-sp="2.12">主胜 2.12</p>
    <p class="betmsg">-9.5</p>
    <p class="betbtn" data-type="rfsf" data-value="2" data-sp="1.92">让负 1.92</p>
    <p class="betbtn" data-type="rfsf" data-value="1" data-sp="1.90">让胜 1.90</p>
    <p class="betmsg">222.5</p>
    <p class="betbtn" data-type="dxf" data-value="1" data-sp="1.85">大 1.85</p>
    <p class="betbtn" data-type="dxf" data-value="2" data-sp="1.95">小 1.95</p>
  </td>
  <td class="td-data"><a href="https://odds.500.com/lq/shuju.php?id=241416">析</a></td>
</tr>
<tr class="bet-more-wrap">
  <td colspan="9"><div class="bet-more">
    <table class="bet-more-tb">
      <tr><td>
        <div class="betbtn-row">
          <p class="sbetbtn" data-type="sfc" data-value="11" data-sp="12.0">客胜1-5</p>
          <p class="sbetbtn" data-type="sfc" data-value="12" data-sp="9.5">客胜6-10</p>
        </div>
        <div class="betbtn-row">
          <p class="sbetbtn" data-type="sfc" data-value="01" data-sp="8.5">主胜1-5</p>
          <p class="sbetbtn" data-type="sfc" data-value="06" data-sp="60.0">主胜26+</p>
        </div>
      </td></tr>
    </table>
  </div></td>
</tr>
<tr class="bet-tb-tr" data-homesxname="密尔沃基雄鹿" data-awaysxname="夏洛特黄蜂"
 data-matchdate="2026-11-14" data-matchtime="09:00" data-rangfen="8.5" data-yszf="219.5"
 data-simpleleague="美职篮" data-processid="26010" data-processdate="2026-11-13"
 data-buyendtime="2026-11-13 22:00:00" data-isend="1"
 data-subactive="sfdg:0,sfgg:1,rfsfdg:0,rfsfgg:1,sfcdg:0,sfcgg:1,dxfdg:0,dxfgg:1,hcdg:0,hcgg:1"
 data-matchnum="周五306" data-kdg="1">
  <td class="td-betbtn">
    <p class="betbtn" data-type="sf" data-value="2">主负</p>
    <p class="betbtn" data-type="sf" data-value="1" data-sp="1.55">主胜 1.55</p>
    <span class="team-bf">108:99</span>
  </td>
  <td class="td-data"><a href="https://odds.500.com/lq/shuju.php?id=241417">析</a></td>
</tr>
</table>
</div>
</body></html>
"""

# 胜分差专页（playid=276）：主行即 sfc 按钮（两组 betbtn-row），无让分/总分
SFC_HTML = """
<html><body>
<table class="bet-tb">
<tr class="bet-tb-tr" data-homesxname="洛杉矶快船" data-awaysxname="萨克拉门托国王"
 data-matchdate="2026-11-14" data-matchtime="11:00" data-rangfen="" data-yszf=""
 data-simpleleague="美职篮" data-processid="26009" data-processdate="2026-11-13"
 data-buyendtime="2026-11-13 22:00:00" data-isend="0"
 data-subactive="sfdg:1,sfgg:1,rfsfdg:1,rfsfgg:1,sfcdg:1,sfcgg:1,dxfdg:1,dxfgg:1,hcdg:1,hcgg:0"
 data-matchnum="周五305" data-kdg="1">
  <td class="td-betbtn">
    <div class="betbtn-row">
      <p class="betbtn" data-type="sfc" data-value="11" data-sp="12.5">客胜1-5</p>
      <p class="betbtn" data-type="sfc" data-value="12" data-sp="10.0">客胜6-10</p>
      <p class="betbtn" data-type="sfc" data-value="13" data-sp="25.0">客胜11-15</p>
      <p class="betbtn" data-type="sfc" data-value="14" data-sp="50.0">客胜16-20</p>
      <p class="betbtn" data-type="sfc" data-value="15" data-sp="90.0">客胜21-25</p>
      <p class="betbtn" data-type="sfc" data-value="16" data-sp="150.0">客胜26+</p>
    </div>
    <div class="betbtn-row">
      <p class="betbtn" data-type="sfc" data-value="01" data-sp="8.0">主胜1-5</p>
      <p class="betbtn" data-type="sfc" data-value="02" data-sp="6.5">主胜6-10</p>
      <p class="betbtn" data-type="sfc" data-value="03" data-sp="15.0">主胜11-15</p>
      <p class="betbtn" data-type="sfc" data-value="04" data-sp="30.0">主胜16-20</p>
      <p class="betbtn" data-type="sfc" data-value="05" data-sp="60.0">主胜21-25</p>
      <p class="betbtn" data-type="sfc" data-value="06" data-sp="100.0">主胜26+</p>
    </div>
  </td>
  <td class="td-data"><a href="https://odds.500.com/lq/shuju.php?id=241416">析</a></td>
</tr>
</table>
</body></html>
"""


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    models.Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine)
    db = TestingSession()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


# ===== 行属性解析 =====

def _parse_mix_rows():
    crawler = JclqTradeCrawler()
    soup = BeautifulSoup(MIX_HTML, "html.parser")
    return crawler._parse_rows(soup, url="mock")


def test_parse_row_attributes():
    rows = _parse_mix_rows()
    assert len(rows) == 2
    r = rows[0]
    # 基础属性
    assert r["process_id"] == "26009"
    assert r["process_date"] == "2026-11-13"
    assert r["process_key"] == "26009|2026-11-13"
    assert r["home_name"] == "洛杉矶快船"
    assert r["away_name"] == "萨克拉门托国王"
    assert r["league_name"] == "美职篮"
    assert r["match_num"] == "周五305"
    assert r["league_rank"] is None  # 篮球行无 data-simpleleagueid
    # 让分 / 预设总分（可带小数）
    assert r["handicap"] == -9.5
    assert r["preset_total"] == 222.5
    # fixture_id 从 td-data 指数链接提取（无 data-fixtureid）
    assert r["fixture_id"] == "241416"
    # 截止时间原样保留
    assert r["buy_end_time"] == "2026-11-13 22:00:00"


def test_parse_subactive_five_plays():
    rows = _parse_mix_rows()
    sub = rows[0]["subactive"]
    assert sub["sf"] == {"dg": True, "gg": True}
    assert sub["rfsf"] == {"dg": True, "gg": True}
    assert sub["sfc"] == {"dg": True, "gg": True}
    assert sub["dxf"] == {"dg": True, "gg": True}
    assert sub["hc"] == {"dg": True, "gg": False}
    # kdg 兜底：data-kdg=0 但 sfdg:1 → True
    assert rows[0]["kdg"] is True


def test_parse_main_odds_and_missing_sp():
    rows = _parse_mix_rows()
    odds = rows[0]["odds"]
    assert odds["sf"] == {"2": 1.75, "1": 2.12}
    assert odds["rfsf"] == {"2": 1.92, "1": 1.90}
    assert odds["dxf"] == {"1": 1.85, "2": 1.95}
    # 未开售按钮无 data-sp → None
    assert rows[1]["odds"]["sf"]["2"] is None
    assert rows[1]["odds"]["sf"]["1"] == 1.55


def test_parse_sfc_zero_padded_keys_from_more_wrap():
    rows = _parse_mix_rows()
    sfc = rows[0]["odds"]["sfc"]
    # 展开区胜分差为零填充键，原样保留
    assert sfc["11"] == 12.0
    assert sfc["01"] == 8.5
    assert sfc["06"] == 60.0


def test_parse_result_from_team_bf():
    rows = _parse_mix_rows()
    r = rows[1]
    assert r["home_goals"] == 108
    assert r["away_goals"] == 99
    assert r["result"] == "H"
    assert r["is_end"] is True
    # 让分为正 = 客让
    assert r["handicap"] == 8.5
    assert r["preset_total"] == 219.5


def test_parse_sfc_page_rows():
    crawler = JclqTradeCrawler()
    soup = BeautifulSoup(SFC_HTML, "html.parser")
    rows = crawler._parse_rows(soup, url="mock", force_play="sfc")
    assert len(rows) == 1
    sfc = rows[0]["odds"]["sfc"]
    # 客胜六档 "11"-"16" + 主胜六档 "01"-"06"（零填充字符串键）
    assert set(sfc.keys()) == {"11", "12", "13", "14", "15", "16", "01", "02", "03", "04", "05", "06"}
    assert sfc["11"] == 12.5
    assert sfc["06"] == 100.0
    # 胜分差专页无让分/总分
    assert rows[0]["handicap"] is None
    assert rows[0]["preset_total"] is None


def test_crawl_merges_mix_and_sfc_pages(monkeypatch):
    """crawl() 跨页合并：混合过关页 + 胜分差专页按 process_key 合并，保留非空 SP。"""
    crawler = JclqTradeCrawler()

    def fake_fetch(url):
        if "playid=313" in url:
            return MIX_HTML
        if "playid=276" in url:
            return SFC_HTML
        return None

    monkeypatch.setattr(crawler, "_fetch", fake_fetch)
    rows = crawler.crawl(days_ahead=7)
    # 混合页 2 行 + 专页 1 行（同 26009）→ 合并后 2 行
    assert len(rows) == 2
    main = [r for r in rows if r["process_id"] == "26009"][0]
    # 主行三玩法保留
    assert main["odds"]["sf"] == {"2": 1.75, "1": 2.12}
    assert main["odds"]["dxf"] == {"1": 1.85, "2": 1.95}
    # sfc 专页补齐 12 档；与足球合并语义一致：后页（专页）非空值覆盖混合页同键值
    sfc = main["odds"]["sfc"]
    assert set(sfc.keys()) == {"11", "12", "13", "14", "15", "16", "01", "02", "03", "04", "05", "06"}
    assert sfc["11"] == 12.5  # 专页值覆盖混合页展开区同档
    assert sfc["13"] == 25.0  # 专页补齐
    assert sfc["06"] == 100.0
    assert main["handicap"] == -9.5


def test_option_order_constant():
    assert PLAY_OPTION_ORDER["sf"] == ["2", "1"]
    assert PLAY_OPTION_ORDER["rfsf"] == ["2", "1"]
    assert PLAY_OPTION_ORDER["dxf"] == ["1", "2"]
    assert svc.option_order("sfc") == ["11", "12", "13", "14", "15", "16",
                                        "01", "02", "03", "04", "05", "06"]


# ===== upsert / 查询 =====

def _row(**over):
    base = {
        "process_id": "9001",
        "process_date": date.today().strftime("%Y-%m-%d"),
        "match_num": "周六301",
        "fixture_id": "241500",
        "match_id": "1",
        "home_team_id": "18",
        "away_team_id": "24",
        "league_name": "美职篮",
        "home_name": "洛杉矶快船",
        "away_name": "萨克拉门托国王",
        "match_date": date.today(),
        "match_time": "11:00",
        "buy_end_time": "10:50",
        "is_end": False,
        "handicap": -9.5,
        "preset_total": 222.5,
        "kdg": True,
        "subactive": {
            "sf": {"dg": True, "gg": True},
            "rfsf": {"dg": True, "gg": True},
            "sfc": {"dg": True, "gg": True},
            "dxf": {"dg": True, "gg": True},
            "hc": {"dg": True, "gg": False},
        },
        "odds": {
            "sf": {"2": 1.75, "1": 2.12},
            "rfsf": {"2": 1.92, "1": 1.90},
            "dxf": {"1": 1.85, "2": 1.95},
            "sfc": {"11": 12.0, "01": 8.5, "06": 60.0},
        },
        "home_goals": None,
        "away_goals": None,
        "result": None,
        "source": "500_trade_jclq",
    }
    base.update(over)
    return base


def test_upsert_insert_and_dedup(db_session):
    stats = svc.upsert_crawl_result(db_session, [_row()])
    assert stats["inserted"] == 1
    assert stats["updated"] == 0
    # 同主键再次 upsert → 更新
    stats = svc.upsert_crawl_result(db_session, [_row(handicap=5.5, preset_total=200.0)])
    assert stats["inserted"] == 0
    assert stats["updated"] == 1
    got = svc.query_matches(db_session, play="dg")
    assert len(got) == 1
    assert got[0]["handicap"] == 5.5
    assert got[0]["preset_total"] == 200.0


def test_upsert_old_date_dropped(db_session):
    old = (date.today() - timedelta(days=30)).strftime("%Y-%m-%d")
    stats = svc.upsert_crawl_result(db_session, [_row(process_date=old)])
    assert stats["inserted"] == 0
    assert svc.list_dates(db_session) == []


def test_query_play_filters(db_session):
    # 行1：可单关、hc 关、全玩法有值
    svc.upsert_crawl_result(db_session, [_row(process_id="9001")])
    # 行2：kdg=0、subactive 全 dg=0、hc 关，无任何 SP → 各视图都应被过滤
    svc.upsert_crawl_result(db_session, [
        _row(process_id="9002", match_num="周六309", kdg=False,
             subactive={"sf": {"dg": False, "gg": True}, "hc": {"dg": False, "gg": False}},
             odds={})
    ])

    dg = svc.query_matches(db_session, play="dg")
    assert {m["process_id"] for m in dg} == {"9001"}
    assert set(dg[0]["odds"].keys()) == {"sf", "rfsf", "dxf", "sfc"}

    hhgg = svc.query_matches(db_session, play="hhgg")
    assert {m["process_id"] for m in hhgg} == {"9001"}
    assert "sfc" in hhgg[0]["odds"]

    sf = svc.query_matches(db_session, play="sf")
    assert set(sf[0]["odds"].keys()) == {"sf"}
    assert sf[0]["odds"]["sf"]["1"] == 2.12

    sfc = svc.query_matches(db_session, play="sfc")
    assert set(sfc[0]["odds"].keys()) == {"sfc"}
    # 零填充键往返不丢
    assert sfc[0]["odds"]["sfc"]["06"] == 60.0


def test_query_only_single_filter(db_session):
    svc.upsert_crawl_result(db_session, [
        _row(process_id="9001", kdg=True),
        _row(process_id="9003", match_num="周六302", kdg=False,
             subactive={"sf": {"dg": False, "gg": True}, "hc": {"dg": False, "gg": True}}),
    ])
    got = svc.query_matches(db_session, play="dg", only_single=True)
    assert {m["process_id"] for m in got} == {"9001"}


def test_list_dates(db_session):
    svc.upsert_crawl_result(db_session, [_row()])
    svc.upsert_crawl_result(db_session, [
        _row(process_id="9004", process_date=(date.today() - timedelta(days=1)).strftime("%Y-%m-%d"))
    ])
    dates = svc.list_dates(db_session)
    assert len(dates) == 2
    assert dates == sorted(dates, reverse=True)


# ===== 销售时序派生（竞篮按星期区分交易时段） =====

def _next_weekday(target: int) -> date:
    today = date.today()
    return today + timedelta(days=(target - today.weekday()) % 7 or 7)


def test_derive_sale_status_weekend_window_fallback(db_session):
    """无封盘时间时按销售日星期兜底：周六收市 23:00。"""
    saturday = _next_weekday(5)
    rec = models.JclqMatchOdds(
        process_id="W1", process_date=saturday.strftime("%Y-%m-%d"),
        home_name="A队", away_name="B队",
        match_date=saturday, match_time=None, buy_end_time=None, is_end=False,
    )
    db_session.add(rec)
    db_session.commit()
    st = svc.derive_sale_status(rec)
    assert st["buy_end_dt"] == f"{saturday.strftime('%Y-%m-%d')} 23:00"


def test_derive_sale_status_weekday_window_fallback(db_session):
    """周一（工作日）兜底收市 22:00。"""
    monday = _next_weekday(0)
    rec = models.JclqMatchOdds(
        process_id="W2", process_date=monday.strftime("%Y-%m-%d"),
        home_name="A队", away_name="B队",
        match_date=monday, match_time=None, buy_end_time=None, is_end=False,
    )
    db_session.add(rec)
    db_session.commit()
    st = svc.derive_sale_status(rec)
    assert st["buy_end_dt"] == f"{monday.strftime('%Y-%m-%d')} 22:00"


def test_derive_sale_status_open_and_closing(db_session):
    tomorrow = date.today() + timedelta(days=1)
    future = (datetime.now() + timedelta(hours=3)).strftime("%H:%M")
    svc.upsert_crawl_result(db_session, [
        _row(process_id="9001", process_date=tomorrow.strftime("%Y-%m-%d"), match_date=tomorrow,
             match_time=future, buy_end_time=future)
    ])
    rec = db_session.query(models.JclqMatchOdds).filter_by(process_id="9001").first()
    st = svc.derive_sale_status(rec)
    assert st["sale_status"] == "open"
    assert st["closed"] is False

    closing = (datetime.now() + timedelta(minutes=10)).strftime("%H:%M")
    svc.upsert_crawl_result(db_session, [
        _row(process_id="9005", match_time=closing, buy_end_time=closing)
    ])
    rec = db_session.query(models.JclqMatchOdds).filter_by(process_id="9005").first()
    st = svc.derive_sale_status(rec)
    assert st["sale_status"] == "closing"
    assert 0 < st["remaining_seconds"] <= 15 * 60


def test_refresh_trigger_required(db_session):
    near = (datetime.now() + timedelta(minutes=30)).strftime("%H:%M")
    svc.upsert_crawl_result(db_session, [_row(process_id="P1", match_time=near, buy_end_time=near)])
    started = (datetime.now() - timedelta(minutes=10)).strftime("%H:%M")
    svc.upsert_crawl_result(db_session, [
        _row(process_id="P2", match_time=started, buy_end_time=started, is_end=False)
    ])
    stat = svc.count_pending_refresh(db_session)
    assert stat["near_kickoff"] >= 1
    assert stat["pending_result"] >= 1
    assert svc.refresh_trigger_required(db_session) is True


# ===== SP 异动 =====

def test_detect_sp_changes_alert(db_session):
    svc.upsert_crawl_result(db_session, [_row()])
    # sf "2" 从 1.75 → 2.50（+42.9%，≥20% 阈值）→ spike/告警
    changed = _row(odds={
        "sf": {"2": 2.50, "1": 2.12},
        "rfsf": {"2": 1.92, "1": 1.90},
        "dxf": {"1": 1.85, "2": 1.95},
        "sfc": {"11": 12.0, "01": 8.5, "06": 60.0},
    })
    out = svc.detect_sp_changes(db_session, [changed])
    assert out["changed"] == 1
    assert out["alerts"] == 1
    assert out["changes"][0]["play"] == "sf"
    assert out["changes"][0]["option"] == "2"
    assert out["changes"][0]["alert"] is True

    recs = svc.query_sp_changes(db_session, play="sf", only_alert=True)
    assert len(recs) == 1
    assert recs[0]["old_sp"] == 1.75
    assert recs[0]["new_sp"] == 2.50
    assert recs[0]["alert"] is True


def test_detect_sp_changes_small_change_no_alert(db_session):
    svc.upsert_crawl_result(db_session, [_row()])
    # sf "1" 从 2.12 → 2.15（+1.4%，< 20%）→ normal、不告警
    changed = _row(odds={
        "sf": {"2": 1.75, "1": 2.15},
        "rfsf": {"2": 1.92, "1": 1.90},
        "dxf": {"1": 1.85, "2": 1.95},
        "sfc": {"11": 12.0, "01": 8.5, "06": 60.0},
    })
    out = svc.detect_sp_changes(db_session, [changed])
    assert out["changed"] == 1
    assert out["alerts"] == 0
    assert out["changes"][0]["change_type"] == "normal"


# ===== 导出 / 汇总 =====

def test_export_and_summary(db_session):
    svc.upsert_crawl_result(db_session, [_row()])
    rows = svc.export_matches(db_session)
    assert rows
    row = rows[0]
    assert row["handicap"] == -9.5
    assert row["preset_total"] == 222.5
    assert "2:1.75" in row["sf"]
    assert "06:60.0" in row["sfc"]

    summary = svc.summarize_matches(db_session)
    assert summary["total_matches"] == 1
    assert summary["play_coverage"]["sfc"] == 1
    assert summary["avg_handicap"] == -9.5
    assert summary["avg_preset_total"] == 222.5
    assert "不构成投注建议" in summary["note"]


# ===== 定时任务注册 =====

def test_jclq_tasks_registered():
    from services.crawler_service import crawler_service
    from services.task_registry import get_task_definitions, DEFAULT_ENABLED_TASK_IDS

    defs = get_task_definitions(crawler_service)
    ids = [d[0] for d in defs]
    assert "jclq_trade_all_crawl" in ids
    assert "jclq_trade_poll" in ids
    assert "jclq_trade_history" in ids
    # 竞篮任务不默认启用
    assert not {"jclq_trade_all_crawl", "jclq_trade_poll", "jclq_trade_history"} & set(DEFAULT_ENABLED_TASK_IDS)


# ===== API 端点 =====

def _seed_api(db):
    svc.upsert_crawl_result(db, [{
        "process_id": "7001",
        "process_date": date.today().strftime("%Y-%m-%d"),
        "match_num": "周日301",
        "fixture_id": "241600",
        "league_name": "美职篮",
        "home_name": "波士顿凯尔特人",
        "away_name": "迈阿密热火",
        "match_date": date.today(),
        "match_time": "23:00",
        "is_end": False,
        "handicap": -5.5,
        "preset_total": 210.5,
        "kdg": True,
        "subactive": {"sf": {"dg": True, "gg": True}, "hc": {"dg": True, "gg": True}},
        "odds": {
            "sf": {"2": 1.80, "1": 2.05},
            "rfsf": {"2": 1.90, "1": 1.95},
            "dxf": {"1": 1.88, "2": 1.92},
            "sfc": {"11": 12.0, "01": 8.5},
        },
    }])


def test_lq_matches_requires_auth(client):
    res = client.get("/api/v1/jingcai/lq-trade/matches")
    assert res.status_code in (401, 403)


def test_lq_matches_ok(client, auth_headers):
    _seed_api(SessionLocal())
    res = client.get("/api/v1/jingcai/lq-trade/matches?play=dg", headers=auth_headers)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["play"] == "dg"
    assert data["count"] >= 1
    assert "dates" in data and "option_order" in data
    m = data["matches"][0]
    assert m["home_name"] == "波士顿凯尔特人"
    assert m["preset_total"] == 210.5


def test_lq_matches_sfc_option_order(client, auth_headers):
    _seed_api(SessionLocal())
    res = client.get("/api/v1/jingcai/lq-trade/matches?play=sfc", headers=auth_headers)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["option_order"] == ["11", "12", "13", "14", "15", "16",
                                    "01", "02", "03", "04", "05", "06"]
    assert set(data["matches"][0]["odds"].keys()) == {"sfc"}


def test_lq_matches_invalid_play(client, auth_headers):
    res = client.get("/api/v1/jingcai/lq-trade/matches?play=xx", headers=auth_headers)
    assert res.status_code == 400


def test_lq_dates(client, auth_headers):
    _seed_api(SessionLocal())
    res = client.get("/api/v1/jingcai/lq-trade/dates", headers=auth_headers)
    assert res.status_code == 200, res.text
    assert date.today().strftime("%Y-%m-%d") in res.json()["dates"]


def test_lq_sp_changes(client, auth_headers):
    _seed_api(SessionLocal())
    res = client.get("/api/v1/jingcai/lq-trade/sp-changes", headers=auth_headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert "changes" in body and "threshold" in body
    assert "不构成投注建议" in body["note"]

    res2 = client.get("/api/v1/jingcai/lq-trade/sp-changes?play=xx", headers=auth_headers)
    assert res2.status_code == 400


def test_lq_summary(client, auth_headers):
    _seed_api(SessionLocal())
    res = client.get("/api/v1/jingcai/lq-trade/summary", headers=auth_headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total_matches"] >= 1
    assert body["play_coverage"]["sf"] >= 1
    assert "不构成投注建议" in body["note"]


def test_lq_export_csv(client, auth_headers):
    _seed_api(SessionLocal())
    res = client.get("/api/v1/jingcai/lq-trade/export", headers=auth_headers)
    assert res.status_code == 200, res.text
    assert "text/csv" in res.headers.get("content-type", "")
    assert "attachment" in res.headers.get("content-disposition", "")
    assert res.content.startswith("\ufeff".encode("utf-8"))
    text = res.content.decode("utf-8-sig")
    lines = text.splitlines()
    assert "销售日" in lines[0] and "预设总分" in lines[0]
    assert "波士顿凯尔特人" in text
