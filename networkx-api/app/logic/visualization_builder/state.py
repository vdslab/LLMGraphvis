"""The style configuration saved with a network (ADR 0023).

Each style channel keeps its last config in one `networks` column. A drawing
reloads every config its caller omitted and saves every config it was given,
so styles persist and only `reset_style` clears one.
"""

from typing import Any, Dict, List

from sqlalchemy.orm import Session

from common import models

# Style channels, mapped to the column holding their config. One table for
# restoring, saving, reading and resetting, so a new channel cannot miss one.
STYLE_COLUMNS = {
    "node_size": "last_node_size_config",
    "node_color": "last_node_color_config",
    "edge_width": "last_edge_width_config",
    "edge_color": "last_edge_color_config",
    "node_label": "last_node_label_config",
    "highlight": "last_highlight_config",
    "filter": "last_filter_config",
}
# Names a model reaches for when it means the zoom, which is not a style channel.
VIEW_TARGET_GUESSES = frozenset({"viewport", "zoom", "view", "camera", "pan"})

DEFAULT_LAYOUT = "forceatlas2"


def get_network(db: Session, network_id: int) -> models.Network:
    network = db.query(models.Network).filter(models.Network.id == network_id).first()
    if not network:
        raise ValueError(f"Network {network_id} not found.")
    return network


def get_current_visualization(db: Session, network_id: int) -> Dict[str, Any]:
    """Retrieves the current visualization state (configs) without re-generating it."""
    network = db.query(models.Network).filter(models.Network.id == network_id).first()
    if not network:
        return {}
    current: Dict[str, Any] = {"layout_name": network.last_layout_name}
    current.update(
        (channel, getattr(network, column)) for channel, column in STYLE_COLUMNS.items()
    )
    return current


def reset_style(db: Session, network_id: int, targets: List[str]) -> List[str]:
    """Clear the stored configuration for the named style channels.

    Needed because the preserve-state mechanism is one-way: a drawing only
    saves a config that is not None and reloads any config the caller omitted,
    so there is no argument to any `visualization_set_*` tool that returns a
    channel to its default. The column has to be NULLed.

    Returns the channels that were actually cleared (i.e. had a config set).
    """
    network = get_network(db, network_id)

    unknown = [t for t in targets if t not in STYLE_COLUMNS]
    if unknown:
        message = (
            f"Unknown style target(s): {', '.join(unknown)}. "
            f"Valid targets: {', '.join(sorted(STYLE_COLUMNS))}."
        )
        if any(t in VIEW_TARGET_GUESSES for t in unknown):
            message += (
                " The zoom is not a style: call "
                "visualization_set_viewport(target='all') to show the whole network."
            )
        raise ValueError(message)

    cleared = []
    for target in targets:
        column = STYLE_COLUMNS[target]
        if getattr(network, column) is not None:
            setattr(network, column, None)
            cleared.append(target)

    if cleared:
        db.commit()
    return cleared
