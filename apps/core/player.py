"""Game-style player status for the Home tab: level, letter rank, and quests.

Everything is derived from finished workout sessions, so nothing new is stored.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from django.db.models.functions import TruncDate
from django.utils import timezone

from tracking.models import SessionSet, WorkoutSession
from tracking.services import local_zone, overview

XP_PER_WORKOUT = 100
XP_PER_LEVEL = 300
WEEKLY_QUEST_TARGET = 3
DAILY_SET_TARGET = 12

# Lowest level that earns each rank, best first.
RANKS: tuple[tuple[str, int], ...] = (
    ("S", 60),
    ("A", 35),
    ("B", 20),
    ("C", 10),
    ("D", 5),
    ("E", 1),
)


@dataclass(frozen=True)
class Quest:
    name: str
    progress: int
    target: int

    @property
    def done(self) -> bool:
        return self.progress >= self.target

    @property
    def shown(self) -> int:
        return min(self.progress, self.target)


def rank_for_level(level: int) -> str:
    for letter, floor in RANKS:
        if level >= floor:
            return letter
    return "E"


def player_status(user, *, today: date | None = None) -> dict:
    today = today or timezone.localdate()
    finished = WorkoutSession.objects.filter(user=user, ended_at__isnull=False)
    total = finished.count()
    xp = total * XP_PER_WORKOUT
    level = 1 + xp // XP_PER_LEVEL
    into_level = xp % XP_PER_LEVEL
    stats = overview(user, today=today)

    today_sessions = finished.annotate(
        day=TruncDate("ended_at", tzinfo=local_zone())
    ).filter(day=today)
    workouts_today = today_sessions.count()
    sets_today = SessionSet.objects.filter(session__in=today_sessions).count()

    daily = [
        Quest("Complete a workout", workouts_today, 1),
        Quest("Log working sets", sets_today, DAILY_SET_TARGET),
    ]
    return {
        "level": level,
        "rank": rank_for_level(level),
        "xp": into_level,
        "xp_needed": XP_PER_LEVEL,
        "xp_percent": round(into_level * 100 / XP_PER_LEVEL),
        "total_workouts": total,
        "streak": stats["current_streak"],
        "week": stats["week"],
        "daily_quests": daily,
        "daily_done": all(quest.done for quest in daily),
        "weekly_quest": Quest(
            "Train on separate days", stats["week"], WEEKLY_QUEST_TARGET
        ),
    }
