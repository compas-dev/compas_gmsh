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
    """Mesh solids and verify their named bearing facets against the footprints."""
    tolerance = TOL.absolute if tolerance is None else tolerance
    if not isfinite(tolerance) or tolerance <= 0.0:
        raise ValueError("Geometry tolerance must be a positive finite length.")
    solids = cast(list[tuple[int, int]], session.model.occ.get_entities(3))
    if not solids:
        raise ValueError("Bearing patches require a solid OCC model.")

    patches: dict[str, tuple[Frame, PlanarPolygon]] = {}
    entities: dict[str, list[tuple[int, int]]] = {}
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
        entities[name] = [(2, session.add_polygon(Polygon(points)))]

    session.imprint(solids, entities)
    result = session.mesh_volume(size=size, sizing=sizing, minimum_quality=minimum_quality, family=family, method=method)
    for name, (frame, polygon) in patches.items():
        _verify_bearing_patch(result, name, frame, polygon, tolerance)
    return result


def _verify_bearing_patch(result: MeshResult, name: str, frame: Frame, polygon: PlanarPolygon, tolerance: float) -> None:
    sides = result.facet_sides(name)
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
