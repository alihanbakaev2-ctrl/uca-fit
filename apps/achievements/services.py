"""Award badges after a member finishes a workout."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.core.cache import cache
from django.db.models import Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from tracking.models import SessionSet, WorkoutSession
from tracking.services import local_zone, workout_days

from .models import (
    Achievement,
    Challenge,
    ChallengeMetric,
    ChallengeParticipant,
    UserAchievement,
)

AWARD_CACHE_SECONDS = 120


def check_achievements(user) -> list[UserAchievement]:
    """Award any badges this member newly qualifies for."""

    earned_keys = set(
        UserAchievement.objects.filter(user=user).values_list(
            "achievement__key", flat=True
        )
    )
    catalog = {row.key: row for row in Achievement.objects.all()}
    matched = _qualified_keys(user)
    created: list[UserAchievement] = []
    for key in matched:
        if key in earned_keys or key not in catalog:
            continue
        award, was_created = UserAchievement.objects.get_or_create(
            user=user,
            achievement=catalog[key],
        )
        if was_created:
            created.append(award)
    if created:
        key = award_cache_key(user.pk)
        pending = cache.get(key) or []
        pending.extend(
            {"name": award.achievement.name, "icon": award.achievement.icon}
            for award in created
        )
        cache.set(key, pending, AWARD_CACHE_SECONDS)
    return created


def award_cache_key(user_id: int) -> str:
    return f"uca-new-achievements:{user_id}"


def _qualified_keys(user) -> set[str]:
    finished = WorkoutSession.objects.filter(user=user, ended_at__isnull=False)
    workout_count = finished.count()
    if workout_count < 1:
        return set()
    keys = {"first-workout"}
    if workout_count >= 10:
        keys.add("workouts-10")
    if workout_count >= 50:
        keys.add("workouts-50")
    volume = finished.aggregate(total=Sum("total_volume_kg"))["total"] or Decimal("0")
    if volume >= Decimal("10000"):
        keys.add("volume-10000")
    working_sets = SessionSet.objects.filter(
        session__user=user,
        is_warmup=False,
        completed_at__isnull=False,
    )
    if working_sets.filter(is_pr=True).exists():
        keys.add("first-pr")
    if working_sets.count() >= 100:
        keys.add("sets-100")
    dates = workout_days(user)
    _add_streak_keys(keys, dates)
    if _trained_four_consistent_weeks(dates):
        keys.add("consistency-king")
    zone = local_zone()
    for started in finished.values_list("started_at", flat=True):
        if started is None:
            continue
        local = timezone.localtime(started, zone)
        if local.hour < 8:
            keys.add("early-bird")
        if local.hour >= 20:
            keys.add("night-owl")
    return keys


def _add_streak_keys(keys: set[str], dates: list) -> None:
    if not dates:
        return
    longest = 1
    run = 1
    for previous, current in zip(dates, dates[1:], strict=False):
        if (current - previous).days == 1:
            run += 1
            longest = max(longest, run)
        else:
            run = 1
    if longest >= 7:
        keys.add("streak-7")
    if longest >= 30:
        keys.add("streak-30")


def _trained_four_consistent_weeks(dates: list) -> bool:
    weeks: dict = {}
    for day in dates:
        start = day - timedelta(days=day.weekday())
        weeks.setdefault(start, set()).add(day)
    run = 0
    previous = None
    for week in sorted(weeks):
        if len(weeks[week]) < 3:
            run = 0
            previous = None
            continue
        if previous is not None and (week - previous).days == 7:
            run += 1
        else:
            run = 1
        if run >= 4:
            return True
        previous = week
    return False


def measure_progress(user, challenge: Challenge) -> Decimal:
    """Score finished sessions whose local day falls inside the challenge."""

    zone = local_zone()
    sessions = WorkoutSession.objects.filter(
        user=user,
        ended_at__isnull=False,
    ).annotate(day=TruncDate("ended_at", tzinfo=zone))
    window = sessions.filter(
        day__gte=challenge.start_date,
        day__lte=challenge.end_date,
    )
    if challenge.metric == ChallengeMetric.VOLUME:
        total = window.aggregate(total=Sum("total_volume_kg"))["total"] or Decimal("0")
        return Decimal(total).quantize(Decimal("0.01"))
    if challenge.metric == ChallengeMetric.STREAK:
        days = [
            day
            for day in window.values_list("day", flat=True).distinct()
            if day is not None
        ]
        return Decimal(longest_run(days))
    return Decimal(window.count())


def refresh_challenge_progress(user) -> None:
    """Store fresh scores for challenges this member has joined."""

    today = timezone.localdate()
    entries = ChallengeParticipant.objects.filter(
        user=user,
        challenge__end_date__gte=today - timedelta(days=1),
    ).select_related("challenge")
    for entry in entries:
        entry.progress = measure_progress(user, entry.challenge)
        entry.save(update_fields=["progress"])


def progress_percent(progress: Decimal, target: Decimal) -> int:
    if target <= 0:
        return 0
    ratio = (Decimal(progress) / Decimal(target)) * Decimal("100")
    if ratio >= 100:
        return 100
    return int(ratio)


def leaderboard_rows(challenge: Challenge, user) -> list[dict]:
    rows = ChallengeParticipant.objects.filter(
        challenge=challenge,
        show_on_leaderboard=True,
    ).exclude(display_name="")
    ranked = rows.order_by("-progress", "display_name", "pk")
    board = []
    for index, row in enumerate(ranked, start=1):
        board.append(
            {
                "rank": index,
                "name": row.display_name,
                "progress": row.progress,
                "mine": row.user_id == user.pk,
                "percent": progress_percent(row.progress, challenge.target_value),
            }
        )
    return board


def challenge_card(user, challenge: Challenge, *, form=None, entry=None) -> dict:
    if entry is None:
        entry = ChallengeParticipant.objects.filter(
            user=user,
            challenge=challenge,
        ).first()
    percent = 0
    if entry is not None:
        percent = progress_percent(entry.progress, challenge.target_value)
    return {
        "challenge": challenge,
        "entry": entry,
        "percent": percent,
        "leaderboard": leaderboard_rows(challenge, user),
        "form": form,
    }


def active_challenge_cards(user) -> list[dict]:
    today = timezone.localdate()
    challenges = Challenge.objects.filter(
        start_date__lte=today,
        end_date__gte=today,
    ).order_by("end_date", "title")
    entries = {
        row.challenge_id: row
        for row in ChallengeParticipant.objects.filter(
            user=user,
            challenge__in=challenges,
        )
    }
    return [
        challenge_card(user, challenge, entry=entries.get(challenge.pk))
        for challenge in challenges
    ]


def longest_run(dates: list) -> int:
    unique = sorted(set(dates))
    if not unique:
        return 0
    best = 1
    run = 1
    for previous, current in zip(unique, unique[1:], strict=False):
        if (current - previous).days == 1:
            run += 1
            best = max(best, run)
        else:
            run = 1
    return best
