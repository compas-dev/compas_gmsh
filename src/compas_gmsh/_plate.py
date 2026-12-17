# pyright: strict, reportUnknownMemberType=false, reportMissingTypeStubs=false

"""Build and verify conforming planar geometry with the native OCC model."""

from collections.abc import Mapping
from collections.abc import Sequence
from itertools import pairwise
from math import isfinite
from typing import TYPE_CHECKING
from typing import cast

import numpy as np
from shapely.geometry import LineString as PlanarLine
from shapely.geometry import MultiPoint
from shapely.geometry import Point as PlanarPoint
from shapely.geometry import Polygon as PlanarPolygon
from shapely.geometry.base import BaseGeometry

from compas.geometry import Frame
from compas.geometry import Line
from compas.geometry import Plane
from compas.geometry import Point
from compas.geometry import Polygon
from compas.geometry import Polyline
from compas.geometry import Vector
from compas.geometry import normal_polygon
from compas.tolerance import TOL
from compas.topology import connected_components
from compas.topology import vertex_adjacency_from_edges

from .result import MeshResult

if TYPE_CHECKING:
    from .session import MeshingSession

_DimTag = tuple[int, int]
_Constraint = Point | Line | Polyline | Polygon


def mesh_plate(
    session: "MeshingSession",
    outline: Polygon,
    holes: Sequence[Polygon],
    constraints: Mapping[str, _Constraint],
    size: float | None,
    tolerance: float | None,
) -> MeshResult:
    """Imprint the domains, mesh the plate, and verify the named mesh entities."""
    tolerance = TOL.absolute if tolerance is None else tolerance
    if not isfinite(tolerance) or tolerance <= 0.0:
        raise ValueError("Geometry tolerance must be a positive finite length.")
    normal = _area_vector(outline, "The plate outline")
    plane = Plane(outline.points[0], normal)
    outer = Polygon(_project(outline.points, plane, tolerance, "The plate outline"))
    openings: list[Polygon] = []
    for index, hole in enumerate(holes, start=1):
        description = f"Opening {index}"
        opening = Polygon(_project(hole.points, plane, tolerance, description))
        _area_vector(opening, description)
        openings.append(opening)
    projected: dict[str, Point | Polygon | Polyline] = {}
    for name, geometry in constraints.items():
        if not name.strip() or "\0" in name:
            raise ValueError("Each constraint needs a nonempty name without null characters.")
        projected[name] = _project_constraint(name, geometry, plane, tolerance)

    frame = Frame.from_plane(plane)
    footprints = _check_footprints(outer, openings, projected, frame, tolerance)
    plate = (2, session.add_polygon(outer))
    tools: list[_DimTag] = [(2, session.add_polygon(opening)) for opening in openings]
    tool_indices: dict[str, range] = {}
    for name, shape in projected.items():
        entities = _add_constraint(session, shape)
        # The first entry of the fragment map belongs to the plate itself.
        tool_indices[name] = range(len(tools) + 1, len(tools) + len(entities) + 1)
        tools.extend(entities)

    if tools:
        _partition_plate(session, plate, tools, len(openings), tool_indices)
    else:
        session.model.occ.synchronize()

    _orient_surfaces(session, plane.normal)
    result = session.mesh_surface(size=size)
    measurements = {name: shape if isinstance(shape, Point) else projected[name] for name, shape in constraints.items()}
    _verify_plate(result, outer, openings, measurements, plane.normal, tolerance)
    _verify_locations(result, footprints, frame, tolerance)
    return result


def _xy(point: Point, frame: Frame) -> tuple[float, float]:
    offset = point - frame.point
    return offset.dot(frame.xaxis), offset.dot(frame.yaxis)


def _check_footprints(
    outline: Polygon, holes: Sequence[Polygon], constraints: Mapping[str, Point | Polygon | Polyline], frame: Frame, tolerance: float
) -> dict[str, BaseGeometry]:
    def polygon_xy(polygon: Polygon) -> PlanarPolygon:
        return PlanarPolygon([_xy(point, frame) for point in polygon.points])

    domain: BaseGeometry = polygon_xy(outline)
    if not domain.is_valid:
        raise ValueError("The plate outline must be a simple polygon.")

    for index, hole in enumerate(holes, start=1):
        opening = polygon_xy(hole)
        if not opening.is_valid or not domain.buffer(tolerance).covers(opening):
            raise ValueError(f"Opening {index} must be a simple polygon contained by the plate with a disjoint interior from other openings.")
        domain = domain.difference(opening)

    coverage = domain.buffer(tolerance)
    footprints: dict[str, BaseGeometry] = {}
    for name, shape in constraints.items():
        if isinstance(shape, Point):
            footprint: BaseGeometry = PlanarPoint(_xy(shape, frame))
        elif isinstance(shape, Polygon):
            footprint = polygon_xy(shape)
        else:
            footprint = PlanarLine([_xy(point, frame) for point in shape.points])

        if not footprint.is_valid or not coverage.covers(footprint):
            raise ValueError(f"Constraint {name!r} must lie entirely on the meshed plate.")
        footprints[name] = footprint

    return footprints


