#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""500 技术统计历史回补（P2 第二统计源）。

对完赛但无任何射门统计且有 fixture_id 的场次，从
odds.500.com/fenxi/stat-{fixture_id}.shtml 回补球队级 match_team_stats
（source='500_fenxi'）。幂等：已有球员/球队统计的场次自动跳过，可断点续跑。

用法（backend 目录下）：
  python scripts/backfill_500_team_stats.py --dry-run            # 只看候选规模
  python scripts/backfill_500_team_stats.py --limit 500         # 分批跑
  python scripts/backfill_500_team_stats.py --league UCL,ECH     # 指定联赛
  python scripts/backfill_500_team_stats.py --cross-validate 100  # 顺带双源交叉校验采样
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import distinct  # noqa: E402

from db.database import SessionLocal  # noqa: E402
from db.models import CrawlLog, Match, MatchPlayerStat, MatchTeamStat  # noqa: E402
from services.crud.match_team_stat import MatchTeamStatService  # noqa: E402
from services.five00_fenxi_crawler import five00_fenxi_crawler  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("backfill_500_team_stats")


def get_candidates(db: Session, leagues: list[str] | None):
    """无任何射门统计且有 fixture_id 的完赛场次。"""
    player_mids = {r[0] for r in db.query(distinct(MatchPlayerStat.match_id)).all()}
    team_mids = {r[0] for r in db.query(distinct(MatchTeamStat.match_id)).all()}
    rows = (
        db.query(Match)
        .filter(
            Match.status == "finished",
            Match.home_goals.isnot(None),
            Match.fixture_id.isnot(None),
        )
        .order_by(Match.match_date.desc())
        .all()
    )
    out = []
    for m in rows:
        fid = str(m.fixture_id or "").strip()
        if not fid or not m.home_team_id or not m.away_team_id:
            continue
        if m.home_team_id == m.away_team_id:
            continue  # 脏数据：主客映射成同一队（LS19879 等个别场次）
        if m.id in player_mids or m.id in team_mids:
            continue
        if leagues and (m.league_id or "") not in leagues:
            continue
        out.append(m)
    return out


