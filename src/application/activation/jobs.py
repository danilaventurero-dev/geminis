"""
Activation Job Manager
Administra trabajos asíncronos de activación de ligas.
"""

import asyncio
import uuid
from datetime import datetime
from enum import Enum
from typing import Dict, Any, Optional
from dataclasses import dataclass, field
import json


class ActivationJobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class ActivationJobState:
    job_id: str
    league_id: int
    league_name: str
    status: str = ActivationJobStatus.PENDING.value
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    fixtures_total: int = 0
    fixtures_processed: int = 0
    finished_count: int = 0
    teams_created: int = 0
    matches_imported: int = 0
    xg_fetched: int = 0
    errors: list = field(default_factory=list)


class ActivationJobRecord:
    def __init__(self, state: ActivationJobState):
        self.state = state
        self.queue: asyncio.Queue = asyncio.Queue()
        self.task: Optional[asyncio.Task] = None


class ActivationJobManager:
    def __init__(self):
        self._jobs: Dict[str, ActivationJobRecord] = {}
        self._lock = asyncio.Lock()

    async def create_job(self, league_id: int, league_name: str) -> str:
        """Crear un nuevo job de activación."""
        job_id = str(uuid.uuid4())
        async with self._lock:
            self._jobs[job_id] = ActivationJobRecord(
                state=ActivationJobState(
                    job_id=job_id,
                    league_id=league_id,
                    league_name=league_name
                )
            )
        return job_id

    async def attach_task(self, job_id: str, task: asyncio.Task) -> None:
        """Adjuntar una tarea al job."""
        async with self._lock:
            record = self._jobs.get(job_id)
            if record:
                record.task = task

    async def start_job(self, job_id: str) -> None:
        """Marcar job como iniciado."""
        async with self._lock:
            record = self._jobs.get(job_id)
            if record:
                record.state.status = ActivationJobStatus.RUNNING.value
                record.state.started_at = datetime.utcnow().isoformat()

    async def publish_event(self, job_id: str, event_type: str, payload: Dict[str, Any]) -> None:
        """Publicar un evento para SSE."""
        async with self._lock:
            record = self._jobs.get(job_id)
            if not record:
                return
            
            state = record.state
            state.last_event_at = datetime.utcnow().isoformat()
            
            if event_type == "job-start":
                state.status = "running"
                state.started_at = datetime.utcnow().isoformat()
            elif event_type == "league-created":
                pass
            elif event_type == "fixtures-fetched":
                state.fixtures_total = payload.get("total", 0)
                state.finished_count = payload.get("finished_count", 0)
            elif event_type == "fixture-imported":
                state.fixtures_processed += 1
                state.matches_imported = payload.get("matches_imported", state.matches_imported)
                state.teams_created = payload.get("teams_created", state.teams_created)
                state.xg_fetched = payload.get("xg_fetched", state.xg_fetched)
            elif event_type == "xg-fetched":
                state.xg_fetched = payload.get("count", 0)
            elif event_type == "job-completed" or event_type == "league-activated":
                state.status = ActivationJobStatus.COMPLETED.value
                state.completed_at = datetime.utcnow().isoformat()
                state.matches_imported = payload.get("matches_imported", state.matches_imported)
                state.teams_created = payload.get("teams_created", state.teams_created)
            elif event_type == "job-failed":
                state.status = ActivationJobStatus.FAILED.value
                state.completed_at = datetime.utcnow().isoformat()
                if payload.get("error"):
                    state.errors.append(payload["error"])
            
            await record.queue.put({"event": event_type, "payload": payload})

    async def snapshot(self, job_id: str) -> ActivationJobState:
        """Obtener el estado actual del job."""
        async with self._lock:
            record = self._jobs.get(job_id)
            if not record:
                raise KeyError(f"Job {job_id} not found")
            return record.state

    async def get_queue(self, job_id: str) -> asyncio.Queue:
        """Obtener la cola de eventos del job."""
        async with self._lock:
            record = self._jobs.get(job_id)
            if not record:
                raise KeyError(f"Job {job_id} not found")
            return record.queue

    async def fail_job(self, job_id: str, error: str) -> None:
        """Marcar job como fallido."""
        await self.publish_event(job_id, "job-failed", {"error": error})