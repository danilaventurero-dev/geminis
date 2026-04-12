from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from src.application.prediction.use_cases import (
    PredictionBatchResult,
    PredictionMatchResult,
    PredictionLineResult,
    PredictableMatch,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def serialize_match(match: PredictableMatch) -> Dict[str, Any]:
    return {
        "match_id": str(match.match_id),
        "match_external_id": match.match_external_id,
        "league_id": str(match.league_id),
        "league_external_id": match.league_external_id,
        "league_name": match.league_name,
        "country": match.country,
        "season": match.season,
        "home_team": match.home_team,
        "away_team": match.away_team,
        "kickoff_time": match.kickoff_time.isoformat(),
        "status": match.status,
    }


def serialize_line(line: PredictionLineResult) -> Dict[str, Any]:
    return {
        "goal_line": line.goal_line,
        "bookmaker": line.bookmaker,
        "over_odds": line.over_odds,
        "under_odds": line.under_odds,
        "fair_prob_over": line.fair_prob_over,
        "fair_prob_under": line.fair_prob_under,
        "model_prob_over": line.model_prob_over,
        "model_prob_under": line.model_prob_under,
        "value_bet_type": line.value_bet_type,
        "value_edge": line.value_edge,
        "stake": line.stake,
    }


def serialize_prediction_match(match: PredictableMatch, match_result: PredictionMatchResult, status: str) -> Dict[str, Any]:
    return {
        "match_id": str(match.match_id),
        "match_external_id": match.match_external_id,
        "league_id": str(match.league_id),
        "league_external_id": match.league_external_id,
        "league_name": match.league_name,
        "country": match.country,
        "season": match.season,
        "home_team": match.home_team,
        "away_team": match.away_team,
        "kickoff_time": match.kickoff_time.isoformat(),
        "status": status,
        "lines": [serialize_line(line) for line in match_result.lines],
        "best_line": serialize_line(match_result.best_line) if match_result.best_line else None,
        "warnings": list(match_result.warnings),
        "errors": list(match_result.errors),
    }


def serialize_batch_result(batch: PredictionBatchResult) -> Dict[str, Any]:
    return {
        "target_date": batch.target_date.isoformat(),
        "total_matches": batch.total_matches,
        "matches_processed": batch.matches_processed,
        "predictions_generated": batch.predictions_generated,
        "value_bets_identified": batch.value_bets_identified,
        "warnings": list(batch.warnings),
        "errors": list(batch.errors),
    }


@dataclass
class PredictionJobMatchState:
    match_id: str
    match_external_id: int
    league_id: str
    league_external_id: int
    league_name: str
    country: str
    season: int
    home_team: str
    away_team: str
    kickoff_time: str
    order: int
    status: str = "pending"
    lines: List[Dict[str, Any]] = field(default_factory=list)
    best_line: Optional[Dict[str, Any]] = None
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)


@dataclass
class PredictionJobState:
    job_id: str
    job_type: str
    target_date: str
    match_id: Optional[str] = None
    status: str = "queued"
    matches_total: int = 0
    matches_processed: int = 0
    predictions_generated: int = 0
    value_bets_identified: int = 0
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    created_at: str = field(default_factory=_utc_now)
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    last_event_at: Optional[str] = None
    matches: Dict[str, PredictionJobMatchState] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        ordered_matches = sorted(self.matches.values(), key=lambda item: item.order)
        return {
            "job_id": self.job_id,
            "job_type": self.job_type,
            "status": self.status,
            "target_date": self.target_date,
            "match_id": self.match_id,
            "matches_total": self.matches_total,
            "matches_processed": self.matches_processed,
            "predictions_generated": self.predictions_generated,
            "value_bets_identified": self.value_bets_identified,
            "warnings": list(self.warnings),
            "errors": list(self.errors),
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "last_event_at": self.last_event_at,
            "matches": [
                {
                    "match_id": match.match_id,
                    "match_external_id": match.match_external_id,
                    "league_id": match.league_id,
                    "league_external_id": match.league_external_id,
                    "league_name": match.league_name,
                    "country": match.country,
                    "season": match.season,
                    "home_team": match.home_team,
                    "away_team": match.away_team,
                    "kickoff_time": match.kickoff_time,
                    "order": match.order,
                    "status": match.status,
                    "lines": list(match.lines),
                    "best_line": match.best_line,
                    "warnings": list(match.warnings),
                    "errors": list(match.errors),
                }
                for match in ordered_matches
            ],
        }


