"""The front door: answers small talk, and only starts the crew for planning requests.

It calls the model directly instead of running an agent, so a greeting gets a
plain reply rather than an agent's structured JSON in the chat.
"""

from google.adk.models.llm_request import LlmRequest
from google.adk.models.registry import LLMRegistry
from google.genai import types
from pydantic import BaseModel, Field

INSTRUCTION = (
    "You are the front door of a crew that plans one-day hackathons. Decide "
    "whether the organizer's message is a greeting or a planning request. "
    "Set wants_plan to true if it asks to plan or organize a hackathon, or gives "
    "event details such as city, date, headcount, budget or theme. Otherwise set "
    "wants_plan to false and write a friendly reply of one or two sentences: say "
    "what the crew does and ask for the city, date, headcount, budget in MAD and theme."
)


class Intake(BaseModel):
    wants_plan: bool = Field(description="True if the message is a hackathon planning request")
    reply: str = Field(description="Short reply for the organizer when wants_plan is false")


async def triage(model: str, text: str) -> Intake:
    request = LlmRequest(
        model=model,
        contents=[types.Content(role="user", parts=[types.Part(text=text)])],
        config=types.GenerateContentConfig(
            system_instruction=INSTRUCTION,
            response_mime_type="application/json",
            response_schema=Intake,
        ),
    )
    answer = ""
    async for response in LLMRegistry.new_llm(model).generate_content_async(request):
        if response.content and response.content.parts:
            answer += "".join(p.text or "" for p in response.content.parts)
    return Intake.model_validate_json(answer)


def user_text(content: types.Content | None) -> str:
    return "".join(p.text or "" for p in (content.parts if content else None) or [])
