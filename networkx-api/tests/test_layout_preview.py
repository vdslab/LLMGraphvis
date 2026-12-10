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


def test_snowball_sample_keeps_links_that_top_degree_would_lose():
    import networkx as nx

    # Two stars whose centres are far apart: the top two by degree are the two
    # centres, which share no edge; the snowball keeps one star connected.
    G = nx.disjoint_union(nx.star_graph(5), nx.star_graph(4))
    sample = layout_preview._snowball(G, 4)
    assert len(sample) == 4
    assert G.subgraph(sample).number_of_edges() == 3
