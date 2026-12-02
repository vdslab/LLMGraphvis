"""NetworkX upgrades must account for every native layout parameter."""

import inspect
from unittest.mock import patch

import networkx as nx
import pytest
from test_layout_parameters import setup_graph

from app.logic.layout import calculate_layout
from app.logic.layouts import SPECS
from app.mcp.tools import layout as tools

# Intentional application contracts, not accidentally missing parameters.
NATIVE_EXCEPTIONS = {
    "dim": "The canvas and persistent coordinates are 2D.",
    "store_pos_as": "Coordinates are persisted as <layout>_x and <layout>_y.",
}


def test_every_native_layout_parameter_is_public_or_explained():
    for name, spec in SPECS.items():
        native = set(inspect.signature(getattr(nx, f"{name}_layout")).parameters)
        native -= {"G", "backend", "backend_kwargs"}
        assert native - spec.params <= NATIVE_EXCEPTIONS.keys(), name
        tool = getattr(tools, f"layout_{name}")
        assert spec.params <= set(inspect.signature(tool).parameters), name
        # The exceptions are this contract's business, not the model's: tool
        # docstrings are prompt surface and must not name parameters it
        # cannot pass.
        assert "store_pos_as" not in tool.__doc__, name
        assert "dim=" not in tool.__doc__, name


def test_spring_descriptions_quote_the_constants_the_code_uses():
    """The thresholds were once typed into the descriptions by hand."""
    from typing import get_args

    from app.logic.layouts import force_directed

    described = " ".join(
        meta.description
        for param in inspect.signature(tools.layout_spring).parameters.values()
        for meta in get_args(param.annotation)[1:]
        if getattr(meta, "description", None)
    )
    assert f"{force_directed.SPRING_ENERGY_FROM}+ nodes" in described
    assert f"after {force_directed.SPRING_SHORT_ITERATIONS} iterations" in described


def test_explicit_null_seed_reaches_networkx(db):
    setup_graph(db)
    with patch("networkx.spring_layout", wraps=nx.spring_layout) as compute:
        calculate_layout(1, "spring", db, overrides={"seed": None})
    assert compute.call_args.kwargs["seed"] is None


def test_explicit_layers_reach_networkx(db):
    setup_graph(db)
    groups = {"left": ["n0", "n1", "n2"], "right": ["n3", "n4", "n5"]}
    result = calculate_layout(1, "multipartite", db, overrides={"subset_key": groups})
    assert result["attributes"] == ["multipartite_x", "multipartite_y"]
    with pytest.raises(ValueError, match="exactly once"):
        calculate_layout(
            1, "multipartite", db, overrides={"subset_key": {"only": ["n0"]}}
        )
