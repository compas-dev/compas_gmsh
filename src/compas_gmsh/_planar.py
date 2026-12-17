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
    """Get a polygon's winding normal scaled by its area."""
    if len(polygon.points) < 3:
        raise ValueError(f"{description} must enclose a nonzero area.")
    x, y, z = normal_polygon(polygon.points, unitized=False)
    normal = Vector(x, y, z)
    if not isfinite(normal.length) or normal.length == 0.0:
        raise ValueError(f"{description} must enclose a nonzero area.")
    return normal


def project_points(points: Sequence[Point], plane: Plane, tolerance: float, description: str) -> list[Point]:
    """Project points within the given tolerance onto their reference plane."""
    projected: list[Point] = []
    for point in points:
        offset = (point - plane.point).dot(plane.normal)
        if not isfinite(offset) or abs(offset) > tolerance:
            raise ValueError(f"{description} must lie within the geometry tolerance of its reference plane.")
        projected.append(point + plane.normal * -offset)
    return projected


def local_xy(point: Point, frame: Frame) -> tuple[float, float]:
    """Express a point in the XY coordinates of a reference frame."""
    offset = point - frame.point
    return offset.dot(frame.xaxis), offset.dot(frame.yaxis)
