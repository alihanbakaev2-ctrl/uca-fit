"""Cover matching, licence filters, credits, and cover_url priority."""

from __future__ import annotations

from io import BytesIO
from unittest.mock import patch

import pytest
from django.core.files.base import ContentFile
from django.urls import reverse
from PIL import Image

from accounts.models import User
from exercises.covers.matching import (
    equipment_compatible,
    licence_allowed,
    licence_needs_attribution,
    match_score,
    normalize_name,
)
from exercises.models import (
    EquipmentType,
    Exercise,
    ExerciseCategory,
    ExerciseStatus,
    Muscle,
)


def _png_bytes(color: tuple[int, int, int] = (20, 80, 160)) -> bytes:
    image = Image.new("RGB", (40, 30), color)
    buf = BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def _exercise(**overrides) -> Exercise:
    values = {
        "name": "Barbell Bench Press",
        "primary_muscle": Muscle.CHEST,
        "equipment_type": EquipmentType.BARBELL,
        "difficulty": "beginner",
        "category": ExerciseCategory.STRENGTH,
        "status": ExerciseStatus.OFFICIAL,
        "is_custom": False,
        "is_active": True,
    }
    values.update(overrides)
    return Exercise.objects.create(**values)


def test_normalize_name_abbreviations_and_word_order():
    left = normalize_name("Wide-Grip Lat Pulldown")
    right = normalize_name("lat pulldown wide grip")
    assert left == right
    assert "dumbbell" in normalize_name("DB Fly").split()
    assert "barbell" in normalize_name("BB Row").split()
    assert {"ez", "bar", "curl"} <= set(normalize_name("EZ-Bar Curl").split())


def test_match_threshold_and_equipment_compatibility():
    assert match_score("Arnold Press", "Arnold Shoulder Press") >= 0.85
    assert match_score("Arnold Press", "Seated Calf Raise") < 0.85
    assert equipment_compatible(
        EquipmentType.DUMBBELL, "dumbbell", candidate_name="Dumbbell Curl"
    )
    assert equipment_compatible(
        EquipmentType.BARBELL, "e-z curl bar", candidate_name="EZ-Bar Curl"
    )
    assert equipment_compatible(EquipmentType.BODYWEIGHT, "body only")
    assert equipment_compatible(EquipmentType.MACHINE, "cable")
    assert not equipment_compatible(
        EquipmentType.DUMBBELL, "barbell", candidate_name="Barbell Curl"
    )
    assert not equipment_compatible(
        EquipmentType.BARBELL, "barbell", candidate_name="Dumbbell Row"
    )
    assert not equipment_compatible(EquipmentType.MACHINE, "dumbbell")


def test_licence_filtering_rejects_nc_nd_unknown():
    assert licence_allowed("CC0", "Creative Commons Public Domain 1.0")
    assert licence_allowed("CC-BY 4", "Creative Commons Attribution 4")
    assert licence_allowed("CC-BY-SA 4", "Creative Commons Attribution Share Alike 4")
    assert not licence_allowed("CC-BY-NC 4", "Attribution NonCommercial")
    assert not licence_allowed("CC-BY-ND 4", "NoDerivatives")
    assert not licence_allowed("ODbL", "Open Data Commons Open Database License")
    assert not licence_allowed("", "")
    assert not licence_allowed(None, None)
    assert licence_needs_attribution("CC-BY-SA 4")
    assert not licence_needs_attribution("CC0")


@pytest.mark.django_db
def test_source1_preferred_over_source2_in_find_covers():
    exercise = _exercise(name="Push Up", equipment_type=EquipmentType.BODYWEIGHT)
    fedb = [
        {
            "source": "free-exercise-db",
            "names": ["Push Up"],
            "equipment": "body only",
            "image_url": "/tmp/fedb.jpg",
            "licence": "Unlicense",
            "author": "",
            "source_page": "https://example.test/fedb",
        }
    ]
    wger = [
        {
            "source": "wger",
            "names": ["Push Up"],
            "equipment": "none (bodyweight exercise)",
            "image_url": "https://example.test/wger.png",
            "licence": "CC-BY-SA 4",
            "author": "coach",
            "source_page": "https://example.test/wger",
        }
    ]
    from exercises.management.commands.find_covers import Command

    command = Command()
    matches = command._match_exercise(exercise, fedb, prefer="free-exercise-db")
    assert matches and matches[0].source == "free-exercise-db"
    # Only call wger when source 1 is empty.
    assert command._match_exercise(exercise, wger, prefer="wger")
    assert not command._match_exercise(exercise, wger, prefer="free-exercise-db")


@pytest.mark.django_db
def test_manager_cover_is_not_overwritten_by_apply(tmp_path):
    exercise = _exercise()
    exercise.cover.save("own.png", ContentFile(_png_bytes()), save=False)
    exercise.cover_is_reference = False
    exercise.cover_source = "manager"
    exercise.save()

    csv_path = tmp_path / "covers.csv"
    csv_path.write_text(
        "exercise,our_equipment,source,candidate_name,candidate_equipment,score,"
        "image_url,licence,author,source_page,chosen,notes\n"
        f"{exercise.slug},barbell,wger,Bench,Barbell,0.99,"
        "https://example.test/x.png,CC-BY-SA 4,author,https://example.test,yes,\n",
        encoding="utf-8",
    )
    from exercises.management.commands.find_covers import Command

    with patch.object(Command, "_download_image", return_value=_png_bytes((9, 9, 9))):
        with patch.object(Command, "_clone_fedb"):
            Command().handle(apply=str(csv_path), dry_run=False, only="")
    exercise.refresh_from_db()
    assert exercise.cover_is_reference is False
    assert exercise.cover_source == "manager"


@pytest.mark.django_db
def test_cover_url_priority_cover_then_thumbnail():
    exercise = _exercise()
    assert exercise.cover_url is None
    exercise.thumbnail.save("thumb.png", ContentFile(_png_bytes((1, 2, 3))), save=True)
    exercise.refresh_from_db()
    assert exercise.cover_url == exercise.thumbnail.url
    exercise.cover.save("cover.png", ContentFile(_png_bytes((4, 5, 6))), save=True)
    exercise.refresh_from_db()
    assert exercise.cover_url == exercise.cover.url


@pytest.mark.django_db
def test_credits_page_lists_attributed_reference_covers(client):
    user = User.objects.create_user("member@uca.edu", password="password123")
    user.profile.onboarding_completed = True
    user.profile.save(update_fields=["onboarding_completed"])
    client.force_login(user)

    attributed = _exercise(name="Cable Row", slug="cable-row-credit")
    attributed.cover.save("ref.png", ContentFile(_png_bytes()), save=False)
    attributed.cover_is_reference = True
    attributed.cover_license = "CC-BY-SA 4"
    attributed.cover_author = "flori"
    attributed.cover_origin_url = "https://wger.de/en/exercise/1/view/"
    attributed.save()

    free = _exercise(name="Sit Up", slug="sit-up-credit")
    free.cover.save("free.png", ContentFile(_png_bytes((7, 7, 7))), save=False)
    free.cover_is_reference = True
    free.cover_license = "Unlicense"
    free.cover_author = ""
    free.save()

    page = client.get(reverse("core:credits"))
    assert page.status_code == 200
    assert b"flori" in page.content
    assert b"Cable Row" in page.content
    assert b"Sit Up" not in page.content
