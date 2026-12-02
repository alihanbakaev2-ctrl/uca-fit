"""Weight choices and the plate calculator for the Naryn gym floor.

Every list is read from GymEquipment and PlateInventory so a manager can
change the floor without a code change.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from django.utils.translation import gettext as _

from gym.models import GymEquipment, PlateInventory

_CENT = Decimal("0.01")
_KIND_TO_EXERCISE = {
    "bar": "barbell",
    "dumbbell": "dumbbell",
    "kettlebell": "kettlebell",
    "machine": "machine",
    "leg_press": "machine",
    "cardio": "cardio",
    "plate": "plate",
    "pullup": "bodyweight",
    "bench": "bodyweight",
}


@dataclass
class LoadedSet:
    weight: Decimal
    reps: int
    bar_weight_kg: Decimal | None
    plates: list[dict]
    load_kind: str
    load_notice: str
    duration_seconds: int | None
    distance_km: Decimal | None
    incline: Decimal | None


def gym_catalog() -> dict:
    return {
        "equipment": list(GymEquipment.objects.filter(is_available=True)),
        "plates": list(PlateInventory.objects.filter(count__gt=0)),
    }


def equipment_filter_choices() -> list[tuple[str, str]]:
    """Exercise-library chips for equipment this gym actually has."""

    from exercises.models import EquipmentType

    present = set(
        GymEquipment.objects.filter(is_available=True).values_list(
            "equipment_type",
            flat=True,
        )
    )
    if not present:
        present = set(_KIND_TO_EXERCISE)
    labels = dict(EquipmentType.choices)
    codes: list[str] = []
    for kind in sorted(present):
        code = _KIND_TO_EXERCISE.get(kind)
        if code and code in labels and code not in codes:
            codes.append(code)
    order = [choice for choice, _label in EquipmentType.choices]
    codes.sort(key=lambda code: order.index(code) if code in order else 99)
    return [(code, labels[code]) for code in codes]


def exercise_type_for_gear(selected: list[str], equipment: list[GymEquipment]) -> str:
    """Map a custom-exercise selection to an equipment_type code."""

    by_id = {str(item.pk): item for item in equipment}
    kinds = []
    special = set()
    for value in selected:
        if value in {"bodyweight", "other"}:
            special.add(value)
            continue
        item = by_id.get(str(value))
        if item is not None:
            kinds.append(item.equipment_type)
    for kind in (
        "bar",
        "dumbbell",
        "kettlebell",
        "leg_press",
        "machine",
        "cardio",
        "plate",
    ):
        if kind in kinds:
            return _KIND_TO_EXERCISE[kind]
    if "pullup" in kinds or "bench" in kinds or "bodyweight" in special:
        return "bodyweight"
    if "other" in special:
        return "other"
    return "bodyweight"


def profile_for(exercise, catalog: dict | None = None) -> dict:
    catalog = catalog or gym_catalog()
    linked = list(exercise.equipment.all()) if exercise.pk else []
    mode = _mode(exercise, linked)
    plates = _plate_rows(catalog["plates"])
    bars = _bars(catalog["equipment"])
    if mode == "dumbbell":
        light = any(item.equipment_type == "kettlebell" for item in linked)
        return {
            "mode": mode,
            "step": "0",
            "options": _dumbbell_options(catalog, light=light),
            "light": light,
        }
    if mode == "kettlebell":
        return {
            "mode": mode,
            "step": "0",
            "options": _weight_options(catalog, "kettlebell", _("kg kettlebell")),
        }
    if mode == "barbell":
        return {
            "mode": mode,
            "step": "2.5",
            "bars": bars,
            "plates": plates,
            "max_added_kg": _money(_paired_mass(catalog["plates"])),
        }
    if mode == "leg_press":
        sled = _sled(linked, catalog["equipment"])
        return {
            "mode": mode,
            "step": "2.5",
            "plates": plates,
            "sled_kg": None if sled is None else _money(sled),
            "max_added_kg": _money(_paired_mass(catalog["plates"])),
        }
    if mode == "machine":
        return {"mode": mode, "step": "5", "options": _stack_options(linked, catalog)}
    if mode == "plate":
        return {"mode": mode, "step": "0", "options": _plate_choices(catalog["plates"])}
    if mode == "cardio":
        return {"mode": mode, "step": "0"}
    return {"mode": "bodyweight", "step": "2.5"}


def resolve_load(exercise, payload: dict, catalog: dict | None = None) -> LoadedSet:
    catalog = catalog or gym_catalog()
    profile = profile_for(exercise, catalog)
    mode = profile["mode"]
    reps = _int(payload.get("reps"), default=0)
    if mode == "cardio":
        if reps < 0 or reps > 500:
            raise ValueError("reps")
        return LoadedSet(
            weight=Decimal("0"),
            reps=reps,
            bar_weight_kg=None,
            plates=[],
            load_kind="cardio",
            load_notice="",
            duration_seconds=_duration(payload.get("duration")),
            distance_km=_optional_decimal(payload.get("distance")),
            incline=_optional_decimal(payload.get("incline")),
        )
    if reps < 1 or reps > 500:
        raise ValueError("reps")
    if mode == "barbell":
        return _resolve_barbell(payload, profile, reps)
    if mode == "leg_press":
        return _resolve_leg_press(payload, profile, reps)
    if mode in {"dumbbell", "kettlebell", "machine", "plate"}:
        return _resolve_choice(payload, profile, reps, mode)
    added = _decimal(payload.get("weight"), default=Decimal("0"))
    if added < 0:
        raise ValueError("weight")
    return LoadedSet(
        weight=added,
        reps=reps,
        bar_weight_kg=None,
        plates=[],
        load_kind="bodyweight",
        load_notice="",
        duration_seconds=None,
        distance_km=None,
        incline=None,
    )


def plates_for_total(
    target: Decimal, bar: Decimal, inventory: list[PlateInventory]
) -> dict:
    """Plates per side for one bar. Impossible targets snap to the nearest pair load."""

    ways = _reachable(_per_side(inventory))
    return _snap(target, bar, ways, kind="barbell")


def _resolve_barbell(payload, profile, reps: int) -> LoadedSet:
    target = _decimal(payload.get("weight"), default=Decimal("0"))
    if target < 0:
        raise ValueError("weight")
    bars = profile.get("bars") or []
    plates = profile.get("plates") or []
    bar = _chosen_bar(payload.get("bar"), bars)
    if not bars or not plates or bar is None:
        return LoadedSet(
            weight=target,
            reps=reps,
            bar_weight_kg=bar,
            plates=[],
            load_kind="barbell",
            load_notice="",
            duration_seconds=None,
            distance_km=None,
            incline=None,
        )
    ways = _reachable(
        [(Decimal(row["weight"]), int(row["per_side"])) for row in plates]
    )
    snapped = _snap(target, bar, ways, kind="barbell")
    return LoadedSet(
        weight=snapped["total"],
        reps=reps,
        bar_weight_kg=bar,
        plates=snapped["plates"],
        load_kind="barbell",
        load_notice=snapped["notice"],
        duration_seconds=None,
        distance_km=None,
        incline=None,
    )


def _resolve_leg_press(payload, profile, reps: int) -> LoadedSet:
    sled = profile.get("sled_kg")
    sled_weight = None if sled in {None, ""} else Decimal(str(sled))
    per_side_raw = payload.get("per_side")
    if per_side_raw not in {None, ""}:
        side = _decimal(per_side_raw, default=Decimal("0"))
        target = side * 2
    else:
        target = _decimal(payload.get("weight"), default=Decimal("0"))
        if sled_weight is not None and target >= sled_weight:
            target = target - sled_weight
    if target < 0:
        raise ValueError("weight")
    plates = profile.get("plates") or []
    notice = ""
    assigned: list[dict] = []
    plate_mass = target
    if plates:
        ways = _reachable(
            [(Decimal(row["weight"]), int(row["per_side"])) for row in plates]
        )
        snapped = _snap(target, Decimal("0"), ways, kind="plates")
        plate_mass = snapped["total"]
        assigned = snapped["plates"]
        notice = snapped["notice"]
    if sled_weight is None:
        extra = _("Sled weight not included.")
        notice = f"{notice} {extra}".strip()
        total = plate_mass
    else:
        total = plate_mass + sled_weight
    return LoadedSet(
        weight=total.quantize(_CENT),
        reps=reps,
        bar_weight_kg=None,
        plates=assigned,
        load_kind="leg_press",
        load_notice=notice,
        duration_seconds=None,
        distance_km=None,
        incline=None,
    )


def _resolve_choice(payload, profile, reps: int, mode: str) -> LoadedSet:
    options = profile.get("options") or []
    raw = _decimal(payload.get("weight"), default=Decimal("0"))
    if raw < 0:
        raise ValueError("weight")
    if not options:
        return LoadedSet(
            weight=raw,
            reps=reps,
            bar_weight_kg=None,
            plates=[],
            load_kind=mode,
            load_notice="",
            duration_seconds=None,
            distance_km=None,
            incline=None,
        )
    chosen, notice = _nearest_option(raw, options)
    return LoadedSet(
        weight=chosen,
        reps=reps,
        bar_weight_kg=None,
        plates=[],
        load_kind=str(payload.get("load_kind") or mode),
        load_notice=notice,
        duration_seconds=None,
        distance_km=None,
        incline=None,
    )


def _nearest_option(raw: Decimal, options: list[dict]) -> tuple[Decimal, str]:
    best = None
    best_distance = None
    for option in options:
        weight = Decimal(str(option["value"]))
        distance = abs(weight - raw)
        if best is None or distance < best_distance:
            best = weight
            best_distance = distance
    assert best is not None
    if best == raw:
        return best, ""
    return best, _("Nearest available weight is %(weight)s kg.") % {
        "weight": _money(best)
    }


def _snap(target: Decimal, bar: Decimal, ways: dict, *, kind: str) -> dict:
    if target < bar:
        target = bar
    side = (target - bar) / 2
    if not ways:
        return {
            "total": bar.quantize(_CENT),
            "plates": [],
            "notice": "",
            "snapped": False,
        }
    best_side = None
    best_distance = None
    for candidate in ways:
        distance = abs(candidate - side)
        if (
            best_side is None
            or distance < best_distance
            or (distance == best_distance and candidate < best_side)
        ):
            best_side = candidate
            best_distance = distance
    total = (bar + (best_side or Decimal("0")) * 2).quantize(_CENT)
    plates = [
        {"weight": _money(weight), "count": count}
        for weight, count in ways.get(best_side or Decimal("0"), [])
    ]
    snapped = total != target.quantize(_CENT)
    if kind == "plates":
        notice = (
            _("Nearest loadable plate total is %(weight)s kg.")
            % {"weight": _money(total)}
            if snapped
            else ""
        )
    else:
        notice = (
            _("Nearest loadable weight is %(weight)s kg.") % {"weight": _money(total)}
            if snapped
            else ""
        )
    return {"total": total, "plates": plates, "notice": notice, "snapped": snapped}


def _reachable(
    per_side: list[tuple[Decimal, int]],
) -> dict[Decimal, list[tuple[Decimal, int]]]:
    ways: dict[Decimal, list[tuple[Decimal, int]]] = {Decimal("0"): []}
    for weight, limit in per_side:
        current = list(ways.items())
        for base, used in current:
            for count in range(1, limit + 1):
                total = (base + weight * count).quantize(_CENT)
                if total not in ways:
                    ways[total] = [*used, (weight, count)]
    return ways


def _per_side(inventory: list[PlateInventory]) -> list[tuple[Decimal, int]]:
    rows = []
    for item in inventory:
        pairs = int(item.count) // 2
        if pairs:
            rows.append((Decimal(item.weight_kg), pairs))
    rows.sort(key=lambda row: row[0], reverse=True)
    return rows


def _paired_mass(inventory: list[PlateInventory]) -> Decimal:
    total = Decimal("0")
    for weight, pairs in _per_side(inventory):
        total += weight * pairs * 2
    return total


def _plate_rows(inventory: list[PlateInventory]) -> list[dict]:
    return [
        {"weight": _money(weight), "per_side": pairs}
        for weight, pairs in _per_side(inventory)
    ]


def _bars(equipment: list[GymEquipment]) -> list[dict]:
    rows = []
    for item in equipment:
        if item.equipment_type != "bar":
            continue
        weight = _config_weight(item)
        if weight is None:
            continue
        rows.append(
            {"weight": _money(weight), "label": f"{item.name} · {_money(weight)} kg"}
        )
    rows.sort(key=lambda row: Decimal(row["weight"]))
    return rows


def _dumbbell_options(catalog: dict, *, light: bool) -> list[dict]:
    options = _weight_options(catalog, "dumbbell", _("kg per dumbbell"))
    if not light:
        return options
    extra = []
    for item in catalog["equipment"]:
        if item.equipment_type != "kettlebell":
            continue
        weight = _config_weight(item)
        if weight == Decimal("8"):
            extra.append(
                {
                    "value": _money(weight),
                    "label": _("8 kg kettlebell"),
                    "kind": "kettlebell",
                }
            )
    extra.extend(_plate_choices(catalog["plates"]))
    return options + extra


def _weight_options(catalog: dict, kind: str, suffix) -> list[dict]:
    options = []
    for item in catalog["equipment"]:
        if item.equipment_type != kind:
            continue
        weight = _config_weight(item)
        if weight is None:
            continue
        options.append(
            {
                "value": _money(weight),
                "label": f"{_money(weight)} {suffix}",
                "kind": kind,
            }
        )
    options.sort(key=lambda row: Decimal(row["value"]))
    return options


def _plate_choices(inventory: list[PlateInventory]) -> list[dict]:
    options = []
    for item in inventory:
        if int(item.count) < 1:
            continue
        weight = Decimal(item.weight_kg)
        options.append(
            {
                "value": _money(weight),
                "label": _("%(weight)s kg plate") % {"weight": _money(weight)},
                "kind": "plate",
            }
        )
    options.sort(key=lambda row: Decimal(row["value"]))
    return options


def _stack_options(linked: list[GymEquipment], catalog: dict) -> list[dict]:
    machine = next((item for item in linked if _has_stack(item)), None)
    if machine is None:
        machine = next(
            (item for item in catalog["equipment"] if _has_stack(item)), None
        )
    if machine is None:
        start, stop, step = Decimal("5"), Decimal("90"), Decimal("5")
    else:
        config = machine.config or {}
        start = Decimal(str(config.get("stack_min_kg", 5)))
        stop = Decimal(str(config.get("stack_max_kg", 90)))
        step = Decimal(str(config.get("step_kg", 5)))
    options = []
    cursor = start
    while cursor <= stop:
        options.append(
            {
                "value": _money(cursor),
                "label": f"{_money(cursor)} kg",
                "kind": "machine",
            }
        )
        cursor += step
    return options


def _sled(linked: list[GymEquipment], equipment: list[GymEquipment]) -> Decimal | None:
    candidates = [item for item in linked if item.equipment_type == "leg_press"]
    if not candidates:
        candidates = [item for item in equipment if item.equipment_type == "leg_press"]
    if not candidates:
        return None
    raw = (candidates[0].config or {}).get("sled_weight_kg")
    if raw in {None, ""}:
        return None
    return Decimal(str(raw))


def _has_stack(item: GymEquipment) -> bool:
    return "stack_min_kg" in (item.config or {})


def _mode(exercise, linked: list[GymEquipment]) -> str:
    if exercise.equipment_type == "cardio" or exercise.category == "cardio":
        return "cardio"
    kinds = {item.equipment_type for item in linked}
    if "leg_press" in kinds:
        return "leg_press"
    # Light-load moves are stored as plate work and linked to the 8 kg
    # kettlebell. They still use the dumbbell list, plus those lighter choices.
    if exercise.equipment_type == "plate" and "kettlebell" in kinds:
        return "dumbbell"
    return exercise.equipment_type or "bodyweight"


def _config_weight(item: GymEquipment) -> Decimal | None:
    raw = (item.config or {}).get("weight_kg")
    if raw in {None, ""}:
        return None
    return Decimal(str(raw))


def _chosen_bar(raw, bars: list[dict]) -> Decimal | None:
    if raw not in {None, ""}:
        return _decimal(raw, default=Decimal("0"))
    if not bars:
        return None
    for bar in bars:
        if Decimal(bar["weight"]) == Decimal("20"):
            return Decimal("20")
    return Decimal(bars[-1]["weight"])


def _duration(raw) -> int | None:
    if raw in {None, ""}:
        return None
    minutes = _decimal(raw, default=Decimal("0"))
    if minutes < 0:
        raise ValueError("duration")
    return int((minutes * 60).quantize(Decimal("1")))


def _optional_decimal(raw) -> Decimal | None:
    if raw in {None, ""}:
        return None
    value = _decimal(raw, default=Decimal("0"))
    if value < 0:
        raise ValueError("weight")
    return value


def _decimal(raw, *, default: Decimal) -> Decimal:
    if raw in {None, ""}:
        return default
    return Decimal(str(raw).replace(",", ".")).quantize(_CENT)


def _int(raw, *, default: int) -> int:
    if raw in {None, ""}:
        return default
    return int(raw)


def _money(value: Decimal) -> str:
    text = format(value.quantize(_CENT), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text
