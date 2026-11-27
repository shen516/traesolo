from typing import Optional

from services.crud._common import *


class NewsService:
    """资讯内容服务（CMS 式，只读为主；仅展示官方信息/分析，不构成投注建议）。"""

    @staticmethod
    def list_published(db: Session, category: Optional[str] = None, limit: int = 20):
        q = db.query(NewsArticle).filter(NewsArticle.is_published.is_(True))
        if category:
            q = q.filter(NewsArticle.category == category)
        return (
            q.order_by(
                NewsArticle.published_at.desc().nullslast(),
                NewsArticle.created_at.desc(),
            )
            .limit(limit)
            .all()
        )

    @staticmethod
    def get(db: Session, article_id: int):
        return db.query(NewsArticle).filter(NewsArticle.id == article_id).first()
