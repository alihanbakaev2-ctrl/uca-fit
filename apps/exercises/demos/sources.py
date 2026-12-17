"""Load demo candidates from each open source into one shape.

Every loader returns ``Candidate`` objects. Network access is isolated in
``fetch_json`` (and the wger client) so tests can feed payloads directly
through the ``*_from_payload`` functions.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from exercises.covers.matching import licence_allowed, licence_needs_attribution
from exercises.covers.wger import ENGLISH_LANGUAGE, WGER_LICENCES
from exercises.demos.matching import map_muscles
from exercises.models import DemoKind, DemoSource

USER_AGENT = "UCAFit/1.0 (exercise demo library)"

# namnq/workout-free-videos, CC0-1.0. jsDelivr first, GitHub raw as a mirror
# of the same tag.
NAMNQ_TAG = "v2.0.0"
NAMNQ_BASES = (
    f"https://cdn.jsdelivr.net/gh/namnq/workout-free-videos@{NAMNQ_TAG}/",
    f"https://raw.githubusercontent.com/namnq/workout-free-videos/{NAMNQ_TAG}/",
)
NAMNQ_CATALOG = "data/exercises.json"
NAMNQ_REPO = "https://github.com/namnq/workout-free-videos"

# Free Exercise DB, Unlicense.
FEDB_REF = "main"
FEDB_RAW = f"https://raw.githubusercontent.com/yuhonas/free-exercise-db/{FEDB_REF}/"
FEDB_CATALOG = FEDB_RAW + "dist/exercises.json"
FEDB_IMAGE_BASE = FEDB_RAW + "exercises/"
FEDB_TREE = "https://github.com/yuhonas/free-exercise-db/tree/main/exercises/"

WGER_CATEGORY_MUSCLE = {
    "chest": "chest",
    "calves": "calves",
    "shoulders": "shoulders",
    "abs": "core",
    "back": "back",
}


@dataclass
class Candidate:
    source: str  # DemoSource value
    kind: str  # DemoKind.VIDEO or DemoKind.PHOTOS
    source_id: str
    names: list[str]
    muscles: set[str]
    equipment: list[str]
    media: list[str]  # one video URL, or [start, end] image URLs
    license: str
    author: str
    origin_url: str
    sha256: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def label(self) -> str:
        return self.names[0] if self.names else self.source_id


def fetch_json(url: str, timeout: int = 60) -> Any:
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


# --- namnq/workout-free-videos -------------------------------------------------


def load_namnq(fetch: Callable[[str], Any] = fetch_json) -> list[Candidate]:
    last_error: Exception | None = None
    for base in NAMNQ_BASES:
        try:
            payload = fetch(base + NAMNQ_CATALOG)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            last_error = exc
            continue
        return namnq_from_payload(payload, base)
    raise RuntimeError(f"Could not load namnq catalog: {last_error}")


def namnq_from_payload(
    payload: list[dict], base: str = NAMNQ_BASES[0]
) -> list[Candidate]:
    out: list[Candidate] = []
    for item in payload or []:
        video = item.get("video") or {}
        path = video.get("path")
        if not path:
            continue
        out.append(
            Candidate(
                source=DemoSource.CC0_NAMNQ,
                kind=DemoKind.VIDEO,
                source_id=item.get("slug") or item.get("id") or path,
                names=[n for n in (item.get("name"), item.get("slug")) if n],
                muscles=map_muscles([item.get("primaryMuscle") or ""]),
                equipment=list(item.get("equipment") or []),
                media=[base + path],
                license="CC0-1.0",
                author="namnq/workout-free-videos",
                origin_url=f"{NAMNQ_REPO}/blob/{NAMNQ_TAG}/{path}",
                sha256=video.get("sha256") or "",
                extra={"mirrors": [b + path for b in NAMNQ_BASES]},
            )
        )
    return out


# --- Free Exercise DB ----------------------------------------------------------


def load_fedb(fetch: Callable[[str], Any] = fetch_json) -> list[Candidate]:
    return fedb_from_payload(fetch(FEDB_CATALOG))


def fedb_from_payload(payload: list[dict]) -> list[Candidate]:
    out: list[Candidate] = []
    for item in payload or []:
        images = item.get("images") or []
        if len(images) < 2:
            continue
        ident = item.get("id") or ""
        out.append(
            Candidate(
                source=DemoSource.FREE_EXERCISE_DB,
                kind=DemoKind.PHOTOS,
                source_id=ident,
                names=[item.get("name") or ident],
                muscles=map_muscles(item.get("primaryMuscles") or []),
                equipment=[item.get("equipment") or "body only"],
                media=[FEDB_IMAGE_BASE + images[0], FEDB_IMAGE_BASE + images[1]],
                license="Unlicense",
                author="Free Exercise DB",
                origin_url=FEDB_TREE + ident,
            )
        )
    return out


# --- wger ----------------------------------------------------------------------


def _wger_licence(value: Any) -> dict[str, str]:
    if isinstance(value, dict):
        return {
            "short_name": value.get("short_name") or "",
            "full_name": value.get("full_name") or "",
        }
    try:
        return dict(WGER_LICENCES.get(int(value or 0), {}))
    except (TypeError, ValueError):
        return {}


def _wger_media_ok(item: dict) -> tuple[bool, str, str]:
    """(usable, licence short name, author) for one wger image or video."""

    licence = _wger_licence(item.get("license"))
    if not licence:
        title = item.get("license_title") or ""
        licence = {"short_name": title, "full_name": title}
    short = licence.get("short_name") or ""
    full = licence.get("full_name") or ""
    if not licence_allowed(short, full):
        return False, short, ""
    author = (item.get("license_author") or "").strip()
    if licence_needs_attribution(short, full) and not author:
        return False, short, ""
    return True, short, author


def _wger_names(row: dict) -> list[str]:
    names: list[str] = []
    for translation in row.get("translations") or []:
        if translation.get("language") != ENGLISH_LANGUAGE:
            continue
        if translation.get("name"):
            names.append(translation["name"].strip())
        for alias in translation.get("aliases") or []:
            label = alias.get("alias") if isinstance(alias, dict) else alias
            if label:
                names.append(str(label).strip())
    if not names and row.get("name"):
        names.append(str(row["name"]).strip())
    return names


def _wger_muscles(row: dict) -> set[str]:
    labels: list[str] = []
    for muscle in row.get("muscles") or []:
        if isinstance(muscle, dict):
            labels += [muscle.get("name_en") or "", muscle.get("name") or ""]
    mapped = map_muscles(labels)
    if mapped:
        return mapped
    category = row.get("category") or {}
    name = (category.get("name") if isinstance(category, dict) else "") or ""
    code = WGER_CATEGORY_MUSCLE.get(name.casefold())
    return {code} if code else set()


def _wger_equipment(row: dict) -> list[str]:
    items = [
        (e.get("name") if isinstance(e, dict) else str(e)) or ""
        for e in row.get("equipment") or []
    ]
    return [i for i in items if i] or ["none (bodyweight exercise)"]


def wger_from_payload(
    exerciseinfo: list[dict], videos: list[dict] | None = None
) -> tuple[list[Candidate], list[Candidate]]:
    """Return (video candidates, image-pair candidates).

    ``videos`` are rows from /api/v2/video/; each links to an exercise through
    ``exercise`` (current API) or ``exercise_base`` (older API). Videos embedded
    in exerciseinfo rows are used too.
    """

    rows_by_id: dict[str, dict] = {}
    for row in exerciseinfo or []:
        for key in ("id", "exercise_base", "exercise_base_id", "base_id"):
            value = row.get(key)
            if value is not None and not isinstance(value, dict):
                rows_by_id.setdefault(str(value), row)

    linked: dict[int, list[dict]] = {}
    seen_videos: set[str] = set()
    for video in videos or []:
        link = video.get("exercise", video.get("exercise_base"))
        row = rows_by_id.get(str(link))
        if row is None:
            continue
        linked.setdefault(id(row), []).append(video)
    for row in exerciseinfo or []:
        for video in row.get("videos") or []:
            linked.setdefault(id(row), []).append(video)

    video_out: list[Candidate] = []
    image_out: list[Candidate] = []
    for row in exerciseinfo or []:
        names = _wger_names(row)
        if not names:
            continue
        ident = str(row.get("id"))
        common = {
            "names": names,
            "muscles": _wger_muscles(row),
            "equipment": _wger_equipment(row),
            "origin_url": f"https://wger.de/en/exercise/{ident}/view/",
        }

        row_videos = sorted(linked.get(id(row), []), key=lambda v: not v.get("is_main"))
        for video in row_videos:
            url = video.get("video") or ""
            key = str(video.get("uuid") or url)
            if not url or key in seen_videos:
                continue
            ok, licence, author = _wger_media_ok(video)
            if not ok:
                continue
            seen_videos.add(key)
            video_out.append(
                Candidate(
                    source=DemoSource.WGER,
                    kind=DemoKind.VIDEO,
                    source_id=f"{ident}/video/{video.get('uuid') or video.get('id')}",
                    media=[url],
                    license=licence,
                    author=author,
                    extra={"size": video.get("size") or 0},
                    **common,
                )
            )

        images = sorted(row.get("images") or [], key=lambda i: not i.get("is_main"))
        usable = []
        for image in images:
            ok, licence, author = _wger_media_ok(image)
            if ok and image.get("image"):
                usable.append((image["image"], licence, author))
        if len(usable) >= 2:
            pair = usable[:2]
            licences = sorted({p[1] for p in pair})
            authors = sorted({p[2] for p in pair if p[2]})
            image_out.append(
                Candidate(
                    source=DemoSource.WGER,
                    kind=DemoKind.PHOTOS,
                    source_id=f"{ident}/images",
                    media=[pair[0][0], pair[1][0]],
                    license=" + ".join(licences)[:64],
                    author="; ".join(authors)[:200],
                    **common,
                )
            )
    return video_out, image_out


def load_wger(client) -> tuple[list[Candidate], list[Candidate]]:
    """Fetch every exerciseinfo and video page through a ``WgerClient``."""

    from exercises.covers.wger import WGER_BASE

    def pages(url: str) -> list[dict]:
        rows: list[dict] = []
        next_url: str | None = url
        while next_url:
            payload = client._get_json(next_url)
            rows += payload.get("results") or []
            next_url = payload.get("next")
        return rows

    info = pages(f"{WGER_BASE}exerciseinfo/?limit=100")
    videos = pages(f"{WGER_BASE}video/?limit=100")
    return wger_from_payload(info, videos)
