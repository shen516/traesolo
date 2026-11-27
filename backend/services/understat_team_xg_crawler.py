"""Understat 位置级 xG 抓取器骨架（P3-1 最低垂果实接入）。

数据源：Understat league 页（如 https://understat.com/league/EPL），页内嵌
`datesData` JSON 脚本，含全季每场比赛的球队级真实 xG：
    {"id": ..., "h_team": "Arsenal", "a_team": "Chelsea",
     "h_goals": ..., "a_goals": ..., "h_xg": 2.1, "a_xg": 0.8,
     "datetime": "2026-08-15 12:30:00", "season": "2026"}

写入 match_team_stats：按 (match_id, team_id, source='understat') upsert，
is_home 区分主客，xg 列写 h_xg/a_xg。球队对齐走 team_alias_service
lookup_confirmed_team_id（本库联赛内 confirmed 别名），映射失败跳过并记日志。

哨兵守卫：Understat 当前 verdict=maintenance（2026-11-15 实测 HTTP 200、无
datesData、维护页），骨架在 verdict != 'reachable' 时 early-return，不抓真实
站点、不写库，仅记录跳过原因。哨兵恢复 reachable 后本模块无需改动即可切换
真实抓取（fetch_dates_data 已实现真实解析路径）。

仅供分析，不构成投注建议。
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from typing import Dict, List, Optional

import requests

from services.team_alias_service import lookup_confirmed_team_id

logger = logging.getLogger(__name__)

# 本库 league_id → Understat league 代码（Understat 未覆盖欧战/国内杯赛）
UNDERSTAT_LEAGUE_MAP = {
    "EPL": "EPL",
    "LALIGA": "La_liga",
    "SERIEA": "Serie_A",
    "BUNDES": "Bundesliga",
    "LIGUE1": "Ligue_1",
}

BASE_URL = "https://understat.com/league/{code}"
TIMEOUT = 20
SOURCE = "understat"  # match_team_stats.source（String(20)）
CRAWL_TYPE = "understat_team_xg_crawl"  # String(20)
CRAWL_CATEGORY = "match"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def _probe_verdict() -> str:
    """读取哨兵最近判定；哨兵不可用/无记录时默认 blocked（保守不抓）。"""
    try:
        from services.understat_sentinel import _probe_once

        return _probe_once()["verdict"]
    except Exception as e:  # noqa: BLE001
        logger.warning("Understat xG sentinel probe failed: %s", e)
        return "blocked"


def parse_dates_data(page_text: str) -> List[Dict]:
    """从 league 页提取并解析 datesData JSON 数组。

    返回空列表：页面无特征 / JSON 损坏 / 非列表。不抛异常（骨架幂等）。
    """
    if not page_text or "datesData" not in page_text:
        return []
    # datesData = JSON.parse('...') 或直接 JSON 赋值；提取括号内 JSON 字符串
    m = re.search(r"datesData\s*=\s*JSON\.parse\('(.+?)'\)", page_text, re.S)
    if not m:
        m = re.search(r"datesData\s*=\s*(\[.*?\])\s*;", page_text, re.S)
    if not m:
        return []
    raw = m.group(1)
    try:
        # JSON.parse 字符串内转义（\\' 等）还原
        data = json.loads(raw.replace("\\'", "'"))
    except Exception:
        try:
            data = json.loads(raw)
        except Exception:
            return []
    if not isinstance(data, list):
        return []
    return data


def _normalize_team_name(value: Optional[str]) -> str:
    return (value or "").strip().lower().replace("-", " ")


def _resolve_team_id(team_name: str) -> Optional[str]:
    """Understat 队名 → 本库 teams.id（confirmed 别名优先）。"""
    if not team_name:
        return None
    tid = lookup_confirmed_team_id(team_name)
    if tid:
        return tid
    # 未确认别名：尝试紧凑匹配（供开发期观察，不写库）
    logger.debug("Understat xG team unmapped: %s", team_name)
    return None


def build_rows(matches_data: List[Dict], league_id: str) -> List[Dict]:
    """datesData 行 → match_team_stats 待写行（含球队对齐）。

    每场比赛产出 2 行（主/客）；球队映射失败的行跳过并记日志。
    """
    rows: List[Dict] = []
    for g in matches_data:
        if not isinstance(g, dict):
            continue
        h_team = _normalize_team_name(g.get("h_team"))
        a_team = _normalize_team_name(g.get("a_team"))
        if not h_team or not a_team:
            continue
        h_id = _resolve_team_id(h_team)
        a_id = _resolve_team_id(a_team)
        # 球队映射可能失败，逐侧独立判断
        if h_id:
            rows.append({
                "team_id": h_id,
                "is_home": True,
                "xg": g.get("h_xg"),
                "source": SOURCE,
                "league_id": league_id,
                "match_date": g.get("datetime"),
                "understat_match_id": g.get("id"),
            })
        else:
            logger.info("Understat xG skip home team: %s (league=%s)", h_team, league_id)
        if a_id:
            rows.append({
                "team_id": a_id,
                "is_home": False,
                "xg": g.get("a_xg"),
                "source": SOURCE,
                "league_id": league_id,
                "match_date": g.get("datetime"),
                "understat_match_id": g.get("id"),
            })
        else:
            logger.info("Understat xG skip away team: %s (league=%s)", a_team, league_id)
    return rows


def fetch_dates_data(league_id: str) -> List[Dict]:
    """抓取单联赛 datesData（真实路径，哨兵守卫通过后由 task 调用）。"""
    code = UNDERSTAT_LEAGUE_MAP.get(league_id)
    if not code:
        logger.info("Understat xG no league mapping: %s", league_id)
        return []
    url = BASE_URL.format(code=code)
    resp = requests.get(url, timeout=TIMEOUT, headers=HEADERS)
    resp.raise_for_status()
    return parse_dates_data(resp.text)


def crawl_understat_team_xg(
    league_ids: Optional[List[str]] = None,
    session_factory=None,
) -> Dict:
    """任务入口：哨兵守卫 + 逐联赛抓取 + 写库。

    session_factory：可注入（离线测试用独立 sqlite）；默认 db.database.SessionLocal。
    哨兵 verdict != 'reachable' 时 early-return（不抓取、不写库），仅记录
    跳过原因——保证骨架在 maintenance 期不碰真实站点。
    """
    from db.database import SessionLocal
    from db.models import MatchTeamStat, Match

    if session_factory is None:
        session_factory = SessionLocal

    started = datetime.now()
    verdict = _probe_verdict()
    if verdict != "reachable":
        logger.info(
            "Understat xG task skipped: sentinel=%s (not reachable), no write",
            verdict,
        )
        return {
            "status": "skipped",
            "sentinel_verdict": verdict,
            "reason": "understat not reachable; skip crawl & write",
            "saved_count": 0,
            "duration_ms": int((datetime.now() - started).total_seconds() * 1000),
        }

    targets = league_ids or list(UNDERSTAT_LEAGUE_MAP.keys())
    db = session_factory()
    saved = 0
    processed_league = 0
    total_matches = 0
    errors: List[str] = []
    try:
        for lid in targets:
            try:
                data = fetch_dates_data(lid)
            except requests.RequestException as e:
                errors.append(f"{lid}: {type(e).__name__}: {e}")
                continue
            if not data:
                errors.append(f"{lid}: no datesData")
                continue
            rows = build_rows(data, lid)
            total_matches += len(rows)
            for r in rows:
                # 按 match_date + 两队定位本库 match_id（Understat 无直接 match_id）
                match = _find_match(db, lid, r["team_id"], r["is_home"], r["match_date"])
                if not match:
                    continue
                existing = (
                    db.query(MatchTeamStat)
                    .filter(
                        MatchTeamStat.match_id == match.id,
                        MatchTeamStat.team_id == r["team_id"],
                        MatchTeamStat.source == SOURCE,
                    )
                    .first()
                )
                if existing:
                    existing.xg = r["xg"]
                    existing.is_home = r["is_home"]
                else:
                    db.add(MatchTeamStat(
                        match_id=match.id,
                        team_id=r["team_id"],
                        is_home=r["is_home"],
                        xg=r["xg"],
                        source=SOURCE,
                    ))
                saved += 1
            processed_league += 1
        db.commit()
    except Exception as e:  # noqa: BLE001
        db.rollback()
        logger.error("Understat xG crawl failed: %s", e)
        errors.append(str(e))
    finally:
        db.close()

    duration_ms = int((datetime.now() - started).total_seconds() * 1000)
    status = "success" if not errors else ("partial" if processed_league else "failed")
    return {
        "status": status,
        "sentinel_verdict": verdict,
        "leagues_processed": processed_league,
        "total_rows": total_matches,
        "saved_count": saved,
        "errors": errors,
        "duration_ms": duration_ms,
    }


def _find_match(db, league_id: str, team_id: str, is_home: bool, match_date: Optional[str]):
    """按日期 + 主客队定位本库 match（Understat 无 match_id，需日期对齐）。

    match_date 形如 "2026-08-15 12:30:00"，取前 10 位；本库 match_date 为 DATE。
    精确到日（+ 主客过滤），匹配唯一场次。
    """
    if not match_date or not team_id:
        return None
    from db.models import Match

    day = str(match_date)[:10]
    q = db.query(Match).filter(
        Match.league_id == league_id,
        Match.match_date == day,
    )
    if is_home:
        q = q.filter(Match.home_team_id == team_id)
    else:
        q = q.filter(Match.away_team_id == team_id)
    return q.first()
