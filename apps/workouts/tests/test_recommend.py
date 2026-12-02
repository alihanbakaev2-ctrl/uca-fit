"""Official program scoring."""

from __future__ import annotations

import pytest

from workouts.models import Program
from workouts.services import recommend_program


def _program(**kwargs) -> Program:
    values = {
        "weeks": 4,
        "days_per_week": 3,
        "level": "beginner",
        "goal": "general",
        "is_official": True,
        "description": "",
    }
    values.update(kwargs)
    return Program.objects.create(**values)


@pytest.mark.django_db
def test_recommendation_follows_goal_experience_and_days():
    full_body = _program(name="Beginner 4-Week Full Body")
    ppl = _program(
        name="Push Pull Legs 8-Week",
        weeks=8,
        days_per_week=6,
        level="intermediate",
        goal="muscle",
    )
    upper = _program(
        name="Upper/Lower Strength 6-Week",
        weeks=6,
        days_per_week=4,
        level="intermediate",
        goal="strength",
    )
    _program(
        name="Personal plan",
        goal="strength",
        level="intermediate",
        days_per_week=4,
        is_official=False,
    )

    assert (
        recommend_program(
            goal="general",
            experience="beginner",
            days_per_week=3,
            session_length_min=45,
        )
        == full_body
    )
    assert (
        recommend_program(
            goal="muscle",
            experience="intermediate",
            days_per_week=6,
            session_length_min=60,
        )
        == ppl
    )
    assert (
        recommend_program(
            goal="strength",
            experience="intermediate",
            days_per_week=4,
            session_length_min=55,
        )
        == upper
    )
    assert (
        recommend_program(
            goal="strength",
            experience="advanced",
            days_per_week=4,
            session_length_min=60,
        )
        == upper
    )
    assert (
        recommend_program(
            goal="fat_loss",
            experience="beginner",
            days_per_week=2,
            session_length_min=30,
        )
        == full_body
    )


@pytest.mark.django_db
def test_recommendation_is_empty_without_official_programs():
    _program(name="Personal plan", is_official=False)
    assert (
        recommend_program(
            goal="general",
            experience="beginner",
            days_per_week=3,
            session_length_min=45,
        )
        is None
    )
