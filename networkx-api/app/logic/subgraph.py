from typing import Any, Dict, List, Optional, Set, Tuple

import networkx as nx
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from common import models

from .layout import calculate_initial_layout
from .style_service import StyleService
from .utils.attribute_copier import AttributeCopier
from .utils.graph_builder import build_graph_from_db
from .utils.node_utils import resolve_node_id
from .visualization_builder.data import fetch_node_data

logger = get_logger(__name__)


def _get_derived_attribute_names(source_network_id: int, db: Session) -> List[str]:
    """Names of the SOURCE network's derived attributes, node and edge combined.

    Derived means marked `is_derived=True`: layout coordinates, centrality
    scores, community labels, etc.

    These are topology-dependent values that become stale once copied into a subgraph
    (a different induced graph), so they are excluded by default when copying attributes
    into a new subgraph network. This replaces a previously-hardcoded attribute-name
    list
    that had drifted out of sync with the real attribute names actually produced by the
    layout/centrality/community logic (e.g. "degree_centrality", "louvain_community").

    Node and edge derived-attribute names are combined into a single exclusion list,
    matching the existing `AttributeCopier.copy_attributes` contract, which applies one
    `excluded_attributes` name list to both the node- and edge-attribute definition copy
    steps.
    """
    node_names = [
        r.attribute_name
        for r in db.query(models.NodeAttribute.attribute_name)
        .filter(
            models.NodeAttribute.network_id == source_network_id,
            models.NodeAttribute.is_derived == True,  # noqa: E712
        )
        .all()
    ]
    edge_names = [
        r.attribute_name
        for r in db.query(models.EdgeAttribute.attribute_name)
        .filter(
            models.EdgeAttribute.network_id == source_network_id,
            models.EdgeAttribute.is_derived == True,  # noqa: E712
        )
        .all()
    ]
    return list(set(node_names) | set(edge_names))


def create_subgraph_from_nodes(
    source_network_id: int,
    node_ids: List[str],
    db: Session,
    suffix: str = "Subgraph",
    preserve_layout: bool = False,
    description: str = None,
    initialize_layout: bool = True,
    reuse_existing: bool = True,
    edge_pks: Optional[Set[int]] = None,
) -> Dict[str, Any]:
    """Creates a new network as a subgraph containing the specified nodes.

    Topological metrics (degree, centrality, etc.) are ALWAYS excluded from the
    copied attributes, since they would be wrong for the subgraph.

    Args:
        source_network_id: The network the nodes are taken from.
        node_ids: GraphML ids of the nodes to keep.
        db: Database session.
        suffix: Name of the new network. The default "Subgraph" instead names
            it after the node ids.
        preserve_layout: If True, copies the current layout's coordinates and
            the styles, with the attributes those styles read, so the child
            looks like the part of the parent it was cut from ("Cutout View").
            If False, excludes them, forcing a new layout calculation
            ("Fresh View").
        description: Description stored on the new network.
        initialize_layout: Whether to compute a ForceAtlas2 layout for the
            new network when the layout is not preserved.
        reuse_existing: Return an existing subgraph of the same name and nodes
            instead of creating a duplicate.
        edge_pks: Copy only these source edges (an edge backbone, ADR 0040)
            instead of every edge between the kept nodes.

    Returns:
        {"new_network_id": ..., "name": ...} of the created or reused network.
    """
    logger.info(
        f"Creating subgraph from network {source_network_id} with {len(node_ids)} "
        f"nodes (suffix='{suffix}', preserve_layout={preserve_layout})"
    )

    # 1. Get Source Network
    source_network = (
        db.query(models.Network).filter(models.Network.id == source_network_id).first()
    )
    if not source_network:
        logger.error(f"Source network {source_network_id} not found")
        raise ValueError(f"Source network {source_network_id} not found")

    # 2. Determine Network Name & Check Existing
    target_name = _determine_subgraph_name(node_ids, suffix)
    existing_network = (
        _find_same_subgraph(db, source_network_id, target_name, node_ids)
        if reuse_existing
        else None
    )
    if existing_network:
        logger.info(
            f"Returning existing subgraph: {existing_network.id} ({target_name})"
        )
        return {"new_network_id": existing_network.id, "name": existing_network.name}

    # One transaction: a failure part-way must not leave a half-built child,
    # which `_find_same_subgraph` would later hand back as if it were whole.
    try:
        new_network = _build_subgraph(
            db,
            source_network,
            target_name,
            node_ids,
            description=description,
            preserve_layout=preserve_layout,
            initialize_layout=initialize_layout,
            edge_pks=edge_pks,
        )
        db.commit()
    except Exception:
        db.rollback()
        logger.error(
            f"Subgraph creation from network {source_network_id} failed; "
            "nothing was saved."
        )
        raise

    return {"new_network_id": new_network.id, "name": new_network.name}


