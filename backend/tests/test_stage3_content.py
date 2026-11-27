"""阶段3 内容/营销/模拟选号模块测试（专家/资讯/领券/模拟选号）。

仅供学习研究/数据分析，不构成投注建议。测试复用 conftest 的
client / admin_token / auth_headers fixture。
"""
import pytest

from db.database import SessionLocal
from db import models


@pytest.fixture
def content_db():
    """独立事务回滚的 DB 会话（自建数据，测后清理）。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.rollback()
        db.close()


def _create_expert(db, name="测试专家", specialty="football", streak=5):
    e = models.Expert(name=name, nickname=name, specialty=specialty,
                      streak=streak, total_picks=20, hit_rate=0.65, is_active=True)
    db.add(e)
    db.commit()
    db.refresh(e)
    return e


def _create_news(db, title="测试资讯", category="资讯"):
    from datetime import datetime
    n = models.NewsArticle(title=title, summary="摘要", content="正文",
                           category=category, is_published=True, published_at=datetime.now())
    db.add(n)
    db.commit()
    db.refresh(n)
    return n


def _create_coupon(db, title="测试券", discount_value=5.0):
    c = models.Coupon(title=title, discount_type="amount", discount_value=discount_value,
                      total_quantity=100, is_active=True)
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def _create_rec(db, expert_id, match_id="m1", pick="主胜", sport="football"):
    r = models.ExpertRecommendation(expert_id=expert_id, match_id=match_id, sport=sport,
                                    match_desc="主队 vs 客队", pick=pick, status="pending")
    db.add(r)
    db.commit()
    db.refresh(r)
    return r


# --- 专家 ---

def test_experts_list_requires_login(client):
    res = client.get("/api/v1/experts")
    assert res.status_code == 401


def test_experts_list_and_detail(client, auth_headers, content_db):
    e = _create_expert(content_db, name="连中专家", specialty="football", streak=8)
    _create_rec(content_db, e.id, pick="主胜")
    _create_rec(content_db, e.id, match_id="m2", pick="客胜")

    res = client.get("/api/v1/experts", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert "items" in data
    assert any(x["id"] == e.id and x["streak"] == 8 for x in data["items"])

    res2 = client.get(f"/api/v1/experts/{e.id}", headers=auth_headers)
    assert res2.status_code == 200
    detail = res2.json()
    assert detail["id"] == e.id
    assert len(detail["recommendations"]) == 2
    assert "不构成投注建议" in detail["note"]


def test_experts_unknown_404(client, auth_headers):
    res = client.get("/api/v1/experts/999999", headers=auth_headers)
    assert res.status_code == 404


# --- 资讯 ---

def test_news_list_and_detail(client, auth_headers, content_db):
    n = _create_news(content_db, title="英超分析", category="分析")
    res = client.get("/api/v1/news", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert any(x["id"] == n.id and x["category"] == "分析" for x in data["items"])

    res2 = client.get(f"/api/v1/news/{n.id}", headers=auth_headers)
    assert res2.status_code == 200
    assert res2.json()["content"] == "正文"
    assert "不构成投注建议" in res2.json()["note"]


def test_news_unknown_404(client, auth_headers):
    res = client.get("/api/v1/news/999999", headers=auth_headers)
    assert res.status_code == 404


# --- 优惠券 ---

def test_coupon_list_and_claim(client, auth_headers, content_db):
    c = _create_coupon(content_db, title="满减券", discount_value=10.0)
    res = client.get("/api/v1/coupons", headers=auth_headers)
    assert res.status_code == 200
    data = res.json()
    assert any(x["id"] == c.id and x["claimed"] is False for x in data["items"])

    # 领取成功
    res2 = client.post(f"/api/v1/coupons/{c.id}/claim", headers=auth_headers)
    assert res2.status_code == 200
    assert res2.json()["status"] == "unused"

    # 幂等：重复领取 → 400
    res3 = client.post(f"/api/v1/coupons/{c.id}/claim", headers=auth_headers)
    assert res3.status_code == 400
    assert "已领取" in res3.json()["detail"]


def test_coupon_claim_nonexistent_404(client, auth_headers):
    res = client.post("/api/v1/coupons/999999/claim", headers=auth_headers)
    assert res.status_code == 404


def test_coupon_claim_exhausted(client, auth_headers, content_db):
    c = models.Coupon(title="限量券", discount_type="amount", discount_value=5.0,
                      total_quantity=1, claimed_quantity=1, is_active=True)
    content_db.add(c)
    content_db.commit()
    content_db.refresh(c)
    res = client.post(f"/api/v1/coupons/{c.id}/claim", headers=auth_headers)
    assert res.status_code == 400
    assert "领完" in res.json()["detail"]


# --- 模拟选号 ---

def test_simulation_pick_create_and_list(client, auth_headers):
    payload = {
        "match_id": "sim-001",
        "sport": "football",
        "match_desc": "曼城 vs 阿森纳",
        "league_name": "英超",
        "home_team": "曼城",
        "away_team": "阿森纳",
        "pick": "主胜",
        "confidence": 0.72,
        "odds": 1.85,
    }
    res = client.post("/api/v1/simulation-picks", json=payload, headers=auth_headers)
    assert res.status_code == 200
    created = res.json()
    assert created["pick"] == "主胜"
    assert "不构成投注建议" in created["note"]

    res2 = client.get("/api/v1/simulation-picks", headers=auth_headers)
    assert res2.status_code == 200
    assert any(x["id"] == created["id"] for x in res2.json()["items"])


def test_simulation_pick_requires_pick(client, auth_headers):
    res = client.post("/api/v1/simulation-picks", json={"pick": None}, headers=auth_headers)
    assert res.status_code == 400
