"""Strict matching rules for exercise demos.

A demo is only attached when the candidate is the same movement:

* name similarity >= ``AUTO_THRESHOLD`` after normalisation,
* no variant word (incline, sumo, single-leg, ...) on one side only,
* the candidate's primary muscle maps to our primary muscle,
* the candidate's equipment is compatible with ours.

Anything that scores >= ``REVIEW_THRESHOLD`` but fails a rule goes to the
review report instead of the app.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from exercises.models import EquipmentType, Muscle

AUTO_THRESHOLD = 0.92
REVIEW_THRESHOLD = 0.75

# Phrase-level synonyms, applied in order to lowercased text.
_SYNONYMS: tuple[tuple[str, str], ...] = (
    (r"\bdbs?\b", "dumbbell"),
    (r"\bdumbbells\b", "dumbbell"),
    (r"\bbbs?\b", "barbell"),
    (r"\bbarbells\b", "barbell"),
    (r"\bkbs?\b", "kettlebell"),
    (r"\bkettlebells\b", "kettlebell"),
    (r"\be[\s-]?z[\s-]?(curl[\s-]?)?bar\b", "ez bar"),
    (r"\bezbar\b", "ez bar"),
    (r"\bsz[\s-]?bar\b", "ez bar"),
    (r"\bohp\b", "overhead press"),
    (r"\brdl\b", "romanian deadlift"),
    (r"\bsldl\b", "stiff leg deadlift"),
    (r"\bskull[\s-]?crushers?\b", "skull crusher"),
    (r"\bpull[\s-]?downs?\b", "pulldown"),
    (r"\bpull[\s-]?ups?\b", "pull up"),
    (r"\bchin[\s-]?ups?\b", "chin up"),
    (r"\bpush[\s-]?ups?\b", "push up"),
    (r"\bpress[\s-]?ups?\b", "push up"),
    (r"\bsit[\s-]?ups?\b", "sit up"),
    (r"\bstep[\s-]?ups?\b", "step up"),
    (r"\bget[\s-]?ups?\b", "get up"),
    (r"\bt[\s-]?bar\b", "tbar"),
    (r"\btri(cep|ceps)?\b", "triceps"),
    (r"\btricep\b", "triceps"),
    (r"\bbicep\b", "biceps"),
    (r"\bdelts?\b", "deltoid"),
    (r"\blats\b", "lat"),
    (r"\bglutes?\b", "glute"),
    (r"\bhams\b", "hamstring"),
    (r"\babs\b", "ab"),
    (r"\bone[\s-]?arm(ed)?\b", "single arm"),
    (r"\bone[\s-]?leg(ged)?\b", "single leg"),
    (r"\bunilateral\b", "single"),
    (r"\bbody[\s-]?weight\b", "bodyweight"),
    (r"\bback squat\b", "squat"),
    (r"\bmilitary press\b", "overhead press"),
    (r"\bshoulder press\b", "overhead press"),
    (r"&", " and "),
)

_STOP = {"the", "a", "an", "and", "with", "of", "on", "to", "for", "in", "exercise"}
# Words that do not change the movement.
_NOISE = {"grip", "medium", "standard", "regular", "basic", "classic", "bodyweight"}

_FREE_WEIGHT_WORDS = frozenset({"barbell", "dumbbell", "kettlebell"})

# A word from this set on only one side means a different variant.
VARIANT_TOKENS = frozenset(
    {
        "incline",
        "decline",
        "flat",
        "reverse",
        "close",
        "wide",
        "narrow",
        "neutral",
        "single",
        "alternating",
        "alternate",
        "seated",
        "standing",
        "lying",
        "kneeling",
        "sumo",
        "romanian",
        "stiff",
        "conventional",
        "front",
        "back",
        "side",
        "lateral",
        "rear",
        "overhead",
        "behind",
        "preacher",
        "hammer",
        "concentration",
        "spider",
        "zottman",
        "bulgarian",
        "split",
        "goblet",
        "hack",
        "jump",
        "box",
        "deficit",
        "pause",
        "paused",
        "negative",
        "scapular",
        "weighted",
        "assisted",
        "smith",
        "band",
        "banded",
        "floor",
        "hanging",
        "walking",
        "upright",
        "bent",
        "chest",
        "supported",
        "pullover",
        "thruster",
        "push",
        "hip",
    }
)


def tokens(value: str) -> list[str]:
    """Lowercase, expand synonyms, drop punctuation, stop words and noise."""

    text = (value or "").casefold()
    text = re.sub(r"[()\[\]]", " ", text)
    for pattern, replacement in _SYNONYMS:
        text = re.sub(pattern, replacement, text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    out: list[str] = []
    for token in text.split():
        if token in _STOP or token in _NOISE:
            continue
        if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
            token = token[:-1]
        out.append(token)
    return out


def normalize_name(value: str) -> str:
    return " ".join(tokens(value))


def similarity(ours: str, theirs: str) -> float:
    """Score in [0, 1]. No partial-name boost: a subset is not a match."""

    left = tokens(ours)
    right = tokens(theirs)
    # Free-weight words are checked exactly by equipment_compatible, so they
    # do not count here ("Barbell Romanian Deadlift" == "Romanian Deadlift"
    # only when the candidate's equipment is a barbell). Cable and machine
    # stay: both fit our "machine" type but are different movements.
    left = [t for t in left if t not in _FREE_WEIGHT_WORDS] or left
    right = [t for t in right if t not in _FREE_WEIGHT_WORDS] or right
    if not left or not right:
        return 0.0
    if sorted(left) == sorted(right):
        return 1.0
    ordered = SequenceMatcher(None, " ".join(left), " ".join(right)).ratio()
    bag = SequenceMatcher(None, " ".join(sorted(left)), " ".join(sorted(right))).ratio()
    return max(ordered, bag)


def variant_conflicts(ours: str, theirs: str) -> set[str]:
    """Variant words present on one side only."""

    left = set(tokens(ours))
    right = set(tokens(theirs))
    return (left ^ right) & VARIANT_TOKENS


# --- muscles -----------------------------------------------------------------

_ALL_MUSCLES = {m.value for m in Muscle}

# Source muscle label (normalised) -> our muscle codes it can stand for.
MUSCLE_MAP: dict[str, frozenset[str]] = {
    # shared / Free Exercise DB
    "chest": frozenset({Muscle.CHEST}),
    "shoulders": frozenset({Muscle.SHOULDERS}),
    "biceps": frozenset({Muscle.BICEPS}),
    "triceps": frozenset({Muscle.TRICEPS}),
    "forearms": frozenset({Muscle.FOREARMS}),
    "abdominals": frozenset({Muscle.CORE}),
    "quadriceps": frozenset({Muscle.QUADRICEPS}),
    "hamstrings": frozenset({Muscle.HAMSTRINGS}),
    "glutes": frozenset({Muscle.GLUTES}),
    "calves": frozenset({Muscle.CALVES}),
    "lats": frozenset({Muscle.BACK}),
    "middle back": frozenset({Muscle.BACK}),
    "lower back": frozenset({Muscle.BACK}),
    # Shrugs are filed under shoulders in our catalog, back in others.
    "traps": frozenset({Muscle.BACK, Muscle.SHOULDERS}),
    "abductors": frozenset({Muscle.GLUTES}),
    # namnq/workout-free-videos
    "quads": frozenset({Muscle.QUADRICEPS}),
    "forearm": frozenset({Muscle.FOREARMS}),
    "upperback": frozenset({Muscle.BACK}),
    "lowerback": frozenset({Muscle.BACK}),
    "abs": frozenset({Muscle.CORE}),
    "obliques": frozenset({Muscle.CORE}),
    # wger (name and name_en)
    "biceps brachii": frozenset({Muscle.BICEPS}),
    "brachialis": frozenset({Muscle.BICEPS}),
    "anterior deltoid": frozenset({Muscle.SHOULDERS}),
    "pectoralis major": frozenset({Muscle.CHEST}),
    "triceps brachii": frozenset({Muscle.TRICEPS}),
    "rectus abdominis": frozenset({Muscle.CORE}),
    "obliquus externus abdominis": frozenset({Muscle.CORE}),
    "gastrocnemius": frozenset({Muscle.CALVES}),
    "soleus": frozenset({Muscle.CALVES}),
    "gluteus maximus": frozenset({Muscle.GLUTES}),
    "quadriceps femoris": frozenset({Muscle.QUADRICEPS}),
    "biceps femoris": frozenset({Muscle.HAMSTRINGS}),
    "latissimus dorsi": frozenset({Muscle.BACK}),
    "trapezius": frozenset({Muscle.BACK, Muscle.SHOULDERS}),
    "lat": frozenset({Muscle.BACK}),
}


def map_muscles(labels: Iterable[str]) -> set[str]:
    out: set[str] = set()
    for label in labels:
        key = re.sub(r"[^a-z ]+", "", (label or "").casefold()).strip()
        key = re.sub(r"\s+", " ", key)
        if key in _ALL_MUSCLES:
            out.add(key)
            continue
        out |= set(MUSCLE_MAP.get(key, frozenset()))
    return out


def muscle_compatible(our_muscle: str, candidate_muscles: set[str]) -> bool:
    if our_muscle == Muscle.FULL_BODY:
        # Only a candidate whose primary muscles span several groups.
        return len(candidate_muscles) >= 2
    return our_muscle in candidate_muscles


# --- equipment ---------------------------------------------------------------

_LOADED = {"barbell", "ez bar", "dumbbell", "kettlebell", "machine", "cable", "plate"}

_EQUIPMENT_ALIASES = {
    "kettlebells": "kettlebell",
    "dumbbells": "dumbbell",
    "e z curl bar": "ez bar",
    "ezbar": "ez bar",
    "sz bar": "ez bar",
    "body only": "bodyweight",
    "none": "bodyweight",
    "none bodyweight exercise": "bodyweight",
    "bodyweight exercise": "bodyweight",
    "cable machine": "cable",
    "pullupbar": "pull up bar",
    "dipbars": "dip bars",
    "smith machine": "machine",
    "leg press": "machine",
}


def normalize_equipment(label: str | None) -> str:
    raw = (label or "").strip()
    # camelCase from namnq -> spaced words
    raw = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", raw)
    text = re.sub(r"[^a-z0-9]+", " ", raw.casefold()).strip()
    if not text:
        return "bodyweight"
    return _EQUIPMENT_ALIASES.get(
        text, _EQUIPMENT_ALIASES.get(text.replace(" ", ""), text)
    )


def _names_equipment(names: Iterable[str]) -> set[str]:
    found: set[str] = set()
    for name in names:
        words = set(tokens(name))
        if "dumbbell" in words:
            found.add("dumbbell")
        if "barbell" in words or "ez" in words:
            found.add("barbell")
        if "kettlebell" in words:
            found.add("kettlebell")
        if "cable" in words:
            found.add("cable")
        if "machine" in words or "smith" in words:
            found.add("machine")
    return found


def equipment_compatible(
    our_equipment: str,
    candidate_equipment: Iterable[str],
    candidate_names: Iterable[str] = (),
) -> bool:
    labels = {normalize_equipment(item) for item in candidate_equipment} or {
        "bodyweight"
    }
    loaded = labels & _LOADED
    loaded |= _names_equipment(candidate_names)
    if "ez bar" in loaded:
        loaded = (loaded - {"ez bar"}) | {"barbell"}

    if our_equipment == EquipmentType.BARBELL:
        return loaded == {"barbell"}
    if our_equipment == EquipmentType.DUMBBELL:
        return loaded == {"dumbbell"}
    if our_equipment == EquipmentType.KETTLEBELL:
        return loaded == {"kettlebell"}
    if our_equipment == EquipmentType.MACHINE:
        return bool(loaded) and loaded <= {"machine", "cable"}
    if our_equipment == EquipmentType.BODYWEIGHT:
        return not loaded
    if our_equipment == EquipmentType.PLATE:
        return loaded == {"plate"}
    if our_equipment == EquipmentType.CARDIO:
        return loaded <= {"machine"} and bool(labels & {"machine", "cardio", "other"})
    if our_equipment == EquipmentType.OTHER:
        return not (loaded & {"barbell", "dumbbell", "kettlebell"})
    return False


# --- evaluation --------------------------------------------------------------


@dataclass
class Evaluation:
    score: float
    matched_name: str
    reasons: list[str] = field(default_factory=list)

    @property
    def accepted(self) -> bool:
        return not self.reasons


def evaluate(
    *,
    our_name: str,
    our_slug: str,
    our_muscle: str,
    our_equipment: str,
    names: Iterable[str],
    muscles: set[str],
    equipment: Iterable[str],
) -> Evaluation:
    """Score one candidate against one exercise and list every failed rule."""

    names = [name for name in names if name]
    best_score = 0.0
    best_name = ""
    for name in names:
        score = max(similarity(our_name, name), similarity(our_slug, name))
        if score > best_score:
            best_score, best_name = score, name

    reasons: list[str] = []
    if best_score < AUTO_THRESHOLD:
        reasons.append(f"similarity {best_score:.2f} < {AUTO_THRESHOLD}")
    conflicts = variant_conflicts(our_name, best_name) if best_name else set()
    if conflicts:
        reasons.append("variant differs: " + ", ".join(sorted(conflicts)))
    if not muscle_compatible(our_muscle, muscles):
        shown = ", ".join(sorted(muscles)) or "unknown"
        reasons.append(f"muscle {shown} != {our_muscle}")
    if not equipment_compatible(our_equipment, equipment, [best_name]):
        shown = ", ".join(sorted({normalize_equipment(e) for e in equipment}))
        reasons.append(
            f"equipment {shown or 'bodyweight'} incompatible with {our_equipment}"
        )
    return Evaluation(score=best_score, matched_name=best_name, reasons=reasons)
