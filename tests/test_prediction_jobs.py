from datetime import datetime
from uuid import uuid4

import pytest

from src.application.prediction.jobs import PredictionJobManager
from src.application.prediction.use_cases import PredictableMatch


@pytest.mark.asyncio
async def test_prediction_job_manager_tracks_match_progress():
    manager = PredictionJobManager()
    job_id = await manager.create_job("day", "2026-04-10")
    match = PredictableMatch(
        match_id=uuid4(),
        match_external_id=123,
        league_id=uuid4(),
        league_external_id=61,
        league_name="Ligue 1",
        country="France",
        season=2025,
        home_team="Paris FC",
        away_team="Monaco",
        kickoff_time=datetime(2026, 4, 10, 21, 0),
        status="NS",
        home_team_id=None,
        away_team_id=None,
    )

    await manager.register_matches(job_id, [match])
    await manager.publish_event(job_id, "job-start", {"matches_total": 1})
    await manager.publish_event(job_id, "match-started", {"match": {"match_id": str(match.match_id)}})
    await manager.publish_event(
        job_id,
        "match-updated",
        {
            "match": {"match_id": str(match.match_id)},
            "status": "completed",
            "lines": [{"goal_line": 2.5, "value_bet_type": "under"}],
            "warnings": [],
            "errors": [],
        },
    )
    await manager.publish_event(
        job_id,
        "progress",
        {"matches_processed": 1, "predictions_generated": 1, "value_bets_identified": 1},
    )

    snapshot = await manager.snapshot(job_id)
    assert snapshot["status"] == "running"
    assert snapshot["matches_total"] == 1
    assert snapshot["matches_processed"] == 1
    assert snapshot["predictions_generated"] == 1
    assert snapshot["value_bets_identified"] == 1
    assert snapshot["matches"][0]["status"] == "completed"
    assert snapshot["matches"][0]["lines"][0]["goal_line"] == 2.5
