#!/usr/bin/env python
"""Run administrative tasks for UCA Fit."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import environ


def main() -> None:
    base_dir = Path(__file__).resolve().parent
    environ.Env.read_env(base_dir / ".env")
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Activate the virtual environment and "
            "install requirements/dev.txt."
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
