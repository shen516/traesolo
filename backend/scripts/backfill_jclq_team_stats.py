# -*- coding: utf-8 -*-
"""竞篮 P2 球队攻防统计历史回补（jclq_team_stats）。

对已完赛（is_end=True）、有 fixture_id 且尚无 jclq_team_stats 行的场次，从
``odds.500.com/lq/shuju.php?id={fixture_id}`` 近期战绩表回补主客得失分
（source='500_fenxi'）。幂等：已有统计的场次自动跳过，可断点续跑。

注意：篮球 P2 源只提供「近 N 场得失分均值」（该队视角），无投篮/三分/罚球/
篮板/助攻/失误细分（源站技术统计为受限 JS 动态），故 jclq_team_stats 仅落
points_for/points_against，细分字段置空。

用法（backend 目录下）：
  python scripts/backfill_jclq_team_stats.py --dry-run      # 只看候选规模
  python scripts/backfill_jclq_team_stats.py --limit 200    # 分批跑
  python scripts/backfill_jclq_team_stats.py --days-back 30 # 只回补近 30 天
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import distinct  # noqa: E402

from db.database import SessionLocal  # noqa: E402
from db.models import CrawlLog, JclqMatchOdds, JclqTeamStat  # noqa: E402
from services.jclq_team_stats_crawler import jclq_team_stats_crawler  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("backfill_jclq_team_stats")


def get_candidates(db, days_back: int | None = None):
    """已完赛（is_end）、有 fixture_id 且无 jclq_team_stats 行的场次。"""
    have_mids = {
        r[0]
        for r in db.query(distinct(JclqTeamStat.match_id_500)).all()
    }
    q = (
        db.query(JclqMatchOdds)
        .filter(
            JclqMatchOdds.is_end.is_(True),
            JclqMatchOdds.fixture_id.isnot(None),
            JclqMatchOdds.home_team_id.isnot(None),
            JclqMatchOdds.away_team_id.isnot(None),
        )
        .order_by(JclqMatchOdds.process_date.desc())
    )
    if days_back:
        cutoff = (date.today() - timedelta(days=int(days_back))).strftime("%Y-%m-%d")
        q = q.filter(JclqMatchOdds.process_date >= cutoff)
    out = []
    for m in q.all():
        fid = str(m.fixture_id or "").strip()
        if not fid:
            continue
        if str(m.home_team_id or "") == str(m.away_team_id or ""):
            continue  # 脏数据：主客映射成同一队
        if fid in have_mids:
            continue
        out.append(m)
    return out


def upsert_team_stats(db, m) -> int:
    """对单场回补 jclq_team_stats，返回本次实际写入行数（0=已存在/无数据）。"""
    fid = str(m.fixture_id or "").strip()
    rows = jclq_team_stats_crawler.crawl_for_match(
        fid, str(m.home_team_id or ""), str(m.away_team_id or ""),
        m.home_name or "", m.away_name or "",
    )
    if not rows:
        return 0
    saved = 0
    for r in rows:
        existing = (
            db.query(JclqTeamStat)
            .filter_by(
                match_id_500=r["match_id_500"],
                team_id=r["team_id"],
                source=r["source"],
            )
            .first()
        )
        if existing:
            existing.points_for = r["points_for"]
            existing.points_against = r["points_against"]
        else:
            db.add(JclqTeamStat(
                match_id_500=r["match_id_500"],
                team_id=r["team_id"],
                is_home=r["is_home"],
                points_for=r["points_for"],
                points_against=r["points_against"],
                source=r["source"],
            ))
        saved += 1
    return saved


def run_backfill(db, args) -> dict:
    candidates = get_candidates(db, args.days_back)
    logger.info("候选场次 %d（已完赛 + 有 fixture_id + 无统计）", len(candidates))
    if args.limit:
        candidates = candidates[: args.limit]
        logger.info("limit=%d，本轮处理 %d 场", args.limit, len(candidates))

    ok, empty = 0, 0
    started = time.time()
    for i, m in enumerate(candidates, 1):
        fid = str(m.fixture_id or "").strip()
        try:
            saved = upsert_team_stats(db, m)
            db.commit()
        except Exception as e:  # noqa: BLE001
            db.rollback()
            saved = 0
            logger.warning("backfill %s (%s %s) error: %s", fid, m.process_date, m.match_num, e)
        if saved:
            ok += 1
        else:
            empty += 1
        if i % 50 == 0:
            logger.info("进度 %d/%d：成功 %d、无数据 %d（%.0f 秒）",
                        i, len(candidates), ok, empty, time.time() - started)
        if i < len(candidates):
            time.sleep(args.sleep)
    return {
        "candidates": len(candidates),
        "success_matches": ok,
        "no_data_matches": empty,
        "elapsed_seconds": round(time.time() - started, 1),
    }


def main():
    parser = argparse.ArgumentParser(description="竞篮 P2 球队攻防统计历史回补")
    parser.add_argument("--days-back", type=int, default=0,
                        help="只回补近 N 天（0=全部历史）")
    parser.add_argument("--limit", type=int, default=0, help="本轮最多处理场次")
    parser.add_argument("--sleep", type=float, default=0.4, help="请求间隔秒")
    parser.add_argument("--dry-run", action="store_true", help="只统计候选规模")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        if args.dry_run:
            candidates = get_candidates(db, args.days_back)
            print(json.dumps({
                "total": len(candidates),
                "by_date": _count_by_date(candidates),
            }, ensure_ascii=False, indent=2))
            return

        run_started = datetime.now()
        result = run_backfill(db, args)
        logger.info("回补完成：%s", json.dumps(result, ensure_ascii=False, default=str))

        db.add(CrawlLog(
            crawl_type="jclq_team_stats_bf",
            crawl_category="odds",
            found_count=result["candidates"],
            saved_count=result["success_matches"],
            crawled_data=json.dumps(result, ensure_ascii=False, default=str),
            status="success",
            started_at=run_started,
            finished_at=datetime.now(),
            duration_ms=int((result.get("elapsed_seconds") or 0) * 1000),
        ))
        db.commit()
        logger.info("CrawlLog 已记录（jclq_team_stats_bf）")
    finally:
        db.close()


def _count_by_date(candidates) -> dict:
    by_date: dict[str, int] = {}
    for m in candidates:
        d = str(m.process_date or "")[:10] or "NONE"
        by_date[d] = by_date.get(d, 0) + 1
    return dict(sorted(by_date.items(), key=lambda x: x[0]))


if __name__ == "__main__":
    main()
