import json
import uuid
from abc import ABC, abstractmethod
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

from .types import (
    LLMFunctionCallPart,
    LLMFunctionResponsePart,
    LLMMessage,
    StreamChunk,
    ToolDefinition,
)


def new_tool_call_id(prefix: str = "call") -> str:
    """A unique id for a tool call the provider streamed without one."""
    return f"{prefix}_{uuid.uuid4().hex}"


def resolve_call_ids(history: List[LLMMessage], prefix: str = "call") -> Dict[int, str]:
    """The id to send for every call and response part, keyed by `id(part)`.

    A call without an id gets a fresh one. A response without one takes the
    id of the call at its position in the preceding model message (the engine
    keeps both in the same order), so a pair stays matched even when one tool
    is called twice in a batch.
    """
    ids: Dict[int, str] = {}
    previous_calls: List[str] = []
    for msg in history:
        if msg.role == "model":
            previous_calls = []
            for part in msg.parts:
                if isinstance(part, LLMFunctionCallPart):
                    ids[id(part)] = part.call_id or new_tool_call_id(prefix)
                    previous_calls.append(ids[id(part)])
        elif msg.role == "tool":
            responses = [
                part for part in msg.parts if isinstance(part, LLMFunctionResponsePart)
            ]
            for position, part in enumerate(responses):
                if part.call_id:
                    ids[id(part)] = part.call_id
                elif position < len(previous_calls):
                    ids[id(part)] = previous_calls[position]
                else:
                    ids[id(part)] = new_tool_call_id(prefix)
    return ids


def parse_tool_arguments(raw: str) -> Tuple[Dict[str, Any], Optional[str]]:
    """Parse a streamed tool-argument string into `(args, error)`.

    An empty string means no arguments. Anything that is not a JSON object
    returns `({}, error)`, so the call can be refused with that error instead
    of running with arguments the model never gave.
    """
    if not raw or not raw.strip():
        return {}, None
    try:
        args = json.loads(raw)
    except json.JSONDecodeError as exc:
        return {}, f"the arguments were not valid JSON: {exc.msg} at char {exc.pos}"
    if not isinstance(args, dict):
        return {}, "the arguments were not a JSON object"
    return args, None


class LLMProvider(ABC):
    """Abstract base class for LLM providers."""

    @property
    def supports_native_thinking(self) -> bool:
        """Whether this provider/model streams its reasoning natively.

        Native reasoning arrives as a "thinking" stream (StreamChunk.thought)
        instead of literal <thought> tags the model writes in its regular text
        output.

        The engine uses this to decide which system-prompt variant to send:
        providers with native thinking must NOT also be asked to hand-write
        <thought> tags in-band, since the engine already captures and renders
        their native thinking through the same UI path, and asking for both
        produces duplicated/conflicting output.
        """
        return False

    @abstractmethod
    def generate(
        self,
        history: List[LLMMessage],
        tools: List[ToolDefinition],
        system_instruction: str,
    ) -> AsyncIterator[StreamChunk]:
        """Return an async iterator of StreamChunks for a single generation."""
        pass
