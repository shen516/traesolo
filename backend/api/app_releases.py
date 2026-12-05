"""App 发布版本 API（发版登记 + 历史版本查询，仅供学习研究，不构成投注建议）。"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.authz import RequireLogin, RequireReleaseManage
from db.database import get_db
from db.models import User
from services import AppReleaseService

router = APIRouter()


class AppReleaseCreate(BaseModel):
    """发版登记请求体。"""

    version: str = Field(..., description="完整版本号，如 1.0.0+2")
    version_name: str = Field(..., description="语义版本，如 1.0.0")
    build_number: int = Field(0, ge=0)
    platform: str = Field("android", description="android / ios")
    apk_filename: Optional[str] = None
    changelog: Optional[str] = None


def _to_dict(r):
    return {
        "id": r.id,
        "version": r.version,
        "version_name": r.version_name,
        "build_number": r.build_number,
        "platform": r.platform,
        "apk_filename": r.apk_filename,
        "changelog": r.changelog,
        "released_at": r.released_at.isoformat() if r.released_at else None,
    }


@router.get("", dependencies=[RequireLogin])
async def list_releases(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    platform: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """历史版本列表（分页，按发版时间降序）。登录即可读。"""
    items, total = AppReleaseService.list(db, limit=limit, offset=offset, platform=platform)
    return {
        "items": [_to_dict(r) for r in items],
        "total": total,
        "has_more": offset + len(items) < total,
    }


@router.get("/latest", dependencies=[RequireLogin])
async def latest_release(
    platform: Optional[str] = Query("android"),
    db: Session = Depends(get_db),
):
    """最新版本。"""
    r = AppReleaseService.get_latest(db, platform=platform or "android")
    if not r:
        return {"item": None}
    return {"item": _to_dict(r)}


@router.post("", dependencies=[RequireReleaseManage])
async def create_release(
    body: AppReleaseCreate,
    db: Session = Depends(get_db),
):
    """登记一次发版（需 release:manage，供打包脚本上报）。"""
    try:
        row = AppReleaseService.create(
            db,
            version=body.version,
            version_name=body.version_name,
            build_number=body.build_number,
            apk_filename=body.apk_filename,
            changelog=body.changelog,
            platform=body.platform,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"item": _to_dict(row)}
