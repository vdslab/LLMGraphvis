"""Extraction tools with no implicit visual side effects."""

from typing import Annotated, Optional

from pydantic import Field

from app.core.database import get_db_context
from app.core.decorators import handle_tool_errors
from app.core.mcp import mcp
from app.logic.extraction import extract_nodes
from app.logic.filter import get_nodes_by_filter, top_ranked_node_ids
from app.schemas.filter import AttributeCondition


@mcp.tool()
@handle_tool_errors
def subgraph_extract_nodes(
    network_id: Annotated[int, Field(description="Source network ID.")],
    node_ids: Annotated[
        list[str],
        Field(
            min_length=1,
            description="Node IDs to retain, including all edges between them. Unknown IDs are rejected.",
        ),
    ],
    description: Annotated[
        str, Field(description="Purpose of this extracted network.")
    ] = "Subgraph",
) -> dict:
    """Extract an induced subgraph; return created_network_id without switching.

    Copies source attributes but excludes derived metrics and coordinates.
    Each call creates a fresh snapshot; does not reuse an older named result.
    Does not calculate layout, select a network, style, or render. To display it,
    call network_select, a layout tool, then visualization_generate explicitly.
    """
    with get_db_context() as db:
        return extract_nodes(network_id, node_ids, db, description)


@mcp.tool()
@handle_tool_errors
def subgraph_extract_filter(
    network_id: Annotated[int, Field(description="Source network ID.")],
    conditions: Annotated[
        list[AttributeCondition],
        Field(
            description="AND between attribute conditions; OR between categories and numeric ranges within each condition. Use attribute_name for the attribute key. May be empty when top_n is given, to rank every node.",
        ),
    ] = [],
    rank_by: Annotated[
        Optional[str],
        Field(
            description="Numeric node attribute to rank by, highest first (e.g. 'degree_centrality', 'pagerank'). Requires top_n.",
        ),
    ] = None,
    top_n: Annotated[
        Optional[int],
        Field(
            ge=1,
            description="Keep only the top_n nodes by rank_by among those matching conditions. Ties are broken by node ID. Requires rank_by.",
        ),
    ] = None,
    description: Annotated[
        str, Field(description="Purpose of this extracted network.")
    ] = "Filtered subgraph",
) -> dict:
    """Extract matching nodes server-side without layout or view changes.

    Returns created_network_id. Empty matches are rejected. Prefer this over
    listing thousands of IDs in chat. Saved analysis attributes make most
    extractions a filter: a k-core is a range with min=k on 'core_number', the
    largest component is categories ["0"] on 'connected_component', and the
    most central nodes are rank_by plus top_n. Source data is copied, derived
    metrics are excluded; recompute metrics on the extracted network when needed.
    """
    if not conditions and top_n is None:
        raise ValueError(
            "Give at least one condition, or rank_by with top_n to keep the "
            "highest-ranked nodes."
        )
    if (rank_by is None) != (top_n is None):
        raise ValueError(
            f"rank_by and top_n go together; got rank_by={rank_by!r}, top_n={top_n!r}."
        )
    with get_db_context() as db:
        matches = [row["id"] for row in get_nodes_by_filter(network_id, conditions, db)]
        if top_n is not None:
            matches = top_ranked_node_ids(network_id, matches, rank_by, top_n, db)
        return extract_nodes(network_id, matches, db, description)


@mcp.tool()
@handle_tool_errors
def network_select(
    network_id: Annotated[
        int,
        Field(
            description="Existing network to use for subsequent analysis in this chat."
        ),
    ],
) -> dict:
    """Select the analysis context without computing a layout or drawing.

    The canvas retains its previous rendering until visualization_generate.
    Use created_network_id from extraction, or an ID returned by subgraph_list.
    """
    with get_db_context() as db:
        from common import models

        network = db.get(models.Network, network_id)
        if network is None:
            raise ValueError(f"Network {network_id} not found")
        return {
            "network_id": network_id,
            "content": "Analysis context selected; not rendered.",
        }
