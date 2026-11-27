"""模拟选号单 API——只落 simulation_picks 表，绝不写 predictions 表。

仅供学习研究/数据分析，不构成投注建议。
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from api.authz import RequireSimulationPick
from api.deps import get_current_user
from db.database import get_db
from db.models import User
from services import SimulationPickService

router = APIRouter()


class SimulationPickCreate(BaseModel):
    match_id: Optional[str] = None
    sport: str = "football"
    match_desc: Optional[str] = None
    league_name: Optional[str] = None
    home_team: Optional[str] = None
    away_team: Optional[str] = None
    match_time: Optional[str] = None
    pick: Optional[str] = None
    confidence: Optional[float] = None
    odds: Optional[float] = None


@router.get("", dependencies=[RequireSimulationPick])
async def list_picks(
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """我的模拟选号单（仅供学习研究）。"""
    rows = SimulationPickService.list_user(db, current.id, limit=limit)
    return {
        "items": [
            {
                "id": r.id,
                "match_id": r.match_id,
                "sport": r.sport,
                "match_desc": r.match_desc,
                "league_name": r.league_name,
                "home_team": r.home_team,
                "away_team": r.away_team,
                "match_time": r.match_time,
                "pick": r.pick,
                "confidence": float(r.confidence) if r.confidence is not None else None,
                "odds": float(r.odds) if r.odds is not None else None,
                "status": r.status,
                "note": r.note,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
        "note": "仅供学习研究，不构成投注建议。",
    }


@router.post("", dependencies=[RequireSimulationPick])
async def create_pick(
    body: SimulationPickCreate,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """保存一条模拟选号单（只落 simulation_picks，不写 predictions 表）。"""
    if not body.pick:
        raise HTTPException(status_code=400, detail="缺少选号方向")
    row = SimulationPickService.create(db, current.id, body.model_dump())
    return {
        "id": row.id,
        "match_id": row.match_id,
        "sport": row.sport,
        "pick": row.pick,
        "confidence": float(row.confidence) if row.confidence is not None else None,
        "odds": float(row.odds) if row.odds is not None else None,
        "status": row.status,
        "note": row.note,
    }
