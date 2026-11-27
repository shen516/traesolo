"""S2 权限矩阵回归：角色 × 权限码 × 端点的自动化验证。

背景：S2 原为「手工 UI 回归」，此处转为可重复的自动化测试，
覆盖 simulation:view / model:manage 在 operator / analyst / user 三角色下
的访问控制契约。

权限矩阵（init_db.py 种子）：
  operator  → simulation:view ✓, model:manage ✗
  analyst   → simulation:view ✓, model:manage ✓
  user      → simulation:view ✓, model:manage ✗

端点契约（authz.py）：
  RequireSimulation = require_permissions("simulation:view", "model:manage")  — OR 逻辑
  RequireModelManage = require_permissions("model:manage")                     — 单码
"""

import hashlib
import time

from fastapi.testclient import TestClient

# 代表性端点
SIM_ENDPOINT = "/api/v1/predictions/simulate/history"
MODEL_ENDPOINT = "/api/v1/model/monitor/calibration"


def _unique(prefix: str) -> str:
    return f"{prefix}_{int(time.time() * 1000)}_{hashlib.md5(prefix.encode()).hexdigest()[:6]}"


def _seed_role(db, code, perm_codes):
    """按权限码建角色（缺的权限一并建）。返回 role。"""
    from db.models import Role, Permission, RolePermission

    def _perm(pcode):
        p = db.query(Permission).filter(Permission.code == pcode).first()
        if not p:
            p = Permission(name=pcode, code=pcode, type="button", parent_id=0)
            db.add(p)
            db.commit()
            db.refresh(p)
        return p

    r = db.query(Role).filter(Role.code == code).first()
    if r is None:
        r = Role(name=code, code=code, is_system=False)
        db.add(r)
        db.commit()
        db.refresh(r)
    db.query(RolePermission).filter(RolePermission.role_id == r.id).delete(synchronize_session=False)
    for pcode in perm_codes:
        db.add(RolePermission(role_id=r.id, permission_id=_perm(pcode).id))
    db.commit()
    return r


def _mk_user(db, role):
    """建用户并挂角色，返回 user（含 _session_roles / _session_permissions）。"""
    from api.deps import load_user_auth_payload
    from db.models import User, UserRole

    uname = _unique("pmx")
    u = User(username=uname, email=f"{uname}@pmx.test", password_hash="x",
             level="free", subscription_plan="free", subscription_status="active",
             is_active=True)
    db.add(u)
    db.commit()
    db.refresh(u)
    db.add(UserRole(user_id=u.id, role_id=role.id))
    db.commit()

    payload = load_user_auth_payload(db, u)
    u._session_roles = payload["roles"]
    u._session_permissions = payload["permissions"]
    return u


def _headers_for(client, user):
    """注入内存 token，返回 headers。"""
    from api.deps import store_token

    tok = hashlib.md5(f"{user.id}:{user.username}:pmx".encode()).hexdigest()
    roles = list(user._session_roles) if getattr(user, "_session_roles", None) else []
    store_token(tok, user.id, user.username, roles, list(user._session_permissions))
    return {"Authorization": f"Bearer {tok}"}


def _drop_user(db, u):
    from db.models import (
        UserRole, UserFavorite, UserHistory, UserPreference,
        OperationLog, SubscriptionRecord, UserFollowedLeague,
    )

    db.query(UserRole).filter(UserRole.user_id == u.id).delete(synchronize_session=False)
    for m in (UserFavorite, UserHistory, UserPreference, OperationLog,
              SubscriptionRecord, UserFollowedLeague):
        db.query(m).filter(m.user_id == u.id).delete(synchronize_session=False)
    db.delete(u)
    db.commit()


def _admin_headers(client):
    """超管走真实登录。"""
    from services.captcha_store import captcha_store

    cap = client.get("/api/v1/auth/captcha")
    assert cap.status_code == 200, cap.text
    data = cap.json()
    stored = captcha_store.get(data["captcha_id"])
    res = client.post("/api/v1/auth/login", json={
        "username": "admin",
        "password": "admin123",
        "captcha_id": data["captcha_id"],
        "captcha_code": stored["code"] if stored else "SKIP",
    })
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}


# ── operator：有 simulation:view，无 model:manage ──

def test_operator_can_access_simulation(client: TestClient):
    """operator 持 simulation:view → 模拟端点 200。"""
    from db.database import SessionLocal

    db = SessionLocal()
    try:
        role = _seed_role(db, "__pmx_operator",
                          ["dashboard:view", "match:upcoming", "simulation:view", "profile:view"])
        user = _mk_user(db, role)
        headers = _headers_for(client, user)

        r = client.get(SIM_ENDPOINT, headers=headers)
        assert r.status_code == 200, f"operator -> {SIM_ENDPOINT}: {r.status_code} {r.text[:200]}"
    finally:
        try:
            _drop_user(db, user)
        except Exception:
            db.rollback()
        db.close()


