"""`get_node_details`, which `node_get_details` returns."""

from app.logic import importer, search
from common import models

SPARSE_GRAPHML = """<?xml version="1.0" encoding="UTF-8"?>
<graphml xmlns="http://graphml.graphdrawing.org/xmlns">
    <key id="d0" for="node" attr.name="full_attr" attr.type="string"/>
    <key id="d1" for="node" attr.name="sparse_attr" attr.type="string"/>
    <graph id="G" edgedefault="undirected">
        <node id="n0">
            <data key="d0">present</data>
        </node>
        <node id="n1">
            <data key="d0">present_too</data>
            <data key="d1">exists_here</data>
        </node>
    </graph>
</graphml>"""


def test_get_node_details_lists_every_attribute(db):
    network = models.Network(name="Sparse")
    db.add(network)
    db.commit()
    network_id = importer.parse_and_save_graphml(network.id, SPARSE_GRAPHML, db)

    details = search.get_node_details(network_id, "n0", db)

    assert details["id"] == "n0"
    assert details["attributes"]["full_attr"] == "present"
    # An attribute the node has no value for is listed as None, not omitted.
    assert "sparse_attr" in details["attributes"]
    assert details["attributes"]["sparse_attr"] is None


def test_get_node_details_unknown_node_is_none(db):
    assert search.get_node_details(999, "non_existent_node", db) is None
