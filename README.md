# Stet

A private vocabulary trainer that runs on your own computer. Stet quizzes you on each word just before you are likely to forget it.

*Stet* is the proofreader's mark for "let it stand".

> **Status:** phase 1 of 4 is built. You can browse, search, add, edit and export words. Daily review comes in phase 2.

## What works now

- **Words:** search and filter 1,773 words, with meanings, synonyms and example sentences
- **Quick add:** type a word and Claude fills in the rest, or fill it in yourself
- **Editing:** change any word, or suspend it to leave it out of reviews
- **Export:** download every word as a CSV file

## What comes next

- **Daily review:** picks the words that are due and adds a few new ones
- **Several question types:** multiple choice, fill in the sentence, type the word, matching and synonyms
- **Spaced repetition:** schedules every word with the FSRS algorithm
- **Progress:** strength, recall rate and upcoming workload

## Running it

You need Docker with Compose v2. From this folder:

```bash
docker compose up --build -d
```

Open <http://localhost:8090>. The first start loads the words, which takes a few seconds.

| To do this | Run |
| --- | --- |
| Stop the app | `docker compose stop` |
| Start it again | `docker compose start` |
| Update after a code change | `docker compose up --build -d` |
| See what the app is doing | `docker compose logs -f app` |

Your words live in a Docker volume called `stet_pgdata` and survive restarts and rebuilds. `docker compose down -v` deletes them, so make a backup first.

To use another port, copy `.env.example` to `.env` and change `STET_PORT`.

## Opening it on a phone or iPad

1. Connect the device to the same Wi-Fi as your Mac.
2. Find your Mac's name by running `scutil --get LocalHostName`.
3. On the device, open `http://YOUR-MAC-NAME.local:8090`.

If that doesn't load, run `ipconfig getifaddr en0` and use the address it prints, such as `http://192.168.1.20:8090`. That address can change, while the name stays the same. If macOS asks whether to allow incoming connections for Docker, allow them.

The Mac must be awake. There is no login, so anyone on your Wi-Fi can open the app, edit words and use your Claude plan to add them.

## Letting Claude fill in words

When you add a word, Stet runs the official Claude Code program inside its container. It sends Claude the word, and Claude returns its meanings, parts of speech, synonyms and an example sentence for each. Everything Claude writes is labeled, and you can edit it.

It signs in with your own Claude plan (Pro or higher), so each word counts against your plan's normal usage limits. It never uses an API key.

1. Install [Claude Code](https://code.claude.com/docs/en/setup) on your Mac if you don't have it.
2. Run `claude setup-token` and approve it in the browser. It prints a token that lasts a year.
3. Run `cp .env.example .env`, then paste the token after `CLAUDE_CODE_OAUTH_TOKEN=` in `.env`.
4. Run `docker compose up -d`.

Treat the token like a password. Git ignores `.env`, so the token won't be committed.

If you reach your plan's limit, adding a word shows Claude's message and you can fill it in yourself. To make sure you never pay more than the plan, keep usage credits turned off in Claude under **Settings > Usage**.

`STET_CLAUDE_MODEL` is `opus`, which always means the latest Opus model.

## Keyboard shortcuts

| Key | Action |
| --- | --- |
| `/` | Search |
| `N` | Add a word |
| `↑` `↓` | Open the previous or next word |
| `E` | Edit the open word |
| `⌘ Enter` | Save |
| `Esc` | Close or cancel |

## Backup and restore

**Back up** everything, including your edits, to a file in `backups/`:

```bash
mkdir -p backups
docker compose exec -T db pg_dump -U stet -d stet -Fc > "backups/stet-$(date +%F).dump"
```

Git ignores `backups/`, so copy the file somewhere else as well.

**Restore** a backup. This replaces everything in the app with what the file holds:

```bash
docker compose stop app
docker compose up -d --wait db
docker compose exec -T db pg_restore -U stet -d stet --clean --if-exists --single-transaction < backups/stet-2026-12-17.dump
docker compose up -d
```

The same steps work on a new computer.

## Stack

| Part | Built with |
| --- | --- |
| Front end | React, TypeScript, Vite, Tailwind CSS |
| Back end | Python, FastAPI |
| Database | PostgreSQL |
| Packaging | Docker Compose |

```
Browser -> port 8090 -> stet-app container
                          nginx: the front end
                          FastAPI: the API, under /api
                        stet-postgres container: the database
```

## Tests

```bash
docker compose exec -w /app/backend app pytest
```

The tests use a separate database called `stet_test`. They never touch your words or your Claude plan.

## Word data

`backend/seed_data/` holds 1,793 flashcards from 36 decks, which come to 1,773 unique words.

| File | What it is |
| --- | --- |
| `vocabulary_terms.csv` | One row per original card, easy to open in a spreadsheet |
| `terms.json` | One entry per unique word, which the app loads |
| `all_terms_raw.csv` | Text as extracted from the printed decks |
| `extract_terms.py` | Turns the printed deck PDFs into `all_terms_raw.csv` |
| `build_seed.py` | Turns `all_terms_raw.csv` into the two files above |

Every start adds any words that are missing from the database. It never changes a word that is already there, so your edits are safe.

To rebuild the word files:

```bash
cd backend/seed_data
python build_seed.py all_terms_raw.csv vocabulary_terms.csv terms.json
```

Some definitions and example sentences were written by others, so keep this repository private.

## Documents

- [Build plan](docs/BUILD_PLAN.md)
- [Prompt for the building agent](docs/BUILD_PROMPT.md)
