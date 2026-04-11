"""
Use cases for the daily matches module.

This keeps the presentation layer thin: the API only resolves the date
and serializes the response, while grouping/sorting live here.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import List, Optional
from uuid import UUID

from src.timezone_utils import get_chile_today


@dataclass(frozen=True)
class MatchDayMatch:
    match_id: UUID
    league_id: UUID
    league_name: str
    country: str
    season: int
    home_team: str
    away_team: str
    kickoff_time: datetime
    status: str
    round: Optional[int]
    home_goals: Optional[int]
    away_goals: Optional[int]
    home_team_id: Optional[UUID]
    away_team_id: Optional[UUID]


@dataclass(frozen=True)
class MatchDayLeagueGroup:
    league_id: UUID
    league_name: str
    country: str
    season: int
    matches: List[MatchDayMatch]


@dataclass(frozen=True)
class MatchDaySchedule:
    target_date: date
    timezone: str
    total_matches: int
    leagues: List[MatchDayLeagueGroup]


class MatchDayRepositoryPort:
    async def get_matches_for_date(self, target_date: date) -> List[MatchDayMatch]:
        raise NotImplementedError


class GetMatchDayUseCase:
    def __init__(self, repository: MatchDayRepositoryPort):
        self.repository = repository

    async def execute(self, target_date: Optional[date] = None) -> MatchDaySchedule:
        selected_date = target_date or get_chile_today()
        matches = await self.repository.get_matches_for_date(selected_date)
        grouped = self._group_by_league(matches)

        return MatchDaySchedule(
            target_date=selected_date,
            timezone="America/Santiago",
            total_matches=len(matches),
            leagues=grouped,
        )

    def _group_by_league(self, matches: List[MatchDayMatch]) -> List[MatchDayLeagueGroup]:
        grouped: dict[UUID, MatchDayLeagueGroup] = {}

        for match in matches:
            group = grouped.get(match.league_id)
            if group is None:
                grouped[match.league_id] = MatchDayLeagueGroup(
                    league_id=match.league_id,
                    league_name=match.league_name,
                    country=match.country,
                    season=match.season,
                    matches=[match],
                )
                continue

            group.matches.append(match)

        ordered = sorted(
            grouped.values(),
            key=lambda item: (
                min(m.kickoff_time for m in item.matches),
                item.league_name.lower(),
            ),
        )

        for group in ordered:
            group.matches.sort(key=lambda match: match.kickoff_time)

        return ordered
