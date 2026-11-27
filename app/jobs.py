from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable

_JOBS: dict[str, Job] = {}
_LOCK = threading.Lock()

JOB_QUEUED = "queued"
JOB_RUNNING = "running"
JOB_DONE = "done"
JOB_ERROR = "error"


@dataclass
class Job:
    id: str
    kind: str
    status: str = JOB_QUEUED
    payload: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] | None = None
    error: str | None = None
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    progress: str = ""

    def snapshot(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "status": self.status,
            "progress": self.progress,
            "payload": self.payload,
            "result": self.result,
            "error": self.error,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


def create_job(kind: str, payload: dict[str, Any] | None = None) -> Job:
    job = Job(id=uuid.uuid4().hex[:12], kind=kind, payload=payload or {})
    with _LOCK:
        _JOBS[job.id] = job
    return job


def get_job(job_id: str) -> Job | None:
    with _LOCK:
        return _JOBS.get(job_id)


def list_jobs() -> list[Job]:
    with _LOCK:
        return sorted(_JOBS.values(), key=lambda j: j.created_at)


def update_job(job: Job, **kw: Any) -> None:
    with _LOCK:
        for k, v in kw.items():
            setattr(job, k, v)
        job.updated_at = datetime.now()


def run_in_thread(job: Job, fn: Callable[[Job], dict[str, Any]]) -> None:
    def wrapper() -> None:
        update_job(job, status=JOB_RUNNING, progress="started")
        try:
            result = fn(job)
            update_job(job, status=JOB_DONE, result=result, progress="finished")
        except Exception as exc:  # keep the failure visible in the UI
            update_job(job, status=JOB_ERROR, error=f"{type(exc).__name__}: {exc}")

    threading.Thread(target=wrapper, daemon=True, name=f"job-{job.id}").start()
