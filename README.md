# Stet

A private vocabulary trainer that runs on your own computer. Stet quizzes you on each word just before you are likely to forget it.

*Stet* is the proofreader's mark for "let it stand".

> **Status:** the first version is complete. All four phases are built.

## What works now

- **Daily review:** the words that are due plus a few new ones, with a question type that gets harder as a word gets stronger
- **Study:** pick a number and study that many words from your whole list, or from one deck, with a mix of question types or just one
- **Matching:** pair words with their meanings, 4 to 10 at a time
- **Example sentences:** every word has one. The 764 words that came without one got a sentence written by Claude, labeled "generated"
- **Quick sort:** mark the words you already know, 50 at a time
- **Words:** search and filter 1,773 words, with meanings, synonyms and example sentences
- **Quick add:** type a word and Claude fills in the rest, or fill it in yourself
- **Editing:** change any word, or suspend it to leave it out of reviews
- **Export:** download every word as a CSV file
- **Progress:** words by strength, how often you remember them, the next 30 days of work, and the words you miss most
- **Daily backups:** made automatically, and each one is test-restored before it's kept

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

Your words live in a Docker volume called `stet_pgdata` and survive restarts and rebuilds. `docker compose down -v` deletes them, so make a [backup](#backup-and-restore) first.

To use another port, copy `.env.example` to `.env` and change `STET_PORT`.

## Opening it on a phone or iPad

1. Connect the device to the same Wi-Fi as your Mac.
2. Find your Mac's name by running `scutil --get LocalHostName`.
3. On the device, open `http://YOUR-MAC-NAME.local:8090`.

If that doesn't load, run `ipconfig getifaddr en0` and use the address it prints, such as `http://192.168.1.20:8090`. That address can change, while the name stays the same. If macOS asks whether to allow incoming connections for Docker, allow them.

The Mac must be awake. There is no login, so anyone on your Wi-Fi can open the app, edit words and use your Claude plan to add them.

## How daily review works

| A word's strength | What you're asked |
| --- | --- |
| New | Pick its meaning from four |
| Weak: likely to be remembered for under 7 days | Pick its meaning, or pick the word for a meaning |
| Medium: 7 to 30 days | Read the meaning and type the word. An example sentence with the word blanked out helps |
| Strong: over 30 days | Mostly typing from the meaning alone, sometimes picking its meaning or its synonyms |

- **Schedule:** [FSRS](https://github.com/open-spaced-repetition/py-fsrs) picks each word's next review for when you're 90% likely to still remember it. A wrong answer brings the word back soon. A hint, a typo or another form of the word counts as hard, so it comes back sooner than a clean answer.
- **One answer a day counts:** your first answer to a word each day sets its schedule. Missed words come back in the same session for practice.
- **Study screen:** study as many words as you like, whenever you like. Words you haven't studied come first, then the ones you saw longest ago, so in time it covers every word. New and due words count just as in the daily review. For a word that isn't due yet, a right answer leaves its schedule alone and a miss brings it back the next day.
- **Days start at 4 a.m. Pacific,** so studying past midnight counts for the day before.
- **Daily limit:** at most 100 words a day in the daily review. Words from the Study screen don't count toward it. If more are due, the ones that have waited longest come first, the rest wait, and new words pause until you catch up.
- **Matching** is a warm-up, because each pair you solve makes the rest easier. It never starts a new word or moves a review later. A miss on a word you're studying brings it back the next day.
- **Near misses:** if you type a synonym, you get another try without penalty.
- **"I was right"** corrects a grade and redoes the schedule.
- **Quick sort:** a word you mark as known gets one typed check within two weeks. If you miss it, it starts over as a new word.

New words come in the order of the original decks, after any you added yourself. Change the number of new words a day, the daily limit and the 90% target under **Settings**.

## The Progress screen

- **Your words:** how many are strong, medium and weak. "Lasts 30 days" means that after 30 days you'd still have a 90% chance of remembering it.
- **Recall:** how often you remembered a word when it came back for review in the last 30 days. Your first answer to a word doesn't count, and neither does practice.
- **The next 30 days:** an estimate. It plays out each day with the same rules as the daily review, and assumes you study every day. Use it to see what a change to **New words a day** would do.
- **Words you miss most:** up to 10 words you got wrong on two or more days.

## Letting Claude fill in words

When you add a word, Stet runs the official Claude Code program inside its container. It sends Claude the word, and Claude returns its meanings, parts of speech, synonyms and an example sentence for each. Everything Claude writes is labeled, and you can edit it.

It signs in with your own Claude plan (Pro or higher), so each word counts against your plan's normal usage limits. It never uses an API key.

1. Install [Claude Code](https://code.claude.com/docs/en/setup) on your Mac if you don't have it.
2. Run `claude setup-token` and approve it in the browser. It prints a token that lasts a year.
3. Run `cp .env.example .env`, then paste the token after `CLAUDE_CODE_OAUTH_TOKEN=` in `.env`.
4. Run `docker compose up -d`.

Treat the token like a password. Git ignores `.env`, so the token won't be committed.

If you add a word you already have, Stet suggests skipping it. **Add anyway** puts it first in line as a new word and has Claude add any common meaning it's missing.

If you reach your plan's limit, adding a word shows Claude's message and you can fill it in yourself. To make sure you never pay more than the plan, keep usage credits turned off in Claude under **Settings > Usage**.

`STET_CLAUDE_MODEL` is `opus`, which always means the latest Opus model.

## Keyboard shortcuts

| Where | Key | Action |
| --- | --- | --- |
| Today | `S` | Start the review |
| Study | `Enter` | Start |
| Review | `1` to `4` | Pick an option |
| Review | `0`, or `⌘ Enter` when typing | I don't know |
| Review | `?` | Hint, when typing |
| Review | `Enter` | Check, or continue |
| Review | `R` | I was right |
| Matching | `1` to `9`, `0` | Pick a word |
| Matching | `A` to `J` | Pick a meaning |
| Quick sort | `↑` `↓` `Space` | Move and tick |
| Words | `/` | Search |
| Words | `N` | Add a word |
| Words | `↑` `↓` | Open the previous or next word |
| Words | `E` | Edit the open word |
| Any form | `⌘ Enter` | Save |
| Words | `Esc` | Close or cancel |

## Backup and restore

Stet makes a backup every day it runs, soon after 4 a.m. Pacific or when your Mac next wakes up. Each one holds everything: words, edits, schedules and every answer. Stet restores it into an empty database and counts your answers before keeping it.

Backups are in `backups/daily/`, one file a day. Stet keeps the last 30 days, and the first backup of each month for good. **Settings** shows the date of the last one, and the Today screen warns you if your answers go without a backup for more than a day.

These files are on the same disk as the app, and Git ignores them. Time Machine copies them if it covers this folder. Otherwise, copy one somewhere else now and then.

**Restore** a backup with its file name:

```bash
scripts/restore.sh backups/daily/stet-2026-12-18.dump
```

It shows what the backup and the app each hold, and asks before replacing anything. What the app held is saved to `backups/` first, so you can undo a restore. A damaged file changes nothing.

To move to a new computer, start Stet there, copy a backup over and restore it the same way.

**Back up right now**, such as before `docker compose down -v`:

```bash
docker compose exec -T db pg_dump -U stet -d stet -Fc > "backups/stet-$(date +%F).dump"
```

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
                        stet-backup container: the daily backup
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
| `generated_examples.json` | The generated example sentences, by word and meaning |
| `corrections.json` | Typos in the original cards and their fixes |
| `definitions.json` | The standardized meanings the app uses in place of the ones on the cards |
| `near_words.json` | Pairs of words too close in meaning to appear as options in the same question |
| `build_near_words.py` | Makes `near_words.json` from [WordNet](https://wordnet.princeton.edu) (its license is in `WORDNET_LICENSE.txt`) |
| `extract_terms.py` | Turns the printed deck PDFs into `all_terms_raw.csv` |
| `build_seed.py` | Turns `all_terms_raw.csv` into the two files above |

Every start adds any words that are missing from the database. It never changes a word that is already there, so your edits are safe. There are three exceptions, each applied once: a generated example sentence for a meaning that has none, the typo fixes in `corrections.json`, and the meanings in `definitions.json`. None of them touches text you've changed, and if you undo one, it stays undone.

### Standardized definitions

The original cards were written by several people. Claude rewrote every meaning to the rules it follows for words you add: one plain, precise phrase that doesn't use the word itself, and up to five real synonyms. It corrected wrong definitions and parts of speech, merged repeated meanings, and added common meanings that were missing, which are labeled "written by Claude". The originals are still in `terms.json` and `vocabulary_terms.csv`.

To rebuild the word files:

```bash
cd backend/seed_data
python build_seed.py all_terms_raw.csv vocabulary_terms.csv terms.json
```

Some definitions and example sentences were written by others, so keep this repository private.

## Documents

- [Build plan](docs/BUILD_PLAN.md)
- [Prompt for the building agent](docs/BUILD_PROMPT.md)
