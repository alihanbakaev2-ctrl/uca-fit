"""YouTube demos: mapping, precedence, covers, seeding and display."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from django.conf import settings as django_settings
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.urls import reverse

from accounts.models import User
from dashboard.forms import ManagerExerciseForm
from exercises.demos import youtube
from exercises.models import (
    DemoKind,
    DemoSource,
    EquipmentType,
    Exercise,
    ExerciseCategory,
    ExerciseStatus,
    Muscle,
)

CATALOGUE = (
    Path(django_settings.BASE_DIR)
    / "apps"
    / "exercises"
    / "fixtures"
    / "uca_gym_exercises.csv"
)
VIDEO_ID = "fRoZhQLpnGs"


@pytest.fixture(autouse=True)
def _media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"


def _exercise(**overrides) -> Exercise:
    values = {
        "name": "Dumbbell Bench Press",
        "slug": "dumbbell-bench-press",
        "primary_muscle": Muscle.CHEST,
        "equipment_type": EquipmentType.DUMBBELL,
        "difficulty": "beginner",
        "category": ExerciseCategory.STRENGTH,
        "status": ExerciseStatus.OFFICIAL,
        "is_custom": False,
        "is_active": True,
    }
    values.update(overrides)
    return Exercise.objects.create(**values)


def _member(client):
    user = User.objects.create_user("m@uca.edu", password="password123")
    user.profile.onboarding_completed = True
    user.profile.save(update_fields=["onboarding_completed"])
    client.force_login(user)
    return user


def test_every_active_catalogue_exercise_has_a_short_demo():
    mapping = youtube.load_mapping()
    with CATALOGUE.open(encoding="utf-8", newline="") as handle:
        active = [
            row["slug"] for row in csv.DictReader(handle) if row["is_active"] == "1"
        ]
    missing = [slug for slug in active if slug not in mapping]
    assert missing == []
    # Short and to the point: nothing over about a minute.
    assert max(entry["seconds"] for entry in mapping.values()) <= 65
    for entry in mapping.values():
        assert youtube.YOUTUBE_ID_RE.match(entry["id"])
        assert entry["channel"]


def test_embed_url_autoplays_muted_and_loops():
    url = youtube.embed_url(VIDEO_ID)
    assert url.startswith("https://www.youtube-nocookie.com/embed/fRoZhQLpnGs?")
    for part in ("autoplay=1", "mute=1", "loop=1", f"playlist={VIDEO_ID}"):
        assert part in url
    assert youtube.thumbnail_url(VIDEO_ID) == (
        "https://i.ytimg.com/vi/fRoZhQLpnGs/mqdefault.jpg"
    )


@pytest.mark.django_db
def test_youtube_beats_pipeline_demos_but_not_an_own_upload():
    exercise = _exercise(youtube_id=VIDEO_ID)
    exercise.demo_kind = DemoKind.VIDEO
    exercise.demo_source = DemoSource.CC0_NAMNQ
    exercise.video_file.save("cc0/x.mp4", ContentFile(b"0"), save=True)
    assert exercise.has_youtube
    assert not exercise.shows_video_file
    assert not exercise.demo_credit_needed

    exercise.demo_source = DemoSource.OWN
    exercise.save()
    assert not exercise.has_youtube
    assert exercise.shows_video_file
    assert exercise.has_demo


@pytest.mark.django_db
def test_youtube_hides_photo_demo():
    exercise = _exercise(youtube_id=VIDEO_ID, demo_kind=DemoKind.PHOTOS)
    exercise.demo_frame_start.save("a.webp", ContentFile(b"0"), save=False)
    exercise.demo_frame_end.save("b.webp", ContentFile(b"0"), save=True)
    assert not exercise.has_photo_demo
    assert exercise.has_demo


@pytest.mark.django_db
def test_cover_priority_own_then_youtube_then_reference():
    exercise = _exercise()
    exercise.cover.save("ref.png", ContentFile(b"0"), save=False)
    exercise.cover_is_reference = True
    exercise.save()
    assert exercise.cover_status == "reference"
    assert exercise.cover_url == exercise.cover.url

    exercise.youtube_id = VIDEO_ID
    exercise.save()
    assert exercise.cover_status == "youtube"
    assert exercise.cover_url == youtube.thumbnail_url(VIDEO_ID)

    exercise.cover_is_reference = False
    exercise.save()
    assert exercise.cover_status == "own"
    assert exercise.cover_url == exercise.cover.url


@pytest.mark.django_db
def test_seed_command_fills_and_keeps_manager_choice():
    seeded = _exercise()
    kept = _exercise(name="Hammer Curl", slug="hammer-curl", youtube_id="aaaaaaaaaaa")
    custom = _exercise(name="Plank", slug="plank", is_custom=True)
    call_command("seed_youtube_demos")
    mapping = youtube.load_mapping()
    seeded.refresh_from_db()
    kept.refresh_from_db()
    custom.refresh_from_db()
    assert seeded.youtube_id == mapping["dumbbell-bench-press"]["id"]
    assert seeded.youtube_channel == mapping["dumbbell-bench-press"]["channel"]
    assert kept.youtube_id == "aaaaaaaaaaa"
    assert custom.youtube_id == ""

    call_command("seed_youtube_demos", "--overwrite")
    kept.refresh_from_db()
    assert kept.youtube_id == mapping["hammer-curl"]["id"]


@pytest.mark.django_db
def test_import_gives_new_exercises_their_demo(tmp_path):
    path = tmp_path / "one.csv"
    with CATALOGUE.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        row = next(r for r in reader if r["slug"] == "plank")
        fieldnames = reader.fieldnames
    row["equipment_names"] = ""
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerow(row)
    call_command("import_exercises", str(path))
    plank = Exercise.objects.get(slug="plank")
    assert plank.youtube_id == youtube.load_mapping()["plank"]["id"]
    assert plank.cover_url == youtube.thumbnail_url(plank.youtube_id)


@pytest.mark.django_db
def test_detail_page_embeds_muted_loop_and_credits_channel(client):
    _member(client)
    exercise = _exercise(youtube_id=VIDEO_ID, youtube_channel="MuscleWiki")
    body = client.get(reverse("exercises:detail", args=[exercise.slug])).content
    body = body.decode()
    assert "<iframe" in body
    assert "youtube-nocookie.com/embed/fRoZhQLpnGs" in body
    assert "mute=1" in body and "loop=1" in body
    assert 'referrerpolicy="strict-origin-when-cross-origin"' in body
    assert "MuscleWiki" in body
    assert "<video" not in body


@pytest.mark.django_db
def test_catalogue_card_uses_youtube_cover(client):
    _member(client)
    _exercise(youtube_id=VIDEO_ID)
    body = client.get(reverse("exercises:index"), {"muscle": "chest"}).content.decode()
    assert youtube.thumbnail_url(VIDEO_ID) in body


@pytest.mark.django_db
def test_manager_form_accepts_a_link_and_validates():
    exercise = _exercise(youtube_id=VIDEO_ID, youtube_channel="MuscleWiki")
    data = {
        "name": exercise.name,
        "primary_muscle": exercise.primary_muscle,
        "equipment_type": exercise.equipment_type,
        "difficulty": exercise.difficulty,
        "category": exercise.category,
        "is_active": "on",
        "youtube_id": "https://youtu.be/2TZqOG9zbMQ?t=3",
    }
    form = ManagerExerciseForm(data=data, instance=exercise)
    if not form.is_valid():
        # Fill whatever else the base form requires, then retry.
        for name in form.errors:
            if name != "youtube_id":
                data.setdefault(name, "")
        form = ManagerExerciseForm(data=data, instance=exercise)
    assert "youtube_id" not in form.errors
    assert form.cleaned_data["youtube_id"] == "2TZqOG9zbMQ"

    bad = ManagerExerciseForm(
        data={**data, "youtube_id": "not a video"}, instance=exercise
    )
    bad.is_valid()
    assert "youtube_id" in bad.errors


def test_mapping_file_is_sorted_json():
    raw = youtube.MAPPING_PATH.read_text(encoding="utf-8")
    data = json.loads(raw)
    assert list(data) == sorted(data)
