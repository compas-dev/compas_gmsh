# pyright: strict, reportUnknownMemberType=false, reportMissingTypeStubs=false

"""Build and verify conforming planar geometry with the native OCC model."""

from collections.abc import Mapping
from collections.abc import Sequence
from itertools import pairwise
from math import isfinite
from typing import TYPE_CHECKING
from typing import Literal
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
from compas.tolerance import TOL
from compas.topology import connected_components
from compas.topology import vertex_adjacency_from_edges

from ._elements import polygon_area_vectors
from ._imprint import attached_entities
from ._planar import area_vector as _area_vector
from ._planar import local_xy as _xy
from ._planar import project_points as _project
from .result import Coordinates
from .result import MeshResult

if TYPE_CHECKING:
    from .session import MeshingSession
    from .session import SurfaceFamily
    from .sizing import MeshSizing

_DimTag = tuple[int, int]
_Constraint = Point | Line | Polyline | Polygon


def mesh_plate(
    session: "MeshingSession",
    outline: Polygon,
    holes: Sequence[Polygon],
    constraints: Mapping[str, _Constraint],
    *,
    size: float | None,
    sizing: "MeshSizing | None",
    minimum_quality: float | None,
    family: "SurfaceFamily | None",
    method: Literal["subdivide"] | None,
    tolerance: float | None,
) -> MeshResult:
    """Mesh a planar plate with holes and named geometric constraints.

    Use an active, empty OCC session. A COMPAS polygon gives the exterior
    and its winding sets the mesh orientation. Interior polygons cut
    openings. Named points, lines, polylines, and polygons become mesh
    sets. The size, sizing, quality, family, and method arguments are
    forwarded to `session.mesh_surface()`. Use `None` for the default
    geometry tolerance.

    Examples
    --------
    >>> from compas_gmsh import MeshingSession
    >>> outline = Polygon.from_rectangle([0, 0, 0], 1, 1)
    >>> with MeshingSession() as session:
    ...     result = mesh_plate(
    ...         session,
    ...         outline,
    ...         [],
    ...         {"load": Point(0.5, 0.5, 0)},
    ...         size=0.4,
    ...         sizing=None,
    ...         minimum_quality=None,
    ...         family=None,
    ...         method=None,
    ...         tolerance=None,
    ...     )
    >>> len(result.sets["load"].nodes)
    1

    """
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
    result = session.mesh_surface(size=size, sizing=sizing, minimum_quality=minimum_quality, family=family, method=method)
    measurements = {name: shape if isinstance(shape, Point) else projected[name] for name, shape in constraints.items()}
    _verify_plate(result, outer, openings, measurements, plane.normal, tolerance)
    _verify_locations(result, footprints, frame, tolerance)
    return result


def _check_footprints(
    outline: Polygon, holes: Sequence[Polygon], constraints: Mapping[str, Point | Polygon | Polyline], frame: Frame, tolerance: float
) -> dict[str, BaseGeometry]:
    """Validate plate openings and constraint coverage in the plate frame.

    Require simple, contained openings with disjoint interiors. Return
    Shapely geometries keyed by constraint name in the frame's XY
    coordinates. The tolerance expands the covered region in model units.

    Examples
    --------
    >>> outline = Polygon.from_rectangle([0, 0, 2], 2, 1)
    >>> frame = Frame([0, 0, 2], [1, 0, 0], [0, 1, 0])
    >>> footprints = _check_footprints(outline, [], {"load": Point(1, 0.5, 2)}, frame, 1e-6)
    >>> tuple(footprints["load"].coords[0])
    (1.0, 0.5)

    """

    def polygon_xy(polygon: Polygon) -> PlanarPolygon:
        """Make a Shapely polygon from the COMPAS polygon in the enclosing frame.

        Examples
        --------
        The footprint check uses this conversion for both the outline and any
        area constraints.

        >>> outline = Polygon.from_rectangle([0, 0, 0], 2, 1)
        >>> footprints = _check_footprints(outline, [], {"patch": outline}, Frame.worldXY(), 1e-6)
        >>> footprints["patch"].area
        2.0

        """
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
    """Check that mesh nodes of named curves and patches stay in their footprints.

    The footprints are Shapely geometries in the plate frame's XY
    coordinates. Buffer them by the given tolerance. Point sets are
    checked in three dimensions by `_verify_plate()`.

    Examples
    --------
    >>> from compas_gmsh import mesh_surface
    >>> outline = Polygon.from_rectangle([0, 0, 0], 1, 1)
    >>> support = Line([0.25, 0.5, 0], [0.75, 0.5, 0])
    >>> result = mesh_surface(outline, size=0.4, constraints={"support": support})
    >>> footprints = {"support": PlanarLine([(0.25, 0.5), (0.75, 0.5)])}
    >>> _verify_locations(result, footprints, Frame.worldXY(), 1e-6)

    """
    axes = np.asarray([list(frame.xaxis), list(frame.yaxis)])
    origin = np.asarray(list(frame.point))
    for name, footprint in footprints.items():
        group = result.sets[name]
        if group.dimension == 0:
            continue  # The three-dimensional point distance is checked separately.
        points = (result.nodes[group.nodes] - origin) @ axes.T
        if not footprint.buffer(tolerance).covers(MultiPoint(points)):
            raise RuntimeError(f"Constraint {name!r} has mesh nodes outside its geometry tolerance.")


