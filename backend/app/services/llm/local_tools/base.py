"""What a local tool is: its name, schema and handler, declared together.

A local tool runs in the backend process instead of over MCP. Each one is a
single `LocalTool`, so the name the model calls, the schema it sees and the
code that runs cannot drift apart.
"""

from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..providers.types import ToolDefinition
from ..tool_schema import model_tool_schema


@dataclass(frozen=True)
class LocalToolContext:
    """What a handler may use besides its arguments."""

    chat_id: int
    db: Session
    turn_state: dict
    queue: Any = None
    session: Any = None


Handler = Callable[[dict, LocalToolContext], Awaitable[dict]]


def no_parameters() -> dict:
    return {"type": "object", "properties": {}, "required": []}


@dataclass(frozen=True)
class LocalTool:
    name: str
    # Text, or a function for a description that names values known only at
    # run time (the loaded skills).
    description: str | Callable[[], str]
    handler: Handler
    # The Pydantic model that validates the arguments, or a function building
    # the schema by hand. Neither means the tool takes no arguments.
    arguments: type[BaseModel] | Callable[[], dict] | None = None
    # Still runs when called (old conversations), but is not offered to the model.
    deprecated: bool = False

    def definition(self) -> ToolDefinition:
        description = (
            self.description() if callable(self.description) else self.description
        )
        if self.arguments is None:
            parameters = no_parameters()
        elif isinstance(self.arguments, type) and issubclass(self.arguments, BaseModel):
            parameters = model_tool_schema(self.arguments)
        else:
            parameters = self.arguments()
        return ToolDefinition(
            name=self.name, description=description, parameters=parameters
        )
