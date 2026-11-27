"""专家与推荐 API（只读，仅供学习研究展示，不构成投注建议）。"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from api.authz import RequireExpertRead
from api.deps import get_current_user
from db.database import get_db
from db.models import User
from services import ExpertService

router = APIRouter()


@router.get("", dependencies=[RequireExpertRead])
async def list_experts(
    specialty: Optional[str] = Query(None, description="football / basketball"),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """专家列表（连中榜，按连中数排序，仅供分析展示）。"""
    rows = ExpertService.list_active(db, specialty=specialty, limit=limit)
    return {
        "items": [
            {
                "id": r.id,
                "name": r.name,
                "nickname": r.nickname,
                "avatar": r.avatar,
                "specialty": r.specialty,
                "description": r.description,
                "streak": r.streak,
                "total_picks": r.total_picks,
                "hit_rate": float(r.hit_rate) if r.hit_rate is not None else None,
            }
            for r in rows
        ]
    }


@router.get("/{expert_id}", dependencies=[RequireExpertRead])
async def get_expert(
    expert_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """专家详情 + 近推荐单（仅供分析展示）。"""
    expert = ExpertService.get(db, expert_id)
    if not expert:
        raise HTTPException(status_code=404, detail="专家不存在")
    recs = ExpertService.list_recommendations(db, expert_id=expert_id, limit=20)
    return {
        "id": expert.id,
        "name": expert.name,
        "nickname": expert.nickname,
        "avatar": expert.avatar,
        "specialty": expert.specialty,
        "description": expert.description,
        "streak": expert.streak,
        "total_picks": expert.total_picks,
        "hit_rate": float(expert.hit_rate) if expert.hit_rate is not None else None,
        "recommendations": [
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
                "analysis": r.analysis,
                "status": r.status,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in recs
        ],
        "note": "仅供学习研究，不构成投注建议。",
    }
