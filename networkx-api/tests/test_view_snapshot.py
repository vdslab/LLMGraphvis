"""Capturing and restoring a network's display state (ADR 0028)."""

from test_layout_parameters import setup_graph

from app.logic import layout as layout_logic
from app.logic import view_snapshot
from common import models


def test_restore_brings_back_styles_and_overwritten_coordinates(db):
    setup_graph(db)
    layout_logic.calculate_layout(1, "spring", db, {"seed": 1})
    network = db.get(models.Network, 1)
    network.last_node_color_config = {"attribute": "group"}
    db.commit()
    before = view_snapshot.capture(1, db)
    assert before["layout_name"] == "spring" and len(before["positions"]) == 6
    assert before["layout_cache"]["computation_params"]["layout_name"] == "spring"

    layout_logic.calculate_layout(1, "spring", db, {"seed": 99}, force=True)
    network.last_node_color_config = None
    network.last_highlight_config = {"nodes": ["0"]}
    db.commit()
    assert view_snapshot.capture(1, db)["positions"] != before["positions"]

    result = view_snapshot.restore(1, before, db)

    after = view_snapshot.capture(1, db)
    assert result["nodes"] == 6
    assert after["positions"] == before["positions"]
    assert after["styles"] == before["styles"]
    assert after["layout_cache"] == before["layout_cache"]


def test_restore_skips_nodes_the_network_no_longer_has(db):
    setup_graph(db)
    snapshot = {
        "layout_name": "circular",
        "styles": {},
        "positions": {"n0": [1, 2], "ghost": [3, 4]},
    }
    assert view_snapshot.restore(1, snapshot, db)["nodes"] == 1
    assert db.get(models.Network, 1).last_layout_name == "circular"


def test_snapshot_routes(db, client):
    setup_graph(db)
    layout_logic.calculate_layout(1, "circular", db)
    snapshot = client.get("/api/v1/networks/1/view-snapshot").json()
    assert snapshot["layout_name"] == "circular"
    response = client.post("/api/v1/networks/1/view-snapshot", json=snapshot)
    assert response.status_code == 200 and response.json()["nodes"] == 6
    assert client.get("/api/v1/networks/999/view-snapshot").status_code == 404
