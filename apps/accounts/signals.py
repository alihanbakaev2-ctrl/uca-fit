"""Create a profile for every new user."""

from __future__ import annotations

from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Profile, User


@receiver(post_save, sender=User)
def create_profile(sender, instance: User, created: bool, raw: bool = False, **kwargs):
    if raw or not created:
        return
    Profile.objects.get_or_create(user=instance)
