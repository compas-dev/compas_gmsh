# pyright: strict, reportMissingTypeStubs=false, reportUnknownMemberType=false

"""Feature-based sizing for Gmsh meshes."""

from collections import defaultdict
from collections.abc import Callable
from collections.abc import Generator
from collections.abc import Mapping
from contextlib import ExitStack
from contextlib import contextmanager
from dataclasses import dataclass
from dataclasses import field
from itertools import combinations
from math import cos
from math import isfinite
from math import radians
from types import MappingProxyType
from typing import cast

import gmsh
import numpy as np
import numpy.typing as npt

__all__ = ["MeshSizing"]

_DimTags = list[tuple[int, int]]
_FloatArray = npt.NDArray[np.float64]
_EntityOptions = ("PointsList", "CurvesList", "SurfacesList", "VolumesList")


@dataclass(frozen=True)
class MeshSizing:
    """Target element sizes for geometry features and named mesh domains.

    Parameters
    ----------
    background_size
        Target size away from features, in geometry units. It also caps
        the target size elsewhere in the model.
    minimum_size
        Lower bound on the target size. Zero leaves the lower bound open.
    crease_angle
        Minimum angle, in degrees, between consistently oriented normals
        of adjacent CAD faces. Defaults to 30 degrees. Set to `None` to
        disable crease refinement.
    crease_size
        Target size on detected creases. The default is half the background
        size, subject to the minimum size.
    elements_per_circle
        Curvature resolution in elements per full turn. Defaults to 16.
        Zero disables curvature-based sizing.
    local_sizes
        Target sizes keyed by named physical group, including groups made
        from the meshing constraints.
    transition_distance
        Distance over which each local target increases to the background
        size. Defaults to the background size, in geometry units.

    Raises
    ------
    ValueError
        If any size, threshold, or transition distance is outside its valid
        range. Local and crease targets must be positive and fall between
        `minimum_size` and `background_size`.

    Notes
    -----
    The finest applicable target takes precedence, bounded by the minimum
    and background sizes. Actual element sizes depend on the geometry,
    constraints, and meshing algorithm. Each name in `local_sizes` must
    match a unique physical group when the mesh is generated.

    Examples
    --------
    Refine near a named point load without reducing the far-field target.

    >>> from compas.geometry import Point
    >>> from compas.geometry import Polygon
    >>> from compas_gmsh import MeshSizing
    >>> from compas_gmsh import mesh_surface
    >>> plate = Polygon.from_rectangle([0, 0, 0], 2, 2)
    >>> sizing = MeshSizing(background_size=0.5, local_sizes={"load": 0.1}, transition_distance=0.4)
    >>> result = mesh_surface(plate, sizing=sizing, constraints={"load": Point(1, 1, 0)})
    >>> len(result.sets["load"].nodes)
    1

    """

    background_size: float
    minimum_size: float = 0.0
    crease_angle: float | None = 30.0
    crease_size: float | None = None
    elements_per_circle: int = 16
    local_sizes: Mapping[str, float] = field(default_factory=dict[str, float], hash=False)
    transition_distance: float | None = None

    def __post_init__(self) -> None:
        """Validate the sizing settings and snapshot the named targets.

        Called by the dataclass constructor. Require a positive finite
        background size, valid feature thresholds, and local targets within
        the permitted size range. Store a read-only copy of the input mapping.

        Examples
        --------
        >>> targets = {"load": 0.1}
        >>> sizing = MeshSizing(background_size=0.5, local_sizes=targets)
        >>> targets["load"] = 0.2
        >>> sizing.local_sizes["load"]
        0.1

        """
        if not isfinite(self.background_size) or self.background_size <= 0.0:
            raise ValueError("Background size must be a positive finite length.")
        if not isfinite(self.minimum_size) or not 0.0 <= self.minimum_size <= self.background_size:
            raise ValueError("Minimum size must be between zero and the background size.")
        if self.crease_angle is not None and not 0.0 < self.crease_angle <= 180.0:
            raise ValueError("Crease angle must be greater than zero and at most 180 degrees.")
        if self.elements_per_circle < 0:
            raise ValueError("Elements per circle must be a nonnegative integer.")
        if self.transition_distance is not None and (not isfinite(self.transition_distance) or self.transition_distance <= 0.0):
            raise ValueError("Transition distance must be a positive finite length.")
        if self.crease_size is not None:
            self._validate_target(self.crease_size, "Crease size")
        local_sizes = dict(self.local_sizes)
        for name, size in local_sizes.items():
            self._validate_target(size, f"Local size for {name!r}")
        object.__setattr__(self, "local_sizes", MappingProxyType(local_sizes))

    def _validate_target(self, size: float, label: str) -> None:
        """Check that a local size is positive, finite, and within the size bounds.

        Use the supplied label to identify the invalid setting in `ValueError`.

        Examples
        --------
        >>> sizing = MeshSizing(background_size=0.5, minimum_size=0.1)
        >>> sizing._validate_target(0.2, "Support size")
        >>> sizing._validate_target(0.05, "Support size")
        Traceback (most recent call last):
            ...
        ValueError: Support size must be positive and between the minimum and background sizes.

        """
        if not isfinite(size) or size <= 0.0 or not self.minimum_size <= size <= self.background_size:
            raise ValueError(f"{label} must be positive and between the minimum and background sizes.")


