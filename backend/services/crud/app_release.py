from typing import Optional, Tuple

from services.crud._common import *


class AppReleaseService:
    """App 发布版本记录服务（发版登记 + 历史版本查询）。"""

    @staticmethod
    def list(
        db: Session,
        limit: int = 20,
        offset: int = 0,
        platform: Optional[str] = None,
    ) -> Tuple[list, int]:
        """按发版时间降序分页，返回 (items, total)。"""
        q = db.query(AppRelease)
        if platform:
            q = q.filter(AppRelease.platform == platform)
        total = q.count()
        items = (
            q.order_by(AppRelease.released_at.desc(), AppRelease.id.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
        return items, total

    @staticmethod
    def create(
        db: Session,
        *,
        version: str,
        version_name: str,
        build_number: int,
        apk_filename: Optional[str] = None,
        changelog: Optional[str] = None,
        platform: str = "android",
    ) -> AppRelease:
        """登记一条发版记录（唯一约束 (version, platform) 冲突抛 ValueError）。"""
        existing = (
            db.query(AppRelease)
            .filter(
                AppRelease.version == version,
                AppRelease.platform == platform,
            )
            .first()
        )
        if existing:
            raise ValueError(f"版本 {version} ({platform}) 已存在")
        row = AppRelease(
            version=version,
            version_name=version_name,
            build_number=build_number,
            apk_filename=apk_filename,
            changelog=changelog,
            platform=platform,
            released_at=datetime.now(),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row

    @staticmethod
    def get_latest(db: Session, platform: str = "android") -> Optional[AppRelease]:
        return (
            db.query(AppRelease)
            .filter(AppRelease.platform == platform)
            .order_by(AppRelease.released_at.desc(), AppRelease.id.desc())
            .first()
        )
