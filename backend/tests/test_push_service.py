"""推送服务测试：设备/订阅/设置/历史/禁用词/免打扰/防重/扫描。

产品边界：推送内容仅为赛程/比分/数据提醒，禁止投注建议与赔率诱导。
"""
from datetime import datetime, date, time as dt_time, timedelta

import uuid

import pytest

from db.database import SessionLocal
from db.models import (
    PushDevice, PushSubscription, PushHistory,
    UserPreference, User, League, Team, Match, UserFollowedLeague,
)
from services import push_service


# ── fixture ───────────────────────────────────────────

@pytest.fixture
def db():
    """每条用例独立 session，结束后回滚。"""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def test_user(db):
    """创建测试用户（用例结束后清理）。"""
    unique = uuid.uuid4().hex[:8]
    user = User(
        username=f"push_test_{unique}",
        email=f"push_test_{unique}@test.local",
        password_hash="dummy",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    try:
        yield user
    finally:
        db.query(PushHistory).filter(PushHistory.user_id == user.id).delete()
        db.query(PushDevice).filter(PushDevice.user_id == user.id).delete()
        db.query(PushSubscription).filter(PushSubscription.user_id == user.id).delete()
        db.query(UserPreference).filter(UserPreference.user_id == user.id).delete()
        db.query(UserFollowedLeague).filter(UserFollowedLeague.user_id == user.id).delete()
        db.query(User).filter(User.id == user.id).delete()
        db.commit()


# ── 禁用词 ────────────────────────────────────────────

class TestForbiddenWords:
    def test_clean_text(self):
        assert not push_service.contains_forbidden_words("比赛将在30分钟后开始")
        assert not push_service.contains_forbidden_words("最终比分 2:1")

    def test_forbidden_words(self):
        assert push_service.contains_forbidden_words("推荐投注")
        assert push_service.contains_forbidden_words("稳赢方案")
        assert push_service.contains_forbidden_words("赔率分析")
        assert push_service.contains_forbidden_words("让球盘口")
        assert push_service.contains_forbidden_words("下注必中")

    def test_empty_text(self):
        assert not push_service.contains_forbidden_words("")
        assert not push_service.contains_forbidden_words(None)


# ── 免打扰 ────────────────────────────────────────────

class TestQuietHours:
    def _make_pref(self, start, end):
        pref = UserPreference(quiet_hours_start=start, quiet_hours_end=end)
        return pref

    def test_no_preference(self):
        assert not push_service.is_in_quiet_hours(None)

    def test_no_quiet_hours_set(self):
        pref = UserPreference()
        assert not push_service.is_in_quiet_hours(pref)

    def test_within_normal_range(self):
        pref = self._make_pref("09:00", "17:00")
        now = datetime(2026, 1, 1, 12, 0)
        assert push_service.is_in_quiet_hours(pref, now)

    def test_outside_normal_range(self):
        pref = self._make_pref("09:00", "17:00")
        now = datetime(2026, 1, 1, 18, 0)
        assert not push_service.is_in_quiet_hours(pref, now)

    def test_cross_midnight_within(self):
        pref = self._make_pref("22:00", "07:00")
        now = datetime(2026, 1, 1, 23, 30)
        assert push_service.is_in_quiet_hours(pref, now)

    def test_cross_midnight_early_morning(self):
        pref = self._make_pref("22:00", "07:00")
        now = datetime(2026, 1, 1, 3, 0)
        assert push_service.is_in_quiet_hours(pref, now)

    def test_cross_midnight_outside(self):
        pref = self._make_pref("22:00", "07:00")
        now = datetime(2026, 1, 1, 10, 0)
        assert not push_service.is_in_quiet_hours(pref, now)

    def test_boundary_start(self):
        pref = self._make_pref("09:00", "17:00")
        now = datetime(2026, 1, 1, 9, 0)
        assert push_service.is_in_quiet_hours(pref, now)

    def test_boundary_end_excluded(self):
        pref = self._make_pref("09:00", "17:00")
        now = datetime(2026, 1, 1, 17, 0)
        assert not push_service.is_in_quiet_hours(pref, now)


# ── 设备管理 ──────────────────────────────────────────

class TestDeviceManagement:
    def test_register_new_device(self, db, test_user):
        dev = push_service.register_device(db, test_user.id, "token_abc", "android", "1.0.0")
        assert dev.id is not None
        assert dev.fcm_token == "token_abc"
        assert dev.platform == "android"
        assert dev.is_active is True

    def test_register_duplicate_updates(self, db, test_user):
        push_service.register_device(db, test_user.id, "token_dup", "android", "1.0.0")
        dev2 = push_service.register_device(db, test_user.id, "token_dup", "ios", "2.0.0")
        assert dev2.platform == "ios"
        assert dev2.app_version == "2.0.0"
        devices = push_service.list_devices(db, test_user.id)
        assert len(devices) == 1

    def test_unregister_device(self, db, test_user):
        dev = push_service.register_device(db, test_user.id, "token_rm", "android")
        ok = push_service.unregister_device(db, test_user.id, dev.id)
        assert ok is True
        devices = push_service.list_devices(db, test_user.id)
        assert devices[0].is_active is False

    def test_unregister_nonexistent(self, db, test_user):
        ok = push_service.unregister_device(db, test_user.id, 99999)
        assert ok is False

    def test_list_devices(self, db, test_user):
        push_service.register_device(db, test_user.id, "t1", "android")
        push_service.register_device(db, test_user.id, "t2", "ios")
        devices = push_service.list_devices(db, test_user.id)
        assert len(devices) == 2


# ── 订阅管理 ──────────────────────────────────────────

class TestSubscriptionManagement:
    def test_create_subscription(self, db, test_user):
        sub = push_service.upsert_subscription(db, test_user.id, "kickoff_reminder", None, 30)
        assert sub.id is not None
        assert sub.sub_type == "kickoff_reminder"
        assert sub.advance_minutes == 30
        assert sub.is_active is True

    def test_upsert_updates_existing(self, db, test_user):
        push_service.upsert_subscription(db, test_user.id, "score_update", None, 30)
        sub2 = push_service.upsert_subscription(db, test_user.id, "score_update", None, 60)
        assert sub2.advance_minutes == 60
        subs = push_service.list_subscriptions(db, test_user.id)
        assert len(subs) == 1

    def test_different_league_separate(self, db, test_user):
        push_service.upsert_subscription(db, test_user.id, "kickoff_reminder", "PL", 30)
        push_service.upsert_subscription(db, test_user.id, "kickoff_reminder", "LL", 30)
        subs = push_service.list_subscriptions(db, test_user.id)
        assert len(subs) == 2

    def test_delete_subscription(self, db, test_user):
        sub = push_service.upsert_subscription(db, test_user.id, "match_finish", None, 30)
        ok = push_service.delete_subscription(db, test_user.id, sub.id)
        assert ok is True
        assert len(push_service.list_subscriptions(db, test_user.id)) == 0

    def test_delete_nonexistent(self, db, test_user):
        ok = push_service.delete_subscription(db, test_user.id, 99999)
        assert ok is False


# ── 设置 ──────────────────────────────────────────────

class TestSettings:
    def test_get_settings_none(self, db, test_user):
        pref = push_service.get_settings(db, test_user.id)
        assert pref is None

    def test_update_settings_create(self, db, test_user):
        pref = push_service.update_settings(db, test_user.id, push_notification=False)
        assert pref.push_notification is False
        assert pref.quiet_hours_start is None

    def test_update_quiet_hours(self, db, test_user):
        pref = push_service.update_settings(
            db, test_user.id, quiet_hours_start="22:00", quiet_hours_end="07:00"
        )
        assert pref.quiet_hours_start == "22:00"
        assert pref.quiet_hours_end == "07:00"

    def test_update_settings_partial(self, db, test_user):
        push_service.update_settings(db, test_user.id, push_notification=False)
        pref = push_service.update_settings(db, test_user.id, quiet_hours_start="23:00")
        assert pref.push_notification is False  # unchanged
        assert pref.quiet_hours_start == "23:00"


# ── 发送（dry_run + 守卫） ───────────────────────────

class TestSendPush:
    def _make_device(self, db, user_id):
        return push_service.register_device(db, user_id, "send_token", "android")

    def test_dry_run_sent(self, db, test_user):
        dev = self._make_device(db, test_user.id)
        hist = push_service.send_push(
            db, test_user.id, dev, "kickoff_reminder",
            "赛事提醒：A vs B", "比赛将在30分钟后开始"
        )
        assert hist.status == "sent"
        assert hist.sent_at is not None

    def test_forbidden_words_skipped(self, db, test_user):
        dev = self._make_device(db, test_user.id)
        hist = push_service.send_push(
            db, test_user.id, dev, "kickoff_reminder",
            "推荐投注", "稳赢方案"
        )
        assert hist.status == "skipped"
        assert "禁用词" in hist.error_msg

    def test_forbidden_in_body(self, db, test_user):
        dev = self._make_device(db, test_user.id)
        hist = push_service.send_push(
            db, test_user.id, dev, "score_update",
            "比分更新", "赔率变化提醒"
        )
        assert hist.status == "skipped"

    def test_push_disabled_skipped(self, db, test_user):
        dev = self._make_device(db, test_user.id)
        push_service.update_settings(db, test_user.id, push_notification=False)
        hist = push_service.send_push(
            db, test_user.id, dev, "kickoff_reminder",
            "赛事提醒", "比赛即将开始"
        )
        assert hist.status == "skipped"
        assert "关闭" in hist.error_msg

    def test_quiet_hours_skipped(self, db, test_user):
        dev = self._make_device(db, test_user.id)
        push_service.update_settings(
            db, test_user.id,
            quiet_hours_start="00:00", quiet_hours_end="23:59",
        )
        hist = push_service.send_push(
            db, test_user.id, dev, "kickoff_reminder",
            "赛事提醒", "比赛即将开始"
        )
        assert hist.status == "skipped"
        assert "免打扰" in hist.error_msg


# ── 历史 ──────────────────────────────────────────────

class TestHistory:
    def test_list_empty(self, db, test_user):
        records = push_service.list_history(db, test_user.id)
        assert len(records) == 0

    def test_list_after_send(self, db, test_user):
        dev = push_service.register_device(db, test_user.id, "hist_token", "android")
        push_service.send_push(db, test_user.id, dev, "data_refresh", "数据更新", "新数据可用")
        records = push_service.list_history(db, test_user.id)
        assert len(records) == 1
        assert records[0].status == "sent"

    def test_pagination(self, db, test_user):
        dev = push_service.register_device(db, test_user.id, "pg_token", "android")
        for i in range(5):
            push_service.send_push(db, test_user.id, dev, "data_refresh", f"t{i}", f"b{i}")
        all_records = push_service.list_history(db, test_user.id, limit=50)
        assert len(all_records) == 5
        page1 = push_service.list_history(db, test_user.id, limit=2, offset=0)
        page2 = push_service.list_history(db, test_user.id, limit=2, offset=2)
        assert len(page1) == 2
        assert len(page2) == 2


# ── 未读 / 已读 ───────────────────────────────────────

class TestUnread:
    def test_count_empty(self, db, test_user):
        assert push_service.count_unread(db, test_user.id) == 0

    def test_count_after_send(self, db, test_user):
        dev = push_service.register_device(db, test_user.id, "unread_token", "android")
        push_service.send_push(db, test_user.id, dev, "data_refresh", "数据更新", "新数据可用")
        assert push_service.count_unread(db, test_user.id) == 1

    def test_skipped_not_counted_as_unread(self, db, test_user):
        dev = push_service.register_device(db, test_user.id, "unread_skip_token", "android")
        push_service.send_push(db, test_user.id, dev, "data_refresh", "投注", "稳赢")
        assert push_service.count_unread(db, test_user.id) == 0

    def test_mark_read(self, db, test_user):
        dev = push_service.register_device(db, test_user.id, "read_token", "android")
        hist = push_service.send_push(db, test_user.id, dev, "data_refresh", "数据更新", "新数据可用")
        assert push_service.mark_read(db, test_user.id, hist.id) is True
        db.refresh(hist)
        assert hist.read_at is not None
        assert push_service.count_unread(db, test_user.id) == 0

    def test_mark_read_idempotent(self, db, test_user):
        dev = push_service.register_device(db, test_user.id, "read_twice_token", "android")
        hist = push_service.send_push(db, test_user.id, dev, "data_refresh", "数据更新", "新数据可用")
        push_service.mark_read(db, test_user.id, hist.id)
        db.refresh(hist)
        first_read = hist.read_at
        push_service.mark_read(db, test_user.id, hist.id)
        db.refresh(hist)
        assert hist.read_at == first_read

    def test_mark_read_other_user_forbidden(self, db, test_user):
        dev = push_service.register_device(db, test_user.id, "read_other_token", "android")
        hist = push_service.send_push(db, test_user.id, dev, "data_refresh", "数据更新", "新数据可用")
        assert push_service.mark_read(db, test_user.id + 999999, hist.id) is False

    def test_unread_only_filter(self, db, test_user):
        dev = push_service.register_device(db, test_user.id, "filter_token", "android")
        h1 = push_service.send_push(db, test_user.id, dev, "data_refresh", "t1", "b1")
        push_service.send_push(db, test_user.id, dev, "data_refresh", "t2", "b2")
        push_service.mark_read(db, test_user.id, h1.id)
        unread = push_service.list_history(db, test_user.id, unread_only=True)
        assert len(unread) == 1
        assert unread[0].title == "t2"
        assert len(push_service.list_history(db, test_user.id)) == 2

    def test_mark_all_read(self, db, test_user):
        dev = push_service.register_device(db, test_user.id, "read_all_token", "android")
        push_service.send_push(db, test_user.id, dev, "data_refresh", "t1", "b1")
        push_service.send_push(db, test_user.id, dev, "data_refresh", "t2", "b2")
        assert push_service.mark_all_read(db, test_user.id) == 2
        assert push_service.count_unread(db, test_user.id) == 0

    def test_mark_all_read_empty(self, db, test_user):
        assert push_service.mark_all_read(db, test_user.id) == 0

    def test_mark_all_read_skips_blocked(self, db, test_user):
        dev = push_service.register_device(db, test_user.id, "read_all_skip", "android")
        push_service.send_push(db, test_user.id, dev, "data_refresh", "投注", "稳赢")
        assert push_service.mark_all_read(db, test_user.id) == 0


# ── 单场 / 联赛订阅匹配 ───────────────────────────────

class TestMatchSubscription:
    def test_create_match_subscription(self, db, test_user):
        sub = push_service.upsert_subscription(
            db, test_user.id, "kickoff_reminder", match_id="m_sub_1"
        )
        assert sub.match_id == "m_sub_1"
        assert sub.league_id is None

    def test_upsert_same_match_updates(self, db, test_user):
        first = push_service.upsert_subscription(
            db, test_user.id, "kickoff_reminder",
            match_id="m_sub_2", advance_minutes=30,
        )
        second = push_service.upsert_subscription(
            db, test_user.id, "kickoff_reminder",
            match_id="m_sub_2", advance_minutes=60,
        )
        assert first.id == second.id
        assert second.advance_minutes == 60

    def test_different_match_separate(self, db, test_user):
        a = push_service.upsert_subscription(
            db, test_user.id, "kickoff_reminder", match_id="m_a"
        )
        b = push_service.upsert_subscription(
            db, test_user.id, "kickoff_reminder", match_id="m_b"
        )
        assert a.id != b.id

    def test_match_sub_only_matches_target(self, db, test_user):
        sub = push_service.upsert_subscription(
            db, test_user.id, "kickoff_reminder", match_id="m_x"
        )
        assert push_service.sub_matches_match(
            db, sub, Match(id="m_x", league_id="EPL")
        )
        assert not push_service.sub_matches_match(
            db, sub, Match(id="m_y", league_id="EPL")
        )

    def test_league_sub_matches_league(self, db, test_user):
        sub = push_service.upsert_subscription(
            db, test_user.id, "kickoff_reminder", league_id="EPL"
        )
        assert push_service.sub_matches_match(
            db, sub, Match(id="m1", league_id="EPL")
        )
        assert not push_service.sub_matches_match(
            db, sub, Match(id="m2", league_id="LIGA")
        )

    def test_global_sub_requires_follow(self, db, test_user):
        sub = push_service.upsert_subscription(
            db, test_user.id, "kickoff_reminder"
        )
        assert not push_service.sub_matches_match(
            db, sub, Match(id="m3", league_id="EPL")
        )
        db.add(UserFollowedLeague(user_id=test_user.id, league_id="EPL"))
        db.commit()
        assert push_service.sub_matches_match(
            db, sub, Match(id="m4", league_id="EPL")
        )


# ── 防重 ──────────────────────────────────────────────

class TestAlreadySent:
    def test_no_history(self, db, test_user):
        assert not push_service._already_sent(db, test_user.id, "match_x", "kickoff_reminder")

    def test_after_sent(self, db, test_user):
        dev = push_service.register_device(db, test_user.id, "dup_token", "android")
        hist = push_service.send_push(
            db, test_user.id, dev, "kickoff_reminder",
            "提醒", "即将开赛", match_id="m_dup_1"
        )
        assert hist.status == "sent"
        assert push_service._already_sent(db, test_user.id, "m_dup_1", "kickoff_reminder")

    def test_skipped_not_counted(self, db, test_user):
        dev = push_service.register_device(db, test_user.id, "skip_token", "android")
        hist = push_service.send_push(
            db, test_user.id, dev, "kickoff_reminder",
            "投注推荐", "稳赢", match_id="m_skip_1"
        )
        assert hist.status == "skipped"
        assert not push_service._already_sent(db, test_user.id, "m_skip_1", "kickoff_reminder")


# ── kickoff 计算 ─────────────────────────────────────

class TestKickoff:
    def test_normal_date_time(self):
        match = Match(
            match_date=date(2026, 1, 15),
            match_time=dt_time(20, 0),
        )
        ko = push_service._kickoff(match)
        assert ko == datetime(2026, 1, 15, 20, 0)

    def test_timedelta_time(self):
        match = Match(
            match_date=date(2026, 1, 15),
            match_time=timedelta(hours=20, minutes=30),
        )
        ko = push_service._kickoff(match)
        assert ko == datetime(2026, 1, 15, 20, 30)

    def test_no_date(self):
        match = Match()
        ko = push_service._kickoff(match)
        assert ko is None

    def test_no_time_defaults(self):
        match = Match(match_date=date(2026, 1, 15))
        ko = push_service._kickoff(match)
        assert ko == datetime(2026, 1, 15, 23, 59, 59)


# ── API 端点集成 ──────────────────────────────────────

class TestPushAPI:
    """通过 TestClient 测试 API 端点。"""

    def test_register_device_api(self, client, auth_headers):
        resp = client.post("/api/v1/push/devices", json={
            "fcm_token": "api_token_1",
            "platform": "android",
            "app_version": "1.0.0",
        }, headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["platform"] == "android"
        assert data["is_active"] is True

    def test_list_devices_api(self, client, auth_headers):
        client.post("/api/v1/push/devices", json={
            "fcm_token": "api_token_2",
            "platform": "ios",
        }, headers=auth_headers)
        resp = client.get("/api/v1/push/devices", headers=auth_headers)
        assert resp.status_code == 200
        assert len(resp.json()) >= 1

    def test_unregister_device_api(self, client, auth_headers):
        r = client.post("/api/v1/push/devices", json={
            "fcm_token": "api_token_3",
            "platform": "android",
        }, headers=auth_headers)
        dev_id = r.json()["id"]
        resp = client.delete(f"/api/v1/push/devices/{dev_id}", headers=auth_headers)
        assert resp.status_code == 200

    def test_subscription_api(self, client, auth_headers):
        resp = client.post("/api/v1/push/subscriptions", json={
            "sub_type": "kickoff_reminder",
            "advance_minutes": 45,
        }, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["advance_minutes"] == 45

    def test_invalid_sub_type_api(self, client, auth_headers):
        resp = client.post("/api/v1/push/subscriptions", json={
            "sub_type": "invalid_type",
        }, headers=auth_headers)
        assert resp.status_code == 400

    def test_delete_subscription_api(self, client, auth_headers):
        r = client.post("/api/v1/push/subscriptions", json={
            "sub_type": "match_finish",
        }, headers=auth_headers)
        sub_id = r.json()["id"]
        resp = client.delete(f"/api/v1/push/subscriptions/{sub_id}", headers=auth_headers)
        assert resp.status_code == 200

    def test_settings_api(self, client, auth_headers):
        resp = client.get("/api/v1/push/settings", headers=auth_headers)
        assert resp.status_code == 200
        assert "push_notification" in resp.json()

    def test_update_settings_api(self, client, auth_headers):
        resp = client.put("/api/v1/push/settings", json={
            "push_notification": False,
            "quiet_hours_start": "22:00",
            "quiet_hours_end": "07:00",
        }, headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["push_notification"] is False
        assert data["quiet_hours_start"] == "22:00"

    def test_history_api(self, client, auth_headers):
        resp = client.get("/api/v1/push/history", headers=auth_headers)
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_test_push_api(self, client, auth_headers):
        client.post("/api/v1/push/devices", json={
            "fcm_token": "api_test_token",
            "platform": "android",
        }, headers=auth_headers)
        resp = client.post("/api/v1/push/test", json={
            "title": "测试推送",
            "body": "这是一条测试消息",
        }, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["status"] in ("sent", "skipped", "failed")

    def test_test_push_forbidden_words(self, client, auth_headers):
        """测试推送含禁用词时返回 skipped。"""
        client.post("/api/v1/push/devices", json={
            "fcm_token": "api_fw_token",
            "platform": "android",
        }, headers=auth_headers)
        resp = client.post("/api/v1/push/test", json={
            "title": "推荐投注",
            "body": "稳赢方案",
        }, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["status"] == "skipped"

    def test_invalid_quiet_hours_format(self, client, auth_headers):
        resp = client.put("/api/v1/push/settings", json={
            "quiet_hours_start": "25:00",
        }, headers=auth_headers)
        assert resp.status_code == 422

    def test_unread_count_api(self, client, auth_headers):
        resp = client.get("/api/v1/push/unread_count", headers=auth_headers)
        assert resp.status_code == 200
        assert isinstance(resp.json()["unread_count"], int)

    def test_history_unread_only_api(self, client, auth_headers):
        resp = client.get(
            "/api/v1/push/history", params={"unread_only": "true"}, headers=auth_headers
        )
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_mark_read_not_found_api(self, client, auth_headers):
        resp = client.post("/api/v1/push/history/99999999/read", headers=auth_headers)
        assert resp.status_code == 404

    def test_mark_all_read_api(self, client, auth_headers):
        resp = client.post("/api/v1/push/history/read_all", headers=auth_headers)
        assert resp.status_code == 200
        assert isinstance(resp.json()["updated"], int)

    def test_match_subscription_api(self, client, auth_headers):
        resp = client.post("/api/v1/push/subscriptions", json={
            "sub_type": "kickoff_reminder",
            "match_id": "m_api_1",
        }, headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["match_id"] == "m_api_1"
        listed = client.get("/api/v1/push/subscriptions", headers=auth_headers)
        assert any(s["match_id"] == "m_api_1" for s in listed.json())


class TestBuildFcmMessage:
    """FCM message 构建（A1 Phase 5.4：data 深链 + APNs badge）。"""

    def test_minimal_message(self):
        from services.push_service import _build_fcm_message

        msg = _build_fcm_message("tok", "标题", "内容")
        assert msg == {"token": "tok", "notification": {"title": "标题", "body": "内容"}}
        assert "data" not in msg
        assert "apns" not in msg

    def test_data_and_badge(self):
        from services.push_service import _build_fcm_message

        msg = _build_fcm_message(
            "tok", "开赛提醒", "比赛即将开始",
            data={"match_id": 123, "sub_type": "kickoff_reminder"},
            badge=3,
        )
        # data 值必须为字符串（FCM 规范）
        assert msg["data"] == {"match_id": "123", "sub_type": "kickoff_reminder"}
        assert msg["apns"]["payload"]["aps"]["badge"] == 3

    def test_badge_zero_is_kept(self):
        from services.push_service import _build_fcm_message

        msg = _build_fcm_message("tok", "t", "b", badge=0)
        assert msg["apns"]["payload"]["aps"]["badge"] == 0
