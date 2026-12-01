"""The four tables behind a node or edge attribute, and how they join.

An attribute is a definition row (`NodeAttribute`), one value row per entity
(`NodeAttributeValue`) and a typed child holding the value
(`NodeFloatAttributeValue` or `NodeTextAttributeValue`); edges mirror it.
"""

from typing import NamedTuple, Type

from common import models


class AttributeTables(NamedTuple):
    attribute: Type[models.Base]
    value: Type[models.Base]
    float_value: Type[models.Base]
    text_value: Type[models.Base]


NODE_TABLES = AttributeTables(
    models.NodeAttribute,
    models.NodeAttributeValue,
    models.NodeFloatAttributeValue,
    models.NodeTextAttributeValue,
)
EDGE_TABLES = AttributeTables(
    models.EdgeAttribute,
    models.EdgeAttributeValue,
    models.EdgeFloatAttributeValue,
    models.EdgeTextAttributeValue,
)


def is_node_value(model_val: Type[models.Base]) -> bool:
    return model_val is models.NodeAttributeValue


def child_fk(model_val: Type[models.Base], model_child: Type[models.Base]):
    """The typed child's column pointing at its value row."""
    if is_node_value(model_val):
        return model_child.node_attribute_value_id
    return model_child.edge_attribute_value_id


def value_join(model_val: Type[models.Base], model_child: Type[models.Base]):
    """Join condition between a value row and its typed child row."""
    return model_val.id == child_fk(model_val, model_child)


def entity_column(model_val: Type[models.Base]):
    """The value row's column holding the node or edge database id."""
    return model_val.node_id if is_node_value(model_val) else model_val.edge_id
