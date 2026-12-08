"""Member-facing gym equipment catalog and rules."""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.core.management import call_command
from django.urls import reverse

from accounts.models import User
from gym.models import GymEquipment, GymSettings, PlateInventory
from gym.services import RULES_BANNER_DISMISSED


def _member(email: str) -> User:
    user = User.objects.create_user(email, password="password123")
    user.profile.onboarding_completed = True
    user.profile.save(update_fields=["onboarding_completed"])
    return user


def _floor() -> None:
    GymEquipment.objects.create(
        name="Dumbbell 12 kg",
        equipment_type="dumbbell",
        quantity=2,
        notes="Fixed dumbbell. One pair.",
        config={"weight_kg": 12},
    )
    GymEquipment.objects.create(
        name="Kettlebell 16 kg",
        equipment_type="kettlebell",
        quantity=1,
        config={"weight_kg": 16},
    )
    GymEquipment.objects.create(
        name="EZ bar",
        equipment_type="bar",
        quantity=1,
        notes="Standard-size wavy bar, 7.5 kg.",
        config={"shape": "ez", "weight_kg": 7.5, "olympic": False},
    )
    GymEquipment.objects.create(
        name="Technogym multi-station",
        equipment_type="machine",
        quantity=1,
        notes="Weight stack 5–90 kg.",
        config={
            "stack_min_kg": 5,
            "stack_max_kg": 90,
            "step_kg": 5,
            "stations": ["lat pulldown", "low row", "chest press"],
        },
    )
    GymEquipment.objects.create(
        name="Shared plate pool",
        equipment_type="plate",
        quantity=1,
        notes="One pool for every bar.",
        config={"total_kg": 137.5},
    )
    PlateInventory.objects.create(weight_kg=Decimal("20"), count=4)
    PlateInventory.objects.create(weight_kg=Decimal("10"), count=4)


@pytest.mark.django_db
def test_equipment_page_groups_floor_gear(client):
    _floor()
    client.force_login(_member("gear@uca.edu"))

    response = client.get(reverse("gym:equipment"))
    assert response.status_code == 200
    body = response.content
    assert b"What&#x27;s in our gym" in body or b"What's in our gym" in body
    assert b"Dumbbell" in body
    assert b"Dumbbell 12 kg" in body
    assert b"12 kg" in body
    assert b"Fixed dumbbell. One pair." in body
    assert b"Kettlebell" in body
    assert b"Kettlebell 16 kg" in body
    assert b"Bar" in body
    assert b"EZ bar" in body
    assert b"Bar weight 7.5 kg" in body
    assert b"Technogym multi-station" in body
    assert b"lat pulldown" in body
    assert b"low row" in body
    assert b"chest press" in body
    assert b"Plate pool" in body
    assert b"Shared plate pool" in body
    assert b"One pool for every bar." in body
    assert b"20.00 kg" in body or b"20 kg" in body


@pytest.mark.django_db
def test_gym_index_links_to_equipment(client):
    client.force_login(_member("linker@uca.edu"))
    response = client.get(reverse("gym:index"))
    assert response.status_code == 200
    assert reverse("gym:equipment").encode() in response.content


@pytest.mark.django_db
def test_rules_page_renders_settings_text(client):
    gym = GymSettings.load()
    gym.rules = "Wipe benches.\nRe-rack plates."
    gym.save()
    client.force_login(_member("rules@uca.edu"))

    response = client.get(reverse("gym:rules"))
    assert response.status_code == 200
    assert b"Wipe benches." in response.content
    assert b"Re-rack plates." in response.content


@pytest.mark.django_db
def test_rules_banner_shows_once_then_dismisses(client):
    gym = GymSettings.load()
    gym.rules = "Share the multi-station."
    gym.save()
    client.force_login(_member("banner@uca.edu"))

    first = client.get(reverse("gym:index"))
    assert first.status_code == 200
    assert b"gym-rules-banner" in first.content
    assert b"Share the multi-station." not in first.content
    assert reverse("gym:rules").encode() in first.content

    dismissed = client.post(reverse("gym:rules_dismiss"))
    assert dismissed.status_code == 302
    assert dismissed["Location"].endswith(reverse("gym:index"))
    assert client.session.get(RULES_BANNER_DISMISSED) is True

    second = client.get(reverse("gym:index"))
    assert second.status_code == 200
    assert b"gym-rules-banner" not in second.content


@pytest.mark.django_db
def test_rules_banner_hidden_when_rules_empty(client):
    gym = GymSettings.load()
    gym.rules = ""
    gym.save()
    client.force_login(_member("empty-rules@uca.edu"))

    response = client.get(reverse("gym:index"))
    assert response.status_code == 200
    assert b"gym-rules-banner" not in response.content


@pytest.mark.django_db
def test_seed_data_loads_placeholder_rules():
    call_command("seed_data")
    rules = GymSettings.load().rules
    assert "EDIT ME" in rules
    assert "Wipe equipment" in rules
