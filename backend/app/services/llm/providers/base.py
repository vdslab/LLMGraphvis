import json
from abc import ABC, abstractmethod
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

from .types import LLMMessage, StreamChunk, ToolDefinition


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
