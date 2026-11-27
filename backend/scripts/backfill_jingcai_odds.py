"""一次性回补竞彩历史赔率（update-only，仅供学习研究分析，不构成投注建议）。

从指定起始日期逐日回补 trade.500.com/jczq 历史页收盘 SP（胜平负/让球/比分），
只更新库中已有场次的赔率，不新建比赛/球队/联赛，不写赔率快照。
历史页 SP 为销售期最后价（开赛前已知，无前视），供市场赔率融合训练/回测。

用法（在 backend 目录下，Windows）：
    .venv 下 python.exe scripts/backfill_jingcai_odds.py --start 2024-07-01
    # 常用参数：
    #   --end YYYY-MM-DD    回补截止日（默认昨天）
    #   --sleep 1.0         每个销售日之间的间隔秒数（防反爬，默认 1.0）
    #   --enable-task       回补结束后启用 jingcai_bf_history_crawl 定时任务（增量兜底）

幂等可断点续跑：值不变不写库，中断后重跑会跳过已补日期的重复写入。
"""
import argparse
import logging
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
logger = logging.getLogger("backfill_jingcai_odds")


def parse_args():
    parser = argparse.ArgumentParser(description="竞彩历史赔率回补（update-only）")
    parser.add_argument("--start", required=True, help="回补起始日 YYYY-MM-DD（含）")
    parser.add_argument("--end", default=None, help="回补截止日 YYYY-MM-DD（含，默认昨天）")
    parser.add_argument("--sleep", type=float, default=1.0, help="销售日间隔秒数（默认 1.0）")
    parser.add_argument(
        "--enable-task", action="store_true",
        help="回补结束后启用 jingcai_bf_history_crawl 定时任务",
    )
    return parser.parse_args()


def enable_bf_history_task() -> bool:
    """启用 jingcai_bf_history_crawl 定时任务（写 DB，后端下次启动时恢复生效）。"""
    from db.database import SessionLocal
    from db.models import ScheduledTaskStatus

    db = SessionLocal()
    try:
        row = (
            db.query(ScheduledTaskStatus)
            .filter(ScheduledTaskStatus.task_id == "jingcai_bf_history_crawl")
            .first()
        )
        if row is None:
            row = ScheduledTaskStatus(
                task_id="jingcai_bf_history_crawl",
                is_enabled=True,
                interval_minutes=360,
            )
            db.add(row)
        else:
            row.is_enabled = True
            row.interval_minutes = 360
        db.commit()
        return True
    except Exception as e:
        db.rollback()
        logger.error("启用定时任务失败: %s", e)
        return False
    finally:
        db.close()


def main() -> int:
    args = parse_args()
    try:
        start = datetime.strptime(args.start, "%Y-%m-%d").date()
    except ValueError:
        logger.error("--start 日期格式错误，应为 YYYY-MM-DD")
        return 1
    end = (
        datetime.strptime(args.end, "%Y-%m-%d").date()
        if args.end
        else date.today() - timedelta(days=1)
    )
    if start > end:
        logger.error("--start 晚于 --end")
        return 1

    from services.crawler_service import crawler_service

    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    total_days = len(days)
    logger.info(
        "回补区间 %s ~ %s，共 %d 个自然日（每日 2 页请求，间隔 %.1fs）",
        start, end, total_days, args.sleep,
    )

    agg = {"found": 0, "nspf": 0, "saved": 0, "updated": 0, "skipped": 0, "failed": 0}
    for idx, day in enumerate(days, 1):
        try:
            result = crawler_service.crawl_jingcai_odds_backfill_day(day)
        except Exception as e:
            logger.error("[%d/%d] %s 回补异常: %s", idx, total_days, day, e)
            agg["failed"] += 1
            time.sleep(args.sleep)
            continue
        if result.get("status") != "success":
            logger.warning("[%d/%d] %s 失败: %s", idx, total_days, day, result.get("error"))
            agg["failed"] += 1
        else:
            agg["found"] += result.get("found_count", 0)
            agg["nspf"] += result.get("nspf_count", 0)
            agg["saved"] += result.get("saved_count", 0)
            agg["updated"] += result.get("updated_count", 0)
            agg["skipped"] += result.get("skipped_count", 0)
            logger.info(
                "[%d/%d] %s 找到 %s 场（含NSPF %s）更新 %s 跳过 %s",
                idx, total_days, day,
                result.get("found_count", 0), result.get("nspf_count", 0),
                result.get("updated_count", 0), result.get("skipped_count", 0),
            )
        time.sleep(args.sleep)

    logger.info(
        "回补完成：%d 日，找到 %d 场（含NSPF %d），更新 %d 场，跳过（库中不存在）%d 场，失败 %d 日",
        total_days, agg["found"], agg["nspf"], agg["updated"], agg["skipped"], agg["failed"],
    )

    if args.enable_task:
        if enable_bf_history_task():
            logger.info(
                "已启用定时任务 jingcai_bf_history_crawl（6 小时增量回补近 90 天）；"
                "正在运行的后端需重启后生效"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
