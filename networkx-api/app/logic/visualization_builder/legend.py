"""The legend: a summary of the mappings a drawing applied.

The canvas draws the node entries; the model reads all of them.
"""

from typing import Any, Dict, Optional

from app.logic.style_service import DEFAULT_EDGE_COLOR, DEFAULT_NODE_GRADIENT


def build_legend(
    *,
    layout_name: Optional[str],
    node_color_config: Optional[Dict],
    node_color_stats: tuple,
    categorical_color_map: Dict,
    node_size_config: Optional[Dict],
    node_size_stats: tuple,
    edge_color_config: Optional[Dict],
    edge_color_stats: tuple,
    edge_width_config: Optional[Dict],
    edge_width_stats: tuple,
) -> Dict[str, Any]:
    legend: Dict[str, Any] = {}
    if node_color_config:
        legend["node_color"] = _node_color_entry(
            node_color_config, node_color_stats, categorical_color_map
        )
    if node_size_config:
        legend["node_size"] = _node_size_entry(node_size_config, node_size_stats)
    # Edges, when styled: the model reports them, the panel does not draw them.
    if edge_color_config:
        legend["edge_color"] = _edge_color_entry(edge_color_config, edge_color_stats)
    if edge_width_config:
        legend["edge_width"] = _edge_width_entry(edge_width_config, edge_width_stats)
    if layout_name:
        legend["layout"] = layout_name
    return legend


def _node_color_entry(config: Dict, stats: tuple, categorical_map: Dict) -> Dict:
    scale = config.get("scale_type", "LINEAR")
    info: Dict[str, Any] = {"attribute": config.get("attribute")}
    if scale == "CATEGORICAL":
        info["type"] = "categorical"
        info["mapping"] = categorical_map
        info["palette"] = config.get("palette")
    elif scale == "RANKING":
        info["type"] = "ranking"
        # The ranking map is keyed by node and can be large: show the rules.
        info["rules"] = config.get("ranking_rules")
    elif scale == "LINEAR":
        info["type"] = "linear"
        info["min"] = stats[1]
        info["max"] = stats[2]
        info["gradient"] = config.get("gradient") or DEFAULT_NODE_GRADIENT
        info.update(mapping_summary(config))
    return info


def _node_size_entry(config: Dict, stats: tuple) -> Dict:
    info: Dict[str, Any] = {"attribute": config.get("attribute"), "type": "linear"}
    if stats[0]:
        info["data_min"] = stats[1]
        info["data_max"] = stats[2]
        info["size_min"] = config.get("min")
        info["size_max"] = config.get("max")
        info.update(mapping_summary(config))
    return info


def _edge_color_entry(config: Dict, stats: tuple) -> Dict:
    info: Dict[str, Any] = {"attribute": config.get("attribute")}
    if config.get("attribute"):
        info["type"] = (config.get("scale_type") or "LINEAR").lower()
        if stats[0] and info["type"] == "linear":
            info["min"] = stats[1]
            info["max"] = stats[2]
            info.update(mapping_summary(config))
    info["default_color"] = config.get("default_color") or DEFAULT_EDGE_COLOR
    if config.get("opacity") is not None:
        info["opacity"] = config["opacity"]
    return info


def _edge_width_entry(config: Dict, stats: tuple) -> Dict:
    info: Dict[str, Any] = {"attribute": config.get("attribute")}
    if stats[0]:
        info["data_min"] = stats[1]
        info["data_max"] = stats[2]
        info.update(mapping_summary(config))
    elif config.get("default") is not None:
        info["width"] = config["default"]
    return info


def mapping_summary(config: Dict[str, Any]) -> Dict[str, Any]:
    """The transform and explicit range of a numeric mapping, when not the default."""
    info: Dict[str, Any] = {}
    if (config.get("transform") or "linear") != "linear":
        info["transform"] = config["transform"]
    for key in ("value_min", "value_max"):
        if config.get(key) is not None:
            info[key] = config[key]
    return info
