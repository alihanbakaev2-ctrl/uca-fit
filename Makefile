.PHONY: run migrate makemigrations test seed css messages lint format collectstatic

ifeq ($(OS),Windows_NT)
  PYTHON ?= .venv/Scripts/python.exe
  TAILWIND ?= tools/tailwindcss.exe
else
  PYTHON ?= .venv/bin/python
  TAILWIND ?= tools/tailwindcss
endif

MANAGE := $(PYTHON) manage.py

run:
	$(MANAGE) runserver

migrate:
	$(MANAGE) migrate

makemigrations:
	$(MANAGE) makemigrations

test:
	$(PYTHON) -m pytest

seed:
	$(MANAGE) seed_data

css:
	$(TAILWIND) -i static/src/input.css -o static/css/app.css --minify

messages:
	$(PYTHON) scripts/compile_messages.py

lint:
	$(PYTHON) -m ruff check .
	$(PYTHON) -m black --check .

format:
	$(PYTHON) -m ruff check --fix .
	$(PYTHON) -m black .

collectstatic:
	$(MANAGE) collectstatic --noinput
