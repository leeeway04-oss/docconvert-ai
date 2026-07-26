"""任务管理：SQLite 持久化 + 线程池执行 + 过期清理。

为什么是异步任务而不是同步接口：
大 PDF 转换动辄几十秒，手机端同步等待既容易超时、体验也差。
流程：上传 -> 立即返回 job_id -> 客户端轮询 /api/jobs/{id} -> done 后下载。
"""
from __future__ import annotations

import logging
import sqlite3
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Optional

import config

log = logging.getLogger("docconvert.jobs")

# 状态流转: queued -> processing -> done / error （过期后 -> expired）
_CREATE_SQL = """
CREATE TABLE IF NOT EXISTS jobs (
    id            TEXT PRIMARY KEY,
    task          TEXT NOT NULL,
    status        TEXT NOT NULL,
    error         TEXT,
    original_name TEXT,
    result_name   TEXT,
    upload_paths  TEXT,          -- 多个路径用 | 分隔
    result_path   TEXT,
    created_at    REAL NOT NULL,
    updated_at    REAL NOT NULL
)
"""

_lock = threading.Lock()
_executor: Optional[ThreadPoolExecutor] = None


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(config.DB_PATH, timeout=30)
    c.row_factory = sqlite3.Row
    return c


def init() -> None:
    """启动时调用：建表、启动线程池、把上次意外中断的任务标记为失败、拉起清理线程。"""
    global _executor
    with _conn() as c:
        c.execute(_CREATE_SQL)
        # 服务重启后，处于 queued/processing 的旧任务已无法继续
        c.execute(
            "UPDATE jobs SET status='error', error='服务重启导致任务中断，请重新提交', updated_at=? "
            "WHERE status IN ('queued','processing')",
            (time.time(),),
        )
    _executor = ThreadPoolExecutor(max_workers=config.MAX_WORKERS, thread_name_prefix="convert")
    t = threading.Thread(target=_cleanup_loop, daemon=True, name="cleanup")
    t.start()
    log.info("job manager ready (workers=%d)", config.MAX_WORKERS)


def create(task: str, original_name: str, upload_paths: list[Path]) -> str:
    job_id = uuid.uuid4().hex
    now = time.time()
    with _lock, _conn() as c:
        c.execute(
            "INSERT INTO jobs (id, task, status, original_name, upload_paths, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (job_id, task, "queued", original_name, "|".join(str(p) for p in upload_paths), now, now),
        )
    return job_id


def submit(job_id: str, fn: Callable[[], Path]) -> None:
    """把转换函数丢进线程池。fn 返回结果文件路径。"""
    assert _executor is not None, "jobs.init() 未调用"

    def _run() -> None:
        _update(job_id, status="processing")
        try:
            result_path = fn()
            _update(job_id, status="done", result_path=str(result_path), result_name=result_path.name)
            log.info("job %s done -> %s", job_id, result_path.name)
        except Exception as e:  # noqa: BLE001 —— 任何转换失败都要落到任务状态里
            log.exception("job %s failed", job_id)
            _update(job_id, status="error", error=str(e))

    _executor.submit(_run)


def get(job_id: str) -> Optional[dict]:
    with _conn() as c:
        row = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    return dict(row) if row else None


def _update(job_id: str, **fields) -> None:
    fields["updated_at"] = time.time()
    keys = ", ".join(f"{k}=?" for k in fields)
    with _lock, _conn() as c:
        c.execute(f"UPDATE jobs SET {keys} WHERE id=?", (*fields.values(), job_id))


# ---------- 过期清理（隐私承诺：RETENTION_HOURS 后删除文件） ----------

def cleanup_expired() -> int:
    deadline = time.time() - config.RETENTION_HOURS * 3600
    removed = 0
    with _conn() as c:
        rows = c.execute(
            "SELECT id, upload_paths, result_path FROM jobs WHERE created_at < ? AND status != 'expired'",
            (deadline,),
        ).fetchall()
    for row in rows:
        paths = [p for p in (row["upload_paths"] or "").split("|") if p]
        if row["result_path"]:
            paths.append(row["result_path"])
        for p in paths:
            try:
                Path(p).unlink(missing_ok=True)
                removed += 1
            except OSError:
                pass
        _update(row["id"], status="expired", error=None)
    if rows:
        log.info("cleanup: expired %d jobs, removed %d files", len(rows), removed)
    return removed


def _cleanup_loop() -> None:
    while True:
        try:
            cleanup_expired()
        except Exception:  # noqa: BLE001
            log.exception("cleanup loop error")
        time.sleep(1800)  # 每 30 分钟清一次
