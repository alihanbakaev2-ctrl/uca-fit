"""Name normalisation, equipment compatibility, and licence checks for covers."""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from exercises.models import EquipmentType

# Tokens expanded before comparison.
_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    (r"\bdb\b", "dumbbell"),
    (r"\bdumbbells\b", "dumbbell"),
    (r"\bbb\b", "barbell"),
    (r"\be[- ]?z\b", "ez"),
    (r"\bez[- ]?bar\b", "ez bar"),
    (r"\be[- ]?z curl bar\b", "ez bar"),
    (r"\bkettlebells\b", "kettlebell"),
    (r"\bkb\b", "kettlebell"),
    (r"\bpullups\b", "pull up"),
    (r"\bpullup\b", "pull up"),
    (r"\bchinups\b", "chin up"),
    (r"\bchinup\b", "chin up"),
    (r"\bpushups\b", "push up"),
    (r"\bpushup\b", "push up"),
    (r"\bsitups\b", "sit up"),
    (r"\bsitup\b", "sit up"),
    (r"\blat pulldowns\b", "lat pulldown"),
    (r"\bpulldowns\b", "pulldown"),
    (r"\bpulldown\b", "pulldown"),
    (r"\bbody only\b", "bodyweight"),
    (r"\bbodyweight\b", "bodyweight"),
    (r"\bnone\b", "bodyweight"),
)

_STOP = {"the", "a", "an", "and", "with", "of", "on", "to", "for", "in"}

# Our equipment -> compatible labels from free-exercise-db / wger (normalised).
_OUR_EQUIPMENT: dict[str, frozenset[str]] = {
    EquipmentType.BARBELL: frozenset({"barbell", "ez bar", "sz bar"}),
    EquipmentType.DUMBBELL: frozenset({"dumbbell"}),
    EquipmentType.KETTLEBELL: frozenset({"kettlebell"}),
    EquipmentType.MACHINE: frozenset(
        {"machine", "cable", "cable machine", "bands", "resistance band"}
    ),
    EquipmentType.BODYWEIGHT: frozenset(
        {"bodyweight", "pull up bar", "gym mat", "bench"}
    ),
    EquipmentType.CARDIO: frozenset({"machine", "other"}),
    EquipmentType.PLATE: frozenset({"other", "medicine ball"}),
    EquipmentType.OTHER: frozenset(
        {"other", "bands", "medicine ball", "exercise ball", "swiss ball"}
    ),
}

MATCH_THRESHOLD = 0.85
AUTO_CHOOSE_THRESHOLD = 0.92


def _tokens(value: str) -> list[str]:
    text = (value or "").casefold()
    for pattern, replacement in _REPLACEMENTS:
        text = re.sub(pattern, replacement, text)
    text = text.replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    tokens: list[str] = []
    for token in text.split():
        if token in _STOP:
            continue
        if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
            token = token[:-1]
        tokens.append(token)
    return tokens


def normalize_name(value: str) -> str:
    """Lowercase, expand abbreviations, drop punctuation, order-independent."""

    return " ".join(sorted(_tokens(value)))


def normalize_equipment_label(value: str | None) -> str:
    text = (value or "").casefold().strip()
    if not text or text in {"none", "null"}:
        return "bodyweight"
    for pattern, replacement in _REPLACEMENTS:
        text = re.sub(pattern, replacement, text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if text in {
        "body only",
        "none bodyweight exercise",
        "bodyweight exercise",
        "none",
    }:
        return "bodyweight"
    if "bodyweight" in text and "exercise" in text:
        return "bodyweight"
    if text == "kettlebells":
        return "kettlebell"
    if text in {"e z curl bar", "sz bar"}:
        return "ez bar"
    if text == "cable machine":
        return "cable"
    return text


def equipment_tokens_in_name(name: str) -> set[str]:
    """Equipment families mentioned in an exercise title."""

    text = " ".join(_tokens(name))
    found: set[str] = set()
    if "dumbbell" in text:
        found.add("dumbbell")
    if "barbell" in text or "ez bar" in text or text.startswith("ez "):
        found.add("barbell")
    if "kettlebell" in text:
        found.add("kettlebell")
    if "cable" in text:
        found.add("cable")
    if "machine" in text:
        found.add("machine")
    return found


def equipment_compatible(
    our_equipment: str,
    candidate_equipment: str | None,
    *,
    candidate_name: str | None = None,
) -> bool:
    """True when dataset equipment (and title, when present) match our type."""

    allowed = _OUR_EQUIPMENT.get(our_equipment)
    if allowed is None:
        return False
    label = normalize_equipment_label(candidate_equipment)
    if label not in allowed:
        return False

    # Hard reject cross-loaded free-weight titles (barbell photo on dumbbell row, etc.).
    if candidate_name:
        named = equipment_tokens_in_name(candidate_name)
        if our_equipment == EquipmentType.BARBELL:
            if "dumbbell" in named or "kettlebell" in named:
                return False
            if named and "barbell" not in named:
                return False
        if our_equipment == EquipmentType.DUMBBELL:
            if "barbell" in named or "kettlebell" in named:
                return False
            if named and "dumbbell" not in named:
                return False
        if our_equipment == EquipmentType.KETTLEBELL:
            if "barbell" in named or "dumbbell" in named:
                return False
            if named and "kettlebell" not in named:
                return False
    return True


def match_score(our_name: str, candidate_name: str) -> float:
    """Fuzzy score in [0, 1] on normalised tokens (order-independent)."""

    left_list = _tokens(our_name)
    right_list = _tokens(candidate_name)
    left = set(left_list)
    right = set(right_list)
    if not left or not right:
        return 0.0
    if left == right:
        return 1.0
    inter = left & right
    union = left | right
    jaccard = len(inter) / len(union)
    bag = SequenceMatcher(None, " ".join(sorted(left)), " ".join(sorted(right))).ratio()
    ordered = SequenceMatcher(None, " ".join(left_list), " ".join(right_list)).ratio()
    score = max(jaccard, bag, ordered)
    shorter, longer = (left, right) if len(left) <= len(right) else (right, left)
    if shorter <= longer:
        score = max(score, 0.85 + 0.15 * (len(shorter) / len(longer)))
    return score


def licence_allowed(short_name: str | None, full_name: str | None = None) -> bool:
    """Accept CC0 / CC BY / CC BY-SA (and Unlicense). Reject NC, ND, ODbL, unknown."""

    blob = f"{short_name or ''} {full_name or ''}".casefold()
    blob = re.sub(r"\s+", " ", blob).strip()
    if not blob:
        return False
    compact = re.sub(r"[^a-z0-9]+", "", blob)
    if "by nc" in blob or "bync" in compact or "noncommercial" in compact:
        return False
    if "by nd" in blob or "bynd" in compact or "noderiv" in compact:
        return False
    if "odbl" in compact:
        return False
    if "cc0" in compact or "unlicense" in compact or "publicdomain" in compact:
        return True
    if "bysa" in compact or "by-sa" in blob or "sharealike" in compact:
        return True
    if re.search(r"\bcc[-\s]?by\b", blob) or (
        "attribution" in blob and "creative commons" in blob
    ):
        return True
    return False


def licence_needs_attribution(
    short_name: str | None, full_name: str | None = None
) -> bool:
    """CC BY / CC BY-SA need credits; CC0 / Unlicense do not."""

    if not licence_allowed(short_name, full_name):
        return False
    compact = re.sub(
        r"[^a-z0-9]+", "", f"{short_name or ''} {full_name or ''}".casefold()
    )
    if "cc0" in compact or "unlicense" in compact or "publicdomain" in compact:
        return False
    return True
