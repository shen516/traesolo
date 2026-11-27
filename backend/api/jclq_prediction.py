"""竞彩篮球预测模型 API（只读分析，无投注功能）。

与竞彩足球 predictions 平行（独立路由 /jingcai/lq-prediction），
提供：按玩法查询预测、手动计算（管理用）、历史命中率回测、汇总报表。
仅输出概率与建议方向（概率最大项），不输出投注金额/期望值，
不构成投注建议；仅供学习研究与数据分析。
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from db.database import get_db
from db.models import User
from api.deps import get_current_user, require_permissions
from services import jclq_prediction_service as svc
from services import jclq_trade_service as trade_svc

router = APIRouter()

PLAY_KEYS = ("dg", "hhgg", "sf", "rfsf", "dxf", "sfc")
SELECT_PLAY_KEYS = ("sf", "rfsf", "dxf", "sfc")

BET_NOTE = "仅供学习研究与数据分析，不构成投注建议。"


@router.get("/matches", dependencies=[Depends(require_permissions("jingcai:config", "jingcai:manage", "match:jingcai_bf", "match:jingcai_lq"))])
async def jclq_predictions(
    play: str = Query("sf", description="玩法: dg/hhgg/sf/rfsf/dxf/sfc"),
    process_date: Optional[str] = Query(None, description="销售日 YYYY-MM-DD"),
    league_name: Optional[str] = Query(None),
    limit: int = Query(500, ge=1, le=500),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    if play not in PLAY_KEYS:
        raise HTTPException(status_code=400, detail=f"无效玩法: {play}")
    rows = svc.query_predictions(
        db, play=play, process_date=process_date,
        league_name=league_name, limit=limit,
    )
    return {
        "play": play,
        "count": len(rows),
        "matches": rows,
        "model_version": svc.MODEL_VERSION,
        "method": svc.METHOD,
        "note": BET_NOTE,
        "dates": svc.list_dates(db),
    }


@router.get("/dates", dependencies=[Depends(require_permissions("jingcai:config", "jingcai:manage", "match:jingcai_bf", "match:jingcai_lq"))])
async def jclq_prediction_dates(db: Session = Depends(get_db), current: User = Depends(get_current_user)):
    return {"dates": svc.list_dates(db)}


@router.post("/calculate", dependencies=[Depends(require_permissions("jingcai:manage", "schedule:manage", "match:jingcai_lq"))])
async def jclq_calculate(
    process_date: Optional[str] = Query(None, description="销售日 YYYY-MM-DD（缺省最近有赔率的销售日）"),
    recalculate: bool = Query(False, description="是否重算已存在的记录"),
    limit: int = Query(500, ge=1, le=1000),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """基于市场赔率 + 历史赛果对场次计算并落库预测（管理用）。"""
    # 取待预测场次：默认最近有赔率的销售日
    from db import models
    q = db.query(models.JclqMatchOdds)
    if process_date:
        q = q.filter(models.JclqMatchOdds.process_date == process_date)
    else:
        latest = trade_svc.list_dates(db)
        if not latest:
            return {"predicted": 0, "skipped": 0, "message": "无可用赔率数据"}
        q = q.filter(models.JclqMatchOdds.process_date == latest[0])
    recs = q.limit(min(int(limit), 1000)).all()

    if not recalculate:
        # 只算未预测的场次
        recs = [r for r in recs if not _has_prediction(db, r.process_id, r.process_date)]
    stats = svc.calculate_and_store(db, recs)
    stats["skipped"] = len(recs) - stats.get("predicted", 0) if recalculate else 0
    stats["message"] = "竞篮预测计算完成"
    return stats


def _has_prediction(db: Session, process_id: str, process_date: str) -> bool:
    from db import models
    return (
        db.query(models.JclqPrediction.id)
        .filter_by(process_id=process_id, process_date=process_date)
        .first()
        is not None
    )


@router.get("/history", dependencies=[Depends(require_permissions("jingcai:config", "jingcai:manage", "match:jingcai_bf", "match:jingcai_lq"))])
async def jclq_prediction_history(
    play: str = Query("sf", description="玩法: sf/rfsf/dxf/sfc"),
    days_back: int = Query(7, ge=1, le=30),
    window_days: Optional[int] = Query(None, ge=1, le=180, description="回看窗口天数（优先于 days_back）"),
    min_sample: int = Query(10, ge=1, le=1000, description="分桶最小样本数，低于则标记样本不足"),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """历史预测命中率回测（基于已完赛样本，分玩法/联赛/置信度分桶，仅供分析）。"""
    if play not in SELECT_PLAY_KEYS:
        raise HTTPException(status_code=400, detail=f"无效玩法: {play}")
    report = svc.backtest_predictions(
        db, play=play, days_back=days_back,
        window_days=window_days, min_sample=min_sample,
    )
    report["note"] = BET_NOTE
    return report


@router.get("/summary", dependencies=[Depends(require_permissions("jingcai:config", "jingcai:manage", "match:jingcai_bf", "match:jingcai_lq"))])
async def jclq_prediction_summary(
    process_date: Optional[str] = Query(None, description="销售日 YYYY-MM-DD"),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """预测汇总报表（仅供分析，不构成投注建议）。"""
    return svc.summarize_predictions(db, process_date=process_date)
