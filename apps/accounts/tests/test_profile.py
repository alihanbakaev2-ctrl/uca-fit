"""Profile rows are created with the user."""

from __future__ import annotations

import pytest

from accounts.models import Profile, User


@pytest.mark.django_db
def test_profile_is_created_with_the_user():
    user = User.objects.create_user("Ada@UCA.edu", password="password123")

    assert user.email == "ada@uca.edu"
    assert user.username == "ada"
    profile = user.profile
    assert isinstance(profile, Profile)
    assert profile.onboarding_completed is False

    user.save()
    assert Profile.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_username_suffix_when_the_local_part_is_taken():
    User.objects.create_user("ada@uca.edu", password="password123")
    second = User.objects.create_user("ada@other.edu", password="password123")

    assert second.username == "ada-2"
