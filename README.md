# UCA Fit

Mobile-first gym companion for students and staff at the University of Central Asia. This repository is the project scaffold: apps, settings, the app shell, and placeholder tabs. Workout logging and the exercise catalog are not built yet.

## Stack

- Python 3.12+ and Django 5.2
- PostgreSQL in deployment, SQLite locally through `DATABASE_URL`
- django-allauth (email login)
- HTMX, Alpine.js, and Chart.js, vendored for offline use
- Tailwind CSS 4 via the standalone CLI
- django-environ and WhiteNoise
- English only
- Installable PWA (`/manifest.webmanifest` and `/sw.js`)

## Layout

```
config/             project settings (base, dev, prod, test)
apps/               accounts, exercises, workouts, tracking, gym, achievements, core
templates/          shell, components, allauth overrides, PWA templates
static/             Tailwind source, built CSS, JavaScript, icons
```

The bottom tabs are Home, Exercises, Workouts, Progress, and Profile. Campus gyms and achievements are linked from Home and Profile.

## Setup

1. Create a virtual environment and install dependencies.

   ```bash
   python -m venv .venv
   source .venv/bin/activate          # Windows: .venv\Scripts\activate
   pip install -r requirements/dev.txt
   ```

2. Copy the environment file.

   ```bash
   cp .env.example .env               # Windows: copy .env.example .env
   ```

   `DATABASE_URL=sqlite:///db.sqlite3` is the local default. For PostgreSQL:

   ```
   DATABASE_URL=postgres://uca_fit:uca_fit@localhost:5432/uca_fit
   ```

3. Apply migrations.

   ```bash
   python manage.py migrate
   ```

4. Build CSS if you change templates or `static/src/input.css`. A compiled `static/css/app.css` is already in the repo.

   Download the [Tailwind standalone CLI](https://github.com/tailwindlabs/tailwindcss/releases) v4.3.5 as `tools/tailwindcss` (or `tools/tailwindcss.exe` on Windows), then:

   ```bash
   make css
   ```

   With Node.js installed, `npm install` and `npm run build:css` do the same thing.

5. Run the app.

   ```bash
   python manage.py runserver
   ```

Open http://127.0.0.1:8000/. The interface defaults to dark mode. The header button switches to light mode and stores the choice in `localStorage`.

## Make targets

| Target | Command |
| --- | --- |
| `make run` | development server |
| `make migrate` | apply migrations |
| `make makemigrations` | create migrations |
| `make test` | pytest |
| `make seed` | load the official catalog, programs, gym board, and demo staff |
| `make css` | rebuild Tailwind |
| `make messages` | compile gettext catalogs with `scripts/compile_messages.py` |
| `make lint` | ruff, then black `--check` |
| `make format` | ruff `--fix`, then black |
| `make collectstatic` | collect static files |

On Windows, GNU Make is required for the Makefile. The `python manage.py` commands above work without it. If the virtualenv is not on `PATH`, run `make PYTHON=.venv/Scripts/python.exe test`.

## Auth

Sign-in and sign-up are email based (`/accounts/login/` and `/accounts/signup/`). django-allauth generates a username behind the scenes. Set `ACCOUNT_EMAIL_VERIFICATION=mandatory` and a real SMTP backend before production. Development prints mail to the console.

Create an admin user with `python manage.py createsuperuser`.

## Progressive Web App

`/sw.js` precaches the home page, the active-workout page (`/workouts/active/`), and the CSS, JavaScript, icon, and vendor files. Other pages use a network-first strategy. Install UCA Fit from the browser once those responses are cached.

The active-workout document is a placeholder. When logging is added, take the CSRF token from the cookie. A cached copy of the HTML will go stale.

## Production

```bash
pip install -r requirements/prod.txt
export DJANGO_SETTINGS_MODULE=config.settings.prod
python manage.py collectstatic --noinput
gunicorn config.wsgi:application
```

Set `SECRET_KEY`, `ALLOWED_HOSTS`, `DATABASE_URL`, and `CSRF_TRUSTED_ORIGINS` in the environment. `config.settings.prod` refuses the example secret key and turns off debug. The process environment wins over `.env`.

## Exercise covers

`python manage.py find_covers` matches official exercises to images from Free Exercise DB and the wger API. It only writes `reports/cover_candidates.csv` and `reports/cover_unmatched.csv`. `--only SLUG` limits that dry run to one exercise. `python manage.py find_covers --apply reports/cover_candidates.csv` downloads and stores rows marked `chosen=yes`.

Sources, in order:

1. [Free Exercise DB](https://github.com/yuhonas/free-exercise-db) (Unlicense) — preferred; no attribution required.
2. [wger](https://wger.de/en/software/api) public API images under CC0, CC BY, or CC BY-SA — attribution required when the licence demands it.

These photos are temporary stand-ins. `/credits/` lists the reference covers that require attribution. Profile links to that page.

## Tests

```bash
pytest
```

Tests use `config.settings.test` and SQLite.
