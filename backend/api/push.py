"""推送通知 API：设备管理 / 订阅 / 设置 / 历史 / 测试推送。"""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from api.authz import RequireProfile
from api.deps import get_current_user
from db.database import get_db
from db.models import User
from services import push_service

router = APIRouter()


# ── 请求模型 ──────────────────────────────────────────

class RegisterDeviceRequest(BaseModel):
    fcm_token: str = Field(..., min_length=1, max_length=255)
    platform: str = Field(..., min_length=1, max_length=20)
    app_version: Optional[str] = Field(None, max_length=50)


class UpsertSubscriptionRequest(BaseModel):
    sub_type: str = Field(..., max_length=30)
    league_id: Optional[str] = Field(None, max_length=20)
    match_id: Optional[str] = Field(None, max_length=50)
    advance_minutes: int = Field(30, ge=1, le=1440)


class UpdateSettingsRequest(BaseModel):
    push_notification: Optional[bool] = None
    quiet_hours_start: Optional[str] = Field(None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    quiet_hours_end: Optional[str] = Field(None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


class TestPushRequest(BaseModel):
    title: str = Field("测试推送", max_length=200)
    body: str = Field("这是一条测试推送消息", max_length=500)


# ── 设备管理 ──────────────────────────────────────────

@router.post("/devices", dependencies=[RequireProfile])
async def register_device(
    req: RegisterDeviceRequest,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """注册或更新设备。"""
    device = push_service.register_device(
        db, current.id, req.fcm_token, req.platform, req.app_version
    )
    return {
        "id": device.id,
        "platform": device.platform,
        "app_version": device.app_version,
        "is_active": device.is_active,
        "last_seen_at": device.last_seen_at.isoformat() if device.last_seen_at else None,
    }


@router.delete("/devices/{device_id}", dependencies=[RequireProfile])
async def unregister_device(
    device_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """停用设备（软删除）。"""
    ok = push_service.unregister_device(db, current.id, device_id)
    if not ok:
        raise HTTPException(status_code=404, detail="设备不存在")
    return {"message": "设备已停用"}


@router.get("/devices", dependencies=[RequireProfile])
async def list_devices(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """设备列表。"""
    devices = push_service.list_devices(db, current.id)
    return [
        {
            "id": d.id,
            "platform": d.platform,
            "app_version": d.app_version,
            "is_active": d.is_active,
            "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None,
            "created_at": d.created_at.isoformat() if d.created_at else None,
        }
        for d in devices
    ]


# ── 订阅管理 ──────────────────────────────────────────

@router.get("/subscriptions", dependencies=[RequireProfile])
async def list_subscriptions(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """订阅列表。"""
    subs = push_service.list_subscriptions(db, current.id)
    return [
        {
            "id": s.id,
            "sub_type": s.sub_type,
            "league_id": s.league_id,
            "match_id": s.match_id,
            "advance_minutes": s.advance_minutes,
            "is_active": s.is_active,
        }
        for s in subs
    ]


@router.post("/subscriptions", dependencies=[RequireProfile])
async def upsert_subscription(
    req: UpsertSubscriptionRequest,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """创建或更新订阅。"""
    if req.sub_type not in push_service.SUB_TYPES:
        raise HTTPException(status_code=400, detail=f"sub_type 必须为 {push_service.SUB_TYPES} 之一")
    sub = push_service.upsert_subscription(
        db, current.id, req.sub_type, req.league_id, req.advance_minutes,
        req.match_id,
    )
    return {
        "id": sub.id,
        "sub_type": sub.sub_type,
        "league_id": sub.league_id,
        "match_id": sub.match_id,
        "advance_minutes": sub.advance_minutes,
        "is_active": sub.is_active,
    }


@router.delete("/subscriptions/{sub_id}", dependencies=[RequireProfile])
async def delete_subscription(
    sub_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """删除订阅。"""
    ok = push_service.delete_subscription(db, current.id, sub_id)
    if not ok:
        raise HTTPException(status_code=404, detail="订阅不存在")
    return {"message": "订阅已删除"}


# ── 设置 ──────────────────────────────────────────────

@router.get("/settings", dependencies=[RequireProfile])
async def get_settings(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """获取推送设置。"""
    pref = push_service.get_settings(db, current.id)
    if not pref:
        return {
            "push_notification": True,
            "quiet_hours_start": None,
            "quiet_hours_end": None,
        }
    return {
        "push_notification": pref.push_notification,
        "quiet_hours_start": pref.quiet_hours_start,
        "quiet_hours_end": pref.quiet_hours_end,
    }


@router.put("/settings", dependencies=[RequireProfile])
async def update_settings(
    req: UpdateSettingsRequest,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """更新推送设置。"""
    pref = push_service.update_settings(
        db, current.id,
        push_notification=req.push_notification,
        quiet_hours_start=req.quiet_hours_start,
        quiet_hours_end=req.quiet_hours_end,
    )
    return {
        "push_notification": pref.push_notification,
        "quiet_hours_start": pref.quiet_hours_start,
        "quiet_hours_end": pref.quiet_hours_end,
    }


# ── 历史 ──────────────────────────────────────────────

@router.get("/history", dependencies=[RequireProfile])
async def list_history(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    unread_only: bool = Query(False),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """推送历史（`unread_only=true` 仅返回未读）。"""
    records = push_service.list_history(db, current.id, limit, offset, unread_only)
    return [
        {
            "id": r.id,
            "sub_type": r.sub_type,
            "title": r.title,
            "body": r.body,
            "match_id": r.match_id,
            "status": r.status,
            "error_msg": r.error_msg,
            "sent_at": r.sent_at.isoformat() if r.sent_at else None,
            "read_at": r.read_at.isoformat() if r.read_at else None,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in records
    ]


@router.get("/unread_count", dependencies=[RequireProfile])
async def unread_count(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """未读推送数（App 角标用）。"""
    return {"unread_count": push_service.count_unread(db, current.id)}


@router.post("/history/read_all", dependencies=[RequireProfile])
async def mark_all_history_read(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """一键全部标记已读（进入消息页/清角标时调用）。"""
    updated = push_service.mark_all_read(db, current.id)
    return {"updated": updated}


@router.post("/history/{history_id}/read", dependencies=[RequireProfile])
async def mark_history_read(
    history_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """标记推送已读（点击通知后上报）。"""
    ok = push_service.mark_read(db, current.id, history_id)
    if not ok:
        raise HTTPException(status_code=404, detail="推送记录不存在")
    return {"message": "已标记已读"}


# ── 测试推送 ──────────────────────────────────────────

@router.post("/test", dependencies=[RequireProfile])
async def test_push(
    req: TestPushRequest,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """发送测试推送到当前用户的第一台活跃设备。"""
    devices = push_service.list_devices(db, current.id)
    active = [d for d in devices if d.is_active]
    if not active:
        raise HTTPException(status_code=400, detail="没有活跃设备，请先注册设备")
    hist = push_service.send_push(
        db, current.id, active[0], "data_refresh", req.title, req.body
    )
    return {
        "status": hist.status,
        "error_msg": hist.error_msg,
        "message": "测试推送已处理" if hist.status != "failed" else "测试推送失败",
    }