def get_cross_validate_candidates(db: Session, n: int, leagues: list[str] | None):
    """有 ESPN 球员统计但无 500 行的场次（按联赛均衡抽样）。"""
    fenxi_mids = {
        r[0]
        for r in db.query(distinct(MatchTeamStat.match_id))
        .filter(MatchTeamStat.source == "500_fenxi")
        .all()
    }
    player_mids = {r[0] for r in db.query(distinct(MatchPlayerStat.match_id)).all()}
    by_league: dict[str, list] = {}
    rows = (
        db.query(Match)
        .filter(
            Match.status == "finished",
            Match.home_goals.isnot(None),
            Match.fixture_id.isnot(None),
        )
        .order_by(Match.match_date.desc())
        .limit(20000)
        .all()
    )
    for m in rows:
        if m.id not in player_mids or m.id in fenxi_mids:
            continue
        if not str(m.fixture_id or "").strip() or not m.home_team_id or not m.away_team_id:
            continue
        if m.home_team_id == m.away_team_id:
            continue  # 脏数据：主客映射成同一队
        if leagues and (m.league_id or "") not in leagues:
            continue
        by_league.setdefault(m.league_id or "NONE", []).append(m)
    if not by_league:
        return []
    per_league = max(1, n // len(by_league))
    picked: list = []
    for ms in by_league.values():
        picked.extend(ms[:per_league])
    return picked[:n]


def run_backfill(db: Session, args) -> dict:
    leagues = [x.strip().upper() for x in args.league.split(",")] if args.league else None
    candidates = get_candidates(db, leagues)
    logger.info("候选场次 %d（无统计 + 有 fixture_id）", len(candidates))
    if args.limit:
        candidates = candidates[: args.limit]
        logger.info("limit=%d，本轮处理 %d 场", args.limit, len(candidates))

    ok, empty, fail_rows = 0, 0, 0
    fail_by_league: dict[str, int] = {}
    started = time.time()
    for i, m in enumerate(candidates, 1):
        fid = str(m.fixture_id or "").strip()
        try:
            rows = five00_fenxi_crawler.crawl_team_shots(
                fid, m.home_team_id, m.away_team_id
            )
        except Exception as e:
            rows = []
            logger.warning("crawl %s (%s %s) error: %s", fid, m.league_id, m.match_date, e)
        if rows:
            fail_rows += MatchTeamStatService.upsert_for_match(db, m.id, rows)
            ok += 1
        else:
            empty += 1
            fail_by_league[m.league_id or "NONE"] = (
                fail_by_league.get(m.league_id or "NONE", 0) + 1
            )
        if i % 50 == 0:
            logger.info("进度 %d/%d：成功 %d、无数据 %d（%.0f 秒）",
                        i, len(candidates), ok, empty, time.time() - started)
        if i < len(candidates):
            time.sleep(args.sleep)
    return {
        "candidates": len(candidates),
        "success_matches": ok,
        "saved_rows": fail_rows,
        "no_data_matches": empty,
        "no_data_by_league": fail_by_league,
        "elapsed_seconds": round(time.time() - started, 1),
    }


def run_cross_validate(db: Session, args) -> int:
    leagues = [x.strip().upper() for x in args.league.split(",")] if args.league else None
    samples = get_cross_validate_candidates(db, args.cross_validate, leagues)
    logger.info("交叉校验采样 %d 场（有 ESPN 球员统计、无 500 行）", len(samples))
    saved = 0
    for m in samples:
        fid = str(m.fixture_id or "").strip()
        try:
            rows = five00_fenxi_crawler.crawl_team_shots(
                fid, m.home_team_id, m.away_team_id
            )
        except Exception as e:
            logger.warning("cross-validate %s error: %s", fid, e)
            rows = []
        if rows:
            saved += MatchTeamStatService.upsert_for_match(db, m.id, rows)
        time.sleep(args.sleep)
    logger.info("交叉校验落库 %d 行（source=500_fenxi，与 ESPN 行并存）", saved)
    return saved


def main():
    parser = argparse.ArgumentParser(description="500 技术统计历史回补")
    parser.add_argument("--league", default="", help="逗号分隔联赛过滤，如 UCL,ECH")
    parser.add_argument("--limit", type=int, default=0, help="本轮最多处理场次")
    parser.add_argument("--sleep", type=float, default=0.4, help="请求间隔秒")
    parser.add_argument("--dry-run", action="store_true", help="只统计候选规模")
    parser.add_argument("--cross-validate", type=int, default=0,
                        help="对有 ESPN 统计的场次抽样落库 500 行做双源交叉校验")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        if args.dry_run:
            leagues = [x.strip().upper() for x in args.league.split(",")] if args.league else None
            candidates = get_candidates(db, leagues)
            by_league: dict[str, int] = {}
            for m in candidates:
                by_league[m.league_id or "NONE"] = by_league.get(m.league_id or "NONE", 0) + 1
            print(json.dumps({
                "total": len(candidates),
                "by_league": dict(sorted(by_league.items(), key=lambda x: -x[1])),
            }, ensure_ascii=False, indent=2))
            return

        run_started = datetime.now()
        result = run_backfill(db, args)
        if args.cross_validate:
            run_cross_validate(db, args)

        from services.data_quality_service import DataQualityService
        consistency = DataQualityService().cross_source_consistency(db)
        result["cross_source"] = consistency
        logger.info("回补完成：%s", json.dumps(result, ensure_ascii=False, default=str))

        db.add(CrawlLog(
            crawl_type="fenxi_stats_bf",
            crawl_category="match_player",
            found_count=result["candidates"],
            saved_count=result["saved_rows"],
            crawled_data=json.dumps(result, ensure_ascii=False, default=str),
            status="success",
            started_at=run_started,
            finished_at=datetime.now(),
            duration_ms=int((result.get("elapsed_seconds") or 0) * 1000),
        ))
        db.commit()
        logger.info("CrawlLog 已记录（fenxi_stats_bf）")
    finally:
        db.close()


if __name__ == "__main__":
    main()
