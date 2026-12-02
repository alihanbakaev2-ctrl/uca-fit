"""Official templates built only from active UCA gym exercises."""

from __future__ import annotations


def _row(
    slug: str,
    sets: int,
    reps: int,
    rest: int,
    superset: int | None = None,
    notes: str = "",
) -> dict:
    return {
        "slug": slug,
        "target_sets": sets,
        "target_reps": reps,
        "rest_seconds": rest,
        "superset_group": superset,
        "notes": notes,
    }


TEMPLATES = [
    {
        "name": "Full Body A",
        "description": "A beginner full-body session: squat, push, pull, hips, and trunk.",
        "level": "beginner",
        "goal": "general",
        "est_duration_min": 45,
        "exercises": [
            _row("kettlebell-goblet-squat", 3, 8, 90),
            _row("push-up", 3, 8, 90),
            _row("one-arm-dumbbell-row", 3, 10, 75),
            _row("dumbbell-hip-thrust", 3, 12, 60),
            _row("plank", 3, 20, 45, notes="Hold for the target number of seconds."),
        ],
    },
    {
        "name": "Full Body B",
        "description": "The second beginner session: a hinge, a press, and a pull.",
        "level": "beginner",
        "goal": "general",
        "est_duration_min": 45,
        "exercises": [
            _row("kettlebell-deadlift", 3, 8, 90),
            _row("seated-dumbbell-shoulder-press", 3, 8, 75),
            _row("lat-pulldown-wide", 3, 10, 75),
            _row("dumbbell-reverse-lunge", 3, 8, 75, notes="Each leg."),
            _row("plank", 3, 20, 45, notes="Hold for the target number of seconds."),
        ],
    },
    {
        "name": "Push",
        "description": "Chest, shoulders, and triceps with the bench, bells, and a bar.",
        "level": "intermediate",
        "goal": "muscle",
        "est_duration_min": 55,
        "exercises": [
            _row("barbell-bench-press", 4, 6, 150),
            _row("incline-dumbbell-press", 3, 10, 90),
            _row("standing-overhead-press", 3, 8, 120),
            _row("dumbbell-fly", 3, 12, 60),
            _row("lateral-raise", 3, 12, 45),
            _row("ez-bar-skull-crusher", 3, 10, 60),
        ],
    },
    {
        "name": "Pull",
        "description": "Back and biceps on the bar, the bench, and the multi-station.",
        "level": "intermediate",
        "goal": "muscle",
        "est_duration_min": 55,
        "exercises": [
            _row("pull-up", 4, 6, 150),
            _row("barbell-bent-over-row", 4, 8, 120),
            _row("seated-low-row", 3, 10, 90),
            _row("bent-over-rear-delt-fly", 3, 12, 60),
            _row("dumbbell-biceps-curl", 3, 10, 60),
            _row("hammer-curl", 3, 12, 45),
        ],
    },
    {
        "name": "Legs",
        "description": "Quads, hamstrings, and calves without a squat rack.",
        "level": "intermediate",
        "goal": "muscle",
        "est_duration_min": 55,
        "exercises": [
            _row("dumbbell-goblet-squat", 4, 8, 120),
            _row("barbell-romanian-deadlift", 3, 8, 120),
            _row("leg-press", 3, 10, 90),
            _row("dumbbell-reverse-lunge", 3, 8, 75, notes="Each leg."),
            _row("leg-press-calf-raise", 3, 12, 45),
        ],
    },
    {
        "name": "Upper",
        "description": "Bench, row, and press work for upper-body strength.",
        "level": "intermediate",
        "goal": "strength",
        "est_duration_min": 55,
        "exercises": [
            _row("barbell-bench-press", 4, 5, 180),
            _row("barbell-bent-over-row", 4, 5, 180),
            _row("standing-overhead-press", 3, 6, 150),
            _row("pull-up", 3, 5, 120),
            _row("barbell-curl", 2, 8, 60),
            _row("ez-bar-skull-crusher", 2, 10, 60),
        ],
    },
    {
        "name": "Lower",
        "description": "Hinge and press strength for the legs and hips. No squat rack.",
        "level": "intermediate",
        "goal": "strength",
        "est_duration_min": 55,
        "exercises": [
            _row("conventional-deadlift", 4, 5, 180),
            _row("barbell-romanian-deadlift", 3, 6, 150),
            _row("barbell-hip-thrust", 3, 8, 120),
            _row("leg-press", 3, 8, 90),
            _row("leg-press-calf-raise", 3, 10, 60),
        ],
    },
    {
        "name": "20-minute Dumbbell Workout",
        "description": "A short dumbbell session using the fixed pairs and a bench.",
        "level": "beginner",
        "goal": "general",
        "est_duration_min": 20,
        "exercises": [
            _row("dumbbell-goblet-squat", 3, 8, 30, superset=1),
            _row("dumbbell-bench-press", 3, 8, 30, superset=1),
            _row("one-arm-dumbbell-row", 3, 8, 30, superset=2, notes="Each arm."),
            _row("dumbbell-romanian-deadlift", 3, 8, 30, superset=2),
        ],
    },
    {
        "name": "20-minute Bodyweight Dorm Workout",
        "description": "Two short supersets and a finisher you can do with no machines.",
        "level": "beginner",
        "goal": "general",
        "est_duration_min": 20,
        "exercises": [
            _row("push-up", 3, 10, 30, superset=1),
            _row("bodyweight-squat", 3, 15, 30, superset=1),
            _row("glute-bridge", 3, 12, 30, superset=2),
            _row("bird-dog", 3, 8, 30, superset=2, notes="Each side."),
            _row("plank", 2, 20, 20, notes="Hold for the target number of seconds."),
            _row("burpee", 2, 8, 30),
        ],
    },
]
