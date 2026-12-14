"""The sponsorship agent."""

import os

from google.adk import Agent

from . import tools
from .callbacks import answer_after_tool
from .schemas import SponsorPlan

MODEL = os.getenv("CREW_MODEL", "gemini-3.5-flash-lite")


def build_sponsorship_agent(**overrides) -> Agent:
    """Returns a new sponsorship agent. Each call builds a fresh instance,
    because an ADK agent can only have one parent."""
    config = dict(
        name="sponsorship_agent",
        model=MODEL,
        description="Picks sponsors for a tech event and drafts a pitch for each.",
        instruction=(
            "You receive a hackathon brief. Call list_sponsors, pick the 2 to 4 "
            "sponsors whose interests best match the theme and audience, choose a "
            "tier for each, and write a two-sentence pitch tailored to them. "
            "Amounts are in Moroccan dirhams (MAD)."
        ),
        tools=[tools.list_sponsors],
        output_schema=SponsorPlan,
        before_model_callback=answer_after_tool,
    )
    config.update(overrides)
    return Agent(**config)