@contextmanager
def mesh_sizing(model: type[gmsh.model], dimension: int, size: float | None, sizing: MeshSizing | None) -> Generator[None, None, None]:
    """Apply temporary Gmsh sizing settings around mesh generation.

    Use an active, synchronized model. Supply a size cap, feature-based
    settings, or neither. Local refinement may add temporary background
    fields. The context restores the options and removes its fields
    when it exits, including after an exception.

    Examples
    --------
    >>> from compas_gmsh import MeshingSession
    >>> with MeshingSession() as session:
    ...     before = gmsh.option.get_number("Mesh.MeshSizeMax")
    ...     with mesh_sizing(session.model, 2, size=0.25, sizing=None):
    ...         cap = gmsh.option.get_number("Mesh.MeshSizeMax")
    ...     restored = gmsh.option.get_number("Mesh.MeshSizeMax") == before
    >>> cap, restored
    (0.25, True)

    """
    options: dict[str, float] = {}
    regions: list[tuple[int, list[int], float]] = []
    if size is not None:
        if not isfinite(size) or size <= 0.0:
            raise ValueError("Mesh size must be a positive finite length.")
        if sizing is not None:
            raise ValueError("Specify either size or sizing.")
        options["Mesh.MeshSizeMax"] = size

    fields = model.mesh.field
    if sizing is not None:
        options.update(
            {
                "Mesh.MeshSizeMax": sizing.background_size,
                "Mesh.MeshSizeMin": sizing.minimum_size,
                "Mesh.MeshSizeFromCurvature": sizing.elements_per_circle,
                "Mesh.MeshSizeFromPoints": 0,
                "Mesh.MeshSizeExtendFromBoundary": 0,
                "Mesh.MeshSizeFactor": 1,
            }
        )
        regions = _refinement_regions(model, sizing)
        if regions and len(fields.list()):
            raise ValueError("Managed local sizing requires a model without custom Gmsh size fields.")
        if regions and dimension == 3 and gmsh.option.get_number("Mesh.Algorithm3D") not in (1.0, 10.0, 11.0):
            raise ValueError("Local mesh sizing in 3D requires the Gmsh Delaunay, HXT, or Parallel Delaunay algorithm.")

    with ExitStack() as restore:
        set_option = cast(Callable[[str, float], None], gmsh.option.set_number)
        for name, value in options.items():
            restore.callback(set_option, name, gmsh.option.get_number(name))
            set_option(name, value)
        if sizing is not None and regions:
            tags = [tag for region in regions for tag in _region_fields(model, region, sizing, restore)]
            background = _add_field(fields, "Min", restore)
            fields.set_numbers(background, "FieldsList", tags)
            set_background = cast(Callable[[int], None], fields.set_as_background_mesh)
            restore.callback(set_background, -1)
            set_background(background)
        yield


def _refinement_regions(model: type[gmsh.model], sizing: MeshSizing) -> list[tuple[int, list[int], float]]:
    """Resolve named physical groups and detected creases to local size targets.

    Return triples containing the entity dimension, native tags, and target
    size. Use a synchronized model. Any configured group must exist and
    its physical name must be unique across dimensions.

    Examples
    --------
    >>> from compas.geometry import Point, Polygon
    >>> from compas_gmsh import MeshingSession
    >>> sizing = MeshSizing(background_size=0.5, local_sizes={"load": 0.1}, crease_angle=None)
    >>> with MeshingSession() as session:
    ...     plate = Polygon.from_rectangle([0, 0, 0], 1, 1)
    ...     _ = session.imprint(plate, {"load": Point(0.5, 0.5, 0)})
    ...     ((dimension, tags, size),) = _refinement_regions(session.model, sizing)
    >>> dimension, len(tags), size
    (0, 1, 0.1)

    """
    regions: list[tuple[int, list[int], float]] = []
    names: dict[str, tuple[int, int]] = {}
    if sizing.local_sizes:
        for dim, tag in cast(_DimTags, model.get_physical_groups()):
            name = model.get_physical_name(dim, tag)
            if name in sizing.local_sizes:
                if name in names:
                    raise ValueError(f"Local size group {name!r} must have a unique name across dimensions.")
                names[name] = (dim, tag)
        for name, size in sizing.local_sizes.items():
            if name not in names:
                raise ValueError(f"Local size group {name!r} does not exist in the Gmsh model.")
            dim, tag = names[name]
            entities = cast(npt.NDArray[np.int32], model.get_entities_for_physical_group(dim, tag))
            regions.append((dim, [int(entity) for entity in entities], size))

    if sizing.crease_angle is not None:
        curves = _crease_curves(model, sizing.crease_angle)
        if curves:
            size = sizing.crease_size if sizing.crease_size is not None else max(sizing.minimum_size, 0.5 * sizing.background_size)
            regions.append((1, curves, size))
    return regions


