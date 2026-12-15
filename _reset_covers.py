"""Clear reference covers and video-seeded stills that leaked as cover fallbacks."""

import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
import django

django.setup()

from exercises.models import Exercise

cleared_covers = 0
cleared_stills = 0
for exercise in Exercise.objects.all():
    changed = []
    if exercise.cover and exercise.cover_is_reference:
        exercise.cover.delete(save=False)
        exercise.cover = ""
        exercise.cover_source = ""
        exercise.cover_license = ""
        exercise.cover_author = ""
        exercise.cover_origin_url = ""
        exercise.cover_is_reference = False
        changed.extend(
            [
                "cover",
                "cover_source",
                "cover_license",
                "cover_author",
                "cover_origin_url",
                "cover_is_reference",
            ]
        )
        cleared_covers += 1
    # Drop auto video frames so wrong equipment stills are not used as cover_url.
    if exercise.thumbnail:
        exercise.thumbnail.delete(save=False)
        exercise.thumbnail = ""
        changed.append("thumbnail")
        cleared_stills += 1
    if exercise.image:
        exercise.image.delete(save=False)
        exercise.image = ""
        changed.append("image")
        cleared_stills += 1
    if changed:
        exercise.save(update_fields=changed)

print("cleared_covers", cleared_covers)
print("cleared_stills_fields", cleared_stills)
