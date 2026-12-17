# Stet

A private vocabulary trainer that runs on your own computer. Stet quizzes you on each word just before you are likely to forget it.

*Stet* is the proofreader's mark for "let it stand".

> **Status:** planned, not built yet. The word data and build plan are ready. The app code comes next.

## What it will do

- **Daily review:** picks the words that are due and adds a few new ones
- **Several question types:** multiple choice, fill in the sentence, type the word, matching and synonyms
- **Spaced repetition:** schedules every word with the FSRS algorithm
- **Your own words:** add words as you find them
- **Your data stays yours:** everything is stored locally and can be exported to CSV

## Stack

| Part | Built with |
| --- | --- |
| Front end | React, TypeScript, Vite, Tailwind CSS |
| Back end | Python, FastAPI |
| Database | PostgreSQL |
| Packaging | Docker Compose |

## Running it

Once phase 1 of the build plan is done, you will need Docker with Compose v2 and one command:

```bash
docker compose up --build
```

The app will be at <http://localhost:8090>, and at the same port on your computer's address for other devices on your home Wi-Fi. There is no login, so anyone on that network can open it.

## Word data

`backend/seed_data/` holds 1,793 flashcards from 36 decks, which come to 1,773 unique words.

| File | What it is |
| --- | --- |
| `vocabulary_terms.csv` | One row per original card, easy to open in a spreadsheet |
| `terms.json` | One entry per unique word, which the app loads |
| `all_terms_raw.csv` | Text as extracted from the printed decks |
| `extract_terms.py` | Turns the printed deck PDFs into `all_terms_raw.csv` |
| `build_seed.py` | Turns `all_terms_raw.csv` into the two files above |

To rebuild the word files:

```bash
cd backend/seed_data
python build_seed.py all_terms_raw.csv vocabulary_terms.csv terms.json
```

Some definitions and example sentences were written by others, so keep this repository private.

## Documents

- [Build plan](docs/BUILD_PLAN.md)
- [Prompt for the building agent](docs/BUILD_PROMPT.md)
