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

## Exercise demos

`python manage.py build_demo_library` picks one demo per official exercise and never a wrong one. It is a dry run by default and writes `reports/demo_library_plan.csv` (one row per exercise) and `reports/demo_library_review.csv` (near misses for a person to check). Add `--apply` to download and save.

Priority, first match wins:

1. A video a manager uploaded. Never replaced.
2. An exact-match CC0 clip from [namnq/workout-free-videos](https://github.com/namnq/workout-free-videos) (jsDelivr, with GitHub raw as a mirror). Checksums are verified.
3. An exact-match [wger](https://wger.de/en/software/api) video (`/api/v2/video/`), with licence, author and source URL kept. `--wger-stream` links it instead of downloading it.
4. An exact-match start/end photo pair from [Free Exercise DB](https://github.com/yuhonas/free-exercise-db) (Unlicense), shown as a slow crossfade labelled "Photo demo".
5. Two or more wger images of the same exercise, shown the same way.
6. Nothing: the page shows the cover and steps. There is no muscle-group fallback.

A candidate is accepted only when the normalised name similarity is at least 0.92, no variant word (incline, sumo, single-leg and so on) appears on one side only, the primary muscle maps to ours, and the equipment is compatible. Anything weaker goes to the review report. To approve a near miss, copy its `approve_with` value into `apps/exercises/demos/overrides.json`; the same file can block a source or a candidate, or force no demo. `--only SLUG` runs one exercise and `--skip STEP` leaves a source out. With `--apply`, the run stops if a source fails to load, so a network error cannot downgrade demos.

`seed_exercise_videos` is kept as an alias for `build_demo_library --apply`.

### YouTube demos

Every catalogue exercise also has a short, hand-picked YouTube demo in `apps/exercises/demos/youtube_demos.json` (slug → video id, title, channel, length). Most clips are 10–30 seconds from PureGym, MuscleWiki and Rogue Fitness; cardio machines use roughly one-minute walkthroughs. The detail page embeds it from `youtube-nocookie.com`, muted, looping and without controls, and the catalogue uses the video's frame (`i.ytimg.com`) as the cover when there is no manager cover.

What shows on the page, first match wins: a video a manager uploaded, then the YouTube demo, then pipeline clips and photo demos. Covers: a manager cover, then the YouTube frame, then reference photos.

Migration `0005` and `import_exercises` (for new rows) fill `youtube_id` from the JSON. `python manage.py seed_youtube_demos` fills exercises that have none; `--overwrite` resets every one to the file and `--only SLUG` limits it. Managers can paste an id or any YouTube link into the exercise form, or clear it.

## Tests

```bash
pytest
```

Tests use `config.settings.test` and SQLite.
