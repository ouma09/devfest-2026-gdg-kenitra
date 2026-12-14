# 7 days to a hackathon: an agent crew with ADK

The demo for the DevFest 2026 talk at GDG Kenitra. A team of agents helps an
organizer plan a one-day hackathon, built with Google's Agent Development Kit
(ADK) and Gemini on Vertex AI.

The talk slides are in `7 Days to a Hackathon - Agent Teams with ADK.html`;
open the file in a browser.

| Pattern | Where |
|---|---|
| Router | `front_door`: small talk gets a direct reply; only planning requests start the crew |
| Sequential | the crew runs brief → research → launch → final plan |
| Parallel | venue, speakers and sponsors are researched at the same time; then marketing and logistics |
| Loop | `venue_loop`: a plain-code `budget_checker` rejects venues over budget, at most 3 rounds |
| Tools + structured output | every agent returns a validated pydantic model |

All venues, speakers and sponsors are **fictional**, read from
`hackathon_crew_classic/data/*.json`, so the demo needs no outside services.

```
SequentialAgent "hackathon_crew_classic"   (front_door callback answers small talk)
├── brief_parser
├── ParallelAgent "research"
│   ├── LoopAgent "venue_loop" (max 3 rounds)
│   │   ├── venue_agent
│   │   └── budget_checker   (plain code; escalates to stop the loop)
│   ├── speaker_scout
│   └── sponsorship_agent
├── ParallelAgent "launch"
│   ├── marketing_agent
│   └── logistics_agent
└── plan_writer
```

`SequentialAgent`, `ParallelAgent` and `LoopAgent` still work in ADK 2 but are
deprecated in favor of `Workflow`.

## Folder layout

```
├── hackathon_crew_classic/
│   ├── agent.py         root_agent: the whole crew
│   ├── intake.py        front door: greeting or planning request?
│   ├── schemas.py       structured outputs (pydantic)
│   ├── tools.py         mock tools over the JSON data
│   ├── sponsors.py      the sponsorship agent
│   ├── callbacks.py     stops agents from re-calling a tool forever
│   └── data/            fictional venues, speakers, sponsors
├── tests/smoke_test.py  offline test with a fake model
├── 7 Days to a Hackathon - Agent Teams with ADK.html   the talk slides
├── setup.ps1            one-time setup on Windows (PowerShell)
├── setup.sh             one-time setup in Cloud Shell / Linux / macOS
└── requirements.txt     google-adk pinned to 2.16.1
```

## 1. Set up

You need Python 3.11+, the [Google Cloud CLI](https://cloud.google.com/sdk/docs/install)
and a Google Cloud project with billing enabled.

```bash
gcloud auth login
gcloud auth application-default login
gcloud config set project YOUR_PROJECT_ID
```

Copy `.env.example` to `.env` and set `GOOGLE_CLOUD_PROJECT`. Then:

**Windows (PowerShell):**

```powershell
. .\setup.ps1
```

If scripts are blocked, run `Set-ExecutionPolicy -Scope Process Bypass` first.

**Cloud Shell, Linux or macOS:**

```bash
source setup.sh
```

The setup script enables Vertex AI, sets the environment variables, creates a
virtual environment and installs ADK. Run it again in each new terminal.

## 2. Check the logic offline (no Gemini calls)

```bash
python tests/smoke_test.py
```

You should see `OK: the crew logic works offline.`

## 3. Run it with Gemini

```bash
crew_web
```

Open http://127.0.0.1:8080 (in Cloud Shell: **Web Preview** → port 8080),
pick **hackathon_crew_classic** and type:

> Organize a 60-person AI agents hackathon in Kenitra on Dec 19, budget 5000 MAD.

What to show:
- **Front door:** say "hi" first; you get a reply, not a plan.
- **Parallel research:** venue, speakers and sponsors run at the same time.
- **Budget loop:** the venue cap is 40% of the budget. With 5000 MAD the cap is
  2000 MAD, so the top-rated Kenitra venue (3200 MAD) is rejected and the
  agent tries again.
- **The trace:** open the Events tab to see each agent's step.

## Settings

| Variable | Default | What it does |
|---|---|---|
| `CREW_MODEL` | `gemini-3.5-flash-lite` | Model for every agent |
| `GOOGLE_CLOUD_LOCATION` | `global` | Vertex AI location |

Tunables at the top of `hackathon_crew_classic/agent.py`: `VENUE_SHARE` (0.4)
and `MAX_ROUNDS` (3).

## Troubleshooting

- **Slow answers:** larger models such as `gemini-3.8-flash` work but take about
  three times longer per run.
- **`429 Resource exhausted`:** quota. Wait a minute and try again.
- **`404 model not found`:** the model may not be offered in that location.
  Check Vertex AI's model versions page and set `CREW_MODEL`.
- **`403 BILLING_DISABLED`:** link a billing account to the project.
- **Permission denied on Vertex AI:** your account needs the
  *Vertex AI User* role on the project.
- **`ModuleNotFoundError: google.adk`:** the virtual environment isn't active;
  run the setup script again.
