"""Attribute values: save, load, stats and deletion round trip."""

import pytest

from app.logic import attributes
from app.logic.importer import parse_and_save_graphml
from common import models

GRAPHML = """<?xml version="1.0" encoding="UTF-8"?>
<graphml xmlns="http://graphml.graphdrawing.org/xmlns">
  <key id="g" for="node" attr.name="group" attr.type="string"/>
  <key id="w" for="edge" attr.name="w2" attr.type="double"/>
  <graph id="G" edgedefault="undirected">
    <node id="a"><data key="g">x</data></node>
    <node id="b"><data key="g">x</data></node>
    <node id="c"><data key="g">y</data></node>
    <edge source="a" target="b"><data key="w">1.5</data></edge>
    <edge source="b" target="c"><data key="w">3.0</data></edge>
  </graph>
</graphml>
"""


@pytest.fixture
def network_id(db):
    return parse_and_save_graphml(1, GRAPHML, db)


def _db_ids(db, network_id):
    return dict(
        db.query(models.Node.node_id, models.Node.id)
        .filter(models.Node.network_id == network_id)
        .all()
    )


def test_float_values_round_trip_and_replace(db, network_id):
    ids = _db_ids(db, network_id)
    attributes.bulk_save_node_attributes(
        network_id, "score", "float", {ids["a"]: 1, ids["b"]: 2}, db
    )
    assert attributes.load_node_attribute_values(network_id, "score", db) == {
        "a": 1.0,
        "b": 2.0,
    }
    attributes.bulk_save_node_attributes(
        network_id, "score", "float", {ids["c"]: 5}, db
    )
    assert attributes.load_node_attribute_values(network_id, "score", db) == {"c": 5.0}


def test_text_values_and_their_stats(db, network_id):
    assert attributes.load_node_attribute_values(network_id, "group", db) == {
        "a": "x",
        "b": "x",
        "c": "y",
    }
    stats = attributes.get_specific_attribute_stats(
        network_id, "group", *attributes.tables.NODE_TABLES, db
    )
    assert stats["stats"] == {"unique_count": 2, "top_values": ["x", "y"]}


def test_edge_listing_carries_float_range_and_core_weight(db, network_id):
    listing = {
        a["name"]: a
        for a in attributes.get_attribute_stats(
            network_id, *attributes.tables.EDGE_TABLES, db
        )
    }
    assert listing["w2"]["stats"] == {"min": 1.5, "max": 3.0}
    assert listing["weight"]["measurement"] == "quantitative"


def test_unknown_type_is_refused(db, network_id):
    with pytest.raises(ValueError, match="Unsupported attribute type"):
        attributes.bulk_save_node_attributes(network_id, "n", "int", {1: 1}, db)


def test_clear_network_data_removes_values_and_keeps_definitions(db, network_id):
    attributes.clear_network_data(network_id, db)
    assert db.query(models.Node).filter_by(network_id=network_id).count() == 0
    assert db.query(models.NodeAttributeValue).count() == 0
    assert db.query(models.NodeTextAttributeValue).count() == 0
    assert db.query(models.EdgeFloatAttributeValue).count() == 0
    assert db.query(models.NodeAttribute).filter_by(network_id=network_id).count()
