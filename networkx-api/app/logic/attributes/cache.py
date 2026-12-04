"""Cache metadata on a computed attribute: when it is still valid, and stamping it.

Every writer of a computed attribute calls `update_attribute_cache_metadata`;
without it the values list as imported data (AGENTS.md).
"""

from datetime import datetime, timezone
from typing import Optional, Type

from sqlalchemy.orm import Session

from common import models

from ..attribute_semantics import (
    ROLE_DATA,
    describe_derived,
    measurement_for_role,
    role_for_source,
)
from .definitions import get_cached_attribute


def is_cache_valid(
    cached_attr: Optional[models.Base],
    current_hash: str,
    current_params: Optional[dict],
) -> bool:
    """Whether a cached attribute's values are still valid.

    True if its stored graph_state_hash and computation_params match the current
    graph state and params, so recomputation can be skipped.
    """
    if cached_attr is None:
        return False
    if cached_attr.graph_state_hash != current_hash:
        return False
    # computation_params stored as JSON; compare as dicts (order-independent)
    return (cached_attr.computation_params or {}) == (current_params or {})


def update_attribute_cache_metadata(
    network_id: int,
    attr_name: str,
    model_class: Type[models.Base],
    db: Session,
    *,
    graph_state_hash: str,
    computation_params: Optional[dict],
    is_derived: bool = True,
    derived_from: Optional[str] = None,
    measurement: Optional[str] = None,
    commit: bool = True,
) -> None:
    """Stamp cache metadata, role, measurement and description onto a row.

    Call after (re)computation, and AFTER the values are saved (e.g. with
    `bulk_save_node_attributes`), since that is what creates or refreshes the
    NodeAttribute/EdgeAttribute row in the first place. With `commit=False`
    the change is only flushed, for a caller that commits once. `measurement`
    overrides the one the provenance implies (a true/false flag is categorical
    although its role is a metric).
    """
    attr = get_cached_attribute(network_id, attr_name, model_class, db)
    if attr is None:
        return
    attr.graph_state_hash = graph_state_hash
    attr.computation_params = computation_params
    attr.is_derived = is_derived
    attr.derived_from = derived_from
    # The computation knows what its values mean; nothing needs inferring.
    attr.role = role_for_source(derived_from) if is_derived else ROLE_DATA
    attr.measurement = (
        measurement or measurement_for_role(attr.role) or attr.measurement
    )
    if is_derived:
        # Replaces an imported description too: the values are now computed.
        attr.description = describe_derived(derived_from, computation_params)
    attr.computed_at = datetime.now(timezone.utc)
    if commit:
        db.commit()
    else:
        db.flush()