def _build_subgraph(
    db: Session,
    source_network: models.Network,
    target_name: str,
    node_ids: List[str],
    *,
    description: Optional[str],
    preserve_layout: bool,
    initialize_layout: bool,
    edge_pks: Optional[Set[int]],
) -> models.Network:
    """Write the child network, its nodes, edges, attributes and layout.

    Only flushes; `create_subgraph_from_nodes` commits it as one unit.
    """
    source_network_id = source_network.id

    # 3. Create New Network
    new_network = models.Network(
        name=target_name,
        parent_network_id=source_network_id,
        description=description,
        is_directed=source_network.is_directed,
    )

    # A preserved layout keeps the source's styles too, so the child looks
    # like the part of the parent it was cut from.
    if preserve_layout:
        new_network.last_layout_name = source_network.last_layout_name
        new_network.last_node_size_config = source_network.last_node_size_config
        new_network.last_node_color_config = source_network.last_node_color_config
        new_network.last_edge_width_config = source_network.last_edge_width_config
        new_network.last_edge_color_config = source_network.last_edge_color_config
        new_network.last_node_label_config = source_network.last_node_label_config

    db.add(new_network)
    db.flush()
    new_network_id = new_network.id
    logger.info(f"Created new network ID: {new_network_id}")

    # 4. Copy Nodes
    node_map = _copy_nodes(db, source_network_id, new_network_id, node_ids)
    logger.debug(f"Copied {len(node_map)} nodes")

    # 5. Copy Edges (Induced Subgraph)
    edge_map = _copy_edges(db, source_network_id, new_network_id, node_map, edge_pks)
    logger.debug(f"Copied {len(edge_map)} edges")

    # 6. Copy Attributes Schema & Values
    # Define exclusion list based on whether layout should be preserved.
    # Dynamically derived from `is_derived=True` attributes on the source network,
    # rather than a hardcoded name list (which drifts out of sync with real attribute
    # names like "degree_centrality" / "louvain_community" / "clustering").
    excluded_attrs = _get_derived_attribute_names(source_network_id, db)

    if preserve_layout and source_network.last_layout_name:
        # If preserving layout, we DO want the current layout's x/y coordinate
        # attributes copied, so remove them from the exclusion set.
        # (Real attribute names are "{layout_name}_x"/"{layout_name}_y", e.g.
        # "forceatlas2_x" — not bare "x"/"y".)
        layout_x = f"{source_network.last_layout_name}_x"
        layout_y = f"{source_network.last_layout_name}_y"
        if layout_x in excluded_attrs:
            excluded_attrs.remove(layout_x)
        if layout_y in excluded_attrs:
            excluded_attrs.remove(layout_y)

    if preserve_layout:
        # The inherited style configs name attributes (often derived ones such
        # as a community or a centrality); without them the child cannot be
        # drawn. Their values are the parent's, kept with their provenance but
        # without a cache stamp, so recomputing on the child replaces them.
        styled = _style_attribute_names(source_network)
        excluded_attrs = [name for name in excluded_attrs if name not in styled]

    copier = AttributeCopier(db)
    copier.copy_attributes(
        source_network_id,
        new_network_id,
        node_map,
        edge_map,
        excluded_attributes=excluded_attrs,
    )
    if preserve_layout:
        _fit_inherited_color_map(db, new_network)
        db.flush()

    # 7. Calculate Initial Layout (only if NOT preserved)
    if not preserve_layout and initialize_layout:
        info = calculate_initial_layout(new_network_id, db, commit=False)
        logger.info(f"Calculated initial layout ({info['layout_name']}).")
    elif preserve_layout:
        logger.info(
            "Preserving existing layout (x, y copied) from "
            f"{source_network.last_layout_name}."
        )

    return new_network


