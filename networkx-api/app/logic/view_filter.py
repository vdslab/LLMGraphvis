"""The filter channel: show only the elements whose attributes are in range (ADR 0054).

A filter is a view, like the highlight: it changes what is drawn, never the
network or what analysis runs on. Its config keeps the *condition*, not the
matching ids, so a re-render after an attribute is recomputed filters by the
new values.

Config shape (stored in `networks.last_filter_config`)::

    {"node": {"attribute": "degree", "min": 5, "max": None, "categories": None},
     "edge": {"attribute": "weight", "min": 0.3, "max": None},
     "mode": "dim" | "hide",
     "isolated": "keep" | "dim" | "hide",
     "dim_opacity": 0.12}
"""

from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from sqlalchemy.orm import Session

from .view_state import DEFAULT_DIM_OPACITY

MODES = ("dim", "hide")
ISOLATED_MODES = ("keep", "dim", "hide")


def _number(value: Any) -> Optional[float]:
    try:
        return None if value is None or isinstance(value, bool) else float(value)
    except (TypeError, ValueError):
        return None


def _in_range(value: Any, low: Optional[float], high: Optional[float]) -> bool:
    number = _number(value)
    if number is None:
        return False
    return (low is None or number >= low) and (high is None or number <= high)


def _check_range(side: str, low: Optional[float], high: Optional[float]) -> None:
    if low is not None and high is not None and low > high:
        raise ValueError(f"{side}_min ({low}) is greater than {side}_max ({high}).")


def _numeric_values(values: Dict[int, Dict[int, Any]], attr_id: int) -> List[float]:
    numbers = (_number(row.get(attr_id)) for row in values.values())
    return [n for n in numbers if n is not None]


def resolve_filter(
    network_id: int,
    db: Session,
    node_attribute: Optional[str] = None,
    node_min: Optional[float] = None,
    node_max: Optional[float] = None,
    node_categories: Optional[Sequence[Any]] = None,
    edge_attribute: Optional[str] = None,
    edge_min: Optional[float] = None,
    edge_max: Optional[float] = None,
    mode: str = "dim",
    isolated: str = "keep",
    dim_opacity: float = DEFAULT_DIM_OPACITY,
) -> Dict[str, Any]:
    """Validate a filter request against the network and return the config to store."""
    # Imported here: the builder imports this module.
    from .visualization_builder.data import fetch_edge_data, fetch_node_data

    if mode not in MODES:
        raise ValueError(f"mode must be one of {', '.join(MODES)}")
    if isolated not in ISOLATED_MODES:
        raise ValueError(f"isolated must be one of {', '.join(ISOLATED_MODES)}")
    if not 0 <= dim_opacity <= 1:
        raise ValueError("dim_opacity must be between 0 and 1")

    node_bounds = node_min is not None or node_max is not None or node_categories
    edge_bounds = edge_min is not None or edge_max is not None
    if node_bounds and not node_attribute:
        raise ValueError("node_min, node_max and node_categories need node_attribute.")
    if edge_bounds and not edge_attribute:
        raise ValueError("edge_min and edge_max need edge_attribute.")
    if node_attribute and not node_bounds:
        raise ValueError(
            f"node_attribute '{node_attribute}' has no condition: give node_min, "
            "node_max or node_categories."
        )
    if edge_attribute and not edge_bounds:
        raise ValueError(
            f"edge_attribute '{edge_attribute}' has no condition: give edge_min or "
            "edge_max."
        )
    if not node_attribute and not edge_attribute:
        raise ValueError(
            "Give a node condition, an edge condition, or both. To remove the "
            "filter use visualization_reset_style(targets=['filter'])."
        )

    config: Dict[str, Any] = {
        "node": None,
        "edge": None,
        "mode": mode,
        "isolated": isolated,
        "dim_opacity": dim_opacity,
    }

    if node_attribute:
        attr_map, values = fetch_node_data(db, network_id, {node_attribute})
        if node_attribute not in attr_map:
            raise ValueError(
                f"Node attribute '{node_attribute}' not found. Use "
                "network_list_node_attributes to see what can be filtered on, or "
                "compute the metric first."
            )
        if node_min is not None or node_max is not None:
            _check_range("node", node_min, node_max)
            if not _numeric_values(values, attr_map[node_attribute]):
                raise ValueError(
                    f"Node attribute '{node_attribute}' is not numeric; filter it "
                    "with node_categories instead of a range."
                )
        config["node"] = {
            "attribute": node_attribute,
            "min": node_min,
            "max": node_max,
            "categories": [str(c) for c in node_categories]
            if node_categories
            else None,
        }

    if edge_attribute:
        attr_map, values = fetch_edge_data(db, network_id, {edge_attribute})
        if edge_attribute not in attr_map:
            raise ValueError(
                f"Edge attribute '{edge_attribute}' not found. Use "
                "network_list_edge_attributes to see the numeric edge attributes; "
                "the imported weight is 'weight'."
            )
        _check_range("edge", edge_min, edge_max)
        if not _numeric_values(values, attr_map[edge_attribute]):
            raise ValueError(f"Edge attribute '{edge_attribute}' is not numeric.")
        config["edge"] = {"attribute": edge_attribute, "min": edge_min, "max": edge_max}

    return config


