# pwork

The app is called **pwork** ("your paperwork, done"), always in small letters. The repo, folder and containers are called `agent-pwork`.

Reads an old policy and its renewal, finds what changed, and drafts an email to the insurer.
Plan, phases and progress: `PLAN.md`.

## Always keep `explain/` up to date
`explain/` holds private notes on how the project works. It is in `.gitignore`: never commit it.

**Every time you change the project, update `explain/` in the same turn, before you finish.**
- Update the note for the part you changed: the flow, which part talks to which, and the reason for the choice.
- Add an entry at the top of `explain/changes.md`: what changed, why, and what we learned.
- For a new part, add a new numbered note and list it in `explain/README.md`. Update "Where we are" there too.
- Remove anything that is no longer true. If the folder is missing, create it again from the code.

How to write these notes:
- Only the important information, in simple and clear words. No jargon. If a technical word is needed, explain it in one line.
- Show flows as plain text diagrams, and use one concrete example (the motor policy MH-4471).
- Use short code snippets from the real code where they help.
- Link to a good page for each topic worth learning. Open the link first to check that it works.

## How we work
- Go step by step through `PLAN.md`. Do only the steps asked for, then stop.
- For each step: build it, run it, commit and push, and tick the phase in `PLAN.md` when it is done.
- Python does the maths and the checks. AI only reads papers and writes text.
- Nothing is ever sent without the approval of the user.

## Secrets
- The Sarvam key is in `.env`. Never read, print or commit it. Run with `uv run --env-file .env ...`.
- All sample papers are made up. Never add real papers. `uploads/` is in `.gitignore`.

## Commands
- `docker compose up -d --wait --build`: the whole app in containers, at http://127.0.0.1:3000. `docker compose down` stops it. Never add `-v`: it deletes the data
- `docker compose up -d --wait db redis mail`, then `uv run alembic upgrade head`: only the helpers, for working on the code. Do not run the containers `api`, `worker` and `web` at the same time
- `uv run pytest`: all tests, free. The database must be running
- `uv run --env-file .env uvicorn app.main:app --reload`: the API, at http://127.0.0.1:8000/docs
- `uv run --env-file .env celery -A app.jobs worker --pool threads --concurrency 4 --beat`: the worker and its timer. It does not reload: restart it after a code change. `FOLLOW_UP_MINUTES=1` in front makes reminders come fast
- `uv run python -m scripts.reply "..."`: play the insurer. The test inbox is at http://127.0.0.1:8025
- `npm --prefix web install`, then `npm --prefix web run dev`: the web app, at http://127.0.0.1:3000. The API and the worker must be running
- `npm --prefix web run build`: checks the types and builds the web app. Stop `dev` first
- `uv run --env-file .env check samples/motor_old.pdf samples/motor_new.pdf`: the full flow, about ₹2
- `uv run --env-file .env python -m scripts.score`: all scores in one table, about ₹1. Add `--details` to see every question. Run it after a change of a prompt, a check or the search
- `docker compose -f docker-compose.langfuse.yml up -d --wait`: Langfuse, at http://localhost:3001. It shows every run. Optional, about 2 GB of memory
- GitHub runs the tests on every push: `gh run list`

## Gotchas
- A fixed JSON shape (`response_format`) turns off the thinking of Sarvam 105B. For answers use `ask_model_to_think` in `app/llm.py`.
- The agent (`app/agent.py`): keep only simple values in `State`. The three steps that pause contain only `interrupt(...)`. What happens next is saved from outside with `update_state(..., as_node=...)`.
- Never use a paper that is not `safe`. An approval counts only for the exact draft version.
- LangGraph makes its own tables in the `agent` schema. Alembic does not touch them.
- Fake replies in tests are not enough. After changing a prompt or a check, run real drafts and read them.
- Tables change only through Alembic: edit `app/models.py`, run `uv run alembic revision --autogenerate -m "..."`, read the new file, then upgrade.
- The database uses port 5433. Port 5432 belongs to another project on this computer: do not touch its container.
- The public server may spend ₹150 a day and ₹500 in total at Sarvam (`BUDGET` in `server/docker-compose.yml`). A fifth is kept for the sample papers. A new expensive call needs its price in `app/limits.py`, with `use(...)` or `pay(...)` right before it.
- On the public server the two sample papers of the web app come from `app/samples.json`. After a change of them, or of what we read from a paper, run `uv run python -m scripts.save_samples`.
- A guest is a user without an email. A guest may use only the two sample papers, and keeps them after making an account (`/guest` and `/register` in `app/main.py`).
- The landing page (`web/components/landing/`, `web/app/landing.css`) tells the way of one letter. It has its own colours, named at the top of `landing.css`, and its own font (Anek). Its class names must not be used in `globals.css`. The pictures in `web/public/screens/` are photos of the app: take new ones when those screens change.
- The web app does not advertise Sarvam or the hackathon: that belongs in the README. In the footer, link only to things that exist.
- The landing page shows real results of the sample papers: numbers and email in `web/components/landing/`, texts and voices from `scripts/save_voices.py` (about ₹15). If a result changes, change them too. The picture for shared links is `web/app/opengraph-image.png`, a photo of the first screen.
- A new API function needs `owner: Owner`, or `owner: Spender` when it uses AI, so the daily limits in `app/limits.py` count it. `tests/test_accounts.py` tries every address without a login.
- Never show the output of `docker compose config` or `docker inspect`: it contains the Sarvam key. Use `config --quiet`.
- `.dockerignore` lists what may go into the image. A new folder that the app needs must be added there and in `Dockerfile`.
- The address of the API is written into the web build (`API_URL` in `web/Dockerfile`).
- A job holds only a task number. Save everything in PostgreSQL before you call the queue, and give the row lock back first.
- Emails go out only through `send_email(approval_id)` in `app/actions.py`. Never give a tool free text or an address.
- Emails go only to Mailpit. "Send once" asks Mailpit whether it already has the email, so a real mail service needs its own way (Phase 9).
- At home there is no HTTPS, so everything must stay on 127.0.0.1. The public server gets its own settings from `server/docker-compose.yml`: HTTPS, S3, limits and its own database password. The web app passes `/api/*` on to the API.
- `server/aws.yml`: never change `ImageId` or `UserData` after the first deploy. AWS may replace the machine, and its database would be gone.
- The web app only shows and sends. Keep every rule and check in Python.
- Changing the shape of `State` breaks tasks that are paused. Finish them first, or read both shapes.
- Colours only through the names at the top of `web/app/globals.css`, each with a light and a dark value. Never write a colour in a component.
- Movement in the web app needs a reason. Write only the start of a `@keyframes`, so the page is complete when movement is off.
- The screens have no automatic tests: after a change, try them in the browser, in light and dark, also at phone width.
- Sarvam 105B allows 60 requests a minute. One run of `scripts.score` uses about 50, so wait a minute before the next one.
- The readings of the sample papers are saved in `samples/*.json`. A change of `app/policy.py` or of a sample paper means reading again, about ₹1.50 per page. Sarvam gives only ₹100 for free.
- A new model call needs `monitor.call(...)` around it, or its cost is missing in Langfuse. In a new thread, use `copy_context().run`.
- After improving something with the score, check it with new questions too.
- Open, save and delete papers only through `app/storage.py`: on the public server they live in S3.
- Every query on papers or chunks must filter by owner (`user_id`).
