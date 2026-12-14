"""Model callbacks shared by the crews."""

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.genai import types


def answer_after_tool(callback_context: CallbackContext, llm_request: LlmRequest) -> None:
    """Once a tool result is in, turn tool calling off so the model must answer.

    With an output schema and tools together, Gemini can otherwise keep calling
    the same tool with the same arguments and never return its structured answer.
    """
    last = llm_request.contents[-1] if llm_request.contents else None
    if last and any(p.function_response for p in last.parts or []):
        llm_request.config.tool_config = types.ToolConfig(
            function_calling_config=types.FunctionCallingConfig(mode="NONE")
        )
