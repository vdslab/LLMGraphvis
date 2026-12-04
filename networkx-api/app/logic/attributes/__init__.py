"""Node and edge attributes stored in the database.

Modules: `tables` (the four tables behind an attribute), `definitions`
(attribute rows), `values` (save, load, delete values), `cache` (computed
attributes' cache metadata and provenance), `stats` (listings with meaning and
value statistics). Import the public names from here.
"""

from .cache import is_cache_valid, update_attribute_cache_metadata
from .definitions import (
    ensure_attributes,
    get_cached_attribute,
    get_or_create_attribute,
)
from .stats import get_attribute_stats, get_measurement, get_specific_attribute_stats
from .values import (
    bulk_save_edge_attributes,
    bulk_save_node_attributes,
    clear_network_data,
    delete_attribute_values,
    fetch_attribute_values,
    load_node_attribute_values,
)

__all__ = [
    "bulk_save_edge_attributes",
    "bulk_save_node_attributes",
    "clear_network_data",
    "delete_attribute_values",
    "ensure_attributes",
    "fetch_attribute_values",
    "get_attribute_stats",
    "get_cached_attribute",
    "get_measurement",
    "get_or_create_attribute",
    "get_specific_attribute_stats",
    "is_cache_valid",
    "load_node_attribute_values",
    "update_attribute_cache_metadata",
]
