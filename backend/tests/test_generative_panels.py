"""Attribute choices in tuning panels and layout previews in questions (ADR 0055)."""

import pytest
from test_parameter_tuning import COLOR, LOUVAIN, _turn, chat  # noqa: F401

from app.services.llm import inputs, tuning
from common import models


def _attribute(db, network_id, name, role="data", measurement=None, data_type="float"):
    db.add(
        models.NodeAttribute(
            network_id=network_id,
            attribute_name=name,
            role=role,
            measurement=measurement,
            data_type=data_type,
        )
    )


def _color_form(**field):
    return {
        "question": "色分けに使う属性",
        "tools": [COLOR],
        "fields": [
            {
                "tool": COLOR,
                "argument": "attribute",
                "kind": "attribute",
                "label": "色分けの基準",
                "explanation": "ノードの色に使う属性を選びます。",
                **field,
            }
        ],
    }


def test_attribute_field_lists_fitting_attributes_metrics_first(db, chat):  # noqa: F811
    network_id = chat.network_id
    _attribute(
        db, network_id, "louvain_community", "community", "categorical", "string"
    )
    _attribute(db, network_id, "pagerank", "metric", "quantitative")
    _attribute(db, network_id, "country", "data", "categorical", "string")
    _attribute(db, network_id, "name", "data", "identifier", "string")
    _attribute(db, network_id, "forceatlas2_x", "coordinate", "quantitative")
    db.commit()
    state = _turn(chat, (COLOR, {"attribute": "louvain_community"}, "completed"))

    result = tuning.present_tuning(
        chat.id, db, _color_form(accepts="categorical"), state
    )
    field = result["parameter_tuning"]["fields"][0]

    assert field["kind"] == "select" and field["source"] == "attribute"
    assert field["options"] == ["louvain_community", "country"]
    assert field["label"] == "色分けの基準"
    assert result["parameter_tuning"]["values"] == {
        f"{COLOR}.attribute": "louvain_community"
    }


def test_attribute_field_needs_a_string_argument_and_takes_no_options(db, chat):  # noqa: F811
    state = _turn(chat, (LOUVAIN, {"resolution": 1.0}, "completed"))
    form = _color_form()
    form["tools"] = [LOUVAIN]
    form["fields"][0].update(tool=LOUVAIN, argument="resolution")
    assert (
        "does not name an attribute"
        in tuning.present_tuning(chat.id, db, form, state)["error"]
    )

    bad = _color_form(options=["a", "b"])
    assert "give no options" in tuning.present_tuning(chat.id, db, bad, state)["error"]


def _question(**field):
    return {
        "question": "どのレイアウトで見ますか？",
        "fields": [
            {
                "id": "layout",
                "label": "レイアウト",
                "kind": "select",
                "options": ["まとまり重視", "円形に並べる"],
                **field,
            }
        ],
    }


def test_layout_previews_map_options_to_layout_names(db, chat):  # noqa: F811
    form = inputs.InputForm.model_validate(
        _question(
            preview_layouts={
                "まとまり重視": "layout_forceatlas2",
                "円形に並べる": "circular",
            }
        )
    )
    assert form.fields[0].preview_layouts == {
        "まとまり重視": "forceatlas2",
        "円形に並べる": "circular",
    }


@pytest.mark.parametrize(
    "field, message",
    [
        ({"preview_layouts": {"ほか": "spring"}}, "keys must be options"),
        ({"preview_layouts": {"まとまり重視": "Spring Layout!"}}, "not a layout name"),
        (
            {"kind": "multiselect", "preview_layouts": {"まとまり重視": "spring"}},
            "needs kind='select'",
        ),
    ],
)
def test_layout_previews_are_validated(field, message):
    with pytest.raises(ValueError, match=message):
        inputs.InputForm.model_validate(_question(**field))
