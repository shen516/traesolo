"""Understat 数据源可达性哨兵（P3-1 位置级 xG 摸底结论落地）。

摸底结论修正（2026-11-14 实测）：Understat 为位置级 xG 首选源；站点 nginx
直出可达（无 IP 屏蔽、无 Cloudflare 挑战），但全站返回维护通知页
"We will come back soon"。正式接入前先跑每日 1 GET 轻量探测，探明服务
恢复（maintenance → reachable）后再启动接入。

判定四态（探测 https://understat.com/league/EPL 单页）：
- reachable   : HTTP 200 且页面含 datesData 特征（后续接入最低垂果实路径可用）
- maintenance : HTTP 200 但返回维护通知页（实测 2026-11-14 为 "We will come
                 back soon" 壳页；站点 nginx 直出可达，服务未恢复）
- degraded    : HTTP 200 且非维护页但缺特征（页面改版，接入前需重新摸底）
- blocked     : 非 200 / 超时 / 连接失败（出口 IP 屏蔽或网络故障）

每次探测写一条 crawl_logs（crawl_type=understat_probe），在采集日志页可查
历史轨迹；「连续 N 天 reachable」达成后再启动位置级 xG 正式接入。
哨兵自身执行成功不等于数据源可达：verdict=blocked/maintenance 时任务
status 仍为 success（探测本身完成了），避免污染任务失败告警。
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Dict

import requests

logger = logging.getLogger(__name__)

PROBE_URL = "https://understat.com/league/EPL"
PROBE_TIMEOUT = 15
PAGE_FEATURE = "datesData"  # league 页内嵌全季比赛级 xG 数据的脚本特征
MAINTENANCE_MARKERS = ("we will come back", "be right back", "under maintenance")
CRAWL_TYPE = "understat_probe"  # String(20)，15 字符
CRAWL_CATEGORY = "sentinel"


def _probe_once() -> Dict:
    """单次 GET 探测，返回四态判定明细（不抛异常）。"""
    started = datetime.now()
    probe: Dict = {
        "url": PROBE_URL,
        "verdict": "blocked",
        "http_status": None,
        "has_feature": False,
        "elapsed_ms": None,
        "error": None,
    }
    try:
        resp = requests.get(
            PROBE_URL,
            timeout=PROBE_TIMEOUT,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "en-US,en;q=0.9",
            },
        )
        probe["http_status"] = int(resp.status_code)
        body = (resp.text or "")
        probe["has_feature"] = PAGE_FEATURE in body
        if resp.status_code == 200:
            if probe["has_feature"]:
                probe["verdict"] = "reachable"
            elif any(m in body.lower() for m in MAINTENANCE_MARKERS):
                probe["verdict"] = "maintenance"
            else:
                probe["verdict"] = "degraded"
        else:
            probe["verdict"] = "blocked"
    except requests.RequestException as e:
        probe["error"] = f"{type(e).__name__}: {e}"
        probe["verdict"] = "blocked"
    finally:
        probe["elapsed_ms"] = int((datetime.now() - started).total_seconds() * 1000)
    return probe


def probe_understat_availability(session_factory=None) -> Dict:
    """每日哨兵入口：探测 Understat 可达性并落一条 crawl_logs。

    无论数据源是否可达，函数都返回 status=success（探测执行成功）；
    仅当写日志/内部异常时才 failed。永不抛异常，保证调度安全。
    """
    started = datetime.now()
    from db.database import SessionLocal
    from db.models import CrawlLog

    factory = session_factory or SessionLocal
    status = "success"
    error_message = None
    probe = _probe_once()
    try:
        db = factory()
        try:
            db.add(
                CrawlLog(
                    crawl_type=CRAWL_TYPE,
                    crawl_category=CRAWL_CATEGORY,
                    league_id="EPL",
                    league_name="Understat 可达性哨兵",
                    found_count=1,
                    saved_count=1 if probe["verdict"] == "reachable" else 0,
                    status="success",
                    crawled_data=json.dumps(probe, ensure_ascii=False),
                    started_at=started,
                    finished_at=datetime.now(),
                    duration_ms=probe["elapsed_ms"],
                )
            )
            db.commit()
        finally:
            db.close()
    except Exception as e:  # 日志落库失败不影响探测结论返回
        logger.error("Understat sentinel failed to save crawl log: %s", e)
        status = "failed"
        error_message = str(e)

    logger.info("Understat probe: verdict=%s http=%s", probe["verdict"], probe["http_status"])
    return {
        "status": status,
        "error_message": error_message,
        **probe,
    }
