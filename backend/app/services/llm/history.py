import base64
import binascii
from typing import List, Optional

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from common import models

from . import markup
from .observations import compact_past_observation, truncate_tool_result
from .providers.types import (
    LLMFunctionCallPart,
    LLMFunctionResponsePart,
    LLMMessage,
    LLMTextPart,
)

logger = get_logger(__name__)


def _decode_thought_signature(value: Optional[str]) -> Optional[bytes]:
    if not value:
        return None
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        return None


def _past_result(status: Optional[str], result, error) -> object:
    """What the model is shown again of a past call's result."""
    if status == "failed":
        return {"error": error}
    return compact_past_observation(truncate_tool_result(result))


def _call_messages(calls: List[tuple]) -> List[LLMMessage]:
    """One step's calls, as a model message of calls and a tool message of results.

    Each entry is `(name, args, call_id, thought_signature, response)`.
    """
    if not calls:
        return []
    return [
        LLMMessage(
            role="model",
            parts=[
                LLMFunctionCallPart(
                    name=name, args=args, call_id=call_id, thought_signature=signature
                )
                for name, args, call_id, signature, _ in calls
            ],
        ),
        LLMMessage(
            role="tool",
            parts=[
                LLMFunctionResponsePart(name=name, response=response, call_id=call_id)
                for name, _, call_id, _, response in calls
            ],
        ),
    ]


def _tool_execution_messages(msg: models.ChatMessage) -> List[LLMMessage]:
    """The reply's stored tool executions, one call/result pair per step.

    Consecutive executions that share a thought belong to one step.
    """
    messages: List[LLMMessage] = []
    step: List[tuple] = []
    step_thought = None
    for execution in sorted(msg.tool_executions, key=lambda x: x.id):
        if step and execution.thought != step_thought:
            messages.extend(_call_messages(step))
            step = []
        step_thought = execution.thought
        step.append(
            (
                execution.tool_name,
                execution.arguments,
                execution.call_id or f"toolu_{execution.id}",
                _decode_thought_signature(execution.thought_signature),
                _past_result(execution.status, execution.result, execution.error),
            )
        )
    messages.extend(_call_messages(step))
    return messages


def _legacy_metadata_messages(msg: models.ChatMessage) -> List[LLMMessage]:
    """Tool steps stored in `meta_data` by replies that predate ToolExecution."""
    messages: List[LLMMessage] = []
    for i, step in enumerate(msg.meta_data):
        messages.extend(
            _call_messages(
                [
                    (
                        tc["name"],
                        tc["args"],
                        f"legacy_{msg.id}_{i}_{j}",
                        None,
                        _past_result(
                            tc.get("status"), tc.get("result"), tc.get("error")
                        ),
                    )
                    for j, tc in enumerate(step.get("tool_calls", []))
                ]
            )
        )
    return messages


def _tool_messages(msg: models.ChatMessage) -> List[LLMMessage]:
    """The tool calls a stored reply made, replayed; [] when it made none.

    A row that cannot be replayed is skipped whole rather than in part: a call
    without its result is a history every provider rejects.
    """
    if msg.role != "model":
        return []
    try:
        if msg.tool_executions:
            return _tool_execution_messages(msg)
        if msg.meta_data and isinstance(msg.meta_data, list):
            return _legacy_metadata_messages(msg)
    except (AttributeError, KeyError, TypeError, ValueError) as e:
        logger.warning(f"Failed to replay the tool calls of msg {msg.id}: {e}")
    return []


def build_history(chat_id: int, user_message: str, db: Session) -> List[LLMMessage]:
    """The chat's stored messages as model history, ending with `user_message`."""
    messages = (
        db.query(models.ChatMessage)
        .filter(models.ChatMessage.chat_id == chat_id)
        .order_by(models.ChatMessage.created_at.asc())
        .all()
    )

    history: List[LLMMessage] = []
    for msg in messages:
        history.extend(_tool_messages(msg))
        content = msg.content
        if msg.role != "user":
            content = markup.history_text(content or "")
        if content:
            role = "user" if msg.role == "user" else "model"
            history.append(LLMMessage(role=role, parts=[LLMTextPart(text=content)]))

    # Append the current user message if not already present
    last_part = history[-1].parts[0] if (history and history[-1].parts) else None
    if not history or not (
        isinstance(last_part, LLMTextPart) and last_part.text == user_message
    ):
        history.append(LLMMessage(role="user", parts=[LLMTextPart(text=user_message)]))

    return history
