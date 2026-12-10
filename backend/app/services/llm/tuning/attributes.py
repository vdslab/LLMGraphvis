"""The attribute choices of an `attribute` panel field (ADR 0055).

Listed from the network's own attribute table, so the model never has to type
attribute names into a panel, and filtered by what the attribute means
(`role`, `measurement`, ADR 0030): coordinates, identifiers and free text are
never offered as a colour or a size.
"""

from common import models

MAX_ATTRIBUTE_OPTIONS = 40
NUMERIC = frozenset({"quantitative", "discrete"})
CATEGORICAL = frozenset({"categorical", "discrete"})
NEVER_ENCODED = frozenset({"identifier", "text"})
NUMERIC_TYPES = frozenset({"int", "long", "float", "double", "integer", "number"})


def _fits(measurement, data_type, accepts: str) -> bool:
    if measurement in NEVER_ENCODED:
        return False
    if accepts == "any":
        return True
    if measurement is None:
        # Imported before measurements were inferred: judge by the stored type.
        numeric = (data_type or "").lower() in NUMERIC_TYPES
        return numeric if accepts == "numeric" else not numeric
    return measurement in (NUMERIC if accepts == "numeric" else CATEGORICAL)


def attribute_options(
    db, network_id, entity: str, accepts: str, keep=None
) -> list[str]:
    """Attribute names worth offering, analysis results first, then imported data."""
    table = models.EdgeAttribute if entity == "edge" else models.NodeAttribute
    rows = (
        db.query(table.attribute_name, table.role, table.measurement, table.data_type)
        .filter(table.network_id == network_id)
        .all()
    )
    ranked = sorted(
        (
            row
            for row in rows
            if row.role != "coordinate"
            and _fits(row.measurement, row.data_type, accepts)
        ),
        key=lambda row: (row.role == "data", row.attribute_name),
    )
    names = [row.attribute_name for row in ranked]
    if entity == "edge" and accepts != "categorical" and "weight" not in names:
        weights = (
            db.query(models.Edge.weight)
            .filter(
                models.Edge.network_id == network_id, models.Edge.weight.isnot(None)
            )
            .distinct()
            .limit(2)
            .all()
        )
        if len(weights) > 1:
            names.insert(0, "weight")
    names = names[:MAX_ATTRIBUTE_OPTIONS]
    if keep and keep not in names:
        names.insert(0, keep)
    return names