def required_attributes(config: Optional[Dict[str, Any]]) -> Tuple[Set[str], Set[str]]:
    """Node and edge attributes a drawing must fetch to apply `config`."""
    config = config or {}
    node = {config["node"]["attribute"]} if config.get("node") else set()
    edge = {config["edge"]["attribute"]} if config.get("edge") else set()
    return node, edge


class ViewFilter:
    """Which nodes and edges pass one stored filter config.

    `evaluate` must run before the per-element tests: whether a node is
    isolated depends on every edge.
    """

    def __init__(self, config: Optional[Dict[str, Any]]):
        config = config or {}
        self.node_rule: Optional[Dict[str, Any]] = config.get("node")
        self.edge_rule: Optional[Dict[str, Any]] = config.get("edge")
        self.active = bool(self.node_rule or self.edge_rule)
        self.mode: str = config.get("mode") or "dim"
        self.isolated_mode: str = config.get("isolated") or "keep"
        self.dim_opacity: float = config.get("dim_opacity", DEFAULT_DIM_OPACITY)
        self.passing_nodes: Set[int] = set()
        self.passing_edges: Set[int] = set()
        self.isolated: Set[int] = set()
        self.total_nodes = 0
        self.total_edges = 0

    def _node_passes(self, db_id: int, attr_map, values) -> bool:
        rule = self.node_rule
        if not rule:
            return True
        attr_id = attr_map.get(rule["attribute"])
        value = values.get(db_id, {}).get(attr_id) if attr_id is not None else None
        if rule.get("categories"):
            if value is None:
                return False
            candidates = {str(value)}
            number = _number(value)
            if number is not None and number.is_integer():
                candidates.add(str(int(number)))
            if candidates & set(rule["categories"]):
                return True
            if rule.get("min") is None and rule.get("max") is None:
                return False
        return _in_range(value, rule.get("min"), rule.get("max"))

    def _edge_passes(self, db_id: int, attr_map, values) -> bool:
        rule = self.edge_rule
        if not rule:
            return True
        attr_id = attr_map.get(rule["attribute"])
        value = values.get(db_id, {}).get(attr_id) if attr_id is not None else None
        return _in_range(value, rule.get("min"), rule.get("max"))

    def evaluate(
        self,
        node_db_ids: Iterable[int],
        edges: Iterable[Tuple[int, int, int]],
        node_table: Tuple[Dict, Dict],
        edge_table: Tuple[Dict, Dict],
    ) -> None:
        """Resolve the passing sets.

        `edges` are (edge_db_id, source_db_id, target_db_id) tuples.
        """
        node_db_ids = list(node_db_ids)
        edges = list(edges)
        self.total_nodes = len(node_db_ids)
        self.total_edges = len(edges)
        self.passing_nodes = {
            n for n in node_db_ids if self._node_passes(n, *node_table)
        }
        touched_before: Set[int] = set()
        touched_after: Set[int] = set()
        self.passing_edges = set()
        for edge_id, source, target in edges:
            if source not in self.passing_nodes or target not in self.passing_nodes:
                continue
            touched_before.update((source, target))
            if self._edge_passes(edge_id, *edge_table):
                self.passing_edges.add(edge_id)
                touched_after.update((source, target))
        # Only an edge condition can strand a node: a node that had edges among
        # the passing nodes and lost all of them to the edge threshold.
        self.isolated = (touched_before - touched_after) if self.edge_rule else set()

    def node_state(self, db_id: int) -> str:
        """'show', 'dim' or 'hide' for one node."""
        if db_id not in self.passing_nodes:
            return self.mode
        if db_id in self.isolated and self.isolated_mode != "keep":
            return self.isolated_mode
        return "show"

    def edge_state(self, db_id: int) -> str:
        return "show" if db_id in self.passing_edges else self.mode

    def summary(self) -> Dict[str, Any]:
        return {
            "nodes_passing": len(self.passing_nodes),
            "nodes_total": self.total_nodes,
            "edges_passing": len(self.passing_edges),
            "edges_total": self.total_edges,
            "isolated_nodes": len(self.isolated),
            "mode": self.mode,
            "isolated": self.isolated_mode,
            "node": self.node_rule,
            "edge": self.edge_rule,
        }


def extraction_calls(network_id: int, config: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The extraction calls that keep exactly what this filter shows (ADR 0054).

    The node condition becomes `subgraph_extract_filter`; the edge condition
    becomes a `subgraph_edge_backbone` threshold, run on the network the first
    call creates when there is one.
    """
    calls: List[Dict[str, Any]] = []
    node = config.get("node")
    if node:
        condition: Dict[str, Any] = {"attribute_name": node["attribute"]}
        if node.get("categories"):
            condition["categories"] = node["categories"]
        if node.get("min") is not None or node.get("max") is not None:
            condition["ranges"] = [{"min": node.get("min"), "max": node.get("max")}]
        calls.append(
            {
                "tool": "subgraph_extract_filter",
                "arguments": {"network_id": network_id, "conditions": [condition]},
            }
        )
    edge = config.get("edge")
    if edge:
        arguments: Dict[str, Any] = {
            "network_id": "<created_network_id of the previous call>"
            if node
            else network_id,
            "method": "threshold",
            "attribute": edge["attribute"],
        }
        if edge.get("min") is not None:
            arguments["min_weight"] = edge["min"]
        if edge.get("max") is not None:
            arguments["max_weight"] = edge["max"]
        calls.append({"tool": "subgraph_edge_backbone", "arguments": arguments})
    return calls
