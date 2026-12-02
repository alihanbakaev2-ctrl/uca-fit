"""Demo accounts. The command prints these credentials."""

from __future__ import annotations

DEMO_PASSWORD = "UcaFit-demo-2026"

DEMO_USERS = [
    {
        "email": "member@uca.edu",
        "password": DEMO_PASSWORD,
        "full_name": "Demo Member",
        "is_gym_manager": False,
        "is_staff": False,
        "is_superuser": False,
    },
    {
        "email": "manager@uca.edu",
        "password": DEMO_PASSWORD,
        "full_name": "Gym Manager",
        "is_gym_manager": True,
        "is_staff": True,
        "is_superuser": False,
    },
]
