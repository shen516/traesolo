from typing import Optional

from services.crud._common import *


class CouponService:
    """优惠券服务（营销展示 + 用户领取，不涉及投注金额，仅供学习研究）。"""

    @staticmethod
    def list_active(db: Session, limit: int = 50):
        return (
            db.query(Coupon)
            .filter(Coupon.is_active.is_(True))
            .order_by(Coupon.sort_order, Coupon.id)
            .limit(limit)
            .all()
        )

    @staticmethod
    def get(db: Session, coupon_id: int):
        return db.query(Coupon).filter(Coupon.id == coupon_id).first()

    @staticmethod
    def list_user(db: Session, user_id: int, status: Optional[str] = None):
        q = (
            db.query(UserCoupon)
            .filter(UserCoupon.user_id == user_id)
            .order_by(UserCoupon.claimed_at.desc())
        )
        if status:
            q = q.filter(UserCoupon.status == status)
        return q.all()

    @staticmethod
    def has_claimed(db: Session, user_id: int, coupon_id: int) -> bool:
        return (
            db.query(UserCoupon.id)
            .filter(
                UserCoupon.user_id == user_id,
                UserCoupon.coupon_id == coupon_id,
            )
            .first()
            is not None
        )

    @staticmethod
    def claim(db: Session, user_id: int, coupon: Coupon):
        """领取一张券（幂等：已领则抛 ValueError）。"""
        if CouponService.has_claimed(db, user_id, coupon.id):
            raise ValueError("已领取该优惠券")
        if not coupon.is_active:
            raise ValueError("优惠券已下架")
        if coupon.total_quantity and coupon.claimed_quantity >= coupon.total_quantity:
            raise ValueError("优惠券已领完")
        from datetime import timedelta

        expires_at = coupon.expires_at
        if expires_at is None:
            expires_at = datetime.now() + timedelta(days=coupon.valid_days or 30)
        row = UserCoupon(
            user_id=user_id,
            coupon_id=coupon.id,
            status="unused",
            expires_at=expires_at,
        )
        db.add(row)
        coupon.claimed_quantity = (coupon.claimed_quantity or 0) + 1
        db.commit()
        db.refresh(row)
        return row