def _crease_curves(model: type[gmsh.model], angle: float) -> list[int]:
    """Find CAD curves shared by faces whose normal angle exceeds a threshold.

    The angle is given in degrees. Sample three interior curve parameters
    and account for the orientation of the face loops. Ignore discrete
    faces and return each detected native curve tag once.

    Examples
    --------
    >>> from compas.geometry import Box
    >>> from compas_gmsh import MeshingSession
    >>> with MeshingSession() as session:
    ...     _ = session.add(Box(1))
    ...     _ = session.model.occ.synchronize()
    ...     creases = _crease_curves(session.model, angle=45)
    >>> len(creases)
    12

    """
    faces_by_curve: dict[int, dict[int, int]] = defaultdict(dict)
    for _, face in cast(_DimTags, model.get_entities(2)):
        if model.get_type(2, face).startswith("Discrete"):
            continue
        for _, signed_curve in cast(_DimTags, model.get_boundary([(2, face)], combined=False, oriented=True)):
            faces_by_curve[abs(signed_curve)][face] = 1 if signed_curve > 0 else -1

    limit = cos(radians(angle))
    creases: list[int] = []
    for curve, faces in faces_by_curve.items():
        if len(faces) < 2:
            continue
        lower, upper = cast(tuple[_FloatArray, _FloatArray], model.get_parametrization_bounds(1, curve))
        times = np.linspace(float(lower[0]), float(upper[0]), 5, dtype=np.float64)[1:-1]
        points = cast(_FloatArray, model.get_value(1, curve, times))
        normals: dict[int, _FloatArray] = {}
        for face in faces:
            uv = cast(_FloatArray, model.get_parametrization(2, face, points))
            normals[face] = cast(_FloatArray, model.get_normal(face, uv)).reshape(-1, 3)
        for first, second in combinations(faces, 2):
            # Consistent face loops traverse their common curve in opposite directions.
            agreement = -faces[first] * faces[second] * np.sum(normals[first] * normals[second], axis=1)
            regular = (np.linalg.norm(normals[first], axis=1) > 0.0) & (np.linalg.norm(normals[second], axis=1) > 0.0)
            if np.any(agreement[regular] < limit):
                creases.append(curve)
                break
    return creases


def _region_fields(model: type[gmsh.model], region: tuple[int, list[int], float], sizing: MeshSizing, restore: ExitStack) -> list[int]:
    """Build size fields for one local refinement region.

    The region supplies a dimension, entity tags, and target size. A
    constant field sets the size on the entities. A threshold field
    transitions to the background size with distance, measured from the
    boundary for volumes. Return the field tags to combine and register
    all fields for removal on the supplied exit stack.

    Examples
    --------
    >>> from compas.geometry import Point
    >>> from compas_gmsh import MeshingSession
    >>> with MeshingSession() as session, ExitStack() as restore:
    ...     ((dimension, point),) = session.add(Point(0, 0, 0))
    ...     _ = session.model.occ.synchronize()
    ...     tags = _region_fields(session.model, (dimension, [point], 0.1), MeshSizing(0.5), restore)
    >>> len(tags)
    2

    """
    dimension, entities, size = region
    fields = model.mesh.field
    constant = _add_field(fields, "Constant", restore)
    fields.set_numbers(constant, _EntityOptions[dimension], entities)
    fields.set_number(constant, "IncludeBoundary", 1)
    fields.set_number(constant, "VIn", size)
    fields.set_number(constant, "VOut", sizing.background_size)

    if dimension == 3:
        boundary = cast(_DimTags, model.get_boundary([(dimension, entity) for entity in entities], oriented=False))
        dimension, entities = 2, sorted({tag for _, tag in boundary})
        if not entities:
            return [constant]

    distance = _add_field(fields, "Distance", restore)
    fields.set_numbers(distance, _EntityOptions[dimension], entities)
    threshold = _add_field(fields, "Threshold", restore)
    fields.set_number(threshold, "InField", distance)
    fields.set_number(threshold, "SizeMin", size)
    fields.set_number(threshold, "SizeMax", sizing.background_size)
    fields.set_number(threshold, "DistMin", 0.0)
    fields.set_number(threshold, "DistMax", sizing.transition_distance or sizing.background_size)
    return [constant, threshold]


def _add_field(fields: type[gmsh.model.mesh.field], kind: str, restore: ExitStack) -> int:
    """Add a native mesh field and schedule its removal on an exit stack.

    Return the field tag for use with Gmsh's field option setters.

    Examples
    --------
    >>> from compas_gmsh import MeshingSession
    >>> with MeshingSession() as session:
    ...     fields = session.model.mesh.field
    ...     with ExitStack() as restore:
    ...         tag = _add_field(fields, "Constant", restore)
    ...         present = tag in fields.list()
    ...     removed = tag not in fields.list()
    >>> present, removed
    (True, True)

    """
    tag = cast(int, fields.add(kind))
    restore.callback(cast(Callable[[int], None], fields.remove), tag)
    return tag
