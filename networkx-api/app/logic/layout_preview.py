"""Thumbnail positions of a layout, computed and thrown away (ADR 0055).

A layout choice offered with small previews must not change anything: the
coordinates are not saved, the network's last layout is not touched, and the
cache is not consulted. Choosing a preview is a call to the real `layout_*`
tool, so tuning replay (ADR 0016) still sees what was drawn.

A preview is a sketch: large networks are cut to their best-connected nodes and
iterative layouts stop early. It shows the character of a layout (rings, groups,
a hub-and-spoke), not the final picture.
"""

from typing import Any, Dict

from sqlalchemy.orm import Session

from .layout import build_layout_graph
from .layout_quality import normalize_like_renderer
from .layouts import get_spec
from .layouts.base import REMOVE_OVERLAP
from .layouts.profile import profile_graph

# Nodes drawn in a thumbnail; beyond this the best-connected nodes are kept.
MAX_PREVIEW_NODES = 300
# Edges drawn in a thumbnail; a dense graph is a grey disc long before this.
MAX_PREVIEW_EDGES = 1500
# Iterative layouts stop here: enough to show their shape, cheap enough to run
# several side by side while the user waits.
PREVIEW_ITERATIONS = 100
_ITERATION_KEYS = ("iterations", "max_iter")


def _snowball(G, limit: int) -> list:
    """Up to `limit` nodes grown outward from the hubs, breadth first.

    The top nodes by degree alone are rarely linked to each other in a large,
    sparse network, so their thumbnail is a cloud of dots that looks the same
    under every layout. Growing from each hub through its neighbours keeps the
    links that give a layout its shape.
    """
    degree = dict(G.degree)
    order = sorted(G.nodes, key=lambda n: (-degree[n], str(n)))
    kept: dict = {}
    for seed in order:
        if len(kept) >= limit:
            break
        if seed in kept:
            continue
        queue = [seed]
        kept[seed] = None
        while queue and len(kept) < limit:
            node = queue.pop(0)
            for neighbour in sorted(G[node], key=lambda n: (-degree[n], str(n))):
                if neighbour not in kept:
                    kept[neighbour] = None
                    queue.append(neighbour)
                    if len(kept) >= limit:
                        break
    return list(kept)


def preview_layout(network_id: int, layout_name: str, db: Session) -> Dict[str, Any]:
    """Positions on [-1000, 1000] for a thumbnail of `layout_name`; nothing is saved."""
    spec = get_spec(layout_name)
    weight_attribute, _, G, _ = build_layout_graph(spec, network_id, db)
    total = G.number_of_nodes()
    if total == 0:
        raise ValueError(f"Network {network_id} has no nodes.")
    sampled = total > MAX_PREVIEW_NODES
    if sampled:
        G = G.subgraph(_snowball(G, MAX_PREVIEW_NODES)).copy()

    params, _ = spec.tuned(G, profile_graph(G, weight_attribute))
    for key in _ITERATION_KEYS:
        if (
            isinstance(params.get(key), (int, float))
            and params[key] > PREVIEW_ITERATIONS
        ):
            params[key] = PREVIEW_ITERATIONS
    # Overlap removal needs drawn sizes and changes little at thumbnail scale.
    params[REMOVE_OVERLAP] = False
    if weight_attribute:
        params["weight"] = weight_attribute
    overrides: Dict[str, Any] = {}
    if spec.prepare:
        spec.prepare(G, network_id, overrides, db)
        params.update(overrides)
    params = {k: v for k, v in params.items() if k in spec.accepted}

    positions = normalize_like_renderer(spec.run(G, params, {}))
    edges = [[str(a), str(b)] for a, b in G.edges()][:MAX_PREVIEW_EDGES]
    return {
        "layout": spec.name,
        "nodes": [
            [str(n), round(x, 1), round(y, 1)] for n, (x, y) in positions.items()
        ],
        "edges": edges,
        "sampled": sampled,
        "total_nodes": total,
    }
