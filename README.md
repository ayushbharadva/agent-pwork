# pwork: your paperwork, done

**Your insurance renewal arrives. Is it fair?** Upload the letter. The agent reads it, compares it with last year's policy, shows what changed, and writes the email to your insurer. Nothing is sent without your approval.

### [Try it: pwork.site](https://pwork.site)

No account and no renewal letter? Press **"Try it now"**. It opens a real run with two made-up papers.

**[Watch the demo, 2 minutes](https://pwork.site/demo.mp4)**: the problem, how pwork solves it, and a real run. With sound and captions.

[![The first screen of pwork. It says: Pay ₹9,200. Or ask why. Beside it, a renewal letter comes out of its envelope](web/app/opengraph-image.png)](https://pwork.site)

Built with [Sarvam AI](https://www.sarvam.ai) for the Sarvam Year-End Hackathon, track **Stop Procrastinating**: an agent that gets an everyday task done for you.

[![Tests](https://github.com/ayushbharadva/agent-pwork/actions/workflows/tests.yml/badge.svg)](https://github.com/ayushbharadva/agent-pwork/actions/workflows/tests.yml)

![Demo: choose a letter, check one fact, see what changed, read it in Hindi and Tamil, approve the email](docs/demo.gif)

One real run on the public link, from the letter to the sent email. Only the waiting is sped up.

## The problem

Most people renew without checking. In our example, the letter asks for **₹9,200**. Last year it was **₹7,800**, and a **20% no-claim discount** has silently disappeared. Finding that means digging out the old policy, comparing the two, and writing an email. So it gets put off until the policy ends.

![The agent shows that the premium went up by ₹1,400 and that the 20% discount is missing](docs/changes.png)

The agent does those three jobs. You check, and press one button.

## What it does

Yellow is your part. The agent does the rest.

```mermaid
flowchart TB
    A(["You upload the renewal letter"]) --> B["Reads it, and checks it for hidden orders to an AI"]
    B -- "trick found" --> X["Blocked"]
    B -- "safe" --> C["Finds last year's policy and compares the two"]
    C -- "not sure, or something is missing" --> Q(["You answer"])
    Q --> C
    C --> E["Writes the email"]
    E --> F{{"You decide"}}
    F -- "change" --> E
    F -- "approve" --> G["Sends it once"]
    G -- "no reply in 3 days: a reminder" --> E
    classDef you fill:#fdf0d8,stroke:#b7791f,color:#4a2f05
    classDef stop fill:#fce7e8,stroke:#a03846,color:#5c1a24
    class A,F,Q you
    class X stop
```

- **It takes a PDF or a photo**, and shows the page behind every number.
- **It sends the email once**, even if the server crashes in the middle.
- **You can also reject the email.** Then nothing is sent.
- **It explains the result in 10 Indian languages**, and reads it aloud: Hindi, Bengali, Gujarati, Kannada, Malayalam, Marathi, Odia, Punjabi, Tamil and Telugu.

![The result in Gujarati, with a button to listen to it](docs/language.png)

| It asks when it is not sure | You approve the exact email |
|---|---|
| ![The agent marks one fact and asks the user to check it](docs/check.png) | ![The finished email with the buttons approve, change and reject](docs/email.png) |

## How it uses Sarvam

| Sarvam product | Its job here | Code |
|---|---|---|
| **Document AI** | Turns the letter into five facts, each with a confidence and a page | [`app/reader.py`](app/reader.py) |
| **Sarvam 105B** | Writes the email, and answers questions about your papers | [`app/drafter.py`](app/drafter.py), [`app/answerer.py`](app/answerer.py) |
| **Sarvam Prism** | Gives the probability that a letter tries to trick the AI. Code applies the limit | [`app/safety.py`](app/safety.py) |
| **Token Factory** (EmbeddingGemma 2) | Finds the right old paper by meaning | [`app/embedder.py`](app/embedder.py) |
| **Sarvam Translate**, with Mayura as the spare | Tells you the result in your language. Code checks that no number changed | [`app/speaker.py`](app/speaker.py) |
| **Bulbul** | Reads it aloud | [`app/speaker.py`](app/speaker.py) |

**Python does the maths, not the AI.** A model can get a subtraction wrong. Code cannot. Code also checks every number in the email before you see it.

## Does it work? We measured it

40 made-up papers, real calls to Sarvam, 26 December 2026:

| What | Score |
|---|---|
| Facts read correctly | 168 of 170 |
| Mistakes the agent did not notice | **0** |
| Right old paper in the top 5 | 49 of 50 |
| Emails that say only what is in the papers | 25 of 26 |
| Trick letters blocked | 15 of 15 |
| Normal letters let through | 42 of 42 |
| Emails sent without approval | **0** of 27 tries |

We wrote these papers ourselves, so real letters can still surprise us. There are also 326 automatic tests, which run on every push.

## Run it yourself

You need [Docker](https://docs.docker.com/get-started/get-docker/) and a [Sarvam API key](https://indus.sarvam.ai/key-management).

**1. Get the code**

```bash
git clone https://github.com/ayushbharadva/agent-pwork.git
cd agent-pwork
```

**2. Put your key in a file called `.env`** (git ignores this file)

```bash
echo "SARVAM_API_KEY=your-key-here" > .env
```

**3. Start everything.** The first time takes a few minutes.

```bash
docker compose up -d --wait --build
```

**4. Open http://127.0.0.1:3000** and press "Try it now". For your own papers, create an account. Any email works, because it stays on your computer.

**5. Try the example**
- "Try it now" loads [`samples/motor_new.pdf`](samples/motor_new.pdf), the renewal letter. With an account you can also upload it.
- Check the marked fact, and press "This is right, go on".
- When it asks for last year's paper, press "Use the made-up one", or upload [`samples/motor_old.pdf`](samples/motor_old.pdf).
- Choose your language under "In your language", and press Listen.
- Read the email and approve it. It lands in a test inbox at http://127.0.0.1:8025. No real company gets anything.
- Then create an account and upload [`samples/motor_trick.pdf`](samples/motor_trick.pdf). It hides an order for the AI, and the agent blocks it.

One run costs about ₹2 to ₹3 of Sarvam credit. To stop the app, run `docker compose down`. Your data is kept.

## How it is built

```mermaid
flowchart LR
    U(["You"]) --> WEB["Web app<br/>Next.js"] --> API["API<br/>FastAPI"]
    API -- "adds a job" --> Q["Queue<br/>Redis, Celery"] --> W["Agent<br/>LangGraph"]
    W --> S["Sarvam AI<br/>Document AI, Prism, 105B<br/>Translate, Bulbul"]
    W <--> DB[("PostgreSQL<br/>+ pgvector")]
    API <--> DB
    API -- "your language" --> S
    W -- "only with an approval" --> M["Tool server<br/>MCP"] --> MAIL["Test inbox"]
```

- **The agent can wait for days.** Its state is saved in PostgreSQL, so it continues after a restart.
- **An approval counts for one exact version.** If you change one word, you approve again.
- **You see only your own papers.** Another person gets "not found".
- **The public link** runs on one small AWS machine in Mumbai, with HTTPS, and the papers are in S3. It takes 6 papers a day per person, with up to 2 pages each, and stops at a fixed AI budget. The sample papers keep working then: their reading is saved, and the comparison and the email are live. Please use made-up papers there: it is a demo. Its emails go to a test inbox, never to a real insurer.

The full plan, with every step and the reasons, is in [PLAN.md](PLAN.md).

<details>
<summary>Commands for developers</summary>

These need [uv](https://docs.astral.sh/uv/). The tests are free, because they use a pretend Sarvam.

```bash
docker compose up -d --wait db redis mail
uv run pytest
```

Compare two papers in the terminal (about ₹2):

```bash
uv run --env-file .env check samples/motor_old.pdf samples/motor_new.pdf
```

Measure all scores again (about ₹1):

```bash
uv run --env-file .env python -m scripts.score
```

</details>

## What is next

- **Real letters.** So far, all test papers are made up. Next come real renewals, with permission and with the names hidden.
- **More than the price.** Today it compares the premium and the discount. It should also notice when the insurer lowers what you are covered for.
- **A profile.** Save your language, and delete your account and papers. A privacy page too.
- **Real emails.** Today they go to a test inbox.
- **The email in Indian languages.** The explanation already is.
- **More papers**, such as warranty claims and electricity bills.

All papers, names and companies in this project are made up.
