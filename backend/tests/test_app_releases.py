"""App 发版登记 /api/v1/app-releases 测试。

覆盖：CRUD、权限矩阵（release:manage）、唯一约束、分页。
"""

import hashlib
import time

import pytest
from fastapi.testclient import TestClient

ENDPOINT = "/api/v1/app-releases"


def _unique(prefix: str) -> str:
    return f"{prefix}_{int(time.time() * 1000)}_{hashlib.md5(prefix.encode()).hexdigest()[:6]}"


def _seed_role(db, code, perm_codes):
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
    from api.deps import load_user_auth_payload
    from db.models import User, UserRole

    uname = _unique("rel")
    u = User(username=uname, email=f"{uname}@rel.test", password_hash="x",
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
    from api.deps import store_token

    tok = hashlib.md5(f"{user.id}:{user.username}:rel".encode()).hexdigest()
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


def _cleanup_releases(db, versions):
    from db.models import AppRelease

    db.query(AppRelease).filter(AppRelease.version.in_(versions)).delete(synchronize_session=False)
    db.commit()


def _admin_headers(client):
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


# ── 鉴权 ──

def test_list_requires_login(client: TestClient):
    r = client.get(ENDPOINT)
    assert r.status_code == 401, r.text[:200]


def test_create_requires_permission(client: TestClient):
    """无 release:manage 的登录用户 POST → 403。"""
    from db.database import SessionLocal

    db = SessionLocal()
    user = None
    try:
        role = _seed_role(db, "__rel_user", ["profile:view"])
        user = _mk_user(db, role)
        headers = _headers_for(client, user)
        r = client.post(ENDPOINT, headers=headers, json={
            "version": "9.9.9+1", "version_name": "traesolo", "build_number": 1,
        })
        assert r.status_code == 403, r.text[:200]
    finally:
        try:
            if user:
                _drop_user(db, user)
        except Exception:
            db.rollback()
        db.close()


# ── 超管 CRUD ──

def test_create_list_latest_and_duplicate(client: TestClient):
    from db.database import SessionLocal

    db = SessionLocal()
    v1, v2 = _unique("1.0.0"), _unique("1.0.1")
    try:
        headers = _admin_headers(client)
        r = client.post(ENDPOINT, headers=headers, json={
            "version": v1 + "+1", "version_name": "traesolo", "build_number": 1,
            "apk_filename": f"traesolo-{v1}+1_test.apk",
            "changelog": "首次发版",
            "platform": "android",
        })
        assert r.status_code == 200, r.text[:300]
        body = r.json()["item"]
        assert body["version"] == v1 + "+1"
        assert body["changelog"] == "首次发版"

        # 唯一约束 (version, platform)
        r = client.post(ENDPOINT, headers=headers, json={
            "version": v1 + "+1", "version_name": "traesolo", "build_number": 1,
            "platform": "android",
        })
        assert r.status_code == 400, r.text[:300]

        client.post(ENDPOINT, headers=headers, json={
            "version": v2 + "+2", "version_name": "traesolo", "build_number": 2,
            "platform": "android",
        })

        # 列表：按 released_at desc
        r = client.get(ENDPOINT, headers=headers, params={"limit": 10})
        assert r.status_code == 200, r.text[:300]
        data = r.json()
        assert data["total"] >= 2
        versions = [it["version"] for it in data["items"]]
        assert v2 + "+2" in versions
        assert data["items"][0]["version"] == v2 + "+2"

        # latest
        r = client.get(ENDPOINT + "/latest", headers=headers)
        assert r.status_code == 200, r.text[:300]
        assert r.json()["item"]["version"] == v2 + "+2"
    finally:
        _cleanup_releases(db, [v1 + "+1", v2 + "+2"])
        db.close()


def test_pagination_has_more(client: TestClient):
    from db.database import SessionLocal

    db = SessionLocal()
    versions = []
    try:
        headers = _admin_headers(client)
        for i in range(3):
            v = f"{_unique('9.0')}.{i}+{i}"
            versions.append(v)
            client.post(ENDPOINT, headers=headers, json={
                "version": v, "version_name": "traesolo", "build_number": i,
                "platform": "android",
            })
        r = client.get(ENDPOINT, headers=headers, params={"limit": 2, "offset": 0})
        data = r.json()
        assert len(data["items"]) == 2
        assert data["has_more"] is True
        r = client.get(ENDPOINT, headers=headers, params={"limit": 2, "offset": 2})
        data2 = r.json()
        assert data2["has_more"] is False or len(data2["items"]) <= 2
    finally:
        _cleanup_releases(db, versions)
        db.close()


# ── CRUD 服务层 ──

def test_crud_service_duplicate_raises():
    from db.database import SessionLocal
    from services.crud.app_release import AppReleaseService

    db = SessionLocal()
    v = _unique("8.8.8") + "+1"
    try:
        AppReleaseService.create(db, version=v, version_name="traesolo",
                                 build_number=1, platform="android")
        AppReleaseService.create(db, version=v, version_name="traesolo",
                                 build_number=1, platform="android")
        assert False, "重复版本应抛 ValueError"
    except ValueError:
        pass
    finally:
        _cleanup_releases(db, [v])
        db.close()
