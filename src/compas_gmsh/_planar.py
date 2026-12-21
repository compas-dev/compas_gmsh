# pyright: strict

"""Geometric operations shared by planar plates and bearing patches."""

from collections.abc import Sequence
from math import isfinite

from compas.geometry import Frame
from compas.geometry import Plane
from compas.geometry import Point
from compas.geometry import Polygon
from compas.geometry import Vector
from compas.geometry import normal_polygon


def area_vector(polygon: Polygon, description: str) -> Vector:
    """Get a polygon's winding normal scaled by its area.

    Pass a planar polygon and a description to use in validation errors.
    Raise `ValueError` when the polygon has zero or nonfinite area.

    Examples
    --------
    >>> triangle = Polygon([[0, 0, 0], [2, 0, 0], [0, 1, 0]])
    >>> list(area_vector(triangle, "Triangle"))
    [0.0, 0.0, 1.0]

    """
    if len(polygon.points) < 3:
        raise ValueError(f"{description} must enclose a nonzero area.")
    x, y, z = normal_polygon(polygon.points, unitized=False)
    normal = Vector(x, y, z)
    if not isfinite(normal.length) or normal.length == 0.0:
        raise ValueError(f"{description} must enclose a nonzero area.")
    return normal


def project_points(points: Sequence[Point], plane: Plane, tolerance: float, description: str) -> list[Point]:
    """Project points within the given tolerance onto their reference plane.

    Return new points in input order. The tolerance is the maximum absolute
    perpendicular distance in geometry units. An out-of-range or nonfinite
    offset raises `ValueError` using the supplied description.

    Examples
    --------
    >>> plane = Plane([0, 0, 0], [0, 0, 1])
    >>> (projected,) = project_points([Point(1, 2, 0.001)], plane, 0.01, "Load")
    >>> list(projected)
    [1.0, 2.0, 0.0]

    """
    projected: list[Point] = []
    for point in points:
        offset = (point - plane.point).dot(plane.normal)
        if not isfinite(offset) or abs(offset) > tolerance:
            raise ValueError(f"{description} must lie within the geometry tolerance of its reference plane.")
        projected.append(point + plane.normal * -offset)
    return projected


def local_xy(point: Point, frame: Frame) -> tuple[float, float]:
    """Express a point in the XY coordinates of a reference frame.

    Return its signed distances along the frame's X and Y axes, relative
    to the frame's origin.

    Examples
    --------
    >>> frame = Frame([1, 2, 3], [0, 1, 0], [-1, 0, 0])
    >>> local_xy(Point(1, 4, 3), frame)
    (2.0, 0.0)

    """
    offset = point - frame.point
    return offset.dot(frame.xaxis), offset.dot(frame.yaxis)
