"""View tools: what stands out and where the camera points (ADR 0023).

Neither changes the graph, the active network, or any attribute encoding.
"""

from typing import Annotated, List, Literal, Optional

from pydantic import Field

from app.core.database import get_db_context
from app.core.decorators import handle_tool_errors
from app.core.mcp import mcp
from app.logic import view_filter, view_state, visualization_builder
from app.mcp.tools.params import NetworkId


@mcp.tool()
@handle_tool_errors
def visualization_highlight(
    network_id: NetworkId,
    node_ids: Annotated[
        Optional[List[str]],
        Field(
            description="Exact node IDs to bring forward (resolve names with node_search). With edges='path', list them in route order, e.g. the `path` from analysis_shortest_path. Omit when subgraph_id is given."
        ),
    ] = None,
    subgraph_id: Annotated[
        Optional[int],
        Field(
            description="Highlight every node of this subgraph (a created_network_id extracted from network_id, directly or through intermediate subgraphs) on network_id's canvas. Use it to show where a subgraph sits in its parent, or to colour only its nodes with `color`. Give either node_ids or subgraph_id."
        ),
    ] = None,
    edges: Annotated[
        Literal["induced", "path", "incident", "none"],
        Field(
            description="Which edges stay prominent. 'induced': edges between highlighted nodes. 'path': only edges between consecutive node_ids (a route). 'incident': every edge touching a highlighted node (shows its connections). 'none': nodes only."
        ),
    ] = "induced",
    neighbor_hops: Annotated[
        int,
        Field(
            ge=0,
            le=3,
            description="Also highlight nodes within this many hops of node_ids, ignoring edge direction. 1 highlights each node's immediate neighbours.",
        ),
    ] = 0,
    dim_opacity: Annotated[
        float,
        Field(
            ge=0,
            le=1,
            description="Opacity of everything not highlighted: 0 hides it, 1 does not dim at all.",
        ),
    ] = view_state.DEFAULT_DIM_OPACITY,
    color: Annotated[
        Optional[str],
        Field(
            description="Hex color for highlighted nodes and edges, e.g. '#e15759'. None keeps their current color encoding, which is usually better when a color channel is already set."
        ),
    ] = None,
    zoom_to: Annotated[
        bool,
        Field(
            description="False (default) preserves the current camera. True frames the highlighted nodes and may move the rest off-screen. Use True only for an explicit zoom, frame, or close-up request; highlighting and dimming alone do not request a zoom."
        ),
    ] = False,
) -> dict:
    """
    Highlights individual nodes by node_ids, a neighbourhood, a route, or the nodes of a subgraph, and dims everything else.

    Use this to focus on nodes or show a path WITHOUT extracting a subgraph: the
    whole network stays on screen and every analysis still runs on it. Extract
    (`subgraph_*`) only when the user wants later analysis restricted to the
    subset.

    The highlight is a saved channel like color or size: it persists through
    later `visualization_set_*` calls and re-renders, and a new call replaces it.
    Remove it with `visualization_reset_style(targets=['highlight'])`.

    Returns:
        dict: A summary of the re-rendered drawing; `legend.highlight` reports how many
        nodes and edges are highlighted.
    """
    if (node_ids is None) == (subgraph_id is None):
        raise ValueError(
            "Give exactly one of node_ids or subgraph_id; got "
            f"node_ids={'set' if node_ids is not None else 'None'}, "
            f"subgraph_id={subgraph_id!r}."
        )
    with get_db_context() as db:
        if subgraph_id is not None:
            node_ids = view_state.subgraph_members(network_id, subgraph_id, db)
        config = view_state.resolve_highlight(
            network_id, db, node_ids, edges, neighbor_hops, dim_opacity, color
        )
        vis_data = visualization_builder.build_visualization(
            db, network_id, highlight_config=config, with_quality=True
        )
        vis_data["network_id"] = network_id
        if zoom_to:
            vis_data["viewport"] = view_state.viewport_directive(
                "nodes", config["node_ids"]
            )
            vis_data["view"] = (
                "The view now frames the highlighted nodes; "
                "no visualization_set_viewport call is needed. To show the whole "
                "network again later, call visualization_set_viewport(target='all'); "
                "visualization_reset_style does not touch the zoom."
            )
        return visualization_builder.drawing_receipt(vis_data)


