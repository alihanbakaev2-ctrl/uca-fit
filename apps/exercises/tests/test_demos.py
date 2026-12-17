"""Demo library: matching rules, priority order, overrides, apply, display."""

from __future__ import annotations

import hashlib
from io import BytesIO

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management import call_command
from django.urls import reverse
from PIL import Image

from accounts.models import User
from exercises.demos.matching import (
    equipment_compatible,
    evaluate,
    map_muscles,
    normalize_name,
    similarity,
    variant_conflicts,
)
from exercises.demos.pipeline import (
    ACTION_ATTACH,
    ACTION_KEEP_OWN,
    ACTION_NONE,
    STEP_FEDB,
    STEP_NAMNQ,
    STEP_WGER_IMAGES,
    STEP_WGER_VIDEO,
    apply_decision,
    plan_exercise,
)
from exercises.demos.sources import (
    Candidate,
    fedb_from_payload,
    namnq_from_payload,
    wger_from_payload,
)
from exercises.models import (
    DemoKind,
    DemoSource,
    EquipmentType,
    Exercise,
    ExerciseCategory,
    ExerciseStatus,
    Muscle,
)


@pytest.fixture(autouse=True)
def _media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"


def _jpeg(color=(200, 30, 30)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (60, 45), color).save(buf, format="JPEG")
    return buf.getvalue()


