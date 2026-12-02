"""Official programs.

`week` is Monday-to-Sunday. None is a rest day. `even_week` replaces `week`
on even weeks when it is set.
"""

from __future__ import annotations

PROGRAMS = [
    {
        "name": "Beginner 4-Week Full Body",
        "description": (
            "Three full-body days a week for four weeks. "
            "A and B swap places on even weeks."
        ),
        "weeks": 4,
        "days_per_week": 3,
        "level": "beginner",
        "goal": "general",
        "week": [
            "Full Body A",
            None,
            "Full Body B",
            None,
            "Full Body A",
            None,
            None,
        ],
        "even_week": [
            "Full Body B",
            None,
            "Full Body A",
            None,
            "Full Body B",
            None,
            None,
        ],
    },
    {
        "name": "Push Pull Legs 8-Week",
        "description": (
            "Six training days: push, pull, and legs twice each week, "
            "with Sunday off."
        ),
        "weeks": 8,
        "days_per_week": 6,
        "level": "intermediate",
        "goal": "muscle",
        "week": ["Push", "Pull", "Legs", "Push", "Pull", "Legs", None],
    },
    {
        "name": "Upper/Lower Strength 6-Week",
        "description": (
            "Four strength days: upper, lower, a rest day, then upper and lower again."
        ),
        "weeks": 6,
        "days_per_week": 4,
        "level": "intermediate",
        "goal": "strength",
        "week": ["Upper", "Lower", None, "Upper", "Lower", None, None],
    },
]
