from typing import Optional

from services.crud._common import *


class SimulationPickService:
    """模拟选号单服务——复用模拟预测结果，只落此表，绝不写 predictions 表。

    仅供学习研究/数据分析，不构成投注建议；note 字段常驻合规声明。
    """

    @staticmethod
    def create(db: Session, user_id: int, data: dict):
        row = SimulationPick(
            user_id=user_id,
            match_id=data.get("match_id"),
            sport=data.get("sport") or "football",
            match_desc=data.get("match_desc"),
            league_name=data.get("league_name"),
            home_team=data.get("home_team"),
            away_team=data.get("away_team"),
            match_time=data.get("match_time"),
            pick=data.get("pick"),
            confidence=data.get("confidence"),
            odds=data.get("odds"),
            status="pending",
            note=data.get("note") or "仅供学习研究，不构成投注建议",
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row

    @staticmethod
    def list_user(db: Session, user_id: int, limit: int = 50):
        return (
            db.query(SimulationPick)
            .filter(SimulationPick.user_id == user_id)
            .order_by(SimulationPick.created_at.desc())
            .limit(limit)
            .all()
        )
