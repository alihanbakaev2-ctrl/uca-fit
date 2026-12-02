"""The real UCA gym floor in Naryn. One shared plate pool, no Olympic bars."""

from __future__ import annotations

from decimal import Decimal

DUMBBELL_WEIGHTS = (12, 14, 16, 18, 20, 22)
KETTLEBELL_WEIGHTS = (8, 12, 16, 24)

PLATES = (
    {"weight_kg": Decimal("20"), "count": 4},
    {"weight_kg": Decimal("10"), "count": 4},
    {"weight_kg": Decimal("5"), "count": 2},
    {"weight_kg": Decimal("2.5"), "count": 2},
    {"weight_kg": Decimal("1.25"), "count": 2},
)

EQUIPMENT = [
    *[
        {
            "name": f"Dumbbell {weight} kg",
            "equipment_type": "dumbbell",
            "quantity": 2,
            "notes": "Fixed dumbbell. One pair.",
            "config": {"weight_kg": weight},
        }
        for weight in DUMBBELL_WEIGHTS
    ],
    {
        "name": "Flat barbell bench",
        "equipment_type": "bench",
        "quantity": 1,
        "notes": "Flat bench with supports. There is no squat rack.",
        "config": {"supports": True, "squat_rack": False, "incline": False},
    },
    {
        "name": "Adjustable incline bench",
        "equipment_type": "bench",
        "quantity": 1,
        "notes": "Incline bench for dumbbell pressing.",
        "config": {"incline": True},
    },
    {
        "name": "EZ bar",
        "equipment_type": "bar",
        "quantity": 1,
        "notes": "Standard-size wavy bar, 7.5 kg. Not an Olympic bar.",
        "config": {"shape": "ez", "weight_kg": 7.5, "olympic": False},
    },
    {
        "name": "Straight bar 10 kg",
        "equipment_type": "bar",
        "quantity": 1,
        "notes": "Standard-size straight bar, 10 kg. Uses the Technogym plates.",
        "config": {"shape": "straight", "weight_kg": 10, "olympic": False},
    },
    {
        "name": "Straight bar 20 kg",
        "equipment_type": "bar",
        "quantity": 1,
        "notes": "Standard-size straight bar, 20 kg. Uses the Technogym plates.",
        "config": {"shape": "straight", "weight_kg": 20, "olympic": False},
    },
    {
        "name": "Shared plate pool",
        "equipment_type": "plate",
        "quantity": 1,
        "notes": (
            "One pool for every bar and the leg press. Pairs only. "
            "Smallest step 2.5 kg. Maximum 68.75 kg per side. 137.5 kg total."
        ),
        "config": {
            "total_kg": 137.5,
            "max_per_side_kg": 68.75,
            "step_kg": 2.5,
            "pairs_only": True,
        },
    },
    {
        "name": "Pull-up bar",
        "equipment_type": "pullup",
        "quantity": 1,
        "notes": "",
        "config": {},
    },
    *[
        {
            "name": f"Kettlebell {weight} kg",
            "equipment_type": "kettlebell",
            "quantity": 1,
            "notes": "",
            "config": {"weight_kg": weight},
        }
        for weight in KETTLEBELL_WEIGHTS
    ],
    {
        "name": "Treadmill",
        "equipment_type": "cardio",
        "quantity": 2,
        "notes": "",
        "config": {},
    },
    {
        "name": "Stationary bike",
        "equipment_type": "cardio",
        "quantity": 1,
        "notes": "",
        "config": {},
    },
    {
        "name": "Elliptical",
        "equipment_type": "cardio",
        "quantity": 2,
        "notes": "",
        "config": {},
    },
    {
        "name": "Technogym multi-station",
        "equipment_type": "machine",
        "quantity": 1,
        "notes": (
            "Weight stack 5–90 kg in 5 kg steps. Stations: lat pulldown, "
            "low row, chest press, preacher curl, leg extension/curl "
            "(managers confirm). No pec fly."
        ),
        "config": {
            "stack_min_kg": 5,
            "stack_max_kg": 90,
            "step_kg": 5,
            "stations": [
                "lat pulldown",
                "low row",
                "chest press",
                "preacher curl",
                "leg extension/curl",
            ],
            "pec_fly": False,
        },
    },
    {
        "name": "Plate-loaded leg press",
        "equipment_type": "leg_press",
        "quantity": 1,
        "notes": "Shares the plate pool. Sled weight is unknown.",
        "config": {"shares_plates": True, "sled_weight_kg": None},
    },
]


def equipment_names(*needles: str) -> str:
    """Pipe-separated names for the exercise CSV."""

    names = []
    for row in EQUIPMENT:
        if any(needle in row["name"] for needle in needles):
            names.append(row["name"])
    return "|".join(names)
