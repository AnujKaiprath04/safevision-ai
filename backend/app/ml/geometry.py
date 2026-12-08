"""Pure geometry helpers for zones (no OpenCV / numpy needed, so they are easy to test).

All coordinates are normalised to 0..1 relative to the frame width/height, so a
zone drawn on a 1280x720 snapshot still fits when the stream runs at 640x360.
"""

from collections.abc import Sequence

Point = tuple[float, float]


def point_in_polygon(pt: Point, polygon: Sequence[Sequence[float]]) -> bool:
    """Ray casting: count how many polygon edges a ray to the right of `pt` crosses.

    An odd count means the point is inside. Points exactly on an edge may go
    either way, which does not matter for safety zones.
    """
    x, y = pt
    inside = False
    n = len(polygon)
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i][0], polygon[i][1]
        xj, yj = polygon[j][0], polygon[j][1]
        if (yi > y) != (yj > y):
            x_cross = (xj - xi) * (y - yi) / (yj - yi) + xi
            if x < x_cross:
                inside = not inside
        j = i
    return inside


def _orientation(a: Point, b: Point, c: Point) -> int:
    val = (b[1] - a[1]) * (c[0] - b[0]) - (b[0] - a[0]) * (c[1] - b[1])
    if abs(val) < 1e-12:
        return 0
    return 1 if val > 0 else 2


def _on_segment(a: Point, b: Point, c: Point) -> bool:
    return min(a[0], c[0]) <= b[0] <= max(a[0], c[0]) and min(a[1], c[1]) <= b[1] <= max(a[1], c[1])


def segments_intersect(p1: Point, q1: Point, p2: Point, q2: Point) -> bool:
    """Classic orientation test for two line segments."""
    o1, o2 = _orientation(p1, q1, p2), _orientation(p1, q1, q2)
    o3, o4 = _orientation(p2, q2, p1), _orientation(p2, q2, q1)
    if o1 != o2 and o3 != o4:
        return True
    return (
        (o1 == 0 and _on_segment(p1, p2, q1))
        or (o2 == 0 and _on_segment(p1, q2, q1))
        or (o3 == 0 and _on_segment(p2, p1, q2))
        or (o4 == 0 and _on_segment(p2, q1, q2))
    )


def is_simple_polygon(polygon: Sequence[Sequence[float]]) -> bool:
    """True if no two non-adjacent edges cross (the outline doesn't cross itself)."""
    pts: list[Point] = [(p[0], p[1]) for p in polygon]
    n = len(pts)
    edges = [(pts[i], pts[(i + 1) % n]) for i in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            # Adjacent edges share a vertex; skip them (and first/last pair).
            if j == i + 1 or (i == 0 and j == n - 1):
                continue
            if segments_intersect(*edges[i], *edges[j]):
                return False
    return True


def polygon_area(polygon: Sequence[Sequence[float]]) -> float:
    """Shoelace formula. Area in normalised units (1.0 = whole frame)."""
    n = len(polygon)
    s = 0.0
    for i in range(n):
        x1, y1 = polygon[i][0], polygon[i][1]
        x2, y2 = polygon[(i + 1) % n][0], polygon[(i + 1) % n][1]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2


def foot_point(bbox: Sequence[float]) -> Point:
    """Bottom-centre of a box: where a person stands, used for zone membership."""
    x1, _, x2, y2 = bbox
    return ((x1 + x2) / 2, y2)


def ground_gap(person: Sequence[float], vehicle: Sequence[float], aspect: float = 1.0) -> float:
    """Distance from a person's feet to a vehicle box, in units of the person's own height.

    Boxes are normalised (0..1). `aspect` is frame width / height, so x and y distances are
    in the same units before they are compared. Dividing by the person's box height makes the
    distance roughly independent of how far the pair is from the camera (a person near the
    lens is tall in pixels, so the same pixel gap means less real distance). 0 means the feet
    are inside the vehicle box. This is an image-plane approximation, not a calibrated ground
    distance: it overestimates gaps along the camera's line of sight.
    """
    fx, fy = foot_point(person)
    dx = max(vehicle[0] - fx, 0.0, fx - vehicle[2]) * aspect
    dy = max(vehicle[1] - fy, 0.0, fy - vehicle[3])
    height = person[3] - person[1]
    if height <= 0:
        return float("inf")
    return (dx * dx + dy * dy) ** 0.5 / height


# A person (~1.75 m) next to a counterbalance forklift (~2.1 m overall) is about 0.8 of its height in
# the image. Allow a factor of two either way (crouching, raised mast, partly visible truck).
SAME_DEPTH_SCALE = (0.4, 2.5)
# Feet within one forklift height (in the image) of the forklift's ground line.
SAME_DEPTH_GROUND = 1.0


def depth_cues(person: Sequence[float], vehicle: Sequence[float]) -> tuple[float, float]:
    """(height ratio, ground offset) between a person and a vehicle box.

    height ratio = person box height / vehicle box height. ground offset = how far the person's
    feet are above (+) or below (-) the vehicle's bottom edge, in vehicle heights. On a flat floor
    seen from above, things at the same distance from the camera stand on about the same image row
    and keep their real size ratio; a worker far behind a forklift is small and stands higher up.
    """
    ph = person[3] - person[1]
    vh = vehicle[3] - vehicle[1]
    if ph <= 0 or vh <= 0:
        return 0.0, float("inf")
    return ph / vh, (vehicle[3] - person[3]) / vh


def same_depth(
    person: Sequence[float],
    vehicle: Sequence[float],
    scale: tuple[float, float] = SAME_DEPTH_SCALE,
    ground: float = SAME_DEPTH_GROUND,
) -> bool:
    """True when a person and a vehicle are plausibly at a similar distance from the camera.

    A monocular check, not a measurement: it rejects the common 2D false alarm of a worker far
    behind (or far in front of) a forklift who only overlaps it in the image.
    """
    ratio, offset = depth_cues(person, vehicle)
    return scale[0] <= ratio <= scale[1] and abs(offset) <= ground
