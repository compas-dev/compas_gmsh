# pyright: strict, reportMissingTypeStubs=false, reportUnknownMemberType=false

"""Build OCC entities from COMPAS geometry and faceted data structures."""

from collections.abc import Mapping
from collections.abc import Sequence
from math import tau
from typing import cast

import gmsh

from compas.datastructures import Mesh
from compas.datastructures import VolMesh
from compas.geometry import Arc
from compas.geometry import Box
from compas.geometry import Brep
from compas.geometry import Circle
from compas.geometry import Cylinder
from compas.geometry import Line
from compas.geometry import Point
from compas.geometry import Polygon
from compas.geometry import Polyline
from compas.geometry import Rotation
from compas.geometry import Shape
from compas.geometry import Sphere
from compas.geometry import Surface

GeometryInput = Point | Line | Polyline | Arc | Circle | Polygon | Shape | Surface | Brep | Mesh | VolMesh
_DimTag = tuple[int, int]
_OCC = type[gmsh.model.occ]


def add_geometry(occ: _OCC, geometry: Point | Line | Polyline | Arc | Circle | Box | Cylinder | Sphere | Mesh | VolMesh) -> tuple[_DimTag, ...]:
    """Create OCC entities for a primitive, mesh, or volume mesh.

    The OCC API must belong to an active session. Return dimension-tag
    pairs for the added geometry in input order. Faceted inputs reuse
    vertices and edges with common keys.

    Examples
    --------
    >>> from compas_gmsh import MeshingSession
    >>> with MeshingSession() as session:
    ...     ((dimension, tag),) = add_geometry(session.model.occ, Box(1))
    >>> dimension
    3

    """
    if isinstance(geometry, Point):
        return ((0, _add_point(occ, geometry)),)
    if isinstance(geometry, Line):
        first = _add_point(occ, geometry.start)
        last = _add_point(occ, geometry.end)
        return ((1, cast(int, occ.add_line(first, last))),)
    if isinstance(geometry, Polyline):
        points = geometry.points
        if len(points) < 2:
            raise ValueError("A Polyline needs at least two points.")
        closed = geometry.is_closed
        tags = [_add_point(occ, point) for point in (points[:-1] if closed else points)]
        if closed:
            tags.append(tags[0])
        return tuple((1, cast(int, occ.add_line(start, end))) for start, end in zip(tags, tags[1:]))
    if isinstance(geometry, Arc):
        sweep = abs(geometry.angle)
        if not 0 < sweep <= tau:
            raise ValueError("An Arc must sweep more than zero and at most one revolution.")
        xaxis = geometry.point_at(0) - geometry.center
        normal = geometry.frame.zaxis if geometry.angle > 0 else -geometry.frame.zaxis
        x, y, z = geometry.center
        return ((1, cast(int, occ.add_circle(x, y, z, geometry.radius, angle2=sweep, xAxis=list(xaxis.unitized()), zAxis=list(normal)))),)
    if isinstance(geometry, Circle):
        x, y, z = geometry.center
        return ((1, cast(int, occ.add_circle(x, y, z, geometry.radius, xAxis=list(geometry.frame.xaxis), zAxis=list(geometry.frame.zaxis)))),)
    if isinstance(geometry, Box):
        xsize, ysize, zsize = geometry.xsize, geometry.ysize, geometry.zsize
        center = geometry.frame.point
        axis, angle = Rotation.from_frame(geometry.frame).axis_and_angle
        if angle == 0:
            return ((3, cast(int, occ.add_box(center.x - xsize / 2, center.y - ysize / 2, center.z - zsize / 2, xsize, ysize, zsize))),)
        box = (3, cast(int, occ.add_box(-xsize / 2, -ysize / 2, -zsize / 2, xsize, ysize, zsize)))
        occ.rotate([box], 0, 0, 0, axis.x, axis.y, axis.z, angle)
        occ.translate([box], center.x, center.y, center.z)
        return (box,)
    if isinstance(geometry, Cylinder):
        start = geometry.start
        axis = geometry.end - start
        return ((3, cast(int, occ.add_cylinder(start.x, start.y, start.z, axis.x, axis.y, axis.z, geometry.radius))),)
    if isinstance(geometry, Sphere):
        x, y, z = geometry.frame.point
        return ((3, cast(int, occ.add_sphere(x, y, z, geometry.radius))),)
    if isinstance(geometry, Mesh):
        faces = {face: geometry.face_vertices(face) for face in geometry.faces()}
        vertices = {key: geometry.vertex_coordinates(key) for key in geometry.vertices()}
        return tuple((2, tag) for tag in _add_faces(occ, faces, vertices).values())
    return _add_volmesh(occ, geometry)


