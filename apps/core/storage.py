"""Storage backends."""

from __future__ import annotations

from functools import cached_property

from django.conf import settings
from django.core.files.storage import FileSystemStorage


class PrivateMediaStorage(FileSystemStorage):
    """Progress photos live outside MEDIA_URL and have no public URL."""

    @cached_property
    def base_location(self):
        return str(settings.PRIVATE_MEDIA_ROOT)

    @cached_property
    def base_url(self):
        return None