def _find_same_subgraph(
    db: Session, source_network_id: int, name: str, node_ids: List[str]
):
    """An existing child of the source with this name AND exactly these nodes.

    A name alone does not identify a subgraph: several creators use a fixed
    name ("_community", "Filtered", "Largest Component"), and the ad-hoc name
    truncates long ID lists. Matching on the name only handed back the first
    community's subgraph when the second one was requested.
    """
    source_ids = {
        row[0]
        for row in db.query(models.Node.node_id).filter(
            models.Node.network_id == source_network_id,
            models.Node.node_id.in_(list(node_ids)),
        )
    }
    candidates = (
        db.query(models.Network)
        .filter(
            models.Network.parent_network_id == source_network_id,
            models.Network.name == name,
        )
        .all()
    )
    for candidate in candidates:
        existing_ids = {
            row[0]
            for row in db.query(models.Node.node_id).filter(
                models.Node.network_id == candidate.id
            )
        }
        if existing_ids == source_ids:
            return candidate
    return None


# --- High Level Helpers ---


def _style_attribute_names(network: models.Network) -> Set[str]:
    """Attribute names the network's saved style configs read when drawn."""
    names = StyleService.collect_required_attributes(
        [
            network.last_node_size_config,
            network.last_node_color_config,
            network.last_node_label_config,
            network.last_edge_width_config,
            network.last_edge_color_config,
        ]
    )
    rank_by = (network.last_node_label_config or {}).get("rank_by")
    if rank_by:
        names.add(rank_by)
    return names


def _fit_inherited_color_map(db: Session, network: models.Network) -> None:
    """Keep only the categories the child still has in its inherited colour map.

    The parent's map pins one colour per category. A category the child lacks
    would be rejected as unknown when the child is drawn; the categories it
    keeps keep the parent's colours.
    """
    config = network.last_node_color_config
    if not config or not config.get("attribute"):
        return
    color_map = config.get("color_map")
    if not isinstance(color_map, dict) or not color_map:
        return
    attr_map, values = fetch_node_data(db, network.id, {config["attribute"]})
    attr_id = attr_map.get(config["attribute"])
    if attr_id is None:
        return
    present = {str(row[attr_id]) for row in values.values() if attr_id in row}
    network.last_node_color_config = {
        **config,
        "color_map": {k: c for k, c in color_map.items() if k in present},
    }


def _determine_subgraph_name(node_ids: List[str], suffix: str) -> str:
    if suffix == "Subgraph":
        # Create a deterministic name for ad-hoc subgraphs based on node IDs
        sorted_ids = sorted(node_ids)
        nodes_str = ",".join(sorted_ids)
        if len(nodes_str) > 50:
            nodes_str = nodes_str[:47] + "..."
        return f"Subgraph ({nodes_str})"
    return suffix


def _copy_nodes(
    db: Session, source_network_id: int, new_network_id: int, node_ids: List[str]
) -> Dict[int, int]:
    """Copies nodes from source to new network. Returns map of old_pk -> new_pk."""
    source_nodes = (
        db.query(models.Node)
        .filter(
            models.Node.network_id == source_network_id,
            models.Node.node_id.in_(node_ids),
        )
        .all()
    )

    node_map = {}  # old_pk -> new_pk

    new_nodes_data = []
    for node in source_nodes:
        new_nodes_data.append(
            {"network_id": new_network_id, "node_id": node.node_id, "label": node.label}
        )

    if new_nodes_data:
        db.bulk_insert_mappings(models.Node, new_nodes_data)
        db.flush()

        # Build maps
        new_nodes = (
            db.query(models.Node).filter(models.Node.network_id == new_network_id).all()
        )
        # We need to map old source nodes to new nodes.
        source_node_map = {n.node_id: n.id for n in source_nodes}
        for new_node in new_nodes:
            old_pk = source_node_map.get(new_node.node_id)
            if old_pk:
                node_map[old_pk] = new_node.id

    return node_map