@dataclass
class PredictionJobRecord:
    state: PredictionJobState
    queue: asyncio.Queue
    task: Optional[asyncio.Task] = None


class PredictionJobManager:
    def __init__(self):
        self._jobs: Dict[str, PredictionJobRecord] = {}
        self._lock = asyncio.Lock()

    async def create_job(self, job_type: str, target_date: str, match_id: Optional[str] = None) -> str:
        job_id = str(uuid4())
        async with self._lock:
            self._jobs[job_id] = PredictionJobRecord(
                state=PredictionJobState(
                    job_id=job_id,
                    job_type=job_type,
                    target_date=target_date,
                    match_id=match_id,
                ),
                queue=asyncio.Queue(),
            )
        return job_id

    async def attach_task(self, job_id: str, task: asyncio.Task) -> None:
        async with self._lock:
            record = self._jobs.get(job_id)
            if record:
                record.task = task

    async def register_matches(self, job_id: str, matches: List[PredictableMatch]) -> None:
        async with self._lock:
            record = self._jobs[job_id]
            record.state.matches_total = len(matches)
            record.state.matches = {
                str(match.match_id): PredictionJobMatchState(
                    match_id=str(match.match_id),
                    match_external_id=match.match_external_id,
                    league_id=str(match.league_id),
                    league_external_id=match.league_external_id,
                    league_name=match.league_name,
                    country=match.country,
                    season=match.season,
                    home_team=match.home_team,
                    away_team=match.away_team,
                    kickoff_time=match.kickoff_time.isoformat(),
                    order=index,
                )
                for index, match in enumerate(matches)
            }

    async def publish_event(self, job_id: str, event_type: str, payload: Dict[str, Any]) -> None:
        async with self._lock:
            record = self._jobs.get(job_id)
            if not record:
                return

            state = record.state
            state.last_event_at = _utc_now()

            if event_type == "job-start":
                state.status = "running"
                state.started_at = state.started_at or _utc_now()
                state.matches_total = payload.get("matches_total", state.matches_total)
            elif event_type == "match-started":
                match = payload.get("match", {})
                match_state = state.matches.get(match.get("match_id"))
                if match_state:
                    match_state.status = "running"
            elif event_type == "match-updated":
                match = payload.get("match", {})
                match_state = state.matches.get(match.get("match_id"))
                if match_state:
                    match_state.status = payload.get("status", "completed")
                    match_state.lines = list(payload.get("lines", []))
                    match_state.best_line = payload.get("best_line")
                    match_state.warnings = list(payload.get("warnings", []))
                    match_state.errors = list(payload.get("errors", []))
            elif event_type == "progress":
                state.matches_processed = payload.get("matches_processed", state.matches_processed)
                state.predictions_generated = payload.get("predictions_generated", state.predictions_generated)
                state.value_bets_identified = payload.get("value_bets_identified", state.value_bets_identified)
            elif event_type == "job-completed":
                state.status = "completed"
                state.finished_at = state.finished_at or _utc_now()
                summary = payload.get("summary", {})
                state.matches_processed = summary.get("matches_processed", state.matches_processed)
                state.predictions_generated = summary.get("predictions_generated", state.predictions_generated)
                state.value_bets_identified = summary.get("value_bets_identified", state.value_bets_identified)
                state.warnings = list(summary.get("warnings", state.warnings))
                state.errors = list(summary.get("errors", state.errors))
            elif event_type == "job-failed":
                state.status = "failed"
                state.finished_at = _utc_now()
                error = payload.get("error")
                if error:
                    state.errors.append(error)

            await record.queue.put({"event": event_type, "payload": payload})

    async def complete_job(self, job_id: str, payload: Dict[str, Any]) -> None:
        await self.publish_event(job_id, "job-completed", payload)
        await self.close_stream(job_id)

    async def fail_job(self, job_id: str, error: str) -> None:
        await self.publish_event(job_id, "job-failed", {"error": error})
        await self.close_stream(job_id)

    async def close_stream(self, job_id: str) -> None:
        async with self._lock:
            record = self._jobs.get(job_id)
            if not record:
                return
            await record.queue.put(None)

    async def get_queue(self, job_id: str) -> asyncio.Queue:
        async with self._lock:
            return self._jobs[job_id].queue

    async def snapshot(self, job_id: str) -> Dict[str, Any]:
        async with self._lock:
            return self._jobs[job_id].state.to_dict()

    async def get_state(self, job_id: str) -> PredictionJobState:
        async with self._lock:
            return self._jobs[job_id].state
