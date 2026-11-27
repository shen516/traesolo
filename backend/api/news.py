"""资讯 API（CMS 式，只读，仅展示官方信息/分析，不构成投注建议）。"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from api.authz import RequireNewsRead
from api.deps import get_current_user
from db.database import get_db
from db.models import User
from services import NewsService

router = APIRouter()


@router.get("", dependencies=[RequireNewsRead])
async def list_news(
    category: Optional[str] = Query(None, description="资讯 / 分析 / 数据 / 公告"),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """资讯列表（仅展示官方信息与分析）。"""
    rows = NewsService.list_published(db, category=category, limit=limit)
    return {
        "items": [
            {
                "id": r.id,
                "title": r.title,
                "summary": r.summary,
                "category": r.category,
                "cover_image": r.cover_image,
                "author": r.author,
                "source": r.source,
                "tags": (r.tags.split(",") if r.tags else []),
                "view_count": r.view_count,
                "published_at": r.published_at.isoformat() if r.published_at else None,
            }
            for r in rows
        ]
    }


@router.get("/{article_id}", dependencies=[RequireNewsRead])
async def get_news(
    article_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """资讯详情（仅展示官方信息与分析）。"""
    article = NewsService.get(db, article_id)
    if not article:
        raise HTTPException(status_code=404, detail="资讯不存在")
    return {
        "id": article.id,
        "title": article.title,
        "summary": article.summary,
        "content": article.content,
        "category": article.category,
        "cover_image": article.cover_image,
        "author": article.author,
        "source": article.source,
        "tags": (article.tags.split(",") if article.tags else []),
        "view_count": article.view_count,
        "published_at": article.published_at.isoformat() if article.published_at else None,
        "note": "仅供学习研究，不构成投注建议。",
    }
