"""Offline smoke test: runs the whole crew with a fake model (no Gemini calls).

It checks the front door, the budget loop, the parallel research and the
final plan.

    python tests/smoke_test.py
"""

import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ["CREW_MODEL"] = "fake-crew"  # must be set before the crew is imported

from google.adk import Runner
from google.adk.models.base_llm import BaseLlm
from google.adk.models._capabilities import LlmCapabilities
from google.adk.models.llm_response import LlmResponse
from google.adk.models.registry import LLMRegistry
from google.adk.sessions import InMemorySessionService
from google.genai import types

BRIEF = {"city": "Kenitra", "date": "2026-12-19", "headcount": 60, "budget_mad": 5000, "theme": "AI agents"}
PRICEY = {"name": "Sebou Innovation Hall", "city": "Kenitra", "capacity": 80, "price_mad": 3200, "has_wifi": True, "reason": "Best rated"}
CHEAP = {"name": "Campus Coworking Kenitra", "city": "Kenitra", "capacity": 70, "price_mad": 1800, "has_wifi": True, "reason": "Fits the cap"}
GREETING = "Hi! Tell me the city, date and budget."

# Which agent is calling is recognised from a phrase in its instruction.
# A reply is final JSON or text, or ("tool", name, args) for a tool call first.
SCRIPT = {
    "front door of a crew": [{"wants_plan": False, "reply": GREETING}, {"wants_plan": True, "reply": ""}],
    "structured hackathon brief": [BRIEF],
    "Call search_venues": [("tool", "search_venues", {"city": "Kenitra", "min_capacity": 60}), PRICEY, CHEAP],
    "Call find_speakers": [{"people": [
        {"name": "Salma B.", "topic": "Multi-agent systems", "city": "Kenitra"},
        {"name": "Hamza E.", "topic": "Darija NLP", "city": "Kenitra"},
        {"name": "Omar R.", "topic": "Pitching", "city": "Kenitra"}]}],
    "Call list_sponsors": [{"sponsors": [{"name": "Kenitra Digital Fund", "tier": "gold", "amount_mad": 2000,
                                          "pitch": "Local talent."}], "expected_total_mad": 2000}],
    "Write a tagline": [{"tagline": "Build an agent team in a day", "linkedin_post": "Join us!",
                         "x_post": "Hackathon in Kenitra!", "registration_blurb": "60 seats."}],
    "day's schedule": [{"schedule": [{"time": "09:00", "item": "Kickoff"}], "checklist": ["Power strips"]}],
    "Write the final plan": ["FINAL PLAN: Campus Coworking Kenitra, 3 speakers, 1 sponsor."],
}
CALLS = {k: 0 for k in SCRIPT}


class FakeLlm(BaseLlm):
    """Scripted stand-in for Gemini, so the test makes no network calls."""

    @classmethod
    def supported_models(cls):
        return [r"fake-.*"]

    @property
    def capabilities(self) -> LlmCapabilities:
        return LlmCapabilities(output_schema_and_tools=True)

    async def generate_content_async(self, llm_request, stream=False):
        system = str(llm_request.config.system_instruction or "")
        key = next(k for k in SCRIPT if k in system)
        replies = SCRIPT[key]
        last = llm_request.contents[-1] if llm_request.contents else None
        after_tool = bool(last and any(p.function_response for p in (last.parts or [])))
        reply = replies[min(CALLS[key], len(replies) - 1)]
        CALLS[key] += 1
        if isinstance(reply, tuple):
            if not after_tool:
                part = types.Part(function_call=types.FunctionCall(name=reply[1], args=reply[2]))
                yield LlmResponse(content=types.Content(role="model", parts=[part]), turn_complete=True)
                return
            reply = replies[min(CALLS[key], len(replies) - 1)]
            CALLS[key] += 1
        part = types.Part(text=reply if isinstance(reply, str) else json.dumps(reply))
        yield LlmResponse(content=types.Content(role="model", parts=[part]), turn_complete=True)


LLMRegistry.register(FakeLlm)

from hackathon_crew_classic import agent as crew  # noqa: E402


async def run(runner, sessions, text):
    session = await sessions.create_session(app_name="crew", user_id="mery")
    msg = types.Content(role="user", parts=[types.Part(text=text)])
    events = [e async for e in runner.run_async(user_id="mery", session_id=session.id, new_message=msg)]
    session = await sessions.get_session(app_name="crew", user_id="mery", session_id=session.id)
    return events, session.state


async def main():
    sessions = InMemorySessionService()
    runner = Runner(app_name="crew", agent=crew.root_agent, session_service=sessions)

    # A greeting gets a plain reply and does not start the crew.
    events, _ = await run(runner, sessions, "hi")
    texts = [p.text for e in events if e.content for p in e.content.parts or [] if p.text]
    print("reply to hi:", texts)
    assert texts == [GREETING], texts
    assert CALLS["structured hackathon brief"] == 0, "a greeting should not start the crew"

    # A planning request runs the whole crew.
    events, state = await run(runner, sessions, "Organize a 60-person AI agents hackathon in Kenitra, budget 5000 MAD.")
    authors = [e.author for e in events]
    final_text = next((e.content.parts[0].text for e in reversed(events)
                       if e.author == "plan_writer" and e.content and e.content.parts), "")
    venue_rounds = authors.count("budget_checker")
    print("order:", [a for i, a in enumerate(authors) if i == 0 or authors[i - 1] != a])
    print("budget checks:", venue_rounds, "| venue:", state["venue"]["name"])
    print("final:", final_text)
    assert venue_rounds == 2, "loop should run twice: over budget, then OK"
    assert state["venue"]["name"] == CHEAP["name"]
    assert all(state.get(k) for k in ("speakers", "sponsors", "marketing", "logistics"))
    assert "FINAL PLAN" in final_text
    print("\nOK: the crew logic works offline.")


if __name__ == "__main__":
    asyncio.run(main())
