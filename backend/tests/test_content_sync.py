"""测试内容数据同步任务 crawl_content_sync（专家推荐/资讯/券模板衍生）。

仅供学习研究/数据分析，不构成投注建议。测试复用 conftest 的 client fixture
或直接 SessionLocal 构造数据，用后清理。注意持久化测试库跨次复用，
用例须自清数据并保证唯一主键。
"""
import json
import uuid
from datetime import date, datetime, timedelta

import pytest

from db.database import SessionLocal
from db import models
from services.crawler_service import CrawlerService


@pytest.fixture
def content_db():
    """独立事务回滚的 DB 会话（自建数据，测后清理）。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.rollback()
        db.close()


# 模板券标题（与实现一致，用于清理）
_TEMPLATE_TITLES = ("新用户礼券", "竞篮体验券", "满减回馈券")


def _make_expert(db, name="内容同步专家", specialty="football"):
    e = models.Expert(name=name, nickname=name, specialty=specialty,
                      streak=3, total_picks=10, hit_rate=0.6, is_active=True)
    db.add(e)
    db.commit()
    db.refresh(e)
    return e


def _make_jingcai_row(db, process_id, match_date=None, is_end=False, kdg=True,
                      home="主队", away="客队", result=None,
                      home_goals=None, away_goals=None):
    m = models.JingcaiMatchOdds(
        process_id=process_id, process_date=(match_date or date.today()).strftime("%Y-%m-%d"),
        match_num="周六001", fixture_id=f"F{process_id}", league_name="英超",
        home_name=home, away_name=away, match_date=match_date or date.today(),
        match_time="20:00", is_end=is_end, kdg=kdg,
        odds_json=json.dumps({"spf": {"3": 2.10, "1": 3.20, "0": 3.50}}),
        home_goals=home_goals, away_goals=away_goals, result=result,
    )
    db.add(m)
    db.commit()
    db.refresh(m)
    return m


def _cleanup(db, expert_ids, process_ids):
    """清理用例产生的数据（持久化测试库跨次复用）。"""
    if expert_ids:
        db.query(models.ExpertRecommendation).filter(
            models.ExpertRecommendation.expert_id.in_(expert_ids)
        ).delete(synchronize_session=False)
        db.query(models.Expert).filter(models.Expert.id.in_(expert_ids)).delete(
            synchronize_session=False
        )
    if process_ids:
        db.query(models.JingcaiMatchOdds).filter(
            models.JingcaiMatchOdds.process_id.in_(process_ids)
        ).delete(synchronize_session=False)
    db.query(models.NewsArticle).filter(
        models.NewsArticle.title.like("今日竞彩焦点%")
    ).delete(synchronize_session=False)
    db.query(models.NewsArticle).filter(
        models.NewsArticle.title.like("昨日赛果综述%")
    ).delete(synchronize_session=False)
    db.query(models.Coupon).filter(
        models.Coupon.title.in_(_TEMPLATE_TITLES)
    ).delete(synchronize_session=False)
    db.commit()


def _snapshot_coupons(db):
    """快照全部券，用于清空后再原样恢复（保持 id 空间，避免 UserCoupon 冲突）。"""
    rows = db.query(models.Coupon).all()
    return [
        (r.id, r.title, r.description, r.discount_type, r.discount_value,
         r.min_amount, r.valid_days, r.total_quantity, r.claimed_quantity,
         r.is_active, r.sort_order, r.expires_at)
        for r in rows
    ]


def _restore_coupons(db, snapshot):
    """按原 id 恢复快照的券（先删模板种子，再插回原数据），并清理孤儿领券记录。

    持久化测试库跨次复用：删除再按显式 id 恢复可能使自增复用旧 id，
    遗留的 user_coupons 引用会导致后续券测试误判 claimed=True，
    因此恢复后一并删除 coupon_id 不在现存券中的孤儿领券记录。
    """
    db.query(models.Coupon).filter(
        models.Coupon.title.in_(_TEMPLATE_TITLES)
    ).delete(synchronize_session=False)
    for (cid, title, desc, dtype, dval, min_amt, days, total, claimed,
         active, sort, expires) in snapshot:
        db.add(models.Coupon(
            id=cid, title=title, description=desc, discount_type=dtype,
            discount_value=dval, min_amount=min_amt, valid_days=days,
            total_quantity=total, claimed_quantity=claimed, is_active=active,
            sort_order=sort, expires_at=expires,
        ))
    db.commit()
    # 清理孤儿领券记录（引用已不存在券 id），避免 id 复用污染后续断言
    valid_ids = [row.id for row in db.query(models.Coupon.id).all()]
    if valid_ids:
        db.query(models.UserCoupon).filter(
            ~models.UserCoupon.coupon_id.in_(valid_ids)
        ).delete(synchronize_session=False)
    else:
        db.query(models.UserCoupon).delete(synchronize_session=False)
    db.commit()


def test_content_sync_generates_and_idempotent(content_db):
    """造少量在售 JingcaiMatchOdds + 活跃 Expert → 生成推荐/资讯/券；再触发一次幂等。"""
    # 唯一主键，避免持久化测试库跨次冲突
    tag = uuid.uuid4().hex[:8]
    p_focus = f"9{tag}"
    p_result = f"8{tag}"
    expert_ids, process_ids = [], [p_focus, p_result]
    coupon_snapshot = None
    try:
        e1 = _make_expert(content_db, name=f"足专家{tag}", specialty="football")
        e2 = _make_expert(content_db, name=f"篮专家{tag}", specialty="basketball")
        expert_ids = [e1.id, e2.id]
        _make_jingcai_row(content_db, process_id=p_focus)
        yesterday = date.today() - timedelta(days=1)
        _make_jingcai_row(content_db, process_id=p_result, match_date=yesterday,
                          is_end=True, result="H", home_goals=2, away_goals=1)

        # 快照并清空券表以强制触发种子（模板券种子仅在表空时执行）
        coupon_snapshot = _snapshot_coupons(content_db)
        content_db.query(models.Coupon).delete(synchronize_session=False)
        content_db.commit()

        svc = CrawlerService()
        result = svc.crawl_content_sync(crawl_type="manual")
        assert result["status"] == "success"
        steps = result["steps"]
        assert steps["expert"]["saved_count"] >= 1
        assert steps["news"]["saved_count"] >= 1
        assert steps["coupon"]["saved_count"] >= 3

        # 幂等：再次触发数量不增加
        rec_before = content_db.query(models.ExpertRecommendation).count()
        news_before = content_db.query(models.NewsArticle).count()
        coupon_before = content_db.query(models.Coupon).count()
        result2 = svc.crawl_content_sync(crawl_type="manual")
        assert result2["status"] == "success"
        assert content_db.query(models.ExpertRecommendation).count() == rec_before
        assert content_db.query(models.NewsArticle).count() == news_before
        assert content_db.query(models.Coupon).count() == coupon_before

        # 推荐方向/合规说明抽查（限定为本用例 expert+match 产生的推荐）
        rec = content_db.query(models.ExpertRecommendation).filter(
            models.ExpertRecommendation.expert_id.in_(expert_ids),
            models.ExpertRecommendation.match_id == p_focus,
        ).first()
        assert rec is not None
        assert rec.pick in ("主胜", "平", "客胜")
        assert "不构成投注建议" in (rec.analysis or "")

        # 券模板合规说明（限定为模板券）
        coupon = content_db.query(models.Coupon).filter(
            models.Coupon.title.in_(_TEMPLATE_TITLES)
        ).first()
        assert coupon is not None
        assert "不涉及真实投注" in (coupon.description or "")
    finally:
        if coupon_snapshot is not None:
            _restore_coupons(content_db, coupon_snapshot)
        _cleanup(content_db, expert_ids, process_ids)


def test_content_sync_coupon_idempotent_when_exists(content_db):
    """已有券时跳过券种子步骤（表非空）。"""
    c = models.Coupon(title="已有券", discount_type="amount", discount_value=1.0,
                      total_quantity=10, is_active=True)
    content_db.add(c)
    content_db.commit()
    try:
        result = CrawlerService().crawl_content_sync(crawl_type="manual")
        steps = result["steps"]
        assert steps["coupon"]["saved_count"] == 0
    finally:
        content_db.query(models.Coupon).filter(
            models.Coupon.title == "已有券"
        ).delete(synchronize_session=False)
        content_db.query(models.Coupon).filter(
            models.Coupon.title.in_(_TEMPLATE_TITLES)
        ).delete(synchronize_session=False)
        content_db.commit()


def test_content_sync_no_expert_skips_recommendation(content_db):
    """无活跃专家时专家步骤 saved=0，且不报错（临时停用全部专家，测后恢复）。"""
    # 快照全部专家的活跃状态，临时置为非活跃（持久化测试库可能残留活跃专家）
    experts = content_db.query(models.Expert).all()
    orig_active = {e.id: e.is_active for e in experts}
    for e in experts:
        e.is_active = False
    content_db.commit()
    try:
        result = CrawlerService().crawl_content_sync(crawl_type="manual")
        assert result["status"] == "success"
        assert result["steps"]["expert"]["saved_count"] == 0
    finally:
        for e in content_db.query(models.Expert).all():
            e.is_active = orig_active.get(e.id, True)
        content_db.commit()
        # 清理本用例可能生成的模板券与资讯（表空时才会种子，这里可能为空表被种子）
        content_db.query(models.Coupon).filter(
            models.Coupon.title.in_(_TEMPLATE_TITLES)
        ).delete(synchronize_session=False)
        content_db.query(models.NewsArticle).filter(
            models.NewsArticle.title.like("今日竞彩焦点%")
        ).delete(synchronize_session=False)
        content_db.query(models.NewsArticle).filter(
            models.NewsArticle.title.like("昨日赛果综述%")
        ).delete(synchronize_session=False)
        content_db.commit()


def test_content_sync_pick_lowest_spf():
    """足球 spf 取赔率最低项映射文案，概率=1/最低赔。"""
    svc = CrawlerService()
    odds = json.dumps({"spf": {"3": 2.10, "1": 3.20, "0": 3.50}})
    label, conf, lowest = svc._derive_pick(odds, "spf", "football")
    assert label == "主胜"
    assert lowest == 2.10
    assert conf == round(1.0 / 2.10, 4)

    odds2 = json.dumps({"sf": {"1": 2.00, "2": 1.80}})
    label2, _, _ = svc._derive_pick(odds2, "sf", "basketball")
    assert label2 == "客胜"


def test_content_sync_pick_invalid():
    """赔率缺失/非法时返回 None 不崩溃。"""
    svc = CrawlerService()
    assert svc._derive_pick(None, "spf", "football") == (None, None, None)
    assert svc._derive_pick("not-json", "spf", "football") == (None, None, None)
    assert svc._derive_pick(json.dumps({"spf": {}}), "spf", "football") == (None, None, None)
