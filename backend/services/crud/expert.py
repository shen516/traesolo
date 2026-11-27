from typing import Optional

from services.crud._common import *


class ExpertService:
    """专家与推荐内容服务（只读为主，仅供学习研究展示，不构成投注建议）。"""

    @staticmethod
    def list_active(db: Session, specialty: Optional[str] = None, limit: int = 20):
        q = db.query(Expert).filter(Expert.is_active.is_(True))
        if specialty:
            q = q.filter(Expert.specialty == specialty)
        return (
            q.order_by(Expert.sort_order, Expert.streak.desc(), Expert.id)
            .limit(limit)
            .all()
        )

    @staticmethod
    def get(db: Session, expert_id: int):
        return db.query(Expert).filter(Expert.id == expert_id).first()

    @staticmethod
    def list_recommendations(
        db: Session,
        expert_id: Optional[int] = None,
        sport: Optional[str] = None,
        limit: int = 20,
    ):
        q = db.query(ExpertRecommendation)
        if expert_id is not None:
            q = q.filter(ExpertRecommendation.expert_id == expert_id)
        if sport:
            q = q.filter(ExpertRecommendation.sport == sport)
        return (
            q.order_by(ExpertRecommendation.created_at.desc(), ExpertRecommendation.id.desc())
            .limit(limit)
            .all()
        )
