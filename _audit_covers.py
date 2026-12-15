import csv
import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
import django

django.setup()

from exercises.covers.matching import equipment_compatible, normalize_equipment_label
from exercises.models import Exercise

rows = list(csv.DictReader(open("reports/cover_candidates.csv", encoding="utf-8")))
chosen = [r for r in rows if r.get("chosen", "").strip().lower() == "yes"]
print("chosen", len(chosen))
print("--- barbell/dumbbell chosen ---")
for r in chosen:
    if r["our_equipment"] not in ("barbell", "dumbbell", "kettlebell"):
        continue
    cand_n = normalize_equipment_label(r["candidate_equipment"])
    ok = equipment_compatible(r["our_equipment"], r["candidate_equipment"])
    name_hint = r["candidate_name"].casefold()
    name_db = "dumbbell" in name_hint or " db " in f" {name_hint} "
    name_bb = "barbell" in name_hint or name_hint.startswith("bb ")
    conflict = False
    if r["our_equipment"] == "barbell" and (cand_n == "dumbbell" or name_db):
        conflict = True
    if r["our_equipment"] == "dumbbell" and (cand_n == "barbell" or (name_bb and not name_db)):
        conflict = True
    mark = "CONFLICT" if conflict or not ok else "ok"
    print(
        f"{mark:8} {r['exercise']:40} our={r['our_equipment']:10} "
        f"cand_eq={r['candidate_equipment']!r:20} name={r['candidate_name']}"
    )

print("--- DB covers with name/equipment mismatch ---")
for ex in Exercise.objects.exclude(cover="").filter(cover_is_reference=True):
    # find chosen row
    match = next((r for r in chosen if r["exercise"] == ex.slug), None)
    if not match:
        print("no csv", ex.slug, ex.equipment_type, ex.cover_source)
        continue