def _copy_edges(
    db: Session,
    source_network_id: int,
    new_network_id: int,
    node_map: Dict[int, int],
    edge_pks: Optional[Set[int]] = None,
) -> Dict[int, int]:
    """Copies edges where both source and target are in node_map.

    With `edge_pks`, only those of them.

    Returns:
        Map of old_pk -> new_pk.
    """
    source_edges = (
        db.query(models.Edge)
        .filter(
            models.Edge.network_id == source_network_id,
            models.Edge.source_node_id.in_(node_map.keys()),
            models.Edge.target_node_id.in_(node_map.keys()),
        )
        .all()
    )
    if edge_pks is not None:
        source_edges = [edge for edge in source_edges if edge.id in edge_pks]

    edge_map = {}  # old_pk -> new_pk
    new_edges_data = []
    for edge in source_edges:
        new_edges_data.append(
            {
                "network_id": new_network_id,
                "edge_id": edge.edge_id,
                "source_node_id": node_map[edge.source_node_id],
                "target_node_id": node_map[edge.target_node_id],
                "weight": edge.weight,
            }
        )

    if new_edges_data:
        db.bulk_insert_mappings(models.Edge, new_edges_data)
        db.flush()

        new_edges = (
            db.query(models.Edge).filter(models.Edge.network_id == new_network_id).all()
        )
        source_edge_map = {e.edge_id: e.id for e in source_edges}
        for new_edge in new_edges:
            old_pk = source_edge_map.get(new_edge.edge_id)
            if old_pk:
                edge_map[old_pk] = new_edge.id

    return edge_map


# --- Other Subgraph Generators ---


def ego_node_ids(
    network_id: int, center_node_id: str, radius: int, db: Session
) -> Tuple[str, List[str]]:
    """The resolved center and every node within `radius` hops of it.

    Hops ignore edge direction, as node_get_neighbors does: a node's
    surroundings include those that point at it. Copied edges keep their
    direction.
    """
    G = build_graph_from_db(network_id, db)
    center_node_id = resolve_node_id(G, center_node_id)
    if center_node_id not in G:
        raise ValueError(
            f"Node '{center_node_id}' not found in network {network_id}. "
            "Use node_search to find its ID."
        )
    ego_G = nx.ego_graph(G, center_node_id, radius=radius, undirected=True)
    return center_node_id, list(ego_G.nodes())


def create_ego_network(
    source_network_id: int,
    center_node_id: str,
    radius: int,
    db: Session,
    preserve_layout: bool = False,
    description: str = None,
) -> Dict[str, Any]:
    logger.info(f"Creating ego network for {center_node_id} (r={radius})")
    center_node_id, node_ids = ego_node_ids(
        source_network_id, center_node_id, radius, db
    )

    if description is None:
        description = f"Ego Network of node '{center_node_id}' with radius {radius}."
    return create_subgraph_from_nodes(
        source_network_id,
        node_ids,
        db,
        suffix=f"Ego {center_node_id} (r={radius})",
        preserve_layout=preserve_layout,
        description=description,
    )


