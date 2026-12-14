"""7 days to a hackathon: an agent crew built with the template workflow
agents SequentialAgent, ParallelAgent and LoopAgent.

They still work in ADK 2, but they are deprecated in favor of Workflow,
so ADK prints a deprecation warning (silenced below).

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
"""

import os
import warnings
from datetime import date
from typing import AsyncGenerator

from google.adk import Agent
from google.adk.agents import BaseAgent, LoopAgent, ParallelAgent, SequentialAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event, EventActions
from google.genai import types

from . import tools
from .callbacks import answer_after_tool
from .intake import triage, user_text
from .schemas import (
    EventBrief,
    LogisticsPlan,
    MarketingKit,
    SpeakerShortlist,
    VenueChoice,
)
from .sponsors import build_sponsorship_agent

warnings.filterwarnings("ignore", message=".*deprecated in favor of Workflow.*")

MODEL = os.getenv("CREW_MODEL", "gemini-3.5-flash-lite")
VENUE_SHARE = 0.4   # the venue may use at most 40% of the budget
MAX_ROUNDS = 3      # LoopAgent stops after this many tries


def _as_dict(value):
    return value.model_dump() if hasattr(value, "model_dump") else value


def brief_instruction(_ctx) -> str:
    return (
        "Turn the organizer's request into a structured hackathon brief. "
        f"Today is {date.today().isoformat()}. "
        "If something is missing, use sensible defaults: Kenitra, 60 participants, "
        "5000 MAD, next Saturday, theme 'AI agents'."
    )


brief_parser = Agent(
    name="brief_parser",
    model=MODEL,
    instruction=brief_instruction,
    output_schema=EventBrief,
    output_key="brief",
)

# ── Loop: venue agent + a code check that stops the loop ────────────────────
venue_agent = Agent(
    name="venue_agent",
    model=MODEL,
    instruction=(
        "Hackathon brief: {brief}\n"
        "Budget feedback (may be empty): {venue_feedback?}\n"
        "Call search_venues with the city and headcount. Only pick venues "
        "with Wi-Fi. Prefer the highest-rated one. If there is budget feedback, "
        "pick a cheaper venue under the stated cap."
    ),
    tools=[tools.search_venues],
    output_schema=VenueChoice,
    output_key="venue",
    before_model_callback=answer_after_tool,
)


class BudgetChecker(BaseAgent):
    """Plain code, zero LLM calls. Escalates (stops the loop) when the venue fits."""

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        state = ctx.session.state
        brief = _as_dict(state.get("brief")) or {}
        venue = _as_dict(state.get("venue")) or {}
        cap = int(brief.get("budget_mad", 0) * VENUE_SHARE)
        ok = venue.get("price_mad", 0) <= cap
        if ok:
            text = f"{venue.get('name')} fits the {cap} MAD venue cap."
            delta = {"venue_feedback": ""}
        else:
            text = f"Too expensive: {venue.get('name')} costs {venue.get('price_mad')} MAD, cap is {cap} MAD."
            delta = {"venue_feedback": text}
        yield Event(
            author=self.name,
            invocation_id=ctx.invocation_id,
            branch=ctx.branch,
            content=types.Content(role="model", parts=[types.Part(text=text)]),
            actions=EventActions(escalate=ok, state_delta=delta),
        )


venue_loop = LoopAgent(
    name="venue_loop",
    sub_agents=[venue_agent, BudgetChecker(name="budget_checker")],
    max_iterations=MAX_ROUNDS,
)

speaker_scout = Agent(
    name="speaker_scout",
    model=MODEL,
    instruction=(
        "Hackathon brief: {brief}\n"
        "Call find_speakers and pick up to 6 people whose topics best fit the "
        "theme. Prefer local speakers."
    ),
    tools=[tools.find_speakers],
    output_schema=SpeakerShortlist,
    output_key="speakers",
    before_model_callback=answer_after_tool,
)

sponsorship_agent = build_sponsorship_agent(output_key="sponsors")

# ── Parallel: research, then launch material ────────────────────────────────
research = ParallelAgent(name="research", sub_agents=[venue_loop, speaker_scout, sponsorship_agent])

marketing_agent = Agent(
    name="marketing_agent",
    model=MODEL,
    instruction=(
        "Venue: {venue}\nSpeakers: {speakers}\nSponsors: {sponsors}\n"
        "Write a tagline, a LinkedIn post, an X post under 280 characters and a "
        "short registration page blurb. Be energetic but concrete."
    ),
    output_schema=MarketingKit,
    output_key="marketing",
)

logistics_agent = Agent(
    name="logistics_agent",
    model=MODEL,
    instruction=(
        "Venue: {venue}\nSpeakers: {speakers}\n"
        "Write the day's schedule (check-in, kickoff, crash course, hacking, "
        "lunch, checkpoints, a surprise 'chaos card', demos, awards) and a "
        "checklist of what to prepare: Wi-Fi, power strips, food, badges."
    ),
    output_schema=LogisticsPlan,
    output_key="logistics",
)

launch = ParallelAgent(name="launch", sub_agents=[marketing_agent, logistics_agent])

plan_writer = Agent(
    name="plan_writer",
    model=MODEL,
    instruction=(
        "Write the final plan for the organizer in short sections: brief, venue, "
        "speakers, sponsors, marketing, schedule and checklist. Use only this data:\n"
        "Brief: {brief}\nVenue: {venue}\nSpeakers: {speakers}\nSponsors: {sponsors}\n"
        "Marketing: {marketing}\nLogistics: {logistics}"
    ),
)

# ── Sequential: the whole crew ──────────────────────────────────────────────
async def front_door(callback_context: CallbackContext) -> types.Content | None:
    """Returning content ends the run, so small talk never starts the crew."""
    intake = await triage(MODEL, user_text(callback_context.user_content))
    if intake.wants_plan:
        return None
    return types.Content(role="model", parts=[types.Part(text=intake.reply)])


root_agent = SequentialAgent(
    name="hackathon_crew_classic",
    sub_agents=[brief_parser, research, launch, plan_writer],
    before_agent_callback=front_door,
)
