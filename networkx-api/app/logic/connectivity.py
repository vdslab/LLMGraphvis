"""Connectivity calculations; they never mutate graphs.

With `save=True` a result is also saved as a derived attribute (ADR 0052):
component ids, articulation-point flags on nodes, bridge flags on edges.
"""

from collections import Counter

import networkx as nx

from app.logic.attribute_semantics import CATEGORICAL

from . import derived
from .utils.graph_builder import build_graph_from_db

_COMPONENTS = {
    "connected_components": (nx.connected_components, False),
    "weakly_connected_components": (nx.weakly_connected_components, True),
    "strongly_connected_components": (nx.strongly_connected_components, True),
}

# kind -> (saved attribute, provenance)
_COMPONENT_ATTRIBUTES = {
    "connected_components": ("connected_component", "component:connected"),
    "weakly_connected_components": (
        "weakly_connected_component",
        "component:weakly_connected",
    ),
    "strongly_connected_components": (
        "strongly_connected_component",
        "component:strongly_connected",
    ),
}


def components(network_id, db, kind, limit=10, node_limit=50, save=False):
    """The largest `limit` components, each listing at most `node_limit` IDs.

    Results do not grow with the network (ADR 0024): `size_distribution` maps
    component size -> number of components and always covers every component,
    so "how fragmented is it" is answered without listing thousands of IDs.
    Components are numbered by size, so with `save` id "0" is the largest.
    """
    function, directed = _COMPONENTS[kind]
    graph = build_graph_from_db(network_id, db)
    if graph.is_directed() != directed:
        choices = (
            "analysis_weakly_connected_components or "
            "analysis_strongly_connected_components"
            if graph.is_directed()
            else "analysis_connected_components"
        )
        raise ValueError(f"Incompatible graph direction. Use {choices}.")
    groups = sorted(
        (sorted(group) for group in function(graph)),
        key=lambda group: (-len(group), group),
    )
    listed = [
        {
            "size": len(group),
            "node_ids": group[:node_limit],
            "omitted_nodes": max(0, len(group) - node_limit),
        }
        for group in groups[:limit]
    ]
    sizes = Counter(len(group) for group in groups)
    result = {
        "components": listed,
        "count": len(groups),
        "omitted": len(groups) - len(listed),
        "size_distribution": {
            str(size): sizes[size] for size in sorted(sizes, reverse=True)
        },
        "is_directed": directed,
    }
    if save:
        name, source = _COMPONENT_ATTRIBUTES[kind]
        ids = {node: str(index) for index, group in enumerate(groups) for node in group}
        result["saved_attribute"] = derived.save_node_values(
            network_id, name, ids, db, derived_from=source
        )
    return result


def _undirected_graph(network_id, db):
    graph = build_graph_from_db(network_id, db)
    if graph.is_directed():
        raise ValueError(
            "This operation requires an undirected graph; no conversion was made."
        )
    return graph


def bridges(network_id, db, limit=50, save=False):
    graph = _undirected_graph(network_id, db)
    edges = sorted(sorted(edge) for edge in nx.bridges(graph))
    result = {
        "bridges": edges[:limit],
        "count": len(edges),
        "omitted": max(0, len(edges) - limit),
    }
    if save:
        found = {tuple(edge) for edge in edges}
        flags = {
            (u, v): derived.flag((u, v) in found or (v, u) in found)
            for u, v in graph.edges()
        }
        result["saved_attribute"] = derived.save_edge_values(
            network_id,
            "is_bridge",
            flags,
            db,
            directed=False,
            derived_from="structure:bridge",
            measurement=CATEGORICAL,
        )
    return result


def articulation_points(network_id, db, limit=50, save=False):
    """Cut vertices, those whose removal leaves the most extra pieces first.

    Removing a cut vertex adds one piece per biconnected component it belongs
    to, minus one, so one linear pass ranks them all.
    """
    graph = _undirected_graph(network_id, db)
    membership = Counter(
        node for block in nx.biconnected_components(graph) for node in block
    )
    points = [node for node, blocks in membership.items() if blocks > 1]
    ranked = sorted(points, key=lambda node: (-membership[node], node))
    result = {
        "node_ids": ranked[:limit],
        "pieces_added": {node: membership[node] - 1 for node in ranked[:limit]},
        "count": len(points),
        "omitted": max(0, len(points) - limit),
    }
    if save:
        cut = set(points)
        result["saved_attribute"] = derived.save_node_values(
            network_id,
            "is_articulation_point",
            {node: derived.flag(node in cut) for node in graph},
            db,
            derived_from="structure:articulation_point",
            measurement=CATEGORICAL,
        )
    return result


def transitivity(network_id, db):
    graph = _undirected_graph(network_id, db)
    return {"transitivity": nx.transitivity(graph)}
