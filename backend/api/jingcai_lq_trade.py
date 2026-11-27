"""竞彩篮球全玩法数据 API（只读，无投注功能）。

与竞彩足球 jingcai_trade 完全平行（独立路由 /jingcai/lq-trade），
不做选号计算 / 过关方式 / 赛果校验端点。
仅供学习研究与数据分析；任何接口/文案不构成投注建议。
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from db.database import get_db
from db.models import User
from api.deps import get_current_user, require_permissions
from services import jclq_trade_service as svc

router = APIRouter()

# 玩法 key → 允许值（视图玩法 dg/hhgg + 落库玩法）
PLAY_KEYS = ("dg", "hhgg", "sf", "rfsf", "dxf", "sfc")
# 落库玩法 key（用于 sp-changes 过滤）
SELECT_PLAY_KEYS = ("sf", "rfsf", "dxf", "sfc")


@router.get("/matches", dependencies=[Depends(require_permissions("jingcai:config", "jingcai:manage", "match:jingcai_bf", "match:jingcai_lq"))])
async def jclq_matches(
    play: str = Query("dg", description="玩法: dg/hhgg/sf/rfsf/dxf/sfc"),
    process_date: Optional[str] = Query(None, description="销售日 YYYY-MM-DD"),
    league_name: Optional[str] = Query(None),
    only_single: bool = Query(False, description="只看可单关"),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    if play not in PLAY_KEYS:
        raise HTTPException(status_code=400, detail=f"无效玩法: {play}")

    rows = svc.query_matches(
        db,
        play=play,
        process_date=process_date,
        league_name=league_name,
        only_single=only_single,
    )
    return {
        "play": play,
        "count": len(rows),
        "matches": rows,
        "option_order": svc.option_order(play if play in SELECT_PLAY_KEYS else "sf"),
        "dates": svc.list_dates(db),
    }


@router.get("/dates", dependencies=[Depends(require_permissions("jingcai:config", "jingcai:manage", "match:jingcai_bf", "match:jingcai_lq"))])
async def jclq_dates(db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    return {"dates": svc.list_dates(db)}


@router.post("/refresh", dependencies=[Depends(require_permissions("jingcai:manage", "schedule:manage", "match:jingcai_lq"))])
async def jclq_refresh(
    days_ahead: int = Query(7, ge=1, le=14, description="向前抓取天数"),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """手动触发一次全玩法采集（管理用）。"""
    from services.jclq_trade_crawler import JclqTradeCrawler

    crawler = JclqTradeCrawler()
    rows = crawler.crawl(days_ahead=days_ahead)
    stats = svc.upsert_crawl_result(db, rows)
    return {"message": "竞篮全玩法刷新完成", "stats": stats}


@router.post("/history", dependencies=[Depends(require_permissions("jingcai:manage", "schedule:manage", "match:jingcai_lq"))])
async def jclq_history(
    days_back: int = Query(7, ge=1, le=7, description="向后回补天数（篮球源站仅约 7 天回溯）"),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """历史数据回补：抓取近 days_back 个销售日的全玩法 SP 与赛果并回填。

    仅供分析对照，不构成投注建议。
    """
    from services.crawler_service import CrawlerService

    svc2 = CrawlerService()
    result = svc2.crawl_jclq_trade_history(days_back=days_back, crawl_type="manual")
    return result


@router.get("/sp-changes", dependencies=[Depends(require_permissions("jingcai:config", "jingcai:manage", "match:jingcai_bf", "match:jingcai_lq"))])
async def jclq_sp_changes(
    play: Optional[str] = Query(None, description="玩法过滤: sf/rfsf/dxf/sfc"),
    only_alert: bool = Query(False, description="只看告警"),
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """最近 SP 异动记录（仅供分析，不构成投注建议）。"""
    if play and play not in SELECT_PLAY_KEYS:
        raise HTTPException(status_code=400, detail=f"无效玩法: {play}")
    changes = svc.query_sp_changes(db, play=play, only_alert=only_alert, limit=limit)
    return {"changes": changes, "count": len(changes), "threshold": svc.SP_ALERT_THRESHOLD, "note": svc.BET_NOTE}


@router.get("/export", dependencies=[Depends(require_permissions("jingcai:config", "jingcai:manage", "match:jingcai_bf", "match:jingcai_lq"))])
async def jclq_export(
    process_date: Optional[str] = Query(None, description="销售日 YYYY-MM-DD"),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """导出全玩法数据为 CSV（仅供分析，不构成投注建议）。"""
    import csv
    import io

    rows = svc.export_matches(db, process_date=process_date)
    buf = io.StringIO()
    writer = csv.writer(buf)
    header = [label for _, label in svc.EXPORT_COLUMNS]
    writer.writerow(header)
    for r in rows:
        writer.writerow([r.get(key, "") for key, _ in svc.EXPORT_COLUMNS])
    csv_text = "\ufeff" + buf.getvalue()  # BOM for Excel UTF-8
    filename = f"jclq_trade_{process_date or 'latest'}.csv"
    from fastapi.responses import Response

    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/summary", dependencies=[Depends(require_permissions("jingcai:config", "jingcai:manage", "match:jingcai_bf", "match:jingcai_lq"))])
async def jclq_summary(
    process_date: Optional[str] = Query(None, description="销售日 YYYY-MM-DD"),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """按销售日/玩法汇总统计报表（仅供分析，不构成投注建议）。"""
    return svc.summarize_matches(db, process_date=process_date)