def _exercise(**overrides) -> Exercise:
    values = {
        "name": "Dumbbell Bench Press",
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


def _candidate(
    source, kind, name, *, muscles=("chest",), equipment=("dumbbell",), **kw
):
    media = kw.pop("media", None) or (
        ["https://example.test/a.jpg", "https://example.test/b.jpg"]
        if kind == DemoKind.PHOTOS
        else ["https://example.test/v.mp4"]
    )
    return Candidate(
        source=source,
        kind=kind,
        source_id=kw.pop("source_id", name.lower().replace(" ", "-")),
        names=[name],
        muscles=set(muscles),
        equipment=list(equipment),
        media=media,
        license=kw.pop("license", "CC0-1.0"),
        author=kw.pop("author", "someone"),
        origin_url=kw.pop("origin_url", f"https://example.test/{source}/{name}"),
        **kw,
    )


# --- matching ------------------------------------------------------------------


def test_normalize_expands_synonyms_and_strips_punctuation():
    assert normalize_name("DB Bench-Press!") == "dumbbell bench press"
    assert normalize_name("BB Row") == "barbell row"
    assert normalize_name("Pullups") == "pull up"
    assert normalize_name("Lying Dumbbell Tricep Extension") == normalize_name(
        "Lying Dumbbell Triceps Extension"
    )


def test_similarity_threshold_and_variant_guard():
    assert similarity("Push-Up", "Pushups") == 1.0
    assert similarity("Lat Pulldown (wide)", "Wide-Grip Lat Pulldown") == 1.0
    # A subset is not a match.
    assert similarity("Arnold Press", "Arnold Shoulder Press Machine") < 0.92
    assert variant_conflicts("Incline Dumbbell Press", "Dumbbell Press") == {"incline"}
    assert variant_conflicts("Sumo Deadlift", "Romanian Deadlift") == {
        "sumo",
        "romanian",
    }


def test_equipment_rules():
    assert equipment_compatible(EquipmentType.DUMBBELL, ["dumbbell", "bench"])
    assert not equipment_compatible(EquipmentType.DUMBBELL, ["barbell", "bench"])
    assert equipment_compatible(EquipmentType.BARBELL, ["e-z curl bar"])
    # A bench is not bodyweight when a barbell is also listed.
    assert not equipment_compatible(EquipmentType.BODYWEIGHT, ["barbell", "bench"])
    assert equipment_compatible(EquipmentType.BODYWEIGHT, ["body only"])
    assert equipment_compatible(EquipmentType.BODYWEIGHT, ["pullupBar"])
    # Equipment named in the title counts too.
    assert not equipment_compatible(
        EquipmentType.BODYWEIGHT, ["body only"], ["Barbell Glute Bridge"]
    )


def test_muscle_mapping_across_sources():
    assert map_muscles(["traps"]) == {"back", "shoulders"}
    assert map_muscles(["quads"]) == {"quadriceps"}
    assert map_muscles(["Latissimus dorsi"]) == {"back"}
    assert map_muscles(["middle back"]) == {"back"}
    assert map_muscles(["neck"]) == set()


def test_evaluate_lists_every_failed_rule():
    result = evaluate(
        our_name="Barbell Bench Press",
        our_slug="barbell-bench-press",
        our_muscle=Muscle.CHEST,
        our_equipment=EquipmentType.BARBELL,
        names=["Dumbbell Bench Press"],
        muscles={"triceps"},
        equipment=["dumbbell"],
    )
    assert not result.accepted
    assert any("muscle" in r for r in result.reasons)
    assert any("equipment" in r for r in result.reasons)


# --- planning ------------------------------------------------------------------


@pytest.mark.django_db
def test_priority_order_first_match_wins():
    exercise = _exercise()
    namnq = _candidate(DemoSource.CC0_NAMNQ, DemoKind.VIDEO, "Dumbbell Bench Press")
    wger_v = _candidate(DemoSource.WGER, DemoKind.VIDEO, "Dumbbell Bench Press")
    fedb = _candidate(
        DemoSource.FREE_EXERCISE_DB, DemoKind.PHOTOS, "Dumbbell Bench Press"
    )
    wger_i = _candidate(DemoSource.WGER, DemoKind.PHOTOS, "Dumbbell Bench Press")
    catalogs = {
        STEP_NAMNQ: [namnq],
        STEP_WGER_VIDEO: [wger_v],
        STEP_FEDB: [fedb],
        STEP_WGER_IMAGES: [wger_i],
    }
    assert plan_exercise(exercise, catalogs).step == STEP_NAMNQ
    catalogs[STEP_NAMNQ] = []
    assert plan_exercise(exercise, catalogs).step == STEP_WGER_VIDEO
    catalogs[STEP_WGER_VIDEO] = []
    assert plan_exercise(exercise, catalogs).step == STEP_FEDB
    catalogs[STEP_FEDB] = []
    assert plan_exercise(exercise, catalogs).step == STEP_WGER_IMAGES


@pytest.mark.django_db
def test_no_muscle_group_fallback_and_near_misses_go_to_review():
    exercise = _exercise(name="Dumbbell Hip Thrust", primary_muscle=Muscle.GLUTES)
    other = _candidate(
        DemoSource.CC0_NAMNQ,
        DemoKind.VIDEO,
        "Barbell Hip Thrust",
        muscles=("glutes",),
        equipment=("barbell", "bench"),
    )
    same_muscle = _candidate(
        DemoSource.CC0_NAMNQ, DemoKind.VIDEO, "Glute Kickback", muscles=("glutes",)
    )
    decision = plan_exercise(exercise, {STEP_NAMNQ: [other, same_muscle]})
    assert decision.action == ACTION_NONE
    assert [row["candidate_name"] for row in decision.review] == ["Barbell Hip Thrust"]
    assert "equipment" in decision.review[0]["reasons"]
    assert decision.review[0]["approve_with"].startswith('"dumbbell-hip-thrust"')


@pytest.mark.django_db
def test_manager_upload_is_kept():
    exercise = _exercise()
    exercise.video_file.save("mine.mp4", ContentFile(b"own-video"), save=True)
    assert exercise.demo_is_own  # legacy upload, no demo_source yet
    namnq = _candidate(DemoSource.CC0_NAMNQ, DemoKind.VIDEO, "Dumbbell Bench Press")
    decision = plan_exercise(exercise, {STEP_NAMNQ: [namnq]})
    assert decision.action == ACTION_KEEP_OWN
    assert apply_decision(decision) == "kept"
    exercise.refresh_from_db()
    assert exercise.demo_source == DemoSource.OWN
    assert exercise.video_file.name.endswith(".mp4")


@pytest.mark.django_db
def test_overrides_use_block_and_none():
    exercise = _exercise(
        name="Seated Low Row",
        primary_muscle=Muscle.BACK,
        equipment_type=EquipmentType.MACHINE,
    )
    near = _candidate(
        DemoSource.CC0_NAMNQ,
        DemoKind.VIDEO,
        "Seated Cable Row",
        muscles=("back",),
        equipment=("cable",),
        source_id="seated-cable-row",
    )
    catalogs = {STEP_NAMNQ: [near]}
    assert plan_exercise(exercise, catalogs).action == ACTION_NONE
    pinned = plan_exercise(exercise, catalogs, {"use": "namnq:seated-cable-row"})
    assert pinned.action == ACTION_ATTACH and pinned.override

    bench = _exercise()
    exact = _candidate(DemoSource.CC0_NAMNQ, DemoKind.VIDEO, "Dumbbell Bench Press")
    assert (
        plan_exercise(bench, {STEP_NAMNQ: [exact]}, {"block": ["namnq"]}).action
        == ACTION_NONE
    )
    assert (
        plan_exercise(bench, {STEP_NAMNQ: [exact]}, {"none": True}).action
        == ACTION_NONE
    )


# --- sources -------------------------------------------------------------------


def test_namnq_and_fedb_payloads():
    namnq = namnq_from_payload(
        [
            {
                "slug": "barbell-shrug",
                "name": "Barbell Shrug",
                "primaryMuscle": "traps",
                "equipment": ["barbell"],
                "video": {"path": "media/video/barbell-shrug.mp4", "sha256": "abc"},
            }
        ]
    )
    assert namnq[0].muscles == {"back", "shoulders"}
    assert namnq[0].media[0].endswith("media/video/barbell-shrug.mp4")
    assert len(namnq[0].extra["mirrors"]) == 2

    fedb = fedb_from_payload(
        [
            {
                "id": "Plank",
                "name": "Plank",
                "primaryMuscles": ["abdominals"],
                "equipment": "body only",
                "images": ["Plank/0.jpg", "Plank/1.jpg"],
            },
            {
                "id": "One",
                "name": "One",
                "primaryMuscles": ["chest"],
                "equipment": None,
                "images": ["One/0.jpg"],
            },
        ]
    )
    assert [c.source_id for c in fedb] == ["Plank"]
    assert fedb[0].media[1].endswith("exercises/Plank/1.jpg")
    assert fedb[0].license == "Unlicense"


def test_wger_videos_link_to_exercise_and_respect_licence():
    info = [
        {
            "id": 73,
            "category": {"name": "Chest"},
            "muscles": [{"name": "Pectoralis major", "name_en": "Chest"}],
            "equipment": [{"name": "Dumbbell"}],
            "translations": [
                {"language": 2, "name": "Dumbbell Bench Press", "aliases": []}
            ],
            "images": [
                {
                    "image": "https://wger.test/1.png",
                    "is_main": True,
                    "license": 2,
                    "license_author": "ana",
                },
                {
                    "image": "https://wger.test/2.png",
                    "license": 1,
                    "license_author": "bo",
                },
            ],
        },
        {
            "id": 74,
            "muscles": [],
            "category": {"name": "Abs"},
            "equipment": [],
            "translations": [{"language": 2, "name": "Crunch"}],
            "images": [{"image": "https://wger.test/3.png", "license": 3}],
        },
    ]
    videos = [
        {
            "uuid": "v1",
            "exercise": 73,
            "video": "https://wger.test/v1.mp4",
            "license": 4,
            "license_author": "cam",
            "is_main": True,
        },
        # Older API linked videos to the exercise base.
        {
            "uuid": "v2",
            "exercise_base": 73,
            "video": "https://wger.test/v2.mp4",
            "license": 3,
            "license_author": "",
        },
        # CC BY with no author cannot be credited: rejected.
        {
            "uuid": "v3",
            "exercise": 73,
            "video": "https://wger.test/v3.mp4",
            "license": 4,
            "license_author": "",
        },
        # Non-commercial licence: rejected.
        {
            "uuid": "v4",
            "exercise": 73,
            "video": "https://wger.test/v4.mp4",
            "license": {"short_name": "CC-BY-NC 4", "full_name": "NonCommercial"},
            "license_author": "dee",
        },
    ]
    video_rows, image_rows = wger_from_payload(info, videos)
    assert [c.media[0] for c in video_rows] == [
        "https://wger.test/v1.mp4",
        "https://wger.test/v2.mp4",
    ]
    assert video_rows[0].author == "cam"
    assert video_rows[0].origin_url == "https://wger.de/en/exercise/73/view/"
    assert video_rows[0].muscles == {"chest"}
    # Only the exercise with 2+ usable images becomes a photo demo.
    assert len(image_rows) == 1
    assert image_rows[0].media == ["https://wger.test/1.png", "https://wger.test/2.png"]
    assert image_rows[0].author == "ana; bo"


# --- applying ------------------------------------------------------------------


@pytest.mark.django_db
def test_apply_photo_demo_then_clear():
    exercise = _exercise()
    fedb = _candidate(
        DemoSource.FREE_EXERCISE_DB,
        DemoKind.PHOTOS,
        "Dumbbell Bench Press",
        license="Unlicense",
        author="Free Exercise DB",
    )
    decision = plan_exercise(exercise, {STEP_FEDB: [fedb]})
    assert apply_decision(decision, fetch=lambda url: _jpeg()) == "updated"
    exercise.refresh_from_db()
    assert exercise.demo_kind == DemoKind.PHOTOS
    assert exercise.demo_source == DemoSource.FREE_EXERCISE_DB
    assert exercise.has_photo_demo and not exercise.has_video
    assert exercise.demo_frame_start.name.endswith("-start.webp")

    # Same plan again: nothing to do.
    assert apply_decision(plan_exercise(exercise, {STEP_FEDB: [fedb]})) == "unchanged"

    # Source gone: back to cover and steps.
    assert apply_decision(plan_exercise(exercise, {})) == "cleared"
    exercise.refresh_from_db()
    assert exercise.demo_kind == DemoKind.NONE
    assert not exercise.demo_frame_start and not exercise.has_demo


@pytest.mark.django_db
def test_apply_namnq_checks_checksum_and_replaces_old_fallback():
    data = b"x" * 2000
    exercise = _exercise()
    # Left over from the old seed: a wrong clip by muscle group.
    exercise.video_file.name = "exercise_videos/cc0/chest-dip.mp4"
    exercise.save()
    assert not exercise.demo_is_own

    good = _candidate(
        DemoSource.CC0_NAMNQ,
        DemoKind.VIDEO,
        "Dumbbell Bench Press",
        source_id="dumbbell-bench-press",
        sha256=hashlib.sha256(data).hexdigest(),
    )
    assert (
        apply_decision(
            plan_exercise(exercise, {STEP_NAMNQ: [good]}), fetch=lambda u: data
        )
        == "updated"
    )
    exercise.refresh_from_db()
    assert exercise.video_file.name == "exercise_videos/cc0/dumbbell-bench-press.mp4"
    assert exercise.demo_kind == DemoKind.VIDEO
    assert default_storage.exists(exercise.video_file.name)

    other = _exercise(name="Dumbbell Fly")
    bad = _candidate(
        DemoSource.CC0_NAMNQ,
        DemoKind.VIDEO,
        "Dumbbell Fly",
        source_id="dumbbell-fly",
        sha256="0" * 64,
    )
    with pytest.raises(RuntimeError):
        apply_decision(plan_exercise(other, {STEP_NAMNQ: [bad]}), fetch=lambda u: data)
    other.refresh_from_db()
    assert other.demo_kind == "" and not other.video_file


@pytest.mark.django_db
def test_apply_wger_video_download_and_stream():
    exercise = _exercise()
    wger = _candidate(
        DemoSource.WGER,
        DemoKind.VIDEO,
        "Dumbbell Bench Press",
        license="CC-BY-SA 4",
        author="cam",
        source_id="73/video/v1",
    )
    decision = plan_exercise(exercise, {STEP_WGER_VIDEO: [wger]})
    apply_decision(decision, wger_stream=True)
    exercise.refresh_from_db()
    assert exercise.demo_kind == DemoKind.VIDEO_EXTERNAL
    assert exercise.demo_video_url == "https://example.test/v.mp4"
    assert exercise.demo_license == "CC-BY-SA 4" and exercise.demo_author == "cam"

    apply_decision(
        plan_exercise(exercise, {STEP_WGER_VIDEO: [wger]}), fetch=lambda u: b"v" * 50
    )
    exercise.refresh_from_db()
    # Already current (same source and origin): stays external until cleared.
    assert exercise.demo_kind == DemoKind.VIDEO_EXTERNAL


@pytest.mark.django_db
def test_command_dry_run_writes_reports_without_saving(tmp_path, monkeypatch):
    exercise = _exercise()
    from exercises.demos import sources

    monkeypatch.setattr(
        sources,
        "load_namnq",
        lambda: [
            _candidate(DemoSource.CC0_NAMNQ, DemoKind.VIDEO, "Dumbbell Bench Press")
        ],
    )
    monkeypatch.setattr(sources, "load_fedb", lambda: [])
    call_command(
        "build_demo_library",
        "--skip",
        "wger_video",
        "--skip",
        "wger_images",
        "--reports",
        str(tmp_path),
    )
    plan_csv = (tmp_path / "demo_library_plan.csv").read_text()
    assert "dumbbell-bench-press" in plan_csv and "namnq" in plan_csv
    assert (tmp_path / "demo_library_review.csv").exists()
    exercise.refresh_from_db()
    assert exercise.demo_kind == ""


@pytest.mark.django_db
def test_command_apply_stops_when_a_source_fails(tmp_path, monkeypatch):
    _exercise()
    from django.core.management.base import CommandError

    from exercises.demos import sources

    def boom():
        raise OSError("offline")

    monkeypatch.setattr(sources, "load_namnq", boom)
    monkeypatch.setattr(sources, "load_fedb", lambda: [])
    with pytest.raises(CommandError):
        call_command(
            "build_demo_library",
            "--apply",
            "--skip",
            "wger_video",
            "--skip",
            "wger_images",
            "--reports",
            str(tmp_path),
        )


# --- display -------------------------------------------------------------------


@pytest.mark.django_db
def test_detail_page_shows_photo_demo_label_and_credit(client):
    user = User.objects.create_user("m@uca.edu", password="password123")
    user.profile.onboarding_completed = True
    user.profile.save(update_fields=["onboarding_completed"])
    client.force_login(user)
    exercise = _exercise()
    exercise.demo_kind = DemoKind.PHOTOS
    exercise.demo_source = DemoSource.WGER
    exercise.demo_license = "CC-BY-SA 4"
    exercise.demo_author = "ana"
    exercise.demo_origin_url = "https://wger.de/en/exercise/73/view/"
    exercise.demo_frame_start.save("a.webp", ContentFile(_jpeg()), save=False)
    exercise.demo_frame_end.save("b.webp", ContentFile(_jpeg()), save=False)
    exercise.save()
    response = client.get(reverse("exercises:detail", args=[exercise.slug]))
    body = response.content.decode()
    assert "Photo demo" in body
    assert "demo-photo-end" in body
    assert "ana" in body and "CC-BY-SA 4" in body
    assert "<video" not in body

    credits = client.get(reverse("core:credits")).content.decode()
    assert "Dumbbell Bench Press" in credits
