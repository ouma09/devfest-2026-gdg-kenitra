# 7 Days to a Hackathon: Building an Agent Crew with Google ADK (and What "hi" Taught Me)

*From my DevFest 2026 talk at GDG Kenitra. The code is on GitHub:
[ouma09/devfest-2026-gdg-kenitra](https://github.com/ouma09/devfest-2026-gdg-kenitra).*

Organizing a hackathon in a week is a lot of small jobs at once. Someone has to
find a venue that fits the budget, shortlist speakers, pitch sponsors, write the
LinkedIn post, plan the schedule and remember the power strips. That list looks
a lot like a team, and a team is a good way to think about AI agents.

For my talk, I built that team with Google's
[Agent Development Kit (ADK)](https://google.github.io/adk-docs/) and Gemini on
Vertex AI. You give it one sentence:

> Organize a 60-person AI agents hackathon in Kenitra on Dec 19, budget 5000 MAD.

It returns a full plan: a venue under budget, speakers, sponsors with pitches,
marketing copy, a schedule and a checklist.

This post walks through how the crew is built and the bugs I hit getting it
demo-ready. The bugs taught me more than the happy path.

## The crew

Each agent does one job and returns structured output: a pydantic model, not
free text. That makes every handoff checkable.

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

Four patterns do the work:

- **Sequential:** brief, then research, then launch material, then the final plan.
- **Parallel:** venue, speakers and sponsors don't depend on each other, so they
  run at the same time. So do marketing and logistics.
- **Loop:** the venue agent proposes and a budget check accepts or rejects, up to
  three rounds.
- **Router:** a front door decides whether the message is a planning request at
  all. More on that below, because it came from a bug.

All venues, speakers and sponsors are fictional and read from local JSON files,
so the demo runs the same everywhere and needs no outside services.

## Not everything needs an LLM

My favorite agent in the crew has no model at all. The budget rule (the venue
may use at most 40% of the budget) is plain Python:

```python
class BudgetChecker(BaseAgent):
    """Plain code, zero LLM calls. Escalates (stops the loop) when the venue fits."""

    async def _run_async_impl(self, ctx):
        brief = _as_dict(ctx.session.state.get("brief")) or {}
        venue = _as_dict(ctx.session.state.get("venue")) or {}
        cap = int(brief.get("budget_mad", 0) * VENUE_SHARE)
        ok = venue.get("price_mad", 0) <= cap
        ...
        yield Event(..., actions=EventActions(escalate=ok, state_delta=delta))
```

With a 5000 MAD budget, the cap is 2000 MAD. The top-rated Kenitra venue costs
3200 MAD, so the checker rejects it and writes feedback to the session state.
The venue agent reads that feedback on its next round and picks Campus Coworking
Kenitra at 1800 MAD. `escalate=True` ends the loop.

Rules that must always hold belong in code. A model can be persuaded to bend a
budget, but an `if` statement can't.

## Bug 1: "hi" planned a hackathon in Casablanca

The first time I opened the dev UI and typed "hi", I waited. And waited. Then I
got this:

```json
{"city": "Casablanca", "date": "2025-01-18", "headcount": 60, "budget_mad": 5000, "theme": "AI agents"}
```

That one output had three problems:

1. **Every message went straight into the pipeline.** The brief parser's job is
   to turn the message into a brief and fill in sensible defaults, so it did
   exactly that with "hi". Then the whole crew planned a hackathon nobody had
   asked for.
2. **No default city.** The defaults covered headcount, budget, date and theme,
   but not the city, so the model invented one.
3. **A date in the past.** "Next Saturday" means nothing to a model that doesn't
   know today's date.

The last two were one-line fixes: add Kenitra to the defaults, and pass the date
in through an instruction function:

```python
def brief_instruction(_ctx) -> str:
    return (
        "Turn the organizer's request into a structured hackathon brief. "
        f"Today is {date.today().isoformat()}. "
        "If something is missing, use sensible defaults: Kenitra, 60 participants, "
        "5000 MAD, next Saturday, theme 'AI agents'."
    )
```

The first problem needed a front door. ADK has a neat hook for this: if an
agent's `before_agent_callback` returns content, ADK shows it as the reply and
ends the run. So the root agent asks one quick question first:

```python
async def front_door(callback_context: CallbackContext) -> types.Content | None:
    """Returning content ends the run, so small talk never starts the crew."""
    intake = await triage(MODEL, user_text(callback_context.user_content))
    if intake.wants_plan:
        return None
    return types.Content(role="model", parts=[types.Part(text=intake.reply)])
```

`triage` is a single structured call: `wants_plan: bool` and a short `reply`. It
calls the model directly instead of running another agent, because an agent step
would print its own JSON in the chat. That JSON in the chat was the original
complaint.

Now "hi" gets a friendly answer in about 4 seconds, asking for the city, date,
headcount, budget and theme. Real requests go straight through.

## Bug 2: the agent that couldn't stop searching

Even with a proper request, some runs never finished. I added logging for every
tool call and saw this:

```
 4.9s  venue_agent -> search_venues({'city': 'Kenitra', 'min_capacity': 60})
 6.3s  venue_agent -> search_venues({'city': 'Kenitra', 'min_capacity': 60})
 7.2s  venue_agent -> search_venues({'city': 'Kenitra', 'min_capacity': 60})
 ...
44.7s  venue_agent -> search_venues({'city': 'Kenitra', 'min_capacity': 60})
```

The venue agent called the same tool with the same arguments more than 60
times. The speaker agent did the same with `find_speakers`.

The pattern was always the same: these agents have **tools and an output schema
together**. On Vertex AI, ADK sends both in one request, and sometimes the model
keeps choosing "call the tool again" over "write the answer". It happened with
both models I tried, so switching models alone didn't fix it.

The fix is a `before_model_callback`. Once a tool result is in, it switches
tool calling off for the next model call, so the only thing left for the model
to do is answer:

```python
def answer_after_tool(callback_context, llm_request) -> None:
    """Once a tool result is in, turn tool calling off so the model must answer."""
    last = llm_request.contents[-1] if llm_request.contents else None
    if last and any(p.function_response for p in last.parts or []):
        llm_request.config.tool_config = types.ToolConfig(
            function_calling_config=types.FunctionCallingConfig(mode="NONE")
        )
```

After that, every run made exactly four tool calls: two venue searches (the
budget loop rejects the first pick), one speaker search and one sponsor lookup.

I also changed the venue tool so an empty result explains itself. Instead of
`[]`, it returns the cities that do have venues. A model handed an empty list
tends to retry. A model handed a list of options picks one.

## Bug 3: slow, even when it worked

With the loop fixed, a full run still took over a minute and a half. I timed
the simplest call in the crew, parsing "hi" into a brief, on two models:

| Model | Time per call | Thinking tokens |
|---|---|---|
| `gemini-3.8-flash` | 7 to 36 s | about 500 to 585 |
| `gemini-3.5-flash-lite` | about 2 s | none |

The larger model spent around 500 tokens thinking before writing a 39-token
answer. A crew makes 10 or more calls per run, so that adds up quickly. Here are
full runs after the loop fix:

| Run | `gemini-3.8-flash` | `gemini-3.5-flash-lite` |
|---|---|---|
| Classic crew, full plan | 97 s | 25 to 38 s |

The jobs in this crew are small and well-defined: pick from a list, fill a
schema, write a short post. A lighter model does them well and is about three
times faster. Use the bigger model when the task needs it, not by default.

## What I'd tell anyone building their first crew

- **Log every tool call with its arguments.** "It's slow" was really "it's
  calling the same tool 60 times", and I only saw that once the arguments were
  printed.
- **Put a router in front.** Not every message is a task. A cheap first call
  that decides whether to start the pipeline saves time and money, and stops the
  crew from doing work nobody asked for.
- **Give tools results the model can act on.** An empty list invites a retry.
  Include what to do next.
- **Measure before picking a model.** Time a real call and look at the token
  counts.
- **Test offline.** The repo includes a smoke test that runs the whole crew
  with a scripted fake model and makes zero Gemini calls. It checks the front
  door, the budget loop and the final plan in about two seconds.

## Try it

```bash
git clone https://github.com/ouma09/devfest-2026-gdg-kenitra
cd devfest-2026-gdg-kenitra
python tests/smoke_test.py      # offline, no Gemini calls
```

Then follow the README to set up Vertex AI (there's a PowerShell script for
Windows and a bash script for Cloud Shell), run `crew_web`, and say "hi". This
time it says hi back.

Thanks to everyone at DevFest 2026 and GDG Kenitra. If you build your own crew,
I'd love to see it.
