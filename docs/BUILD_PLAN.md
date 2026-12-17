# Stet build plan

Dec 17, 2026 · Rob Schuetz

Stet is a private, single-user web app that teaches 1,773 vocabulary words and schedules each one for review just before it is likely to be forgotten. It runs in Docker with the same stack and look as Line2Gain. The word data is already extracted and ready to load.

## Name and repository

The name is the proofreader’s mark for “let it stand”, which suits words that stay put.

- **Local folder:** `~/projects/stet`, a git repository on branch `main`
- **Remote:** `Rob-Schuetz/stet` on GitHub, kept private
- **Commits:** Rob makes every commit and push

## Decisions

These are settled, so the build can start.

| Topic | Decision | What it means for the build |
| --- | --- | --- |
| Adding vocabulary | Rob types the word and Claude fills in everything else | The app never suggests or generates words. Claude writes the meanings, synonyms and example for a word Rob gives it |
| How Claude is used | Through Rob’s $20 Claude plan, with the Opus model | Run the official Claude Code program with a token from `claude setup-token`. Never use an API key |
| Daily pace through the existing decks | 10, which introduces every word in about 6 months | A setting, so the pace can change at any time |
| Words without an example sentence (764) | Generate one example sentence for each | Written once during the build, saved in the repo and labeled as generated |
| Main skill | Both: understand a word on sight and produce it from its meaning | Question types cover both directions |
| Who uses it | One learner, no login | No accounts or profiles for now |
| Where it runs | In Docker on Rob’s Mac, reachable from other devices on home Wi-Fi | The README explains how to open it from a phone or iPad |

## Word data

All 1,793 cards from the 36 Quizlet decks are extracted, and every deck’s count matches Quizlet’s. Twenty words appear in two decks, which leaves 1,773 unique words.

| Deck family | Cards | Example sentences | Synonyms |
| --- | --- | --- | --- |
| New Words I–XVI | 783 | None | Most |
| Magoosh GRE Flashcards, Basic and Advanced I–VII | 703 | All | Most |
| Magoosh Common Words 1–6 | 307 | Nearly all | Most |

The seed pack is in `backend/seed_data/` and holds everything the build needs:

- `vocabulary_terms.csv`: the keepsake file, one row per original card. It includes the untouched source text.
- `terms.json`: the file the app loads, one entry per unique word. Duplicates are merged and multiple meanings are split out.
- `extract_terms.py` and `build_seed.py`: the scripts that made both files, so the result can be reproduced.

Rules for the build:

- Load `terms.json`. Do not parse the PDFs again.
- At Rob’s request, `definitions.json` holds a standardized version of every meaning, written to the same rules as words added in the app. It replaces the original meanings wherever Rob hasn’t edited them. 23 repeated meanings were merged and 110 common ones added, so the app has 1,949 meanings.
- 30 words had a typo, stray text or a misplaced sentence in the original cards. `corrections.json` fixes them as they load and in an existing database, only where the text is unchanged. `terms.json` stays as it is.
- Twelve cards had garbled or run-together text and were corrected by hand in `build_seed.py`. Six more had a missing or garbled part of speech filled in.
- Some words have more than one sense. Show every sense in feedback, but quiz one sense at a time.
- Keep the repository private. The Magoosh definitions and sentences are someone else’s writing.

### Example sentences to generate

764 words have no example sentence. The building agent writes one for each during the build, so the running app needs no AI service for them.

- Save them in `backend/seed_data/generated_examples.json`, keyed by term and sense. Leave `terms.json` unchanged.
- Write 12 to 25 words per sentence. The meaning should be clear from context, and the word or a close form must appear once.
- Use the sense given in the deck and the same part of speech. Do not restate the definition.
- Label them “generated” in the app, and let Rob edit or replace any of them.

### Words Rob adds later

The Words screen has a quick add form that asks only for the word. Claude fills in the meanings, parts of speech, synonyms and an example sentence, all labeled as written by Claude and open to edits. Rob can also fill in the form by hand, which is the fallback when Claude is not connected or the plan’s limit is reached. Added words go into a deck called “My words” and to the front of the new-word queue.

- When the word already exists, say so and suggest skipping it. “Add anyway” overrides: the word moves to the front of the new-word queue and Claude adds any common meaning it lacks. A word already being studied keeps its schedule.
- Never suggest or generate words.
- If Claude does not recognize a word, save nothing and offer the correct spelling if there is one.
- If a word has no sentence, the definition is shown alone when he types it.

## How it teaches

The home screen has one main button, **Today’s review**. The app picks the words and the question type, and questions get harder as a word gets stronger.

Three findings drive this design:

