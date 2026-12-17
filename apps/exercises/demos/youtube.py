"""Short YouTube demos picked by hand for the official catalogue.

`youtube_demos.json` maps an exercise slug to one video: its id, title,
channel and length in seconds. Every clip is a short, clear demonstration
(most are 10 to 30 seconds; machine walkthroughs for cardio are about a
minute). The page embeds it muted, looping and without controls.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

MAPPING_PATH = Path(__file__).with_name("youtube_demos.json")
YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")

EMBED_HOST = "https://www.youtube-nocookie.com"
THUMBNAIL_HOST = "https://i.ytimg.com"


@lru_cache(maxsize=1)
def load_mapping() -> dict[str, dict]:
    with MAPPING_PATH.open(encoding="utf-8") as handle:
        data = json.load(handle)
    for slug, entry in data.items():
        if not YOUTUBE_ID_RE.match(entry.get("id", "")):
            raise ValueError(f"{slug}: invalid YouTube id {entry.get('id')!r}")
    return data


def embed_url(video_id: str) -> str:
    # loop=1 only loops when the playlist names the same video.
    return (
        f"{EMBED_HOST}/embed/{video_id}"
        f"?autoplay=1&mute=1&loop=1&playlist={video_id}"
        "&controls=0&playsinline=1&rel=0&modestbranding=1&iv_load_policy=3"
    )


def thumbnail_url(video_id: str) -> str:
    # mqdefault is 16:9 with no letterbox bars and exists for every video.
    return f"{THUMBNAIL_HOST}/vi/{video_id}/mqdefault.jpg"


def watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def apply_mapping(queryset, *, overwrite: bool = False, only: str | None = None):
    """Store the mapped video on each exercise. Returns (updated, skipped)."""

    mapping = load_mapping()
    updated = skipped = 0
    rows = queryset.filter(slug__in=list(mapping))
    if only:
        rows = rows.filter(slug=only)
    for exercise in rows:
        entry = mapping[exercise.slug]
        if exercise.youtube_id and not overwrite:
            skipped += 1
            continue
        if (
            exercise.youtube_id == entry["id"]
            and exercise.youtube_channel == entry["channel"]
        ):
            skipped += 1
            continue
        exercise.youtube_id = entry["id"]
        exercise.youtube_channel = entry["channel"][:120]
        exercise.save(update_fields=["youtube_id", "youtube_channel"])
        updated += 1
    return updated, skipped
