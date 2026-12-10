"""Thumbnail positions of a layout, computed and thrown away (ADR 0055).

A layout choice offered with small previews must not change anything: the
coordinates are not saved, the network's last layout is not touched, and the
cache is not consulted. Choosing a preview is a call to the real `layout_*`
tool, so tuning replay (ADR 0016) still sees what was drawn.

A preview is a sketch: large networks are sampled by a random walk that keeps
their overall shape (ADR 0062), and iterative layouts stop early. It shows the
character of a layout (rings, groups, a hub-and-spoke), not the final picture.
"""

import random
from typing import Any, Dict

import networkx as nx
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
# A piece of the network smaller than this, or given fewer nodes than this,
# is left out of a sample.
MIN_PIECE = 10
# The sampling walk's chance, at each step, of resuming from a visited node.
WALK_RESTART = 0.15
# Steps the walk may take per node it should collect, before giving up.
WALK_STEPS_PER_NODE = 200


def _fill(sizes: list, limit: int) -> list:
    """Split `limit` in proportion to `sizes`, no share above its size.

    What a piece cannot use (it is smaller than its share) goes to the others.
    """
    shares = [0] * len(sizes)
    open_ = list(range(len(sizes)))
    remaining = limit
    while open_ and remaining > 0:
        total = sum(sizes[i] for i in open_)
        full = [i for i in open_ if remaining * sizes[i] / total >= sizes[i]]
        if not full:
            for i in open_:
                shares[i] = int(remaining * sizes[i] / total)
            # Rounding down leaves a few nodes; the largest pieces take them.
            for i in open_[: remaining - sum(shares[i] for i in open_)]:
                shares[i] += 1
            break
        for i in full:
            shares[i] = sizes[i]
            remaining -= sizes[i]
        open_ = [i for i in open_ if i not in full]
    return shares


def _shares(pieces: list, limit: int) -> list:
    """Nodes to draw from each piece of the network, largest piece first.

    Pieces too small to show a shape are left out, and so is any piece whose
    share would be one: a thumbnail whose edges are full of tiny islands
    squeezes the network's main body into its middle (ADR 0062).
    """
    pieces = [p for p in pieces if len(p) >= MIN_PIECE] or list(pieces[:1])
    while True:
        shares = _fill([len(p) for p in pieces], limit)
        if len(pieces) == 1 or shares[-1] >= MIN_PIECE:
            return list(zip(pieces, shares))
        pieces.pop()


def _walk_sample(G, limit: int, seed: int = 0) -> list:
    """Up to `limit` nodes that keep the shape of the whole network (ADR 0062).

    Breadth first from the top hub collects one hub's surroundings, which draw
    as a tree under every layout. A random walk spreads through the network
    instead and stays connected; restarting from a node it has already visited
    (rather than from the start) keeps it from circling one neighbourhood.
    Each connected piece gets its share, so the sample is as fragmented as the
    network and no more.
    """
    rng = random.Random(seed)
    pieces = sorted(
        nx.connected_components(G), key=lambda c: (-len(c), min(map(str, c)))
    )
    kept: list = []
    for piece, share in _shares(pieces, limit):
        if share >= len(piece):
            kept.extend(sorted(piece, key=str))
            continue
        sub = G.subgraph(piece)
        start = max(sub.nodes, key=lambda n: (sub.degree[n], str(n)))
        visited = {start: None}
        order = [start]
        current = start
        for _ in range(WALK_STEPS_PER_NODE * share):
            if len(order) >= share:
                break
            if rng.random() < WALK_RESTART:
                current = rng.choice(order)
            current = rng.choice(sorted(sub[current], key=str))
            if current not in visited:
                visited[current] = None
                order.append(current)
        kept.extend(order)
    return kept


def preview_layout(network_id: int, layout_name: str, db: Session) -> Dict[str, Any]:
    """Positions on [-1000, 1000] for a thumbnail of `layout_name`; nothing is saved."""
    spec = get_spec(layout_name)
    weight_attribute, _, G, _ = build_layout_graph(spec, network_id, db)
    total = G.number_of_nodes()
    if total == 0:
        raise ValueError(f"Network {network_id} has no nodes.")
    sampled = total > MAX_PREVIEW_NODES
    if sampled:
        G = G.subgraph(_walk_sample(G, MAX_PREVIEW_NODES, seed=network_id)).copy()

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