- A review of ten study techniques rated self-testing and spaced practice as the two most useful ([Dunlosky et al., 2013](https://scholars.duke.edu/publication/954654)).
- Question format mattered little in three of four experiments. In the fourth, mixing typed and multiple-choice answers beat multiple choice alone ([Smith and Karpicke, 2014](https://learninglab.psych.purdue.edu/downloads/2014/2014_Smith_Karpicke_Memory.pdf)).
- The same paper concludes that showing the correct answer is probably needed to stop wrong choices from sticking.

### Study modes

| Mode | What you do | When it appears | Words it can cover |
| --- | --- | --- | --- |
| Multiple choice | Pick the meaning of a word, or the word for a meaning, from 4 options | New and weak words | 1,773 |
| Type the word | Read the definition and type the word. For all but strong words, the example sentence with the word blanked out is shown under the definition | Medium and strong words | 1,773 |
| Matching | Pair n words with their meanings (4 to 10 pairs, default 6) | Warm-up and free practice | 1,773 |
| Synonym pick | Choose the closest synonyms, two per option where the word has two | Strong words, for variety | 1,733, leaving out synonyms that give the word away |

Matching is for warm-up only. Each pair you solve makes the rest easier, so a correct match is weak evidence that you know the word.

At Rob’s request, the definition always shows when he types a word, so fill in the sentence is part of “Type the word” and not a mode of its own.

### Question rules

- **Wrong options:** use the same part of speech. Prefer words you have confused before, then words from the same deck. Never offer a synonym of the answer.
- **Typed answers:** ignore case and accents. One typo in a word of 6 or more letters counts as correct but is graded Hard.
- **Near misses:** if you type a listed synonym, say so and allow another try without penalty.
- **Sentence blanks:** accept the form used in the sentence or the base word. For example, accept “thrifty” for “thriftily”.
- **Leaks:** hide the answer word and its close forms when they appear in a definition. At least 29 definitions need this.
- **Feedback:** after every answer, show the word, all senses, synonyms and the example sentence. Missed words return later in the same session.
- **Override:** an “I was right” button corrects a bad grade.

### Scheduling

Use FSRS through the MIT-licensed `fsrs` Python package (6.3.4 checked). On about 10,000 Anki collections, FSRS-6 predicted recall better than the older SM-2 method for [99.6% of users](https://expertium.github.io/Benchmark.html). That comparison comes from the FSRS community, and SM-2 was not designed to make such predictions.

- One schedule per word, with a 90% recall target that you can change in settings.
- Wrong = Again. Correct with a hint or typo = Hard. Correct = Good. Never assign Easy automatically.
- Question type follows the word’s stability: under 7 days is multiple choice, 7 to 30 days is sentence or typed, and over 30 days is mostly typed. These cutoffs are starting guesses, so keep them in config.
- Free practice and matching never push a due date later. A miss there brings the word back tomorrow.
- On the Study screen, new and due words count as in the daily review. Words not yet due are practice. It does not use up the daily cap.
- The Study screen picks words never answered first, at random, then the ones answered longest ago.
- Only the first answer to a word each study day changes its schedule. Later answers that day are logged as practice.
- A word marked “know it” starts with an assumed stability of 14 days. If it fails its first check, it starts over as a new word.
- When more words are due than the cap allows, the ones due longest come first.
- After missed days, cap the session at 100 answers, spread the backlog out and pause new words.

**Expected workload:** at 10 new words a day, a simulation gives about 55 answers a day in the first month and about 120 a day near month six. It falls to about 40 a day by the end of the first year. At 20 new words a day, the peak is about 195. The simulation uses default FSRS settings and assumes you already know half the new words, so treat these as rough.

### Starting point

You studied these decks years ago, so some words will still be familiar. A **quick sort** shows 50 words at a time, and you mark each one “know it” or “learn it”. Known words get a typed check within the first two weeks, so a wrong guess shows up early.

## Architecture

Copy Line2Gain’s structure: one app container with the front end and back end, and one PostgreSQL container beside it.

```
Browser (Mac, phone or iPad)
   |
   |  http://localhost:8090, or the Mac's Wi-Fi address
   v
stet-app container
   nginx :8080 -- serves the built React front end
      |           passes /api/ to the back end
      v
   FastAPI :8001 -- picks words, grades answers, schedules reviews
   |
   v
stet-postgres container -- words, schedules, every answer
   ^  (filled from backend/seed_data/terms.json at first start)
   |
stet-backup container -- a tested backup every day, in backups/daily
```

### What to reuse from Line2Gain

- **Docker:** the two-stage `Dockerfile`, `nginx.conf`, `start.sh`, health checks and named database volume.
- **Front end:** React 19, TypeScript, Vite, Tailwind 4, TanStack Query, React Router and lucide icons.
- **Styling:** the color variables in `frontend/src/index.css`, dark mode, the accent picker, and the `Card`, `Button` and `Pill` components.
- **Layout:** `backend/app/{routers,db,seeding,tests}` and `frontend/src/{pages,components,lib}`.

### What to change

- **Ports:** publish the app on 8090, set by an environment variable. Line2Gain already uses 8080 and 5432. Listen on all network interfaces so phones and tablets on home Wi-Fi can connect. Do not publish the database port.
- **Pydantic:** use version 2. Line2Gain is held on version 1 by its football data library, which this app does not need.
- **Text size:** Line2Gain’s base text is 12px, which suits dense tables. Study screens need a 16px base and a word at 32px or larger.
- **Phone layout:** design study screens for a phone first. Every action also needs a keyboard shortcut.
- **Names:** rename every `l2g` prefix, including browser storage keys, containers and the volume.
- **Look:** use original branding, and do not copy Quizlet’s name, logo or screens.

### Screens

1. **Today:** words due, new words, streak and the review button.
2. **Study:** one question at a time, then feedback.
3. **Study:** type a number of words, from the whole list or one deck, and study them in the same mode as the daily review. Built after phase 2 at Rob’s request. Phase 3 adds the choice of mode and matching.
4. **Words:** search and filter, quick add, edit a word, export to CSV.
5. **Progress:** words by strength, recall rate, upcoming workload and the words you miss most.

## Data model and API

The review log is the one table that cannot be rebuilt, so it is append-only and included in every backup.

| Table | Holds |
| --- | --- |
| `deck` | Name, source link |
| `term` | Word, notes, your own edits and whether it is suspended |
| `sense` | Term, order, part of speech, definition, synonyms, antonyms, examples (each marked original, generated or added by Rob) |
| `term_deck` | Which decks a word came from, with the original card number |
| `schedule` | One row per term: FSRS state, stability, difficulty, due time, last review |
| `review_log` | Term, sense, mode, prompt, answer given, correct, rating, response time, whether it changed the schedule |
| `settings` | New words per day, recall target, session cap, pairs per match |

- Store times in UTC, which the `fsrs` package requires. Work out “today” in America/Los_Angeles, with the day rolling over at 4 a.m.
- Seeding is safe to run again. It must never overwrite edits, schedules or the review log.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/today` | Counts and streak |
| `POST /api/sessions` | Start a review or practice session and return its questions |
| `POST /api/answers` | Grade an answer, log it and return feedback |
| `POST /api/answers/{id}/override` | Correct a grade and recompute the schedule |
| `POST /api/triage` | Save quick sort choices |
| `GET`, `POST`, `PATCH /api/terms` | Search, add and edit words |
| `GET /api/stats` | Progress screen data |
| `GET /api/backups` | Date of the last backup, and whether one is overdue |
| `GET /api/export.csv` | All words with their current strength |
| `GET /api/health` | Container health check |

Grading happens on the back end. Questions sent to the browser must not include the answer.

## Build order

Build in four phases. The app is usable for daily study after phase 2. Finish and check each phase before starting the next.

1. **Foundation**
   - Docker setup, database, seed loader, Words screen with quick add, and CSV export.
   - Done when `docker compose up --build` on a clean machine shows 1,773 words from 36 decks, a second seed run changes nothing, and the app opens from a phone on the same Wi-Fi.
2. **Daily review**
   - FSRS scheduling, quick sort, multiple choice, typed answers, feedback, override and the Today screen.
   - Done when a full session works by keyboard and on a phone, and schedules survive a restart.
3. **More modes**
   - The 764 generated sentences, fill in the sentence, matching with n pairs, synonym pick and a choice of mode on the Study screen.
   - Done when matching works at 4, 6 and 10 pairs, and practice never pushes a due date later.
4. **Progress and upkeep**
   - Progress screen, workload forecast, a daily database backup and a tested restore.
   - Done when a backup restores into an empty database with the same review count.

### Tests that must pass

- The seed loads 1,793 source cards, 1,773 terms and 1,862 senses, which become 1,949 standardized meanings.
- No multiple-choice question offers two right answers, checked across every term.
- Every seeded word has an example sentence after phase 3, and each generated sentence contains its word.
- No prompt contains its own answer, checked across every term and mode.
- Typed grading handles case, accents, typos, synonyms and word forms.
- Missing a week of study never creates a session over the cap.
- A review at 11 p.m. Pacific counts for that day.

### Left out of the first version

Accounts, a phone app, audio, suggested or generated words, tuning FSRS to your history, and social features. Saving every answer now makes the tuning possible later.

### Instructions for the building agent

- Work in `~/projects/stet`. The git repository, README, this plan and the seed pack are already there.
- Read `~/projects/Line2Gain` for patterns, but do not change it. Do not mention it in the README or the app.
- Leave every commit and push to Rob. Stop at the end of each phase with a summary and a suggested commit message.
- Keep the README current with setup, home Wi-Fi access, backup and restore steps.
- Ask before adding any paid service or outside API.
