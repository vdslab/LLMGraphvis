"""Parameter types shared by many tools, so their descriptions stay identical.

A description is prompt surface: the model reads it verbatim. Declaring a
recurring parameter once keeps every tool saying the same thing about it.
Defaults stay at each use, where the signature shows them.
"""

from typing import Annotated

from pydantic import Field

NetworkId = Annotated[int, Field(description="The ID of the network.")]

# For an analysis whose result is cached per graph state and parameters.
AnalysisForceRecompute = Annotated[
    bool,
    Field(
        description="If True, bypasses the cache and always recomputes, even if a valid cached result exists for this exact graph state and parameters. Default False preserves current auto-caching behavior."
    ),
]

# For a layout, whose cache key includes every other parameter.
LayoutForceRecompute = Annotated[
    bool,
    Field(
        description=(
            "If True, bypasses the cache and always recomputes. The cache key already includes "
            "every parameter below, so changing a parameter recomputes on its own — set this only "
            "when the user explicitly wants the same computation redone."
        )
    ),
]
