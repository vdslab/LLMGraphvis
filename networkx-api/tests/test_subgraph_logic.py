from sqlalchemy.orm import Session

from app.logic import subgraph
from common import models


def test_subgraph_fresh_view(db: Session):
    """Test 'Fresh View' (preserve_layout=False):
    - Should exclude 'x', 'y' from source.
    - Should exclude topological metrics (e.g. 'degree').
    - Should calculate new layout.
    """
    # 1. Setup Source Network
    network = models.Network(name="Source Network")
    db.add(network)
    db.commit()
    db.refresh(network)

    # Add Nodes with Layout and Metrics
    nodes = []
    for i in range(5):
        n = models.Node(network_id=network.id, node_id=str(i), label=str(i))
        db.add(n)
        nodes.append(n)
    db.commit()

    # Add Edges (Cycle)
    for i in range(5):
        e = models.Edge(
            network_id=network.id,
            edge_id=f"e{i}",
            source_node_id=nodes[i].id,
            target_node_id=nodes[(i + 1) % 5].id,
        )
        db.add(e)
    db.commit()

    # Add Attributes (x, y, degree)
    # Define Attributes
    attr_x = models.NodeAttribute(
        network_id=network.id, attribute_name="x", data_type="float", is_derived=True
    )
    attr_y = models.NodeAttribute(
        network_id=network.id, attribute_name="y", data_type="float", is_derived=True
    )
    attr_deg = models.NodeAttribute(
        network_id=network.id,
        attribute_name="degree",
        data_type="float",
        is_derived=True,
    )
    attr_custom = models.NodeAttribute(
        network_id=network.id, attribute_name="custom_score", data_type="float"
    )
    db.add_all([attr_x, attr_y, attr_deg, attr_custom])
    db.commit()

    # Add Values
    for n in nodes:
        # Layout values
        db.add(
            models.NodeAttributeValue(
                node_id=n.id,
                attribute_id=attr_x.id,
                float_value=models.NodeFloatAttributeValue(float_value=10.0),
            )
        )
        db.add(
            models.NodeAttributeValue(
                node_id=n.id,
                attribute_id=attr_y.id,
                float_value=models.NodeFloatAttributeValue(float_value=10.0),
            )
        )
        # Metric values
        db.add(
            models.NodeAttributeValue(
                node_id=n.id,
                attribute_id=attr_deg.id,
                float_value=models.NodeFloatAttributeValue(float_value=2.0),
            )
        )
        # Custom values (should be preserved)
        db.add(
            models.NodeAttributeValue(
                node_id=n.id,
                attribute_id=attr_custom.id,
                float_value=models.NodeFloatAttributeValue(float_value=99.0),
            )
        )
    db.commit()

    # 2. Create Subgraph (Fresh View)
    node_ids = ["0", "1", "2"]
    result = subgraph.create_subgraph_from_nodes(
        network.id, node_ids, db, suffix="Fresh", preserve_layout=False
    )
    new_net_id = result["new_network_id"]

    # 3. Verify
    # Check attributes existence in new network
    new_attrs = (
        db.query(models.NodeAttribute)
        .filter(models.NodeAttribute.network_id == new_net_id)
        .all()
    )
    attr_names = [a.attribute_name for a in new_attrs]

    # 'degree' should be GONE
    assert "degree" not in attr_names

    # 'x', 'y' should be GONE (excluded)
    assert "x" not in attr_names
    assert "y" not in attr_names

    # 'forceatlas2_x', 'forceatlas2_y' should be PRESENT because calculating new layout adds them!
    assert "forceatlas2_x" in attr_names
    assert "forceatlas2_y" in attr_names
    assert "custom_score" in attr_names

    # Check values
    new_nodes = db.query(models.Node).filter(models.Node.network_id == new_net_id).all()

    # Get custom score - should be 99.0
    custom_attr = next(a for a in new_attrs if a.attribute_name == "custom_score")
    val_custom = (
        db.query(models.NodeFloatAttributeValue)
        .join(models.NodeAttributeValue)
        .filter(
            models.NodeAttributeValue.node_id == new_nodes[0].id,
            models.NodeAttributeValue.attribute_id == custom_attr.id,
        )
        .first()
    )
    assert val_custom.float_value == 99.0

    # Get forceatlas2_x - should verify it created values
    spring_x_attr = next(a for a in new_attrs if a.attribute_name == "forceatlas2_x")
    val_sx = (
        db.query(models.NodeFloatAttributeValue)
        .join(models.NodeAttributeValue)
        .filter(
            models.NodeAttributeValue.node_id == new_nodes[0].id,
            models.NodeAttributeValue.attribute_id == spring_x_attr.id,
        )
        .first()
    )

    assert val_sx is not None
    assert isinstance(val_sx.float_value, float)


