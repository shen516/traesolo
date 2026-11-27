"""定时任务执行编排——层3：锁 + 状态 + 入队/同步执行。

与 scheduler（层2，纯调度引擎）分离：到点回调只入队不执行任务体；
worker 与线程回退通过 invoke_scheduled_task 同步执行。
"""
import logging

logger = logging.getLogger(__name__)


def dispatch_task(task_id: str) -> str:
    """到点或手动触发：只入队，不在调度线程里执行任务体。

    返回 queued / busy / missing / error。
    """
    from services.scheduler import scheduler

    if task_id not in scheduler._registry and task_id not in scheduler._tasks:
        return "missing"
    from services.job_queue import enqueue_crawler
    from services.task_run_lock import task_run_lock

    if task_run_lock.is_locked(task_id):
        logger.info("Task %s already in progress, skip dispatch", task_id)
        return "busy"
    token = task_run_lock.acquire(task_id)
    if not token:
        return "busy"
    task_run_lock.write_status(task_id, {
        "phase": "queued",
        "in_progress": True,
        "message": "已入队",
    })
    try:
        queued = enqueue_crawler(task_id, lock_token=token)
    except Exception:
        logger.exception("Failed to enqueue scheduled task: %s", task_id)
        task_run_lock.release(task_id, token)
        return "error"
    status = (queued or {}).get("status")
    if status not in ("queued", "started"):
        task_run_lock.release(task_id, token)
        logger.error("Enqueue scheduled task %s rejected: %s", task_id, queued)
        return "error"
    logger.info(
        "Dispatched task %s via %s job=%s",
        task_id, queued.get("mode"), queued.get("job_id"),
    )
    return "queued"


def invoke_scheduled_task(task_id: str, lock_token: str = None) -> dict:
    """同步执行已注册任务，直到函数返回。供 worker 与线程回退调用，不要在调度线程里直接用。"""
    from services.scheduler import scheduler
    from services.task_run_lock import task_run_lock
    from services.task_registry import ensure_task_registry

    ensure_task_registry(enable_defaults=False)
    info = scheduler._registry.get(task_id) or {}
    func = info.get("func")
    if func is None:
        return {"task_id": task_id, "success": False, "error": "任务未注册"}

    token = lock_token if lock_token and task_run_lock.refresh(task_id, lock_token) else None
    if token is None:
        token = task_run_lock.acquire(task_id)
    if not token:
        logger.info("跳过任务 %s：已有一份正在执行", task_id)
        return {
            "task_id": task_id,
            "success": False,
            "skipped": True,
            "message": "任务正在执行",
        }

    task_run_lock.write_status(task_id, {
        "phase": "running",
        "in_progress": True,
        "message": "执行中",
    })
    task_run_lock.start_heartbeat(task_id, token)
    logger.info("开始执行定时任务: %s", task_id)
    try:
        result = func()
        scheduler._update_last_run(task_id)
        logger.info("定时任务完成: %s", task_id)
        return {
            "task_id": task_id,
            "success": True,
            "result": _brief_result(result),
        }
    except Exception as e:
        logger.exception("定时任务失败: %s", task_id)
        return {"task_id": task_id, "success": False, "error": str(e)}
    finally:
        task_run_lock.release(task_id, token)


def _brief_result(result) -> dict:
    if not isinstance(result, dict):
        text = "" if result is None else str(result)
        return {"value": text[:300]}
    brief = {}
    for key in (
        "status", "message", "saved", "saved_count", "saved_matches",
        "updated", "found", "error", "total_matches", "model_version",
    ):
        if key in result and result[key] is not None:
            brief[key] = result[key]
    if not brief:
        brief["keys"] = list(result.keys())[:12]
    return brief