def create_path_subgraph(
    source_network_id: int,
    source_node_id: str,
    target_node_id: str,
    db: Session,
    preserve_layout: bool = False,
    description: str = None,
) -> Dict[str, Any]:
    logger.info(f"Creating path subgraph: {source_node_id} -> {target_node_id}")
    G = build_graph_from_db(source_network_id, db)

    # Resolve node IDs
    source_node_id = resolve_node_id(G, source_node_id)
    target_node_id = resolve_node_id(G, target_node_id)

    try:
        path_nodes = nx.shortest_path(G, source=source_node_id, target=target_node_id)
    except nx.NetworkXNoPath:
        logger.warning(f"No path found between {source_node_id} and {target_node_id}")
        raise ValueError(f"No path between {source_node_id} and {target_node_id}")

    if description is None:
        description = f"Shortest path from '{source_node_id}' to '{target_node_id}'."
    return create_subgraph_from_nodes(
        source_network_id,
        path_nodes,
        db,
        suffix=f"Path {source_node_id}->{target_node_id}",
        preserve_layout=preserve_layout,
        description=description,
    )


def create_k_core_subgraph(
    source_network_id: int,
    k: int,
    db: Session,
    preserve_layout: bool = False,
    description: str = None,
) -> Dict[str, Any]:
    logger.info(f"Creating k-core subgraph (k={k})")
    G = build_graph_from_db(source_network_id, db)

    # Remove self-loops as k-core is defined for simple graphs usually
    G.remove_edges_from(nx.selfloop_edges(G))

    k_core_G = nx.k_core(G, k=k)
    node_ids = list(k_core_G.nodes())

    if not node_ids:
        logger.warning(f"No k-core found for k={k}")
        raise ValueError(f"No k-core found for k={k}")

    if description is None:
        description = f"k-Core subgraph with k={k}."
    return create_subgraph_from_nodes(
        source_network_id,
        node_ids,
        db,
        suffix=f"K-Core (k={k})",
        preserve_layout=preserve_layout,
        description=description,
    )


def create_largest_component_subgraph(
    source_network_id: int,
    db: Session,
    preserve_layout: bool = False,
    description: str = None,
) -> Dict[str, Any]:
    logger.info("Creating largest component subgraph")
    G = build_graph_from_db(source_network_id, db)

    # Directed graphs have no plain connected components; "connected" here
    # means connected ignoring direction.
    if G.is_directed():
        components = list(nx.weakly_connected_components(G))
    else:
        components = list(nx.connected_components(G))
    if not components:
        raise ValueError("Network is empty")

    largest_component = max(components, key=len)
    node_ids = list(largest_component)

    if description is None:
        description = "Largest connected component of the network."
    return create_subgraph_from_nodes(
        source_network_id,
        node_ids,
        db,
        suffix="Largest Component",
        preserve_layout=preserve_layout,
        description=description,
    )


def filter_nodes_by_degree(
    source_network_id: int,
    min_degree: int,
    db: Session,
    preserve_layout: bool = True,
    description: str = None,
) -> Dict[str, Any]:
    logger.info(
        f"Filtering nodes by degree >= {min_degree} in network {source_network_id}"
    )
    G = build_graph_from_db(source_network_id, db)
    node_ids = [n for n, d in G.degree() if d >= min_degree]
    if not node_ids:
        raise ValueError(f"No nodes found with degree >= {min_degree}")
    if description is None:
        description = f"Nodes with degree >= {min_degree}."
    return create_subgraph_from_nodes(
        source_network_id,
        node_ids,
        db,
        suffix=f"HighDegree(k={min_degree})",
        preserve_layout=preserve_layout,
        description=description,
    )


def create_component_containing_node(
    source_network_id: int,
    node_id: str,
    db: Session,
    preserve_layout: bool = False,
    description: str = None,
) -> Dict[str, Any]:
    logger.info(f"Creating component subgraph containing node {node_id}")
    G = build_graph_from_db(source_network_id, db)

    # Resolve node ID
    node_id = resolve_node_id(G, node_id)

    if node_id not in G:
        logger.warning(f"Node {node_id} not found in network {source_network_id}")
        raise ValueError(f"Node {node_id} not found in network")

    component_nodes = nx.node_connected_component(G, node_id)
    node_ids = list(component_nodes)

    if description is None:
        description = f"Connected component containing node '{node_id}'."
    return create_subgraph_from_nodes(
        source_network_id,
        node_ids,
        db,
        suffix=f"Component ({node_id})",
        preserve_layout=preserve_layout,
        description=description,
    )
