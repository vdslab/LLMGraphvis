from test_layout_parameters import setup_graph

from app.logic.layout import calculate_layout
from app.logic.visualization_builder import build_visualization
from app.schemas.visualization import NodeColorConfig


def test_unspecified_gradient_matches_legend_and_survives_reload(db):
    setup_graph(db, attrs={"score": {f"n{i}": i for i in range(6)}})
    calculate_layout(1, "circular", db)
    result = build_visualization(
        db,
        1,
        node_color_config=NodeColorConfig(
            attribute="score", scale_type="LINEAR", gradient=None
        ),
    )
    gradient = result["legend"]["node_color"]["gradient"]
    colors = {node["id"]: node["color"] for node in result["nodes"]}
    assert colors["n0"].lower() == gradient[0].lower()
    assert colors["n5"].lower() == gradient[-1].lower()
    assert len(set(colors.values())) == 6
    reloaded = build_visualization(db, 1)
    assert reloaded["nodes"] == result["nodes"]
    assert reloaded["legend"] == result["legend"]


def test_gradient_colours_accept_hex_short_hex_and_names():
    from app.logic.common_utils import color_to_rgb

    assert color_to_rgb("#1f77b4") == (0x1F, 0x77, 0xB4)
    assert color_to_rgb("#fff") == (255, 255, 255)
    assert color_to_rgb("Grey") == (128, 128, 128)


def test_an_unknown_gradient_colour_is_an_error_not_black():
    import pytest

    from app.logic.common_utils import interpolate_gradient

    with pytest.raises(ValueError, match="Unrecognized colour 'teal'"):
        interpolate_gradient(0.5, 0, 1, ["#ffffff", "teal"])
