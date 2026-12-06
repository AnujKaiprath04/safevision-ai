import pytest

from app.ml.geometry import foot_point, is_simple_polygon, point_in_polygon, polygon_area

SQUARE = [(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)]
BOWTIE = [(0.1, 0.1), (0.9, 0.9), (0.9, 0.1), (0.1, 0.9)]
L_SHAPE = [(0, 0), (0.5, 0), (0.5, 0.5), (1, 0.5), (1, 1), (0, 1)]


@pytest.mark.parametrize(
    ("pt", "inside"),
    [((0.5, 0.5), True), ((0.1, 0.5), False), ((0.9, 0.9), False), ((0.21, 0.79), True)],
)
def test_point_in_square(pt, inside):
    assert point_in_polygon(pt, SQUARE) is inside


def test_point_in_concave_polygon():
    assert point_in_polygon((0.25, 0.25), L_SHAPE)
    assert not point_in_polygon((0.75, 0.25), L_SHAPE)  # the notch
    assert point_in_polygon((0.75, 0.75), L_SHAPE)


def test_simple_vs_self_intersecting():
    assert is_simple_polygon(SQUARE)
    assert is_simple_polygon(L_SHAPE)
    assert not is_simple_polygon(BOWTIE)


def test_area():
    assert polygon_area(SQUARE) == pytest.approx(0.36)
    assert polygon_area(list(reversed(SQUARE))) == pytest.approx(0.36)


def test_foot_point_is_bottom_centre():
    assert foot_point((0.2, 0.1, 0.4, 0.9)) == pytest.approx((0.3, 0.9))
