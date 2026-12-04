"""Multi-step writes are all-or-nothing.

Subgraph creation and a layout save once committed after every step, so a
failure part-way left a half-built child network (which a later request could
reuse as if it were whole) or an x coordinate without its y.

These tests use their own engine: the shared `db` fixture wraps each test in an
outer transaction, which a rollback would discard wholesale and so hide what a
real session keeps.
"""

from unittest.mock import patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from test_layout import setup_simple_graph

from app.logic import subgraph
from app.logic.attributes import update_attribute_cache_metadata
from app.logic.layout import calculate_layout
from common import models
from common.models import Base


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    yield db
    db.close()
    engine.dispose()


def test_failed_subgraph_creation_leaves_nothing_behind(session):
    setup_simple_graph(session)

    with patch.object(
        subgraph.AttributeCopier, "copy_attributes", side_effect=RuntimeError("boom")
    ):
        with pytest.raises(RuntimeError):
            subgraph.create_subgraph_from_nodes(
                1, ["n0", "n1"], session, suffix="Part", initialize_layout=False
            )

    assert session.query(models.Network).count() == 1
    assert session.query(models.Node).filter(models.Node.network_id != 1).count() == 0
    assert session.query(models.Edge).filter(models.Edge.network_id != 1).count() == 0

    # Retrying builds a whole child instead of reusing a half-built one.
    child = subgraph.create_subgraph_from_nodes(
        1, ["n0", "n1"], session, suffix="Part", initialize_layout=False
    )["new_network_id"]
    assert session.query(models.Edge).filter_by(network_id=child).count() == 1


def test_failed_initial_layout_rolls_back_the_new_subgraph(session):
    setup_simple_graph(session)

    with patch(
        "app.logic.subgraph.calculate_initial_layout",
        side_effect=RuntimeError("boom"),
    ):
        with pytest.raises(RuntimeError):
            subgraph.create_subgraph_from_nodes(1, ["n0", "n1"], session)

    assert session.query(models.Network).count() == 1


def test_failed_layout_save_keeps_no_partial_coordinates(session):
    setup_simple_graph(session)
    real = update_attribute_cache_metadata
    calls = []

    def fail_on_y(*args, **kwargs):
        calls.append(args[1])
        if args[1].endswith("_y"):
            raise RuntimeError("boom")
        return real(*args, **kwargs)

    with patch("app.logic.layout.update_attribute_cache_metadata", fail_on_y):
        with pytest.raises(RuntimeError):
            calculate_layout(1, "circular", session)

    assert calls == ["circular_x", "circular_y"]
    names = {a.attribute_name for a in session.query(models.NodeAttribute)}
    assert not names & {"circular_x", "circular_y"}
    assert session.get(models.Network, 1).last_layout_name is None
