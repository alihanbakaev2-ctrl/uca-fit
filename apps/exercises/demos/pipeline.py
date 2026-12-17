"""Pick the best correct demo per exercise, then store it.

Priority (first match wins):

1. manager upload (never touched)
2. namnq/workout-free-videos CC0 clip
3. wger video
4. Free Exercise DB start/end photos
5. wger images (2+)
6. nothing

``plan`` is pure: it only reads exercises and candidates. ``apply_decision``
downloads files and writes one exercise.
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from PIL import Image

from exercises.demos.matching import REVIEW_THRESHOLD, Evaluation, evaluate
from exercises.demos.sources import USER_AGENT, Candidate
from exercises.models import (
    PIPELINE_VIDEO_PREFIXES,
    VIDEO_MAX_BYTES,
    DemoKind,
    DemoSource,
    Exercise,
)

STEP_NAMNQ = "namnq"
STEP_WGER_VIDEO = "wger_video"
STEP_FEDB = "fedb"
STEP_WGER_IMAGES = "wger_images"
STEPS = (STEP_NAMNQ, STEP_WGER_VIDEO, STEP_FEDB, STEP_WGER_IMAGES)

DEFAULT_OVERRIDES = Path(__file__).with_name("overrides.json")

ACTION_KEEP_OWN = "keep_own"
ACTION_ATTACH = "attach"
ACTION_NONE = "none"

DEMO_FIELDS = [
    "video_file",
    "video_url",
    "demo_kind",
    "demo_source",
    "demo_license",
    "demo_author",
    "demo_origin_url",
    "demo_frame_start",
    "demo_frame_end",
]


@dataclass
class Decision:
    exercise: Exercise
    action: str
    step: str = ""
    candidate: Candidate | None = None
    evaluation: Evaluation | None = None
    override: bool = False
    review: list[dict] = field(default_factory=list)


# --- overrides ---------------------------------------------------------------


def load_overrides(path: Path | None) -> dict[str, dict]:
    """Reviewed decisions, keyed by exercise slug.

    ``{"slug": {"use": "fedb:Barbell_Squat"}}`` pins a candidate a person
    checked. ``{"slug": {"block": ["wger_video", "fedb:Some_Id"]}}`` skips a
    step or one candidate. ``{"slug": {"none": true}}`` forces no demo.
    """

    if path is None or not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def _blocked(override: dict, step: str, source_id: str | None = None) -> bool:
    for entry in override.get("block") or []:
        if entry == step:
            return True
        if source_id is not None and entry == f"{step}:{source_id}":
            return True
    return False


# --- planning ----------------------------------------------------------------


def _approve_line(slug: str, step: str, candidate: Candidate) -> str:
    return json.dumps({slug: {"use": f"{step}:{candidate.source_id}"}})[1:-1]


def plan_exercise(
    exercise: Exercise,
    catalogs: dict[str, list[Candidate]],
    override: dict | None = None,
) -> Decision:
    override = override or {}
    if exercise.demo_is_own:
        return Decision(exercise, ACTION_KEEP_OWN, step="own")
    if override.get("none"):
        return Decision(exercise, ACTION_NONE, step="override")

    pinned_step, _, pinned_id = (override.get("use") or "").partition(":")
    review: list[dict] = []
    for step in STEPS:
        if _blocked(override, step):
            continue
        candidates = catalogs.get(step) or []
        if pinned_step == step:
            for candidate in candidates:
                if candidate.source_id == pinned_id:
                    return Decision(
                        exercise,
                        ACTION_ATTACH,
                        step=step,
                        candidate=candidate,
                        override=True,
                        review=review,
                    )
        scored: list[tuple[Evaluation, Candidate]] = []
        for candidate in candidates:
            if _blocked(override, step, candidate.source_id):
                continue
            result = evaluate(
                our_name=exercise.name,
                our_slug=exercise.slug,
                our_muscle=exercise.primary_muscle,
                our_equipment=exercise.equipment_type,
                names=candidate.names,
                muscles=candidate.muscles,
                equipment=candidate.equipment,
            )
            scored.append((result, candidate))
        scored.sort(key=lambda pair: pair[0].score, reverse=True)
        accepted = [pair for pair in scored if pair[0].accepted]
        if accepted:
            result, candidate = accepted[0]
            return Decision(
                exercise,
                ACTION_ATTACH,
                step=step,
                candidate=candidate,
                evaluation=result,
                review=review,
            )
        for result, candidate in scored[:3]:
            if result.score < REVIEW_THRESHOLD:
                break
            review.append(
                {
                    "exercise": exercise.slug,
                    "name": exercise.name,
                    "primary_muscle": exercise.primary_muscle,
                    "equipment": exercise.equipment_type,
                    "step": step,
                    "candidate_id": candidate.source_id,
                    "candidate_name": result.matched_name,
                    "candidate_muscles": ", ".join(sorted(candidate.muscles)),
                    "candidate_equipment": ", ".join(candidate.equipment),
                    "score": f"{result.score:.3f}",
                    "reasons": "; ".join(result.reasons),
                    "origin_url": candidate.origin_url,
                    "approve_with": _approve_line(exercise.slug, step, candidate),
                }
            )
    return Decision(exercise, ACTION_NONE, review=review)


def plan(
    exercises: Iterable[Exercise],
    catalogs: dict[str, list[Candidate]],
    overrides: dict[str, dict] | None = None,
) -> list[Decision]:
    overrides = overrides or {}
    return [
        plan_exercise(exercise, catalogs, overrides.get(exercise.slug))
        for exercise in exercises
    ]


# --- applying ----------------------------------------------------------------

Fetcher = Callable[[str], bytes]


def fetch_bytes(url: str, *, max_bytes: int = VIDEO_MAX_BYTES) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response:
        data = response.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"{url} is larger than {max_bytes} bytes")
    return data


def _fetch_first(urls: list[str], fetch: Fetcher) -> bytes:
    last: Exception | None = None
    for url in urls:
        try:
            return fetch(url)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            last = exc
    raise RuntimeError(f"download failed: {last}")


def _is_pipeline_video(exercise: Exercise) -> bool:
    return bool(exercise.video_file) and (exercise.video_file.name or "").startswith(
        PIPELINE_VIDEO_PREFIXES
    )


def _frame_webp(raw: bytes) -> bytes:
    image = Image.open(BytesIO(raw)).convert("RGB")
    if image.width > 800:
        ratio = 800 / float(image.width)
        image = image.resize(
            (800, max(1, int(image.height * ratio))), Image.Resampling.LANCZOS
        )
    buf = BytesIO()
    image.save(buf, format="WEBP", quality=80, method=6)
    return buf.getvalue()


def _safe(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", value).strip("-")[:120] or "demo"


def _clear_frames(exercise: Exercise) -> None:
    for name in ("demo_frame_start", "demo_frame_end"):
        frame = getattr(exercise, name)
        if frame:
            frame.delete(save=False)
        setattr(exercise, name, "")


def _clear_pipeline_video(exercise: Exercise) -> None:
    # Shared CC0 files are used by several exercises: unlink, never delete.
    if _is_pipeline_video(exercise):
        exercise.video_file = ""
    if exercise.demo_kind == DemoKind.VIDEO_EXTERNAL:
        exercise.video_url = ""


def is_current(exercise: Exercise, decision: Decision) -> bool:
    candidate = decision.candidate
    if decision.action == ACTION_KEEP_OWN:
        return exercise.demo_source == DemoSource.OWN
    if decision.action == ACTION_NONE:
        return exercise.demo_kind == DemoKind.NONE and not _is_pipeline_video(exercise)
    if candidate is None:
        return False
    if (
        exercise.demo_source != candidate.source
        or exercise.demo_origin_url != candidate.origin_url
    ):
        return False
    if candidate.kind == DemoKind.PHOTOS:
        return exercise.demo_kind == DemoKind.PHOTOS and exercise.has_photo_demo
    if exercise.demo_kind == DemoKind.VIDEO_EXTERNAL:
        return exercise.video_url == candidate.media[0]
    return exercise.demo_kind == DemoKind.VIDEO and bool(exercise.video_file)


def apply_decision(
    decision: Decision,
    *,
    fetch: Fetcher = fetch_bytes,
    wger_stream: bool = False,
    storage=default_storage,
) -> str:
    """Write one decision. Returns "kept", "unchanged", "updated" or "cleared"."""

    exercise = decision.exercise
    if decision.action == ACTION_KEEP_OWN:
        if (
            exercise.demo_source != DemoSource.OWN
            or exercise.demo_kind != DemoKind.VIDEO
        ):
            exercise.demo_source = DemoSource.OWN
            exercise.demo_kind = DemoKind.VIDEO
            exercise.save(update_fields=["demo_source", "demo_kind"])
        return "kept"

    if is_current(exercise, decision):
        return "unchanged"

    if decision.action == ACTION_NONE:
        with transaction.atomic():
            _clear_pipeline_video(exercise)
            _clear_frames(exercise)
            exercise.demo_kind = DemoKind.NONE
            exercise.demo_source = ""
            exercise.demo_license = ""
            exercise.demo_author = ""
            exercise.demo_origin_url = ""
            exercise.save(update_fields=DEMO_FIELDS)
        return "cleared"

    candidate = decision.candidate
    assert candidate is not None

    # Download first so a failure leaves the exercise as it was.
    video_name = ""
    video_url = ""
    frames: list[bytes] = []
    if candidate.kind == DemoKind.PHOTOS:
        frames = [
            _frame_webp(_fetch_first([url], fetch)) for url in candidate.media[:2]
        ]
    elif candidate.source == DemoSource.CC0_NAMNQ:
        video_name = f"exercise_videos/cc0/{_safe(candidate.source_id)}.mp4"
        if not storage.exists(video_name):
            data = _fetch_first(
                candidate.extra.get("mirrors") or candidate.media, fetch
            )
            if (
                candidate.sha256
                and hashlib.sha256(data).hexdigest() != candidate.sha256
            ):
                raise RuntimeError(f"checksum mismatch for {candidate.source_id}")
            storage.save(video_name, ContentFile(data))
    elif wger_stream:
        video_url = candidate.media[0]
    else:
        url = candidate.media[0]
        extension = Path(url.split("?")[0]).suffix.lower()
        if extension not in {".mp4", ".webm"}:
            raise RuntimeError(f"unsupported wger video type: {url}")
        video_name = f"exercise_videos/wger/{_safe(candidate.source_id)}{extension}"
        if not storage.exists(video_name):
            storage.save(video_name, ContentFile(_fetch_first([url], fetch)))

    with transaction.atomic():
        _clear_pipeline_video(exercise)
        _clear_frames(exercise)
        if frames:
            exercise.demo_kind = DemoKind.PHOTOS
            exercise.demo_frame_start.save(
                f"{exercise.slug}-start.webp", ContentFile(frames[0]), save=False
            )
            exercise.demo_frame_end.save(
                f"{exercise.slug}-end.webp", ContentFile(frames[1]), save=False
            )
        elif video_url:
            exercise.demo_kind = DemoKind.VIDEO_EXTERNAL
            exercise.video_url = video_url
        else:
            exercise.demo_kind = DemoKind.VIDEO
            exercise.video_file.name = video_name
        exercise.demo_source = candidate.source
        exercise.demo_license = candidate.license[:64]
        exercise.demo_author = candidate.author[:200]
        exercise.demo_origin_url = candidate.origin_url[:500]
        exercise.save(update_fields=DEMO_FIELDS)
    return "updated"