def _project_constraint(name: str, geometry: _Constraint, plane: Plane, tolerance: float) -> Point | Polygon | Polyline:
    """Project a named plate constraint onto its reference plane.

    Pass a point, polygon, line, or polyline within the absolute normal
    tolerance. Convert lines to polylines. Reject zero-area polygons and
    segments at or below the tolerance.

    Examples
    --------
    >>> line = Line([0, 0, 0.001], [1, 0, 0.001])
    >>> plane = Plane([0, 0, 0], [0, 0, 1])
    >>> support = _project_constraint("support", line, plane, 0.01)
    >>> [list(point) for point in support.points]
    [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]]

    """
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
    """Create OCC entities for a projected plate constraint.

    The active session receives one vertex for a point, one surface for a
    polygon, or one curve per polyline segment. Return the dimension-tag
    pairs in segment order for a polyline.

    Examples
    --------
    >>> from compas_gmsh import MeshingSession
    >>> with MeshingSession() as session:
    ...     entities = _add_constraint(session, Polyline([[0, 0, 0], [1, 0, 0], [1, 1, 0]]))
    >>> [dimension for dimension, _ in entities]
    [1, 1]

    """
    occ = session.model.occ
    if isinstance(geometry, Point):
        return [(0, cast(int, occ.add_point(geometry.x, geometry.y, geometry.z)))]
    if isinstance(geometry, Polygon):
        return [(2, session.add_polygon(geometry))]
    tags = [cast(int, occ.add_point(point.x, point.y, point.z)) for point in geometry.points]
    return [(1, cast(int, occ.add_line(start, end))) for start, end in pairwise(tags)]


def _partition_plate(session: "MeshingSession", plate: _DimTag, tools: list[_DimTag], opening_count: int, tool_indices: Mapping[str, range]) -> None:
    """Fragment the plate, remove opening surfaces, and name the constraints.

    Supply opening entities first in `tools`. Each range in `tool_indices`
    indexes the OCC fragment map, where index zero belongs to the plate
    and indices starting at one belong to tools. Update the session in place
    and require every named fragment to stay attached to the remaining plate.

    Examples
    --------
    >>> from compas_gmsh import MeshingSession
    >>> outline = Polygon.from_rectangle([0, 0, 0], 1, 1)
    >>> with MeshingSession() as session:
    ...     (plate,) = session.add(outline)
    ...     tools = _add_constraint(session, Point(0.5, 0.5, 0))
    ...     _partition_plate(session, plate, tools, 0, {"load": range(1, 2)})
    ...     result = session.mesh_surface(size=0.4)
    >>> len(result.sets["load"].nodes)
    1

    """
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

    on_plate = attached_entities(model, faces)

    for name, indices in tool_indices.items():
        entities = {entity for index in indices for entity in fragments[index]}
        dimension = tools[indices.start - 1][0]
        if not entities or not entities <= on_plate or any(dim != dimension for dim, _ in entities):
            raise ValueError(f"Constraint {name!r} must lie entirely on the meshed plate.")
        model.add_physical_group(dimension, sorted(tag for _, tag in entities), name=name)


