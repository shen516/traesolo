"""优惠券 API（营销展示 + 用户领取，不涉及投注金额，仅供学习研究）。"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from api.authz import RequireCouponRead
from api.deps import get_current_user
from db.database import get_db
from db.models import User
from services import CouponService

router = APIRouter()


@router.get("", dependencies=[RequireCouponRead])
async def list_coupons(
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """可领优惠券列表（含当前用户是否已领）。"""
    rows = CouponService.list_active(db)
    return {
        "items": [
            {
                "id": c.id,
                "title": c.title,
                "description": c.description,
                "discount_type": c.discount_type,
                "discount_value": float(c.discount_value),
                "min_amount": float(c.min_amount or 0),
                "valid_days": c.valid_days,
                "total_quantity": c.total_quantity,
                "claimed_quantity": c.claimed_quantity,
                "expires_at": c.expires_at.isoformat() if c.expires_at else None,
                "claimed": CouponService.has_claimed(db, current.id, c.id),
            }
            for c in rows
        ]
    }


@router.get("/mine", dependencies=[RequireCouponRead])
async def my_coupons(
    status: Optional[str] = Query(None, description="unused / used / expired"),
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """我的优惠券。"""
    rows = CouponService.list_user(db, current.id, status=status)
    return {
        "items": [
            {
                "id": uc.id,
                "coupon_id": uc.coupon_id,
                "title": uc.coupon.title if uc.coupon else "",
                "status": uc.status,
                "claimed_at": uc.claimed_at.isoformat() if uc.claimed_at else None,
                "expires_at": uc.expires_at.isoformat() if uc.expires_at else None,
            }
            for uc in rows
        ]
    }


@router.post("/{coupon_id}/claim", dependencies=[RequireCouponRead])
async def claim_coupon(
    coupon_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(get_current_user),
):
    """领取优惠券（幂等：已领/下架/领完抛 400）。"""
    coupon = CouponService.get(db, coupon_id)
    if not coupon:
        raise HTTPException(status_code=404, detail="优惠券不存在")
    try:
        row = CouponService.claim(db, current.id, coupon)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "message": "领取成功",
        "id": row.id,
        "coupon_id": row.coupon_id,
        "status": row.status,
    }
