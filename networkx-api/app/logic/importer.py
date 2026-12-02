import datetime
import itertools
from collections import defaultdict

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.logic.parsing.graphml_parser import GraphMLParser
from common import models

from .attribute_semantics import MeasurementProfiler
from .attributes import ensure_attributes


def chunked_iterable(iterable, size):
    """Yield chunks of size from iterable."""
    it = iter(iterable)
    while True:
        chunk = tuple(itertools.islice(it, size))
        if not chunk:
            break
        yield chunk


def _unique_edge_id(source: str, target: str, taken: set) -> str:
    """The stored edge id "source-target", made unique within the network.

    Node ids may contain "-", so two edges can spell the same string
    ("a-b"->"c" and "a"->"b-c"); the later one gets a "#n" suffix rather than
    violating the per-network uniqueness of `edges.edge_id`. Edges that do not
    collide keep the plain form.
    """
    edge_id = base = f"{source}-{target}"
    n = 2
    while edge_id in taken:
        edge_id = f"{base}#{n}"
        n += 1
    taken.add(edge_id)
    return edge_id


def parse_and_save_graphml(network_id: int, graphml_content: str, db: Session):
    # 1. Parse using dedicated parser
    parser = GraphMLParser()
    try:
        parsed_data = parser.parse(graphml_content)
        G = parsed_data.graph
    except ValueError as e:
        raise ValueError(f"Failed to parse GraphML: {e}")

    if G.is_multigraph():
        raise ValueError(
            "Parallel edges are not supported by this application's simple-graph "
            "storage. Aggregate them explicitly before importing; no data was saved."
        )

    # Access metadata from parser result
    network_desc = parsed_data.network_message
    node_descs = parsed_data.node_messages
    edge_descs = parsed_data.edge_messages
    node_attr_descs = parsed_data.node_attr_descriptions
    edge_attr_descs = parsed_data.edge_attr_descriptions

    node_attr_types = {}
    edge_attr_types = {}
    # Each attribute's values are profiled in the passes below, so its
    # measurement is known without reading the values back.
    node_profiles = defaultdict(MeasurementProfiler)
    edge_profiles = defaultdict(MeasurementProfiler)

    # Pre-register description attribute as string if we found any
    if node_descs:
        node_attr_types["description"] = "string"
    if edge_descs:
        edge_attr_types["description"] = "string"

    # Wrap writes in a single transaction to reduce commit overhead
    # Check if transaction is already active (e.g. during tests)
    ctx = db.begin_nested() if db.in_transaction() else db.begin()
    with ctx:
        # Ensure Network exists in DB
        network = (
            db.query(models.Network).filter(models.Network.id == network_id).first()
        )

        final_network_id = network_id

        if not network:
            # Should typically exist if called from Backend, but if not, create it
            network = models.Network(id=network_id, name=f"Network {network_id}")
            db.add(network)
            db.flush()
        else:
            # Check if network already has data (nodes)
            existing_node_count = (
                db.query(models.Node)
                .filter(models.Node.network_id == network_id)
                .count()
            )
            if existing_node_count > 0:
                # COLLISION: Network exists and has data.
                # Create a NEW network instead of overwriting.
                new_network = models.Network(
                    name=(
                        f"{network.name} (Uploaded "
                        f"{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')})"
                    )
                )
                db.add(new_network)
                db.flush()
                final_network_id = new_network.id

                # Note: We do NOT delete the old data. We just switch to a new ID.
            else:
                # Network exists but is empty (e.g. created by Backend chat
                # initialization).
                # No content update needed for Network table anymore.
                pass

        # Update Network Description if found
        network_for_update = (
            db.query(models.Network)
            .filter(models.Network.id == final_network_id)
            .first()
        )
        network_for_update.is_directed = G.is_directed()
        if network_desc and network_for_update:
            network_for_update.description = network_desc

        network_id = (
            final_network_id  # Use the confirmed ID for all subsequent operations
        )

        # --- 1. Bulk Insert Nodes with ID Return ---
        # We use chunks to avoid massive SQL statements
        CHUNK_SIZE = 5000
        node_map = {}  # node_id_str -> db_id

        # 1st Pass: Nodes
        for chunk in chunked_iterable(G.nodes(data=True), CHUNK_SIZE):
            nodes_data = []
            for node_id, data in chunk:
                # Inject Description
                n_id_str = str(node_id)
                if n_id_str in node_descs:
                    data["description"] = node_descs[n_id_str]

                nodes_data.append(
                    {
                        "network_id": network_id,
                        "node_id": n_id_str,
                        "label": data.get("label", n_id_str),
                    }
                )

                # Track attribute type inference during the first pass to avoid extra
                # scans
                for key, val in data.items():
                    if key == "label":
                        continue
                    node_profiles[key].add(val)
                    if key not in node_attr_types:
                        node_attr_types[key] = "float"
                    if node_attr_types[key] == "float":
                        if not isinstance(val, (int, float)) or isinstance(val, bool):
                            node_attr_types[key] = "string"

            if nodes_data:
                stmt = (
                    insert(models.Node)
                    .values(nodes_data)
                    .returning(models.Node.node_id, models.Node.id)
                )
                # No on_conflict needed as we are inserting into a fresh (or verified
                # empty) network ID space
                result = db.execute(stmt)
                for row in result:
                    node_map[row.node_id] = row.id

        # --- 2. Bulk Insert Edges with ID Return ---
        # Keyed by the endpoints' db ids: the stored "u-v" string is ambiguous
        # when node ids contain "-" ("a-b"->"c" and "a"->"b-c").
        edge_map = {}  # (source_db_id, target_db_id) -> edge db_id
        taken_edge_ids = set()

        for chunk in chunked_iterable(G.edges(data=True), CHUNK_SIZE):
            edges_data = []
            for u, v, data in chunk:
                u_str, v_str = str(u), str(v)

                # Descriptions are keyed by the XML's source/target order, which
                # an undirected graph may hand back reversed.
                desc = edge_descs.get((u_str, v_str))
                if not desc and not G.is_directed():
                    desc = edge_descs.get((v_str, u_str))

                if desc:
                    data["description"] = desc

                if u_str in node_map and v_str in node_map:
                    edges_data.append(
                        {
                            "network_id": network_id,
                            "edge_id": _unique_edge_id(u_str, v_str, taken_edge_ids),
                            "source_node_id": node_map[u_str],
                            "target_node_id": node_map[v_str],
                            "weight": float(data.get("weight", 1.0)),
                        }
                    )

                    for key, val in data.items():
                        if key == "weight":
                            continue
                        edge_profiles[key].add(val)
                        if key not in edge_attr_types:
                            edge_attr_types[key] = "float"
                        if edge_attr_types[key] == "float":
                            if not isinstance(val, (int, float)) or isinstance(
                                val, bool
                            ):
                                edge_attr_types[key] = "string"

            if edges_data:
                stmt = (
                    insert(models.Edge)
                    .values(edges_data)
                    .returning(
                        models.Edge.source_node_id,
                        models.Edge.target_node_id,
                        models.Edge.id,
                    )
                )
                result = db.execute(stmt)
                for row in result:
                    edge_map[(row.source_node_id, row.target_node_id)] = row.id

        # --- 3. Process Attributes ---
        node_attr_map = ensure_attributes(
            network_id,
            node_attr_types,
            models.NodeAttribute,
            db,
            commit=False,
            descriptions=node_attr_descs,
            measurements={k: p.result() for k, p in node_profiles.items()},
        )
        edge_attr_map = ensure_attributes(
            network_id,
            edge_attr_types,
            models.EdgeAttribute,
            db,
            commit=False,
            descriptions=edge_attr_descs,
            measurements={k: p.result() for k, p in edge_profiles.items()},
        )

        # --- 3b. Bulk Insert Attribute Values ---

        # Prepare data for NodeAttributeValue
        # We iterate nodes again.

        # Chunks for Attributes
        for chunk in chunked_iterable(G.nodes(data=True), CHUNK_SIZE):
            nav_data = []  # (node_id_str, attr_name, value) for processing

            # Prepare Batch 1: NodeAttributeValue parents
            batch_nav_inserts = []

            for node_id, data in chunk:
                db_node_id = node_map.get(str(node_id))
                if not db_node_id:
                    continue  # Should not happen

                for key, value in data.items():
                    if key == "label":
                        continue
                    if key in node_attr_map:
                        batch_nav_inserts.append(
                            {"node_id": db_node_id, "attribute_id": node_attr_map[key]}
                        )
                        nav_data.append((db_node_id, key, value))

            if batch_nav_inserts:
                # Insert Parents and get IDs
                stmt = (
                    insert(models.NodeAttributeValue)
                    .values(batch_nav_inserts)
                    .returning(
                        models.NodeAttributeValue.id,
                        models.NodeAttributeValue.node_id,
                        models.NodeAttributeValue.attribute_id,
                    )
                )
                result = db.execute(stmt)

                # Map (node_id, attr_id) -> nav_id
                local_nav_map = {}
                for row in result:
                    local_nav_map[(row.node_id, row.attribute_id)] = row.id

                # Prepare Batch 2: Children (Float/Text)
                node_float_vals = []
                node_text_vals = []

                for db_node_id, key, value in nav_data:
                    attr_id = node_attr_map[key]
                    nav_id = local_nav_map.get((db_node_id, attr_id))

                    if nav_id:
                        if isinstance(value, (int, float)) and not isinstance(
                            value, bool
                        ):
                            node_float_vals.append(
                                {
                                    "node_attribute_value_id": nav_id,
                                    "float_value": float(value),
                                }
                            )
                        else:
                            node_text_vals.append(
                                {
                                    "node_attribute_value_id": nav_id,
                                    "text_value": str(value),
                                }
                            )

                if node_float_vals:
                    db.execute(
                        insert(models.NodeFloatAttributeValue).values(node_float_vals)
                    )
                if node_text_vals:
                    db.execute(
                        insert(models.NodeTextAttributeValue).values(node_text_vals)
                    )

        # Edge Attributes
        for chunk in chunked_iterable(G.edges(data=True), CHUNK_SIZE):
            eav_data = []
            batch_eav_inserts = []

            for u, v, data in chunk:
                endpoints = (node_map.get(str(u)), node_map.get(str(v)))
                if endpoints in edge_map:
                    db_edge_id = edge_map[endpoints]
                    for key, value in data.items():
                        if key == "weight":
                            continue
                        if key in edge_attr_map:
                            batch_eav_inserts.append(
                                {
                                    "edge_id": db_edge_id,
                                    "attribute_id": edge_attr_map[key],
                                }
                            )
                            eav_data.append((db_edge_id, key, value))

            if batch_eav_inserts:
                stmt = (
                    insert(models.EdgeAttributeValue)
                    .values(batch_eav_inserts)
                    .returning(
                        models.EdgeAttributeValue.id,
                        models.EdgeAttributeValue.edge_id,
                        models.EdgeAttributeValue.attribute_id,
                    )
                )
                result = db.execute(stmt)

                local_eav_map = {}
                for row in result:
                    local_eav_map[(row.edge_id, row.attribute_id)] = row.id

                edge_float_vals = []
                edge_text_vals = []

                for db_edge_id, key, value in eav_data:
                    attr_id = edge_attr_map[key]
                    eav_id = local_eav_map.get((db_edge_id, attr_id))

                    if eav_id:
                        if isinstance(value, (int, float)) and not isinstance(
                            value, bool
                        ):
                            edge_float_vals.append(
                                {
                                    "edge_attribute_value_id": eav_id,
                                    "float_value": float(value),
                                }
                            )
                        else:
                            edge_text_vals.append(
                                {
                                    "edge_attribute_value_id": eav_id,
                                    "text_value": str(value),
                                }
                            )

                if edge_float_vals:
                    db.execute(
                        insert(models.EdgeFloatAttributeValue).values(edge_float_vals)
                    )
                if edge_text_vals:
                    db.execute(
                        insert(models.EdgeTextAttributeValue).values(edge_text_vals)
                    )

    return final_network_id