def _verify_locations(result: MeshResult, footprints: Mapping[str, BaseGeometry], frame: Frame, tolerance: float) -> None:
    axes = np.asarray([list(frame.xaxis), list(frame.yaxis)])
    origin = np.asarray(list(frame.point))
    for name, footprint in footprints.items():
        group = result.sets[name]
        if group.dimension == 0:
            continue  # The three-dimensional point distance is checked separately.
        points = (result.nodes[group.nodes] - origin) @ axes.T
        if not footprint.buffer(tolerance).covers(MultiPoint(points)):
            raise RuntimeError(f"Constraint {name!r} has mesh nodes outside its geometry tolerance.")


def _area_vector(polygon: Polygon, description: str) -> Vector:
    if len(polygon.points) < 3:
        raise ValueError(f"{description} must enclose a nonzero area.")
    x, y, z = normal_polygon(polygon.points, unitized=False)
    normal = Vector(x, y, z)
    if not isfinite(normal.length) or normal.length == 0.0:
        raise ValueError(f"{description} must enclose a nonzero area.")
    return normal


def _project(points: Sequence[Point], plane: Plane, tolerance: float, description: str) -> list[Point]:
    projected: list[Point] = []
    for point in points:
        offset = (point - plane.point).dot(plane.normal)
        if not isfinite(offset) or abs(offset) > tolerance:
            raise ValueError(f"{description} must lie within the geometry tolerance of the plate plane.")
        projected.append(point + plane.normal * -offset)
    return projected


def _project_constraint(name: str, geometry: _Constraint, plane: Plane, tolerance: float) -> Point | Polygon | Polyline:
    description = f"Constraint {name!r}"
    if isinstance(geometry, Point):
        (point,) = _project([geometry], plane, tolerance, description)
        return point

    if isinstance(geometry, Polygon):
        polygon = Polygon(_project(geometry.points, plane, tolerance, description))
        _area_vector(polygon, description)
        return polygon

    points = _project([geometry.start, geometry.end] if isinstance(geometry, Line) else geometry.points, plane, tolerance, description)
    if len(points) < 2 or any(start.distance_to_point(end) <= tolerance for start, end in pairwise(points)):
        raise ValueError(f"{description} must have segments longer than the geometry tolerance.")
    return Polyline(points)


def _add_constraint(session: "MeshingSession", geometry: Point | Polygon | Polyline) -> list[_DimTag]:
    occ = session.model.occ
    if isinstance(geometry, Point):
        return [(0, cast(int, occ.add_point(geometry.x, geometry.y, geometry.z)))]
    if isinstance(geometry, Polygon):
        return [(2, session.add_polygon(geometry))]
    tags = [cast(int, occ.add_point(point.x, point.y, point.z)) for point in geometry.points]
    return [(1, cast(int, occ.add_line(start, end))) for start, end in pairwise(tags)]