def test_operator_blocked_from_model_manage(client: TestClient):
    """operator 无 model:manage → 模型管理端点 403。"""
    from db.database import SessionLocal

    db = SessionLocal()
    try:
        role = _seed_role(db, "__pmx_operator",
                          ["dashboard:view", "match:upcoming", "simulation:view", "profile:view"])
        user = _mk_user(db, role)
        headers = _headers_for(client, user)

        r = client.get(MODEL_ENDPOINT, headers=headers)
        assert r.status_code == 403, f"operator -> {MODEL_ENDPOINT}: {r.status_code} {r.text[:200]}"
    finally:
        try:
            _drop_user(db, user)
        except Exception:
            db.rollback()
        db.close()


# ── analyst：同时有 simulation:view 和 model:manage ──

def test_analyst_can_access_simulation(client: TestClient):
    """analyst 持 simulation:view + model:manage → 模拟端点 200。"""
    from db.database import SessionLocal

    db = SessionLocal()
    try:
        role = _seed_role(db, "__pmx_analyst",
                          ["dashboard:view", "match:upcoming", "model:manage",
                           "simulation:view", "profile:view"])
        user = _mk_user(db, role)
        headers = _headers_for(client, user)

        r = client.get(SIM_ENDPOINT, headers=headers)
        assert r.status_code == 200, f"analyst -> {SIM_ENDPOINT}: {r.status_code} {r.text[:200]}"
    finally:
        try:
            _drop_user(db, user)
        except Exception:
            db.rollback()
        db.close()


def test_analyst_can_access_model_manage(client: TestClient):
    """analyst 持 model:manage → 模型管理端点 200。"""
    from db.database import SessionLocal

    db = SessionLocal()
    try:
        role = _seed_role(db, "__pmx_analyst",
                          ["dashboard:view", "match:upcoming", "model:manage",
                           "simulation:view", "profile:view"])
        user = _mk_user(db, role)
        headers = _headers_for(client, user)

        r = client.get(MODEL_ENDPOINT, headers=headers)
        assert r.status_code == 200, f"analyst -> {MODEL_ENDPOINT}: {r.status_code} {r.text[:200]}"
    finally:
        try:
            _drop_user(db, user)
        except Exception:
            db.rollback()
        db.close()


# ── user：有 simulation:view，无 model:manage ──

def test_plain_user_can_access_simulation(client: TestClient):
    """user 持 simulation:view → 模拟端点 200。"""
    from db.database import SessionLocal

    db = SessionLocal()
    try:
        role = _seed_role(db, "__pmx_user",
                          ["dashboard:view", "match:upcoming", "simulation:view", "profile:view"])
        user = _mk_user(db, role)
        headers = _headers_for(client, user)

        r = client.get(SIM_ENDPOINT, headers=headers)
        assert r.status_code == 200, f"user -> {SIM_ENDPOINT}: {r.status_code} {r.text[:200]}"
    finally:
        try:
            _drop_user(db, user)
        except Exception:
            db.rollback()
        db.close()


def test_plain_user_blocked_from_model_manage(client: TestClient):
    """user 无 model:manage → 模型管理端点 403。"""
    from db.database import SessionLocal

    db = SessionLocal()
    try:
        role = _seed_role(db, "__pmx_user",
                          ["dashboard:view", "match:upcoming", "simulation:view", "profile:view"])
        user = _mk_user(db, role)
        headers = _headers_for(client, user)

        r = client.get(MODEL_ENDPOINT, headers=headers)
        assert r.status_code == 403, f"user -> {MODEL_ENDPOINT}: {r.status_code} {r.text[:200]}"
    finally:
        try:
            _drop_user(db, user)
        except Exception:
            db.rollback()
        db.close()


# ── 无权限角色：两个端点都 403 ──

def test_no_perm_role_blocked_everywhere(client: TestClient):
    """只持 profile:view 的角色 → 模拟和模型管理端点均 403。"""
    from db.database import SessionLocal

    db = SessionLocal()
    try:
        role = _seed_role(db, "__pmx_noperm", ["profile:view"])
        user = _mk_user(db, role)
        headers = _headers_for(client, user)

        r1 = client.get(SIM_ENDPOINT, headers=headers)
        assert r1.status_code == 403, f"noperm -> {SIM_ENDPOINT}: {r1.status_code}"

        r2 = client.get(MODEL_ENDPOINT, headers=headers)
        assert r2.status_code == 403, f"noperm -> {MODEL_ENDPOINT}: {r2.status_code}"
    finally:
        try:
            _drop_user(db, user)
        except Exception:
            db.rollback()
        db.close()


# ── 超管：全部放行 ──

def test_super_admin_can_access_both(client: TestClient):
    """超管角色直接放行 → 两个端点均 200。"""
    headers = _admin_headers(client)

    r1 = client.get(SIM_ENDPOINT, headers=headers)
    assert r1.status_code == 200, f"admin -> {SIM_ENDPOINT}: {r1.status_code} {r1.text[:200]}"

    r2 = client.get(MODEL_ENDPOINT, headers=headers)
    assert r2.status_code == 200, f"admin -> {MODEL_ENDPOINT}: {r2.status_code} {r2.text[:200]}"
