"""Layout previews compute positions and save nothing (ADR 0055)."""

import pytest
from test_layout_parameters import setup_graph

from app.logic import layout_preview
from common import models


def test_preview_returns_normalized_positions_and_saves_nothing(db):
    setup_graph(db)
    before = db.query(models.NodeAttribute).count()

    preview = layout_preview.preview_layout(1, "circular", db)

    assert preview["layout"] == "circular" and preview["total_nodes"] == 6
    assert len(preview["nodes"]) == 6 and not preview["sampled"]
    assert all(
        -1000 <= x <= 1000 and -1000 <= y <= 1000 for _, x, y in preview["nodes"]
    )
    assert len(preview["edges"]) == 5
    assert db.query(models.NodeAttribute).count() == before
    assert db.get(models.Network, 1).last_layout_name is None


def test_preview_samples_large_networks_and_caps_iterations(db, monkeypatch):
    setup_graph(db, n=12)
    monkeypatch.setattr(layout_preview, "MAX_PREVIEW_NODES", 5)
    preview = layout_preview.preview_layout(1, "forceatlas2", db)
    assert preview["sampled"] and len(preview["nodes"]) == 5
    assert preview["total_nodes"] == 12


def test_preview_rejects_unknown_layouts(db):
    setup_graph(db)
    with pytest.raises(ValueError, match="Unknown layout"):
        layout_preview.preview_layout(1, "nope", db)


def test_preview_route(db, client):
    setup_graph(db)
    response = client.get(
        "/api/v1/networks/1/layout-preview", params={"layout": "spring"}
    )
    assert response.status_code == 200 and response.json()["layout"] == "spring"
    assert (
        client.get(
            "/api/v1/networks/1/layout-preview", params={"layout": "nope"}
        ).status_code
        == 422
    )


def test_walk_sample_spreads_beyond_the_top_hub_and_stays_connected():
    import networkx as nx

    # A big hub with a long tail of leaves, and a separate, well-knit body.
    # Breadth first from the hub would take only its leaves (ADR 0062).
    G = nx.star_graph(60)
    body = nx.relabel_nodes(
        nx.connected_watts_strogatz_graph(200, 6, 0.1, seed=1), lambda n: f"b{n}"
    )
    G = nx.compose(G, body)
    G.add_edge(0, "b0")

    sample = layout_preview._walk_sample(G, 60, seed=1)

    assert len(sample) == 60
    assert nx.is_connected(G.subgraph(sample))
    # Breadth first would have taken none of the body.
    assert sum(str(n).startswith("b") for n in sample) >= 10


def test_walk_sample_drops_specks_and_shares_by_size():
    import networkx as nx

    big = nx.relabel_nodes(nx.cycle_graph(300), lambda n: f"a{n}")
    mid = nx.relabel_nodes(nx.cycle_graph(100), lambda n: f"m{n}")
    specks = [
        nx.relabel_nodes(nx.path_graph(3), lambda n, i=i: f"s{i}-{n}")
        for i in range(30)
    ]
    G = nx.union_all([big, mid, *specks])

    sample = layout_preview._walk_sample(G, 100, seed=3)

    assert len(sample) == 100
    assert not any(str(n).startswith("s") for n in sample)
    assert sum(str(n).startswith("a") for n in sample) == 75


def test_walk_sample_is_deterministic():
    import networkx as nx

    G = nx.connected_watts_strogatz_graph(500, 4, 0.2, seed=7)
    assert layout_preview._walk_sample(G, 80, seed=2) == layout_preview._walk_sample(
        G, 80, seed=2
    )


def test_walk_sample_spends_its_budget_on_a_fragmented_network():
    import networkx as nx

    # Forty pieces of twelve: none is large, all are worth drawing whole.
    G = nx.union_all(
        [
            nx.relabel_nodes(nx.cycle_graph(12), lambda n, i=i: f"p{i}-{n}")
            for i in range(40)
        ]
    )

    sample = layout_preview._walk_sample(G, 300, seed=0)

    assert len(sample) == 300
    pieces = [c for c in nx.connected_components(G.subgraph(sample))]
    assert all(len(c) >= layout_preview.MIN_PIECE for c in pieces)
