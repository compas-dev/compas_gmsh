# pyright: strict, reportMissingTypeStubs=false, reportUnknownMemberType=false

"""Imprint planar load footprints on the exterior of an OCC solid."""

from collections.abc import Mapping
from math import isfinite
from typing import TYPE_CHECKING
from typing import Literal
from typing import cast

import numpy as np
from shapely.geometry import MultiPoint
from shapely.geometry import Polygon as PlanarPolygon

from compas.geometry import Frame
from compas.geometry import Plane
from compas.geometry import Polygon
from compas.tolerance import TOL

from ._elements import polygon_area_vectors
from ._planar import area_vector
from ._planar import local_xy
from ._planar import project_points
from .result import MeshResult

if TYPE_CHECKING:
    from .session import MeshingSession
    from .session import VolumeFamily
    from .sizing import MeshSizing


def mesh_with_bearing_patches(
    session: "MeshingSession",
    constraints: Mapping[str, Polygon],
    *,
    size: float | None,
    sizing: "MeshSizing | None",
    minimum_quality: float | None,
    family: "VolumeFamily | None",
    method: Literal["transfinite"] | None,
    tolerance: float | None,
) -> MeshResult:
    """Imprint planar bearing patches on a solid model and mesh the result.

    The active session must contain OCC solids. Map each patch name to
    its COMPAS footprint in model coordinates. The size, sizing, quality,
    family, and method arguments are forwarded to `session.mesh_volume()`.
    Use `None` for the default geometry tolerance. Return the detached mesh
    after checking that the patches cover their footprints on its exterior.

    Examples
    --------
    >>> from compas.geometry import Box
    >>> from compas_gmsh import MeshingSession
    >>> patch = Polygon.from_rectangle([-0.25, -0.25, 0.5], 0.5, 0.5)
    >>> with MeshingSession() as session:
    ...     _ = session.add(Box(1))
    ...     result = mesh_with_bearing_patches(
    ...         session,
    ...         {"bearing": patch},
    ...         size=0.35,
    ...         sizing=None,
    ...         minimum_quality=None,
    ...         family=None,
    ...         method=None,
    ...         tolerance=None,
    ...     )
    >>> bool(result.face_owners("bearing"))
    True

    """
    tolerance = TOL.absolute if tolerance is None else tolerance
    if not isfinite(tolerance) or tolerance <= 0.0:
        raise ValueError("Geometry tolerance must be a positive finite length.")
    solids = cast(list[tuple[int, int]], session.model.occ.get_entities(3))
    if not solids:
        raise ValueError("Bearing patches require a solid OCC model.")

    patches: dict[str, tuple[Frame, PlanarPolygon]] = {}
    projected: dict[str, Polygon] = {}
    for name, footprint in constraints.items():
        description = f"Bearing patch {name!r}"
        normal = area_vector(footprint, description)
        plane = Plane(footprint.points[0], normal)
        points = project_points(footprint.points, plane, tolerance, description)
        frame = Frame.from_plane(plane)
        polygon = PlanarPolygon([local_xy(point, frame) for point in points])
        if not polygon.is_valid:
            raise ValueError(f"{description} must be a simple planar polygon.")
        patches[name] = (frame, polygon)
        projected[name] = Polygon(points)

    session.imprint(solids, projected)
    result = session.mesh_volume(size=size, sizing=sizing, minimum_quality=minimum_quality, family=family, method=method)
    for name, (frame, polygon) in patches.items():
        _verify_bearing_patch(result, name, frame, polygon, tolerance)
    return result


def _verify_bearing_patch(result: MeshResult, name: str, frame: Frame, polygon: PlanarPolygon, tolerance: float) -> None:
    """Check that the named exterior facets cover a planar footprint.

    Pass the footprint as a Shapely polygon in the supplied frame's XY
    coordinates. An interior facet raises `ValueError`. Excess plane
    distance, footprint mismatch, or area mismatch raises `RuntimeError`.

    Examples
    --------
    >>> from compas.geometry import Box
    >>> from compas_gmsh import mesh_volume
    >>> patch = Polygon.from_rectangle([-0.25, -0.25, 0.5], 0.5, 0.5)
    >>> result = mesh_volume(Box(1), size=0.35, constraints={"bearing": patch})
    >>> frame = Frame([0, 0, 0.5], [1, 0, 0], [0, 1, 0])
    >>> footprint = PlanarPolygon([local_xy(point, frame) for point in patch.points])
    >>> _verify_bearing_patch(result, "bearing", frame, footprint, 1e-6)

    """
    sides = result.face_owners(name)
    if len(sides) != len({side.facet for side in sides}):
        raise ValueError(f"Bearing patch {name!r} must lie on the exterior of the solid mesh.")

    area = 0.0
    for corners in (3, 4):
        faces = [side.nodes for side in sides if len(side.nodes) == corners]
        if faces:
            vectors = polygon_area_vectors(result.nodes[np.asarray(faces)])
            area += float(np.linalg.norm(vectors, axis=1).sum())
    relative = result.nodes[result.sets[name].nodes] - np.asarray(list(frame.point))
    distance = np.abs(relative @ np.asarray(list(frame.zaxis)))
    axes = np.asarray([list(frame.xaxis), list(frame.yaxis)])
    covered = polygon.buffer(tolerance).covers(MultiPoint(relative @ axes.T))
    if np.any(distance > tolerance) or not covered or abs(area - polygon.area) > tolerance * polygon.length:
        raise RuntimeError(f"The mesh facets of bearing patch {name!r} do not cover its prescribed footprint within tolerance.")