def _orient_surfaces(session: "MeshingSession", normal: Vector) -> None:
    """Set the mesh winding of synchronized OCC surfaces to follow a normal.

    Compare each surface's CAD normal at its center of mass with the
    reference vector. Reverse the mesh orientation where they oppose.

    Examples
    --------
    >>> from compas_gmsh import MeshingSession
    >>> outline = Polygon.from_rectangle([0, 0, 0], 1, 1)
    >>> with MeshingSession() as session:
    ...     _ = session.add(outline)
    ...     _ = session.model.occ.synchronize()
    ...     _orient_surfaces(session, Vector(0, 0, -1))
    ...     mesh = session.mesh_surface(size=0.4).to_mesh()
    >>> all(mesh.face_normal(face).z < 0 for face in mesh.faces())
    True

    """
    model = session.model
    for _, tag in cast(list[_DimTag], model.get_entities(2)):
        center = model.occ.get_center_of_mass(2, tag)
        uv = model.get_parametrization(2, tag, center)
        direction = cast(Sequence[float], model.get_normal(tag, uv))
        if normal.dot(direction) < 0.0:
            model.mesh.set_reverse(2, tag)


def _verify_plate(result: MeshResult, outline: Polygon, holes: Sequence[Polygon], constraints: Mapping[str, _Constraint], normal: Vector, tolerance: float) -> None:
    """Check plate winding, net area, and conformity to the prescribed constraints.

    Compare surface element areas with the outline area minus the openings.
    Verify that named points map to plate nodes, named curves form connected
    edges of the plate, and named patches cover the prescribed area. Raise
    `RuntimeError` on a mismatch beyond the geometry tolerance.

    Examples
    --------
    >>> from compas_gmsh import mesh_surface
    >>> outline = Polygon.from_rectangle([0, 0, 0], 1, 1)
    >>> constraints = {"load": Point(0.5, 0.5, 0)}
    >>> result = mesh_surface(outline, size=0.4, constraints=constraints)
    >>> _verify_plate(result, outline, [], constraints, Vector(0, 0, 1), 1e-6)

    """
    direction = np.asarray(list(normal))
    needs_nodes = any(isinstance(geometry, Point) for geometry in constraints.values())
    needs_edges = any(isinstance(geometry, (Line, Polyline)) for geometry in constraints.values())
    areas: dict[int, Coordinates] = {}
    surface_nodes: set[np.intp] = set()
    surface_edges: set[tuple[np.intp, ...]] = set()
    for index, block in enumerate(result.element_blocks):
        if block.dimension != 2:
            continue
        if block.name.startswith("Triangle"):
            corners = 3
        elif block.name.startswith("Quadrilateral"):
            corners = 4
        else:
            raise RuntimeError(f"Unsupported plate element type {block.name!r}.")
        faces = block.connectivity[:, :corners]
        areas[index] = polygon_area_vectors(result.nodes[faces]) @ direction
        if np.any(areas[index] <= 0.0):
            raise RuntimeError("The plate mesh contains degenerate or inconsistently oriented faces.")
        if needs_nodes:
            surface_nodes.update(block.connectivity.ravel())
        if needs_edges:
            surface_edges.update(tuple(sorted((face[i - 1], face[i]))) for face in faces for i in range(corners))

    expected_area = _area_vector(outline, "The plate outline").length - sum(_area_vector(hole, "The opening").length for hole in holes)
    perimeter = outline.length + sum(hole.length for hole in holes)
    if abs(sum(float(block.sum()) for block in areas.values()) - expected_area) > tolerance * perimeter:
        raise RuntimeError("The mesh area does not match the plate and its openings.")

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
            mesh_area = sum(float(areas[index][rows].sum()) for index, rows in group.elements.items())
            if abs(mesh_area - area) > tolerance * geometry.length:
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