@mcp.tool()
@handle_tool_errors
def visualization_set_filter(
    network_id: NetworkId,
    node_attribute: Annotated[
        Optional[str],
        Field(
            description="Node attribute the node condition reads, e.g. 'degree', 'pagerank', 'louvain_community'. Nodes outside the condition are dimmed or hidden, with their edges. Omit for no node condition."
        ),
    ] = None,
    node_min: Annotated[
        Optional[float],
        Field(
            description="Keep nodes whose node_attribute is at least this. Raising it shows fewer nodes. Omit for no lower bound."
        ),
    ] = None,
    node_max: Annotated[
        Optional[float],
        Field(
            description="Keep nodes whose node_attribute is at most this. Lowering it shows fewer nodes. Omit for no upper bound."
        ),
    ] = None,
    node_categories: Annotated[
        Optional[List[str]],
        Field(
            description="For a categorical node_attribute: keep nodes whose value is one of these, e.g. ['3', '5'] for two communities."
        ),
    ] = None,
    edge_attribute: Annotated[
        Optional[str],
        Field(
            description="Numeric edge attribute the edge condition reads: 'weight' (the imported weight) or any numeric edge attribute from network_list_edge_attributes. Omit for no edge condition."
        ),
    ] = None,
    edge_min: Annotated[
        Optional[float],
        Field(
            description="Keep edges whose edge_attribute is at least this. Raising it removes weak edges and thins a hairball; nodes may be left with no edge (reported as isolated_nodes)."
        ),
    ] = None,
    edge_max: Annotated[
        Optional[float],
        Field(
            description="Keep edges whose edge_attribute is at most this. Omit for no upper bound."
        ),
    ] = None,
    mode: Annotated[
        Literal["dim", "hide"],
        Field(
            description="'dim' (default) draws filtered-out elements faintly, so what was removed stays in context. 'hide' does not draw them."
        ),
    ] = "dim",
    isolated: Annotated[
        Literal["keep", "dim", "hide"],
        Field(
            description="Nodes that pass the node condition but lose every edge to the edge condition. 'keep' (default) draws them normally, 'dim' draws them faintly, 'hide' does not draw them."
        ),
    ] = "keep",
    dim_opacity: Annotated[
        float,
        Field(
            ge=0,
            le=1,
            description="Opacity of dimmed elements: 0 is invisible, 1 does not dim at all.",
        ),
    ] = view_state.DEFAULT_DIM_OPACITY,
) -> dict:
    """
    Shows only the nodes and edges whose attributes are in range, and dims or hides the rest.

    A view, like visualization_highlight: the network, the layout and every
    analysis stay on the whole network. Use it to look at a threshold before
    deciding, e.g. "only nodes with degree 5 or more" or "drop edges with weight
    under 0.3". To make the result a network of its own (so later analysis runs
    on it), call the extraction calls listed in `extract_with`, then
    visualization_switch_network to show it.

    One node condition and one edge condition at most; a new call replaces the
    whole filter. The filter is a saved channel separate from the highlight,
    so both can be on at once. Remove it with
    `visualization_reset_style(targets=['filter'])`.

    Returns:
        dict: A summary of the re-rendered drawing; `legend.filter` reports how many
        nodes and edges pass and how many nodes the edge condition left isolated,
        and `extract_with` lists the extraction calls that keep the same elements.
    """
    with get_db_context() as db:
        config = view_filter.resolve_filter(
            network_id,
            db,
            node_attribute=node_attribute,
            node_min=node_min,
            node_max=node_max,
            node_categories=node_categories,
            edge_attribute=edge_attribute,
            edge_min=edge_min,
            edge_max=edge_max,
            mode=mode,
            isolated=isolated,
            dim_opacity=dim_opacity,
        )
        vis_data = visualization_builder.build_visualization(
            db, network_id, filter_config=config, with_quality=True
        )
        vis_data["network_id"] = network_id
        vis_data["extract_with"] = view_filter.extraction_calls(network_id, config)
        return visualization_builder.drawing_receipt(vis_data)


@mcp.tool()
@handle_tool_errors
def visualization_set_viewport(
    network_id: NetworkId,
    target: Annotated[
        Literal["all", "nodes", "highlighted"],
        Field(
            description="'all' fits the whole network (reset zoom). 'nodes' frames node_ids. 'highlighted' frames the current highlight."
        ),
    ] = "all",
    node_ids: Annotated[
        Optional[List[str]],
        Field(
            description="For target='nodes': exact node IDs to frame. One node zooms in on it and its surroundings."
        ),
    ] = None,
    padding: Annotated[
        float,
        Field(
            ge=0,
            le=2,
            description="Margin around the framed nodes as a fraction of their extent; larger shows more context.",
        ),
    ] = view_state.DEFAULT_VIEWPORT_PADDING,
) -> dict:
    """
    Moves the user's view (zoom and pan) to frame some nodes, or back to the whole network.

    This is the tool for "zoom in on X", "show me that area", or "zoom out". It
    changes nothing else: no data, style, or layout. The move applies once;
    the user can pan and zoom freely afterwards, and later renders keep their
    view. Layout `scale`/`center` parameters are not a zoom and have no visible
    effect.

    Returns:
        dict: A summary of the drawing with a `viewport` instruction for the canvas.
    """
    with get_db_context() as db:
        from common import models

        if target == "nodes":
            if not node_ids:
                raise ValueError("target='nodes' needs node_ids")
            known = {
                row[0]
                for row in db.query(models.Node.node_id)
                .filter(models.Node.network_id == network_id)
                .all()
            }
            missing = [n for n in node_ids if n not in known]
            if missing:
                raise ValueError(
                    f"Unknown node ID(s): {', '.join(missing[:10])}. "
                    "Use node_search to resolve labels to exact IDs."
                )
            directive = view_state.viewport_directive("nodes", node_ids, padding)
        elif target == "highlighted":
            network = db.get(models.Network, network_id)
            highlighted = ((network and network.last_highlight_config) or {}).get(
                "node_ids"
            )
            if not highlighted:
                raise ValueError(
                    "Nothing is highlighted; call visualization_highlight first "
                    "or use target='nodes'."
                )
            directive = view_state.viewport_directive("nodes", highlighted, padding)
        else:
            directive = view_state.viewport_directive("fit", [], padding)

        vis_data = visualization_builder.build_visualization(
            db, network_id, with_quality=True
        )
        vis_data["network_id"] = network_id
        vis_data["viewport"] = directive
        framed = "the whole network" if target == "all" else "the requested nodes"
        vis_data["view"] = (
            f"The view now shows {framed}; no further visualization_set_viewport "
            "call is needed."
        )
        return visualization_builder.drawing_receipt(vis_data)
