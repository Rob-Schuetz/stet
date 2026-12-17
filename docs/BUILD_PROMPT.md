# Prompt for the building agent

Open the agent in `~/projects/stet` and paste everything below the line.

---

Build Stet, a vocabulary trainer, in this repository (`~/projects/stet`).

Read `docs/BUILD_PLAN.md` in full before you write any code. It is the source of truth for scope, study modes, scheduling, data model, API, screens and tests. If something is missing or contradicts itself, ask me. Do not guess on anything that affects stored data.

Use `~/projects/Line2Gain` as a read-only reference for the Docker setup, project layout and styling. Do not change anything there. Do not mention it in the README, the code comments or the app.

Build one phase at a time, starting with phase 1. At the end of each phase:

1. Run the tests and go through the phase's "Done when" checks.
2. Tell me what works, what you could not check, and any change from the plan.
3. Suggest a commit message, then stop and wait for me. I make every commit and push.

Rules that are easy to miss:

- Load words from `backend/seed_data/terms.json`. Expect 1,773 terms, 1,862 senses, 1,793 source cards and 36 decks.
- Running the seed again must never overwrite my edits, schedules or review history.
- Never suggest or generate new vocabulary. I add words myself.
- Do generate example sentences for the 764 words without one, in phase 3. Write them yourself, save them in `backend/seed_data/generated_examples.json`, and label them as generated in the app.
- Publish the app on port 8090 and make it reachable from other devices on my home Wi-Fi. Do not publish the database port.
- Ask before adding a paid service or an outside API.
- Update the README as you go: setup, opening it on a phone, backup and restore.

Start by summarizing the phase 1 plan in a few lines, with any questions. Then build it.
