from common import models

# Mock Data
GRAPHML_CONTENT = """<?xml version="1.0" encoding="UTF-8"?>
<graphml xmlns="http://graphml.graphdrawing.org/xmlns"
    xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
    xsi:schemaLocation="http://graphml.graphdrawing.org/xmlns
     http://graphml.graphdrawing.org/xmlns/1.0/graphml.xsd">
  <graph id="G" edgedefault="directed">
    <node id="n0"/>
    <node id="n1"/>
    <edge source="n0" target="n1"/>
  </graph>
</graphml>"""


def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def _imported(client, db) -> int:
    """A network saved through the upload pipeline's routes (ADR 0035)."""
    network = models.Network(name="Endpoints")
    db.add(network)
    db.commit()
    response = client.post(
        f"/api/v1/networks/{network.id}/import", content=GRAPHML_CONTENT.encode()
    )
    assert response.status_code == 200, response.text
    return response.json()["network_id"]


def test_initial_layout_is_recorded_in_metadata(client, db):
    network_id = _imported(client, db)

    response = client.post(f"/api/v1/networks/{network_id}/layout/initial")

    assert response.status_code == 200, response.text
    layout_name = response.json()["layout"]
    meta_response = client.get(f"/api/v1/networks/{network_id}/metadata")
    assert meta_response.status_code == 200
    meta = meta_response.json()
    assert meta["id"] == network_id
    assert meta["last_layout_name"] == layout_name


def test_missing_network(client):
    response = client.get("/api/v1/networks/999999/metadata")
    assert response.status_code == 404


def test_export_network_returns_graphml(client, db):
    network_id = _imported(client, db)

    response = client.get(f"/api/v1/networks/{network_id}/export")

    assert response.status_code == 200
    graphml = response.json()["graphml"]
    assert "<graphml" in graphml
    assert 'id="n0"' in graphml and 'id="n1"' in graphml


def test_export_missing_network_is_404(client):
    response = client.get("/api/v1/networks/999999/export")
    assert response.status_code == 404