def _partition_plate(session: "MeshingSession", plate: _DimTag, tools: list[_DimTag], opening_count: int, tool_indices: Mapping[str, range]) -> None:
    model = session.model
    _, fragments = cast(tuple[list[_DimTag], list[list[_DimTag]]], model.occ.fragment([plate], tools))
    outline = set(fragments[0])
    removed: set[_DimTag] = set()
    for index, fragments_of_opening in enumerate(fragments[1 : opening_count + 1], start=1):
        opening = set(fragments_of_opening)
        if not opening or not opening <= outline or opening & removed:
            raise ValueError(f"Opening {index} must be contained by the plate outline and have a disjoint interior from other openings.")
        removed.update(opening)

    faces = outline - removed
    if not faces:
        raise ValueError("The openings remove the entire plate.")

    if removed:
        model.occ.remove(sorted(removed), recursive=True)
    model.occ.synchronize()

    # Walk the surface boundaries and embeddings to include points at intersections.
    on_plate = set(faces)
    for face in faces:
        on_plate.update(cast(list[_DimTag], model.get_boundary([face], oriented=False)))
        on_plate.update(cast(list[_DimTag], model.mesh.get_embedded(*face)))
    for edge in tuple(on_plate):
        if edge[0] == 1:
            on_plate.update(cast(list[_DimTag], model.get_boundary([edge], oriented=False)))
            on_plate.update(cast(list[_DimTag], model.mesh.get_embedded(*edge)))

    for name, indices in tool_indices.items():
        entities = {entity for index in indices for entity in fragments[index]}
        dimension = tools[indices.start - 1][0]
        if not entities or not entities <= on_plate or any(dim != dimension for dim, _ in entities):
            raise ValueError(f"Constraint {name!r} must lie entirely on the meshed plate.")
        model.add_physical_group(dimension, sorted(tag for _, tag in entities), name=name)


def _orient_surfaces(session: "MeshingSession", normal: Vector) -> None:
    model = session.model
    for _, tag in cast(list[_DimTag], model.get_entities(2)):
        center = model.occ.get_center_of_mass(2, tag)
        uv = model.get_parametrization(2, tag, center)
        direction = cast(Sequence[float], model.get_normal(tag, uv))
        if normal.dot(direction) < 0.0:
            model.mesh.set_reverse(2, tag)


def _verify_plate(result: MeshResult, outline: Polygon, holes: Sequence[Polygon], constraints: Mapping[str, _Constraint], normal: Vector, tolerance: float) -> None:
    ((surface_index, surface),) = [(index, block) for index, block in enumerate(result.element_blocks) if block.dimension == 2]
    triangles = surface.connectivity
    points = result.nodes[triangles]
    normals = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
    areas = 0.5 * (normals @ np.asarray(list(normal)))
    if np.any(areas <= 0.0):
        raise RuntimeError("The plate mesh contains degenerate or inconsistently oriented faces.")
    expected_area = _area_vector(outline, "The plate outline").length - sum(_area_vector(hole, "The opening").length for hole in holes)
    perimeter = outline.length + sum(hole.length for hole in holes)
    if abs(float(areas.sum()) - expected_area) > tolerance * perimeter:
        raise RuntimeError("The mesh area does not match the plate and its openings.")

    surface_nodes: set[np.intp] = set(triangles.ravel()) if any(isinstance(geometry, Point) for geometry in constraints.values()) else set()
    surface_edges: set[tuple[np.intp, ...]] = (
        {tuple(sorted((face[index - 1], face[index]))) for face in triangles for index in range(3)}
        if any(isinstance(geometry, (Line, Polyline)) for geometry in constraints.values())
        else set()
    )
    for name, geometry in constraints.items():
        group = result.sets.get(name)
        if group is None or not len(group.nodes):
            raise RuntimeError(f"Constraint {name!r} has no mesh elements.")

        if isinstance(geometry, Point):
            distance = np.linalg.norm(result.nodes[group.nodes] - np.asarray(list(geometry)), axis=1)
            if len(group.nodes) != 1 or group.nodes[0] not in surface_nodes or distance[0] > tolerance:
                raise RuntimeError(f"Constraint {name!r} does not match a single node of the plate mesh.")
            continue

        if isinstance(geometry, Polygon):
            area = _area_vector(geometry, f"Constraint {name!r}").length
            if abs(float(areas[group.elements[surface_index]].sum()) - area) > tolerance * geometry.length:
                raise RuntimeError(f"Constraint {name!r} does not cover its prescribed area.")
        else:
            elements = np.concatenate([result.element_blocks[index].connectivity[rows] for index, rows in group.elements.items()])
            length = float(np.linalg.norm(result.nodes[elements[:, 1]] - result.nodes[elements[:, 0]], axis=1).sum())
            edges: list[tuple[np.intp, np.intp]] = [(edge[0], edge[1]) for edge in elements]
            adjacency = vertex_adjacency_from_edges(edges)
            on_surface = all(tuple(sorted(edge)) in surface_edges for edge in edges)
            connected = len(connected_components(adjacency)) == 1
            if abs(length - geometry.length) > tolerance or not on_surface or not connected:
                raise RuntimeError(f"Constraint {name!r} does not form a complete chain of plate element edges.")
