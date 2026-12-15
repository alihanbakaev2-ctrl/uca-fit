"""Polite, cached client for the public wger REST API."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from exercises.covers.matching import licence_allowed

WGER_BASE = "https://wger.de/api/v2/"
ENGLISH_LANGUAGE = 2

# From GET /api/v2/license/ on wger.de
WGER_LICENCES: dict[int, dict[str, str]] = {
    1: {
        "short_name": "CC-BY-SA 3",
        "full_name": "Creative Commons Attribution Share Alike 3",
        "url": "https://creativecommons.org/licenses/by-sa/3.0/deed.en",
    },
    2: {
        "short_name": "CC-BY-SA 4",
        "full_name": "Creative Commons Attribution Share Alike 4",
        "url": "https://creativecommons.org/licenses/by-sa/4.0/deed.en",
    },
    3: {
        "short_name": "CC0",
        "full_name": "Creative Commons Public Domain 1.0",
        "url": "https://creativecommons.org/publicdomain/zero/1.0/deed.en",
    },
    4: {
        "short_name": "CC-BY 4",
        "full_name": "Creative Commons Attribution 4",
        "url": "https://creativecommons.org/licenses/by/4.0/deed.en",
    },
}


class WgerClient:
    """Fetch exerciseinfo pages with 1 req/s, retries, and disk cache."""

    def __init__(self, cache_dir: Path, *, contact_email: str = "") -> None:
        email = contact_email or os.environ.get("WGER_CONTACT_EMAIL", "")
        contact = email or "unconfigured@example.com"
        self.user_agent = f"UCAFit/1.0 (contact {contact})"
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._last_request = 0.0

    def load_exercises(self) -> list[dict[str, Any]]:
        """Return English-oriented exerciseinfo rows that have a usable image."""

        results: list[dict[str, Any]] = []
        url: str | None = (
            f"{WGER_BASE}exerciseinfo/?limit=50&language={ENGLISH_LANGUAGE}"
        )
        while url:
            payload = self._get_json(url)
            for row in payload.get("results") or []:
                parsed = self._parse_row(row)
                if parsed:
                    results.append(parsed)
            url = payload.get("next")
        return results

    def _parse_row(self, row: dict[str, Any]) -> dict[str, Any] | None:
        images = row.get("images") or []
        if not images:
            return None
        main = next((img for img in images if img.get("is_main")), images[0])
        image_url = main.get("image") or ""
        if not image_url:
            return None

        licence_id = main.get("license")
        if isinstance(licence_id, dict):
            licence_meta = {
                "short_name": licence_id.get("short_name") or "",
                "full_name": licence_id.get("full_name") or "",
                "url": licence_id.get("url") or "",
            }
        else:
            licence_meta = dict(WGER_LICENCES.get(int(licence_id or 0), {}))
        if not licence_meta:
            exercise_licence = row.get("license") or {}
            if isinstance(exercise_licence, dict) and exercise_licence:
                licence_meta = {
                    "short_name": exercise_licence.get("short_name") or "",
                    "full_name": exercise_licence.get("full_name") or "",
                    "url": exercise_licence.get("url") or "",
                }
            else:
                return None
        if not licence_allowed(
            licence_meta.get("short_name"), licence_meta.get("full_name")
        ):
            return None

        author = (main.get("license_author") or "").strip()
        if not author:
            author = (row.get("license_author") or "").strip()
        if not author:
            return None

        names: list[str] = []
        for translation in row.get("translations") or []:
            if translation.get("language") != ENGLISH_LANGUAGE:
                continue
            name = (translation.get("name") or "").strip()
            if name:
                names.append(name)
            for alias in translation.get("aliases") or []:
                if isinstance(alias, dict):
                    label = (alias.get("alias") or "").strip()
                else:
                    label = str(alias).strip()
                if label:
                    names.append(label)
        if not names:
            return None

        equipment_rows = row.get("equipment") or []
        if equipment_rows:
            equipment = equipment_rows[0].get("name") or "none"
        else:
            equipment = "none (bodyweight exercise)"

        exercise_id = row.get("id")
        return {
            "source": "wger",
            "names": names,
            "equipment": equipment,
            "image_url": image_url,
            "licence": licence_meta.get("short_name") or "",
            "licence_full": licence_meta.get("full_name") or "",
            "licence_url": licence_meta.get("url") or "",
            "author": author,
            "source_page": f"https://wger.de/en/exercise/{exercise_id}/view/",
            "id": str(exercise_id),
        }

    def _get_json(self, url: str) -> dict[str, Any]:
        cache_key = re_sub_url(url)
        cache_path = self.cache_dir / f"{cache_key}.json"
        if cache_path.exists():
            return json.loads(cache_path.read_text(encoding="utf-8"))

        payload = self._request_with_retries(url)
        cache_path.write_text(json.dumps(payload), encoding="utf-8")
        return payload

    def _request_with_retries(self, url: str, attempts: int = 4) -> dict[str, Any]:
        delay = 1.0
        last_error: Exception | None = None
        for _ in range(attempts):
            self._throttle()
            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent": self.user_agent,
                    "Accept": "application/json",
                },
            )
            try:
                with urllib.request.urlopen(request, timeout=45) as response:
                    return json.loads(response.read().decode("utf-8"))
            except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
                last_error = exc
                time.sleep(delay)
                delay *= 2
        raise RuntimeError(f"wger request failed for {url}: {last_error}")

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request
        if elapsed < 1.0:
            time.sleep(1.0 - elapsed)
        self._last_request = time.monotonic()


def re_sub_url(url: str) -> str:
    return (
        url.replace("https://", "")
        .replace("http://", "")
        .replace("/", "_")
        .replace("?", "_")
        .replace("&", "_")
        .replace("=", "_")
    )
