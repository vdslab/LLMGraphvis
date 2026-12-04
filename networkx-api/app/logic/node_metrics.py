"""Node metrics that save more than one attribute: HITS and structural holes.

Both are saved as derived attributes (ADR 0052) and return what they saved in
`saved_attributes`, with a short ranking of each.
"""

import math

import networkx as nx

from . import derived
from .result_shaping import shaped_per_node
from .utils.graph_builder import build_graph_from_db


def hits(network_id, db, max_iter=100, tol=1e-8, limit=10):
    """HITS hub and authority scores, saved as `hits_hub` and `hits_authority`."""
    graph = build_graph_from_db(network_id, db)
    if graph.number_of_edges() == 0:
        raise ValueError(
            "HITS needs at least one edge; this network has none, so every "
            "score would be undefined."
        )
    try:
        hubs, authorities = nx.hits(graph, max_iter=max_iter, tol=tol)
    except nx.PowerIterationFailedConvergence:
        raise ValueError(
            f"HITS did not converge within max_iter={max_iter} (tol={tol}). "
            "Retry with a larger max_iter, for example 1000, or a larger tol."
        ) from None
    params = {"max_iter": max_iter, "tol": tol}
    for name, values in (("hits_hub", hubs), ("hits_authority", authorities)):
        derived.save_node_values(
            network_id,
            name,
            values,
            db,
            derived_from=f"centrality:{name}",
            params=params,
        )
    return {
        "saved_attributes": ["hits_hub", "hits_authority"],
        "hubs": shaped_per_node(hubs, limit, key="top"),
        "authorities": shaped_per_node(authorities, limit, key="top"),
        "is_directed": graph.is_directed(),
        "note": (
            None
            if graph.is_directed()
            else "On an undirected network hub and authority scores are equal."
        ),
    }


def structural_holes(network_id, db, weight=None, limit=10):
    """Burt's constraint and effective size, saved as attributes of those names.

    Isolated nodes get no value (networkx returns NaN for them).
    """
    weight = None if weight == "none" else weight
    graph = build_graph_from_db(network_id, db, weight_attribute=weight)
    if weight and any(
        not math.isfinite(d[weight]) or d[weight] < 0
        for _, _, d in graph.edges(data=True)
    ):
        raise ValueError(
            f"Edge attribute '{weight}' must hold finite nonnegative tie "
            "strengths to be used by structural-hole measures."
        )
    constraint = nx.constraint(graph, weight=weight)
    effective = nx.effective_size(graph, weight=weight)
    params = {"weight": weight}
    results = {}
    for name, values in (("constraint", constraint), ("effective_size", effective)):
        finite = {n: v for n, v in values.items() if not math.isnan(v)}
        derived.save_node_values(
            network_id,
            name,
            finite,
            db,
            derived_from=f"centrality:{name}",
            params=params,
            weight=weight,
        )
        results[name] = finite
    return {
        "saved_attributes": ["constraint", "effective_size"],
        # The lowest constraint first: those are the brokers.
        "constraint": shaped_per_node(
            results["constraint"], limit, key="lowest", ascending=True
        ),
        "effective_size": shaped_per_node(
            results["effective_size"], limit, key="highest"
        ),
        "nodes_without_value": len(graph) - len(results["constraint"]),
        "weight": weight,
        "is_directed": graph.is_directed(),
    }
