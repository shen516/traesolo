"""推送通知服务：设备管理 / 订阅 / 发送 / 定时扫描 / 禁用词与免打扰守卫。

产品边界：推送内容仅为赛程/比分/数据提醒，禁止投注建议与赔率诱导。
"""
from __future__ import annotations

import logging
import re
import os
from datetime import datetime, date, time as dt_time, timedelta
from typing import Any, Dict, List, Optional

import yaml
from sqlalchemy.orm import Session

from db.models import (
    PushDevice, PushSubscription, PushHistory,
    UserPreference, Match, UserFollowedLeague,
)

logger = logging.getLogger(__name__)

# ── 禁用词正则（发送前强制扫描，命中则不发 + 告警） ──
_FORBIDDEN_RE = re.compile(r"投注|稳赢|推荐购买|下注|必中|稳赚|包赚|回本|赔率|让球|盘口")

# ── 推送类型 ──
SUB_TYPES = ("kickoff_reminder", "score_update", "match_finish", "data_refresh")


# ── 配置 ──────────────────────────────────────────────

def _load_fcm_config() -> Dict[str, Any]:
    cfg_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.yaml")
    with open(cfg_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    return cfg.get("fcm", {})


# ── 禁用词守卫 ────────────────────────────────────────

def contains_forbidden_words(text: str) -> bool:
    """检查文本是否包含禁用词。"""
    return bool(_FORBIDDEN_RE.search(text or ""))


# ── 免打扰守卫 ────────────────────────────────────────

def is_in_quiet_hours(preference: Optional[UserPreference], now: Optional[datetime] = None) -> bool:
    """检查当前时间是否在用户的免打扰时段内。

    quiet_hours_start/end 为 "HH:MM" 格式。
    支持跨午夜：如 22:00~07:00。
    """
    if not preference or not preference.quiet_hours_start or not preference.quiet_hours_end:
        return False
    now = now or datetime.now()
    try:
        start = dt_time.fromisoformat(preference.quiet_hours_start)
        end = dt_time.fromisoformat(preference.quiet_hours_end)
    except (ValueError, TypeError):
        return False
    current = now.time()
    if start <= end:
        return start <= current < end
    else:
        # 跨午夜：如 22:00~07:00
        return current >= start or current < end


# ── kickoff 计算 ──────────────────────────────────────

def _kickoff(match: Match) -> Optional[datetime]:
    match_date = getattr(match, "match_date", None)
    if isinstance(match_date, datetime):
        match_date = match_date.date()
    if not isinstance(match_date, date):
        return None
    match_time = getattr(match, "match_time", None)
    if isinstance(match_time, timedelta):
        match_time = (datetime.min + match_time).time()
    if not isinstance(match_time, dt_time):
        match_time = dt_time(23, 59, 59)
    return datetime.combine(match_date, match_time)


# ── 发送 ──────────────────────────────────────────────

def send_push(
    db: Session,
    user_id: int,
    device: PushDevice,
    sub_type: str,
    title: str,
    body: str,
    match_id: Optional[int] = None,
) -> PushHistory:
    """发送一条推送（含禁用词与免打扰守卫）。

    返回 PushHistory 记录（status 可能是 sent / skipped / failed）。
    """
    # 禁用词检查
    if contains_forbidden_words(title) or contains_forbidden_words(body):
        logger.warning("Push blocked (forbidden words): user=%s title=%s", user_id, title)
        hist = PushHistory(
            user_id=user_id, device_id=device.id, sub_type=sub_type,
            title=title, body=body, match_id=match_id,
            status="skipped", error_msg="禁用词拦截",
        )
        db.add(hist)
        db.commit()
        return hist

    # 免打扰检查
    pref = db.query(UserPreference).filter(UserPreference.user_id == user_id).first()
    if pref and not pref.push_notification:
        hist = PushHistory(
            user_id=user_id, device_id=device.id, sub_type=sub_type,
            title=title, body=body, match_id=match_id,
            status="skipped", error_msg="用户已关闭推送",
        )
        db.add(hist)
        db.commit()
        return hist
    if is_in_quiet_hours(pref):
        hist = PushHistory(
            user_id=user_id, device_id=device.id, sub_type=sub_type,
            title=title, body=body, match_id=match_id,
            status="skipped", error_msg="免打扰时段",
        )
        db.add(hist)
        db.commit()
        return hist

    # 实际发送（FCM）
    fcm_cfg = _load_fcm_config()
    dry_run = fcm_cfg.get("dry_run", True)

    hist = PushHistory(
        user_id=user_id, device_id=device.id, sub_type=sub_type,
        title=title, body=body, match_id=match_id,
        status="pending",
    )
    db.add(hist)
    db.commit()

    try:
        if dry_run:
            logger.info("Push (dry_run): user=%s token=%s title=%s", user_id, device.fcm_token[:20], title)
        else:
            # APNs badge：本条计入后的未读数（iOS 桌面角标）
            badge = (
                db.query(PushHistory)
                .filter(PushHistory.user_id == user_id, PushHistory.read_at.is_(None))
                .count()
            )
            data = {
                "match_id": str(match_id) if match_id is not None else "",
                "sub_type": sub_type,
            }
            _call_fcm(fcm_cfg, device.fcm_token, title, body, data=data, badge=badge)
        hist.status = "sent"
        hist.sent_at = datetime.now()
    except Exception as e:
        hist.status = "failed"
        hist.error_msg = str(e)[:500]
        logger.error("Push failed: user=%s error=%s", user_id, e)

    db.commit()
    return hist


def _build_fcm_message(token: str, title: str, body: str, data: Optional[Dict] = None, badge: Optional[int] = None) -> Dict:
    """构建 FCM HTTP v1 message（便于单测，不发网络请求）。

    - data：透传给客户端（match_id/sub_type），供通知点击深链跳转
    - badge：APNs 桌面角标（iOS）；Android 忽略
    """
    message: Dict[str, Any] = {
        "token": token,
        "notification": {"title": title, "body": body},
    }
    if data:
        message["data"] = {k: str(v) for k, v in data.items()}
    if badge is not None:
        message["apns"] = {"payload": {"aps": {"badge": int(badge)}}}
    return message


def _call_fcm(
    fcm_cfg: Dict,
    token: str,
    title: str,
    body: str,
    data: Optional[Dict] = None,
    badge: Optional[int] = None,
) -> None:
    """调用 FCM HTTP v1 API 发送推送。"""
    import requests
    from google.auth.transport.requests import Request as GoogleAuthRequest
    from google.oauth2 import service_account

    credentials_path = fcm_cfg.get("credentials_path", "")
    project_id = fcm_cfg.get("project_id", "")
    if not credentials_path or not project_id:
        raise RuntimeError("FCM credentials_path 或 project_id 未配置")

    creds = service_account.Credentials.from_service_account_file(
        credentials_path, scopes=["https://www.googleapis.com/auth/firebase.messaging"]
    )
    creds.refresh(GoogleAuthRequest())
    access_token = creds.token

    url = f"https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"
    payload = {"message": _build_fcm_message(token, title, body, data=data, badge=badge)}
    resp = requests.post(
        url, json=payload,
        headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"},
        timeout=10,
    )
    resp.raise_for_status()


# ── 设备管理 ──────────────────────────────────────────

def register_device(
    db: Session, user_id: int, fcm_token: str, platform: str, app_version: Optional[str] = None
) -> PushDevice:
    """注册或更新设备。"""
    existing = db.query(PushDevice).filter(
        PushDevice.user_id == user_id, PushDevice.fcm_token == fcm_token
    ).first()
    if existing:
        existing.platform = platform
        existing.app_version = app_version
        existing.is_active = True
        existing.last_seen_at = datetime.now()
        db.commit()
        return existing
    device = PushDevice(
        user_id=user_id, fcm_token=fcm_token, platform=platform,
        app_version=app_version, last_seen_at=datetime.now(),
    )
    db.add(device)
    db.commit()
    return device


def unregister_device(db: Session, user_id: int, device_id: int) -> bool:
    """停用设备（软删除）。"""
    device = db.query(PushDevice).filter(
        PushDevice.id == device_id, PushDevice.user_id == user_id
    ).first()
    if not device:
        return False
    device.is_active = False
    db.commit()
    return True


def list_devices(db: Session, user_id: int) -> List[PushDevice]:
    return db.query(PushDevice).filter(PushDevice.user_id == user_id).all()


# ── 订阅管理 ──────────────────────────────────────────

def list_subscriptions(db: Session, user_id: int) -> List[PushSubscription]:
    return db.query(PushSubscription).filter(PushSubscription.user_id == user_id).all()


def upsert_subscription(
    db: Session, user_id: int, sub_type: str,
    league_id: Optional[str] = None, advance_minutes: int = 30,
    match_id: Optional[str] = None,
) -> PushSubscription:
    """创建或更新订阅（match_id 优先：单场订阅不按联赛过滤）。"""
    existing = db.query(PushSubscription).filter(
        PushSubscription.user_id == user_id,
        PushSubscription.sub_type == sub_type,
        PushSubscription.league_id == league_id,
        PushSubscription.match_id == match_id,
    ).first()
    if existing:
        existing.advance_minutes = advance_minutes
        existing.is_active = True
        db.commit()
        return existing
    sub = PushSubscription(
        user_id=user_id, sub_type=sub_type, league_id=league_id,
        match_id=match_id, advance_minutes=advance_minutes,
    )
    db.add(sub)
    db.commit()
    return sub


def delete_subscription(db: Session, user_id: int, sub_id: int) -> bool:
    sub = db.query(PushSubscription).filter(
        PushSubscription.id == sub_id, PushSubscription.user_id == user_id
    ).first()
    if not sub:
        return False
    db.delete(sub)
    db.commit()
    return True


# ── 设置 ──────────────────────────────────────────────

def get_settings(db: Session, user_id: int) -> Optional[UserPreference]:
    return db.query(UserPreference).filter(UserPreference.user_id == user_id).first()


def update_settings(
    db: Session, user_id: int,
    push_notification: Optional[bool] = None,
    quiet_hours_start: Optional[str] = None,
    quiet_hours_end: Optional[str] = None,
) -> UserPreference:
    pref = db.query(UserPreference).filter(UserPreference.user_id == user_id).first()
    if not pref:
        pref = UserPreference(user_id=user_id)
        db.add(pref)
    if push_notification is not None:
        pref.push_notification = push_notification
    if quiet_hours_start is not None:
        pref.quiet_hours_start = quiet_hours_start or None
    if quiet_hours_end is not None:
        pref.quiet_hours_end = quiet_hours_end or None
    db.commit()
    return pref


# ── 历史 ──────────────────────────────────────────────

def list_history(
    db: Session, user_id: int, limit: int = 50, offset: int = 0,
    unread_only: bool = False,
) -> List[PushHistory]:
    q = db.query(PushHistory).filter(PushHistory.user_id == user_id)
    if unread_only:
        q = q.filter(PushHistory.read_at.is_(None))
    return (
        q.order_by(PushHistory.created_at.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )


def count_unread(db: Session, user_id: int) -> int:
    """未读推送数（仅统计实际发出的，跳过被拦截/失败的）。"""
    return (
        db.query(PushHistory)
        .filter(
            PushHistory.user_id == user_id,
            PushHistory.read_at.is_(None),
            PushHistory.status == "sent",
        )
        .count()
    )


def mark_read(db: Session, user_id: int, history_id: int) -> bool:
    """标记单条推送已读；重复上报保持首次已读时间。"""
    record = db.query(PushHistory).filter(
        PushHistory.id == history_id, PushHistory.user_id == user_id
    ).first()
    if not record:
        return False
    if record.read_at is None:
        record.read_at = datetime.now()
        db.commit()
    return True


def mark_all_read(db: Session, user_id: int) -> int:
    """把当前用户所有未读且已发出的推送标记为已读，返回更新条数。"""
    updated = (
        db.query(PushHistory)
        .filter(
            PushHistory.user_id == user_id,
            PushHistory.read_at.is_(None),
            PushHistory.status == "sent",
        )
        .update({PushHistory.read_at: datetime.now()}, synchronize_session=False)
    )
    db.commit()
    return int(updated or 0)


# ── 定时扫描任务 ──────────────────────────────────────

def _get_followed_league_ids(db: Session, user_id: int) -> set:
    rows = db.query(UserFollowedLeague).filter(UserFollowedLeague.user_id == user_id).all()
    return {r.league_id for r in rows}


def sub_matches_match(db: Session, sub: PushSubscription, match: Match) -> bool:
    """判断订阅是否覆盖该赛事：单场订阅 > 指定联赛 > 全部关注联赛。"""
    if sub.match_id:
        return sub.match_id == match.id
    if sub.league_id:
        return match.league_id == sub.league_id
    return match.league_id in _get_followed_league_ids(db, sub.user_id)


def _already_sent(db: Session, user_id: int, match_id: int, sub_type: str, window_minutes: int = 60) -> bool:
    """防重：同一用户、赛事、类型在 window 分钟内已发过。"""
    since = datetime.now() - timedelta(minutes=window_minutes)
    return db.query(PushHistory).filter(
        PushHistory.user_id == user_id,
        PushHistory.match_id == match_id,
        PushHistory.sub_type == sub_type,
        PushHistory.status == "sent",
        PushHistory.created_at >= since,
    ).first() is not None


def push_reminder_scan() -> None:
    """赛前提醒扫描：检查即将开赛的赛事，向订阅用户发送提醒。"""
    from db.database import SessionLocal
    db = SessionLocal()
    try:
        now = datetime.now()
        # 查找 5~120 分钟内开赛的未开始赛事
        soon = now + timedelta(minutes=120)
        matches = db.query(Match).filter(
            Match.status == "upcoming",
        ).all()

        for match in matches:
            kickoff = _kickoff(match)
            if not kickoff or kickoff <= now or kickoff > soon:
                continue

            minutes_to_kickoff = int((kickoff - now).total_seconds() / 60)

            # 找到订阅了 kickoff_reminder 的用户
            subs = db.query(PushSubscription).filter(
                PushSubscription.sub_type == "kickoff_reminder",
                PushSubscription.is_active == True,
            ).all()

            for sub in subs:
                # 检查 advance_minutes 是否匹配（±5 分钟窗口）
                if abs(minutes_to_kickoff - sub.advance_minutes) > 5:
                    continue

                # 检查订阅覆盖范围（单场 / 联赛 / 关注联赛）
                if not sub_matches_match(db, sub, match):
                    continue

                # 防重
                if _already_sent(db, sub.user_id, match.id, "kickoff_reminder", window_minutes=30):
                    continue

                # 发送到用户所有活跃设备
                devices = db.query(PushDevice).filter(
                    PushDevice.user_id == sub.user_id, PushDevice.is_active == True,
                ).all()

                home_team = match.home_team.short_name if match.home_team else ""
                away_team = match.away_team.short_name if match.away_team else ""
                title = f"赛事提醒：{home_team} vs {away_team}"
                body = f"比赛将在 {minutes_to_kickoff} 分钟后开始"

                for device in devices:
                    send_push(db, sub.user_id, device, "kickoff_reminder", title, body, match.id)

    except Exception as e:
        logger.error("push_reminder_scan error: %s", e)
    finally:
        db.close()


def push_kickoff_scan() -> None:
    """开赛扫描：检查刚开赛的赛事，通知用户。"""
    from db.database import SessionLocal
    db = SessionLocal()
    try:
        now = datetime.now()
        recent = now - timedelta(minutes=10)
        matches = db.query(Match).filter(
            Match.status == "live",
        ).all()

        for match in matches:
            kickoff = _kickoff(match)
            if not kickoff or kickoff < recent or kickoff > now:
                continue

            subs = db.query(PushSubscription).filter(
                PushSubscription.sub_type == "score_update",
                PushSubscription.is_active == True,
            ).all()

            for sub in subs:
                if not sub_matches_match(db, sub, match):
                    continue

                if _already_sent(db, sub.user_id, match.id, "score_update", window_minutes=60):
                    continue

                devices = db.query(PushDevice).filter(
                    PushDevice.user_id == sub.user_id, PushDevice.is_active == True,
                ).all()

                home_team = match.home_team.short_name if match.home_team else ""
                away_team = match.away_team.short_name if match.away_team else ""
                title = f"比赛开始：{home_team} vs {away_team}"
                body = "比赛已开始，关注实时比分"

                for device in devices:
                    send_push(db, sub.user_id, device, "score_update", title, body, match.id)

    except Exception as e:
        logger.error("push_kickoff_scan error: %s", e)
    finally:
        db.close()


def push_finish_scan() -> None:
    """完赛扫描：检查刚完赛的赛事，通知用户比分。"""
    from db.database import SessionLocal
    db = SessionLocal()
    try:
        now = datetime.now()
        recent = now - timedelta(minutes=30)
        matches = db.query(Match).filter(
            Match.status == "finished",
        ).all()

        for match in matches:
            # 用 match 的 updated_at 或 finished_at 判断是否近期完赛
            updated = getattr(match, "updated_at", None)
            if updated and isinstance(updated, datetime) and updated < recent:
                continue

            subs = db.query(PushSubscription).filter(
                PushSubscription.sub_type == "match_finish",
                PushSubscription.is_active == True,
            ).all()

            for sub in subs:
                if not sub_matches_match(db, sub, match):
                    continue

                if _already_sent(db, sub.user_id, match.id, "match_finish", window_minutes=120):
                    continue

                devices = db.query(PushDevice).filter(
                    PushDevice.user_id == sub.user_id, PushDevice.is_active == True,
                ).all()

                home_team = match.home_team.short_name if match.home_team else ""
                away_team = match.away_team.short_name if match.away_team else ""
                home_score = getattr(match, "home_goals", None)
                away_score = getattr(match, "away_goals", None)
                title = f"比赛结束：{home_team} vs {away_team}"
                body = f"最终比分 {home_score}:{away_score}" if home_score is not None else "比赛已结束"

                for device in devices:
                    send_push(db, sub.user_id, device, "match_finish", title, body, match.id)

    except Exception as e:
        logger.error("push_finish_scan error: %s", e)
    finally:
        db.close()


def push_device_cleanup() -> None:
    """清理长期不活跃的设备（30 天未上线则停用）。"""
    from db.database import SessionLocal
    db = SessionLocal()
    try:
        cutoff = datetime.now() - timedelta(days=30)
        stale = db.query(PushDevice).filter(
            PushDevice.is_active == True,
            PushDevice.last_seen_at < cutoff,
        ).all()
        for device in stale:
            device.is_active = False
        db.commit()
        if stale:
            logger.info("Deactivated %d stale push devices", len(stale))
    except Exception as e:
        logger.error("push_device_cleanup error: %s", e)
    finally:
        db.close()


def push_expire_history() -> None:
    """清理 90 天前的推送历史。"""
    from db.database import SessionLocal
    db = SessionLocal()
    try:
        cutoff = datetime.now() - timedelta(days=90)
        deleted = db.query(PushHistory).filter(PushHistory.created_at < cutoff).delete(
            synchronize_session=False
        )
        db.commit()
        if deleted:
            logger.info("Expired %d old push history records", deleted)
    except Exception as e:
        logger.error("push_expire_history error: %s", e)
    finally:
        db.close()