def test_subgraph_cutout_view(db: Session):
    """Test 'Cutout View' (preserve_layout=True):
    - Should KEEP 'x', 'y' from source.
    - Should exclude topological metrics (e.g. 'degree').
    """
    # 1. Setup Source Network
    network = models.Network(name="Source Cutout", last_layout_name="forceatlas2")
    db.add(network)
    db.commit()
    db.refresh(network)

    nodes = []
    for i in range(3):
        n = models.Node(network_id=network.id, node_id=str(i), label=str(i))
        db.add(n)
        nodes.append(n)
    db.commit()

    attr_x = models.NodeAttribute(
        network_id=network.id,
        attribute_name="forceatlas2_x",
        data_type="float",
        is_derived=True,
    )
    attr_y = models.NodeAttribute(
        network_id=network.id,
        attribute_name="forceatlas2_y",
        data_type="float",
        is_derived=True,
    )
    attr_deg = models.NodeAttribute(
        network_id=network.id,
        attribute_name="degree",
        data_type="float",
        is_derived=True,
    )
    db.add_all([attr_x, attr_y, attr_deg])
    db.commit()

    # Set explicit source positions
    source_pos = {"0": (1.0, 1.0), "1": (2.0, 2.0), "2": (3.0, 3.0)}

    for n in nodes:
        px, py = source_pos[n.node_id]
        db.add(
            models.NodeAttributeValue(
                node_id=n.id,
                attribute_id=attr_x.id,
                float_value=models.NodeFloatAttributeValue(float_value=px),
            )
        )
        db.add(
            models.NodeAttributeValue(
                node_id=n.id,
                attribute_id=attr_y.id,
                float_value=models.NodeFloatAttributeValue(float_value=py),
            )
        )
        db.add(
            models.NodeAttributeValue(
                node_id=n.id,
                attribute_id=attr_deg.id,
                float_value=models.NodeFloatAttributeValue(float_value=5.0),
            )
        )
    db.commit()

    # 2. Create Subgraph (Cutout View)
    result = subgraph.create_subgraph_from_nodes(
        network.id, ["0", "1"], db, suffix="Cutout", preserve_layout=True
    )
    new_net_id = result["new_network_id"]

    # 3. Verify
    new_attrs = (
        db.query(models.NodeAttribute)
        .filter(models.NodeAttribute.network_id == new_net_id)
        .all()
    )
    attr_names = [a.attribute_name for a in new_attrs]

    # 'degree' should be GONE
    assert "degree" not in attr_names

    # Layout coordinates should be PRESENT (preserve_layout keeps the
    # current layout's coordinate attributes)
    assert "forceatlas2_x" in attr_names
    assert "forceatlas2_y" in attr_names

    new_nodes = db.query(models.Node).filter(models.Node.network_id == new_net_id).all()
    node_map = {n.node_id: n for n in new_nodes}

    x_attr = next(a for a in new_attrs if a.attribute_name == "forceatlas2_x")

    # Verify values match source exactly
    n0 = node_map["0"]
    val_x0 = (
        db.query(models.NodeFloatAttributeValue)
        .join(models.NodeAttributeValue)
        .filter(
            models.NodeAttributeValue.node_id == n0.id,
            models.NodeAttributeValue.attribute_id == x_attr.id,
        )
        .first()
    )
    assert val_x0.float_value == 1.0


def test_cutout_view_keeps_attributes_its_inherited_styles_read(db: Session):
    """A cutout of a community-coloured network once failed to draw.

    The child inherited `last_node_color_config` naming `louvain_community`
    but not the derived attribute itself: "Missing required attributes".
    """
    from test_community import setup_clique_network

    from app.logic import visualizer
    from app.logic.community import calculate_community
    from app.logic.layout import calculate_layout

    setup_clique_network(db)
    community = calculate_community(1, "louvain", db, seed=1)
    calculate_layout(1, "circular", db)
    parent = visualizer.generate_visualization_data(
        1,
        db,
        layout_name=None,
        node_color_config={"attribute": community, "scale_type": "CATEGORICAL"},
    )
    parent_colors = {n["id"]: n["color"] for n in parent["nodes"]}

    child = subgraph.create_subgraph_from_nodes(
        1, ["n0", "n1", "n2"], db, suffix="Cutout", preserve_layout=True
    )["new_network_id"]

    # The parent's colour map named both communities; the child has one.
    drawn = visualizer.generate_visualization_data(child, db, layout_name=None)
    assert drawn["legend"]["node_color"]["attribute"] == community
    assert {n["id"]: n["color"] for n in drawn["nodes"]} == {
        k: parent_colors[k] for k in ("n0", "n1", "n2")
    }
    copied = (
        db.query(models.NodeAttribute)
        .filter_by(network_id=child, attribute_name=community)
        .one()
    )
    # Provenance travels with the values; the cache stamp does not.
    assert copied.is_derived and copied.derived_from == "community:louvain"
    assert copied.graph_state_hash is None
