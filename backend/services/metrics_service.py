"""Prometheus 指标与 HTTP 请求统计。"""

from __future__ import annotations

import os
import time
from typing import Callable

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

HTTP_REQUESTS = Counter(
    "traesolo_http_requests_total",
    "HTTP requests",
    ["method", "path", "status"],
)
HTTP_LATENCY = Histogram(
    "traesolo_http_request_duration_seconds",
    "HTTP request latency",
    ["method", "path"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0),
)
PREDICTIONS = Counter(
    "traesolo_predictions_total",
    "Predictions computed",
    ["source"],
)
DB_QUERY_LATENCY = Histogram(
    "traesolo_db_query_duration_seconds",
    "DB query duration",
    buckets=(0.005, 0.01, 0.05, 0.1, 0.2, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0),
)
DB_SLOW_QUERIES = Counter(
    "traesolo_db_slow_queries_total",
    "DB queries slower than the slow-query threshold",
)
# 慢 SQL 阈值（秒），与 db/database.py 的监听保持一致；可用环境变量覆盖
SLOW_QUERY_THRESHOLD = float(os.environ.get("SLOW_SQL_SECONDS", "0.2"))
RISK_ALERTS_OPEN = Gauge(
    "traesolo_risk_alerts_open",
    "Open (unprocessed) risk alerts by type",
    ["type"],
)


def metrics_payload() -> bytes:
    return generate_latest()


def metrics_content_type() -> str:
    return CONTENT_TYPE_LATEST


def record_request(method: str, path: str, status: int, elapsed: float) -> None:
    route = _normalize_path(path)
    HTTP_REQUESTS.labels(method=method, path=route, status=str(status)).inc()
    HTTP_LATENCY.labels(method=method, path=route).observe(elapsed)


def record_prediction(source: str = "api") -> None:
    PREDICTIONS.labels(source=source).inc()


def record_db_query(duration: float) -> bool:
    """记录单条 SQL 耗时；超过阈值时计入慢查询并返回 True（调用方据此打日志）。"""
    try:
        DB_QUERY_LATENCY.observe(duration)
        if duration > SLOW_QUERY_THRESHOLD:
            DB_SLOW_QUERIES.inc()
            return True
    except Exception:
        pass
    return False


def update_risk_alert_gauge(db) -> None:
    """查询未处理 RiskAlert 按 type 计数，更新 Gauge。"""
    try:
        from db.models import RiskAlert
        from sqlalchemy import func

        rows = (
            db.query(RiskAlert.type, func.count(RiskAlert.id))
            .filter(RiskAlert.is_processed == False)  # noqa: E712
            .group_by(RiskAlert.type)
            .all()
        )
        current_types = {r[0] for r in rows}
        for r in rows:
            RISK_ALERTS_OPEN.labels(type=r[0] or "unknown").set(r[1])
        # 清零已无开放告警的 type
        for t in ("data_abnormal", "high_risk", "weather", "pitch", "injury"):
            if t not in current_types:
                RISK_ALERTS_OPEN.labels(type=t).set(0)
    except Exception:
        pass


def _normalize_path(path: str) -> str:
    if not path.startswith("/api/"):
        return path or "/"
    parts = path.strip("/").split("/")
    if len(parts) >= 4 and parts[2] == "matches" and parts[3].isdigit() is False and len(parts) > 3:
        # /api/v1/matches/{id}/...
        if len(parts) >= 4:
            parts[3] = ":id"
    elif len(parts) >= 4 and parts[2] in ("users", "teams", "players", "model"):
        if len(parts) >= 4 and parts[3] not in ("train", "status", "current", "upcoming", "finished"):
            parts[3] = ":id"
    return "/" + "/".join(parts[:6])


async def metrics_middleware(request, call_next: Callable):
    start = time.perf_counter()
    response = await call_next(request)
    elapsed = time.perf_counter() - start
    try:
        record_request(request.method, request.url.path, response.status_code, elapsed)
    except Exception:
        pass
    return response