def _add_point(occ: _OCC, point: Point | Sequence[float]) -> int:
    """Create an OCC vertex from a COMPAS point or an XYZ sequence.

    Return the native point tag from the active model's OCC API.

    Examples
    --------
    >>> from compas_gmsh import MeshingSession
    >>> with MeshingSession() as session:
    ...     tag = _add_point(session.model.occ, [1, 2, 3])
    ...     _ = session.model.occ.synchronize()
    ...     found = (0, tag) in session.model.get_entities(0)
    >>> found
    True

    """
    x, y, z = point
    return cast(int, occ.add_point(x, y, z))


def _add_faces(occ: _OCC, faces: Mapping[int, Sequence[int]], vertices: Mapping[int, Sequence[float]]) -> dict[int, int]:
    """Create planar OCC surfaces keyed by their input face identifiers.

    Each face is an ordered loop of vertex keys into the XYZ mapping.
    Validate all loops before creating geometry. Adjacent loops reuse a
    signed OCC curve where they traverse the same pair of vertex keys.

    Examples
    --------
    >>> from compas_gmsh import MeshingSession
    >>> vertices = {0: [0, 0, 0], 1: [1, 0, 0], 2: [0, 1, 0]}
    >>> with MeshingSession() as session:
    ...     surfaces = _add_faces(session.model.occ, {10: [0, 1, 2]}, vertices)
    >>> sorted(surfaces)
    [10]

    """
    if not faces:
        raise ValueError("A faceted meshing domain needs at least one face.")
    for key, face in faces.items():
        if len(set(face)) != len(face) or len(face) < 3 or not Polygon([vertices[vertex] for vertex in face]).is_planar:
            raise ValueError(f"Mesh face {key} must be a planar polygon with at least three distinct vertices.")

    points = {key: _add_point(occ, vertices[key]) for key in dict.fromkeys(vertex for face in faces.values() for vertex in face)}
    edges: dict[tuple[int, int], int] = {}
    surfaces: dict[int, int] = {}
    for key, face in faces.items():
        curves: list[int] = []
        for first, last in zip(face, (*face[1:], face[0])):
            if (first, last) not in edges:
                edge = cast(int, occ.add_line(points[first], points[last]))
                edges[first, last] = edge
                edges[last, first] = -edge
            curves.append(edges[first, last])
        loop = cast(int, occ.add_curve_loop(curves))
        surfaces[key] = cast(int, occ.add_plane_surface([loop]))
    return surfaces


def _add_volmesh(occ: _OCC, volmesh: VolMesh) -> tuple[_DimTag, ...]:
    """Create an OCC solid for each planar-faced VolMesh cell.

    Reuse the same OCC surface for both sides of each interior face.
    Raise `ValueError` if a cell boundary is open or inconsistently
    oriented. Return native dimension-tag pairs in cell order.

    Examples
    --------
    >>> from compas_gmsh import MeshingSession, mesh_volume
    >>> result = mesh_volume(Box(1), size=1, family="hex", method="transfinite")
    >>> volume = result.to_volmesh()
    >>> with MeshingSession() as session:
    ...     solids = _add_volmesh(session.model.occ, volume)
    >>> len(solids) == volume.number_of_cells()
    True

    """
    cells: list[list[int]] = []
    faces: dict[int, list[int]] = {}
    for cell in volmesh.cells():
        cell_faces: list[int] = []
        edges: dict[tuple[int, int], int] = {}
        for face in volmesh.cell_faces(cell):
            loop = volmesh.halfface_vertices(face)
            for first, last in zip(loop, (*loop[1:], loop[0])):
                edges[first, last] = edges.get((first, last), 0) + 1
            opposite = volmesh.halfface_opposite_halfface(face)
            key = min(face, opposite) if opposite is not None else face
            if key not in faces:
                faces[key] = loop
            cell_faces.append(key)
        if not edges or any(count != 1 or edges.get((last, first)) != 1 for (first, last), count in edges.items()):
            raise ValueError(f"VolMesh cell {cell} must have a closed, consistently oriented boundary.")
        cells.append(cell_faces)

    vertices = {key: volmesh.vertex_coordinates(key) for key in volmesh.vertices()}
    surfaces = _add_faces(occ, faces, vertices)
    volumes: list[_DimTag] = []
    for cell_faces in cells:
        shell = cast(int, occ.add_surface_loop([surfaces[face] for face in cell_faces]))
        volumes.append((3, cast(int, occ.add_volume([shell]))))
    return tuple(volumes)
