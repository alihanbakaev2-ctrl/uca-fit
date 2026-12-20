"""Game-style player status for the Home tab: level, letter rank, and quests.

Everything is derived from finished workout sessions, so nothing new is stored.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone

from tracking.models import SessionSet, WorkoutSession
from tracking.services import local_zone, overview

XP_PER_WORKOUT = 100
XP_PER_LEVEL = 300
WEEKLY_QUEST_TARGET = 3
# Working-set goal for one session. It follows the player's own recent
# sessions so it stays reachable in a single workout, within these bounds.
DEFAULT_SET_TARGET = 12
MIN_SET_TARGET = 6
MAX_SET_TARGET = 20
RECENT_SESSIONS = 5
DAILY_EXERCISE_TARGET = 3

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


def _working_sets(sessions):
    return SessionSet.objects.filter(
        session__in=sessions, is_warmup=False, completed_at__isnull=False
    )


def set_target(finished_before_today) -> int:
    """Average working sets over recent sessions, clamped to a sane range."""

    counts = list(
        finished_before_today.annotate(
            working=Count(
                "sets",
                filter=Q(sets__is_warmup=False, sets__completed_at__isnull=False),
            )
        )
        .filter(working__gt=0)
        .order_by("-ended_at")
        .values_list("working", flat=True)[:RECENT_SESSIONS]
    )
    if not counts:
        return DEFAULT_SET_TARGET
    average = round(sum(counts) / len(counts))
    return max(MIN_SET_TARGET, min(MAX_SET_TARGET, average))


def player_status(user, *, today: date | None = None) -> dict:
    today = today or timezone.localdate()
    finished = WorkoutSession.objects.filter(user=user, ended_at__isnull=False)
    total = finished.count()
    xp = total * XP_PER_WORKOUT
    level = 1 + xp // XP_PER_LEVEL
    into_level = xp % XP_PER_LEVEL
    stats = overview(user, today=today)

    by_day = finished.annotate(day=TruncDate("ended_at", tzinfo=local_zone()))
    today_sessions = by_day.filter(day=today)
    today_sets = _working_sets(today_sessions)
    week_start = today - timedelta(days=today.weekday())
    days_this_week = (
        by_day.filter(day__gte=week_start, day__lte=today)
        .values("day")
        .distinct()
        .count()
    )

    # Every daily goal fits inside one ordinary workout.
    daily = [
        Quest("Complete a workout", min(today_sessions.count(), 1), 1),
        Quest(
            "Log working sets",
            today_sets.count(),
            set_target(by_day.filter(day__lt=today)),
        ),
        Quest(
            "Train different exercises",
            today_sets.values("exercise").distinct().count(),
            DAILY_EXERCISE_TARGET,
        ),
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
            "Train on separate days", days_this_week, WEEKLY_QUEST_TARGET
        ),
    }
