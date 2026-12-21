# pyright: strict, reportMissingTypeStubs=false, reportUnknownMemberType=false

"""Adapt Gmsh's generated Python API to the typed COMPAS meshing interface."""

import os
import tempfile
from collections.abc import Callable
from collections.abc import Generator
from collections.abc import Iterable
from collections.abc import Mapping
from collections.abc import Sequence
from contextlib import ExitStack
from contextlib import contextmanager
from importlib import import_module
from pathlib import Path
from threading import Lock
from types import MappingProxyType
from types import TracebackType
from typing import Literal
from typing import Self
from typing import TypeAlias
from typing import cast

import gmsh
import numpy as np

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
from compas.geometry import Shape
from compas.geometry import Sphere
from compas.geometry import Surface

from ._bearing import mesh_with_bearing_patches
from ._elements import SURFACE_FAMILIES
from ._elements import VOLUME_FAMILIES
from ._geometry import GeometryInput
from ._geometry import add_geometry
from ._imprint import imprint
from ._imprint import validate_imprint
from ._plate import mesh_plate
from .quality import MeshQualityError
from .quality import measure_quality
from .result import Coordinates
from .result import ElementBlock
from .result import Indices
from .result import MeshResult
from .result import MeshSet
from .result import Tags
from .sizing import MeshSizing
from .sizing import mesh_sizing

__all__ = ["MeshingSession", "SurfaceFamily", "VolumeFamily", "mesh_surface", "mesh_volume"]

SurfaceFamily: TypeAlias = Literal["triangle", "quad", "mixed"]
"""Linear surface element choices for `mesh_surface()`.

Use `"triangle"` for triangles, `"quad"` for quadrilaterals, or `"mixed"`
to allow both in the same mesh.
"""

VolumeFamily: TypeAlias = Literal["tet", "hex", "prism", "mixed"]
"""Linear volume element choices for `mesh_volume()`.

Use `"tet"` for tetrahedra, `"hex"` for hexahedra, or `"prism"` for prisms.
Use `"mixed"` to allow these families and pyramids in the same mesh.
"""

_DimTag: TypeAlias = tuple[int, int]
_ImprintInput: TypeAlias = GeometryInput | _DimTag
_Elements: TypeAlias = tuple[Iterable[int], list[Tags], list[Tags]]
_RUNTIME_LOCK = Lock()


def _write_occ_brep(brep: Brep, filepath: Path) -> bool:
    """Write a COMPAS BRep to an Open CASCADE BREP file when supported.

    Try the BRep's own writer first, then the writer for its wrapped OCC
    shape. Return `True` after writing the file or `False` when no
    BREP writer is available. The caller can then choose STEP export.

    Examples
    --------
    Check whether the wrapper can export through the native BREP path.

    >>> with tempfile.TemporaryDirectory() as directory:
    ...     saved = _write_occ_brep(Brep(), Path(directory) / "geometry.brep")
    >>> saved
    False

    """
    export_brep = getattr(brep, "to_brep", None)
    if callable(export_brep):
        try:
            export_brep(filepath)
        except NotImplementedError:
            pass
        else:
            return True

    # COMPAS Brep wrappers expose the shape, while the backend provides the writer.
    shape = getattr(brep, "native_brep", None)
    modules = {base.__module__ for base in type(shape).__mro__}
    if "OCC.Core.TopoDS" in modules:
        backend = "compas_occ"
    elif "compas_occt._occt" in modules:
        backend = "compas_occt"
    else:
        return False

    files_module = f"{backend}.files"
    try:
        files = import_module(files_module)
    except ModuleNotFoundError as error:
        if error.name not in (backend, files_module):
            raise
        return False

    write_brep = getattr(files, "write_brep", None)
    if not callable(write_brep):
        return False
    write_brep(filepath, [shape])
    return True


class MeshingSession:
    """Manage one Gmsh model in a `with` block.

    Parameters
    ----------
    name
        Name of the Gmsh model.
    verbose
        Print Gmsh messages to the terminal.

    Notes
    -----
    Gmsh uses process-global state. A session owns that state until it exits.
    Entering while another session or a native Gmsh runtime is active raises
    `RuntimeError`. Use the native SDK within the session that owns the model.
    Mesh results can be used after the session finalizes Gmsh.

    Examples
    --------
    >>> from compas.geometry import Box
    >>> from compas_gmsh import MeshingSession
    >>> with MeshingSession("Unit cube") as session:
    ...     _ = session.add(Box(1))
    ...     result = session.mesh_volume(size=0.5)
    >>> result.dimension
    3

    """

    def __init__(self, name: str = "compas_gmsh", *, verbose: bool = False) -> None:
        """Store the model name and terminal verbosity for a new session.

        Gmsh initializes when the session is entered as a context manager.

        Examples
        --------
        >>> session = MeshingSession("plate")
        >>> with session:
        ...     name = session.model.get_current()
        >>> name
        'plate'

        """
        self._name = name
        self._verbose = verbose
        self._active = False

    def __enter__(self) -> Self:
        """Initialize Gmsh and create the model owned by this session.

        Return the active session. Raise `RuntimeError` if another session
        or a native Gmsh runtime is already active.

        Examples
        --------
        >>> with MeshingSession("volume") as session:
        ...     name = session.model.get_current()
        >>> name
        'volume'

        """
        if not _RUNTIME_LOCK.acquire(blocking=False):
            raise RuntimeError("A Gmsh meshing session is already active.")

        try:
            if gmsh.is_initialized():
                raise RuntimeError("A native Gmsh runtime is already active.")
            try:
                gmsh.initialize(readConfigFiles=False, interruptible=False)
                gmsh.option.set_number("General.Terminal", int(self._verbose))
                gmsh.model.add(self._name)
            except BaseException:
                if gmsh.is_initialized():
                    gmsh.finalize()
                raise
        except BaseException:
            _RUNTIME_LOCK.release()
            raise

        self._active = True
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc_value: BaseException | None, traceback: TracebackType | None) -> None:
        """Finalize Gmsh and release the runtime lock when the context exits.

        Python supplies the exception information on exceptional exit.
        Any exception from the context propagates to the caller.

        Examples
        --------
        >>> with MeshingSession():
        ...     active = bool(gmsh.is_initialized())
        >>> active, bool(gmsh.is_initialized())
        (True, False)

        """
        self._require_active()
        try:
            gmsh.finalize()
        finally:
            self._active = False
            _RUNTIME_LOCK.release()

    @property
    def model(self) -> type[gmsh.model]:
        """Access the native Gmsh model API for the active session.

        Returns
        -------
        type[gmsh.model]
            Access to the current model, including its CAD and mesh commands.

        Raises
        ------
        RuntimeError
            If accessed outside an active session.

        Examples
        --------
        Query the native model after meshing a COMPAS polygon.

        >>> from compas.geometry import Polygon
        >>> from compas_gmsh import MeshingSession
        >>> with MeshingSession() as session:
        ...     _ = session.add(Polygon.from_rectangle([0, 0, 0], 2, 1))
        ...     _ = session.mesh_surface(size=0.5)
        ...     session.model.get_dimension()
        2

        """
        self._require_active()
        return gmsh.model

    def add(self, geometry: GeometryInput) -> tuple[tuple[int, int], ...]:
        """Add COMPAS geometry to the session as a meshing domain or constraint.

        Parameters
        ----------
        geometry
            A point, line, polyline, arc, circle, planar polygon, box, cylinder,
            sphere, BRep, mesh, or volume mesh. Other COMPAS shapes and surfaces
            use `to_brep()` and require a backend that can export that BRep.
            Mesh faces and volume mesh cell faces must be planar.

        Returns
        -------
        tuple[tuple[int, int], ...]
            The highest-dimensional entities added to the model. These dimension
            and tag pairs are available for advanced native operations.

        Notes
        -----
        A Mesh supplies a faceted surface. A VolMesh supplies one volume per cell,
        with shared faces at interfaces. Gmsh creates new connectivity when meshing.

        Examples
        --------
        >>> from compas.geometry import Polygon
        >>> from compas_gmsh import MeshingSession
        >>> with MeshingSession() as session:
        ...     _ = session.add(Polygon.from_rectangle([0, 0, 0], 2, 1))
        ...     result = session.mesh_surface(size=0.5)
        >>> result.dimension
        2

        """
        with self._adding_geometry():
            return self._add(geometry)

    def add_polygon(self, polygon: Polygon) -> int:
        """Add a planar COMPAS polygon to the OCC model.

        Parameters
        ----------
        polygon
            A planar polygon with at least three vertices and no holes.

        Returns
        -------
        int
            The OCC surface tag.

        Raises
        ------
        ValueError
            If the polygon has fewer than three vertices or is nonplanar.
        RuntimeError
            If called outside an active session.

        Notes
        -----
        Call `model.occ.synchronize()` before accessing the surface through
        native mesh commands. `mesh_surface()` synchronizes automatically.

        Examples
        --------
        >>> from compas.geometry import Polygon
        >>> from compas_gmsh import MeshingSession
        >>> outline = Polygon.from_rectangle([0, 0, 0], 2, 1)
        >>> with MeshingSession() as session:
        ...     _ = session.add_polygon(outline)
        ...     result = session.mesh_surface(size=0.5)
        >>> result.dimension
        2

        """
        occ = self.model.occ
        if len(polygon.points) < 3 or not polygon.is_planar:
            raise ValueError("A surface polygon must be planar and have at least three vertices.")
        points = [cast(int, occ.add_point(point.x, point.y, point.z)) for point in polygon.points]
        curves = [cast(int, occ.add_line(start, end)) for start, end in zip(points, points[1:] + points[:1])]
        loop = cast(int, occ.add_curve_loop(curves))
        return cast(int, occ.add_plane_surface([loop]))

    def import_step(self, filepath: str | os.PathLike[str]) -> list[tuple[int, int]]:
        """Import STEP geometry into the session's OCC model.

        Parameters
        ----------
        filepath
            Path to the STEP file. The file is read in place.

        Returns
        -------
        list[tuple[int, int]]
            Imported entity dimensions and tags reported by Gmsh.

        Raises
        ------
        RuntimeError
            If called outside an active session.

        Notes
        -----
        The import includes lower-dimensional CAD entities. Synchronize
        OCC before using them through the native model API. Native Gmsh
        errors propagate if the file cannot be read.

        Examples
        --------
        Import an existing STEP file containing a solid and mesh it.

        >>> from compas_gmsh import MeshingSession
        >>> with MeshingSession() as session:  # doctest: +SKIP
        ...     _ = session.import_step("solid.step")
        ...     result = session.mesh_volume(size=0.5)

        """
        return cast(list[_DimTag], self.model.occ.import_shapes(os.fspath(filepath), highestDimOnly=False, format="step"))

    def import_brep(self, brep: Brep) -> list[tuple[int, int]]:
        """Import a COMPAS BRep into the session's OCC model.

        Parameters
        ----------
        brep
            Boundary representation with an Open CASCADE BREP or STEP exporter.

        Returns
        -------
        list[tuple[int, int]]
            Imported entity dimensions and tags reported by Gmsh. The
            intermediate file is removed before the method returns.

        Raises
        ------
        RuntimeError
            If called outside an active session or the BREP reader returns
            no CAD entities.

        Notes
        -----
        Use a temporary `.brep` file when an Open CASCADE BREP writer is
        available for the geometry. Use STEP otherwise. Files are removed even if
        export or import fails. The import includes lower-dimensional CAD
        entities. Synchronize OCC before using the native model API.

        Examples
        --------
        This example uses `compas_occ` with Open CASCADE bindings.

        >>> from compas.geometry import Box
        >>> from compas.geometry import Brep
        >>> from compas_gmsh import MeshingSession
        >>> brep = Brep.from_box(Box(1.0))  # doctest: +SKIP
        >>> with MeshingSession() as session:  # doctest: +SKIP
        ...     _ = session.import_brep(brep)
        ...     result = session.mesh_volume(size=0.5)
        >>> result.dimension  # doctest: +SKIP
        3

        """
        self._require_active()
        with tempfile.TemporaryDirectory(prefix="compas-gmsh-") as directory:
            filepath = Path(directory) / "geometry.brep"
            if _write_occ_brep(brep, filepath):
                entities = cast(list[_DimTag], self.model.occ.import_shapes(os.fspath(filepath), highestDimOnly=False, format="brep"))
                if not entities:
                    raise RuntimeError("Gmsh imported no entities from the BREP file.")
                return entities

            filepath = Path(directory) / "geometry.step"
            brep.to_step(filepath)
            return self.import_step(filepath)

    def mesh_surface(
        self,
        *,
        size: float | None = None,
        sizing: MeshSizing | None = None,
        minimum_quality: float | None = None,
        family: SurfaceFamily | None = None,
        method: Literal["subdivide"] | None = None,
    ) -> MeshResult:
        """Generate a mesh of the surfaces in the session.

        Parameters
        ----------
        size
            Optional upper bound on Gmsh's target size in geometry units.
        sizing
            Feature-based sizing settings. Supply at most one of `sizing`
            and `size`.
        minimum_quality
            Optional minimum shape score between zero and one.
        family
            `"triangle"` requires linear triangles. `"quad"` requests full
            quadrilateral recombination and requires linear quads.
            `"mixed"` recombines where possible and allows both families.
            `None` uses the native Gmsh settings.
        method
            `"subdivide"` recombines and subdivides the surface mesh into
            quads. Sizing applies before subdivision. This is useful on
            curved or periodic faces where full-quad recombination fails.
            `None` uses full-quad recombination when `family="quad"`.

        Returns
        -------
        MeshResult
            A two-dimensional mesh detached from the session.

        Raises
        ------
        ValueError
            If the model is not two-dimensional or the options conflict.
        RuntimeError
            If the session is inactive, no surface elements are generated,
            or an element falls outside the selected family.
        MeshQualityError
            If a surface element is invalid or below `minimum_quality`.

        Examples
        --------
        >>> from compas.geometry import Polygon
        >>> from compas_gmsh import MeshingSession
        >>> with MeshingSession() as session:
        ...     _ = session.add(Polygon.from_rectangle([0, 0, 0], 1, 1))
        ...     result = session.mesh_surface(size=0.4, family="quad", method="subdivide")
        >>> {block.connectivity.shape[1] for block in result.element_blocks if block.dimension == 2}
        {4}

        """
        if method is not None:
            if method != "subdivide":
                raise ValueError(f"Unknown surface meshing method {method!r}.")
            if family not in (None, "quad"):
                raise ValueError("Surface subdivision requires family='quad'.")
            family = "quad"
        return self._mesh(2, size, sizing, minimum_quality, family, method)

    def imprint(
        self, domains: GeometryInput | Sequence[_ImprintInput], constraints: Mapping[str, GeometryInput | Sequence[_ImprintInput]] | None = None
    ) -> dict[tuple[int, int], tuple[tuple[int, int], ...]]:
        """Partition OCC domains and assign named constraints before meshing.

        Parameters
        ----------
        domains
            A COMPAS surface or solid, or a sequence of surfaces or solids to
            partition. The domains can meet at their boundaries. Existing OCC
            entities can also be passed as a sequence of dimension and tag pairs.
        constraints
            Names mapped to a COMPAS object or sequence of objects or existing
            OCC entities. Each name must refer to one dimension. A constraint
            must lie on or in the supplied domains. A surface patch on a curved
            shell should already follow the shell geometry.

        Returns
        -------
        dict[tuple[int, int], tuple[tuple[int, int], ...]]
            Original domain entities mapped to their surviving fragments.
            The constraints are registered as named physical groups.

        Raises
        ------
        ValueError
            If the domains have overlapping interiors, the entities or names
            are invalid, or a constraint lies outside the domains.
        RuntimeError
            If the session is inactive or the model already has physical
            groups or a generated mesh.

        Notes
        -----
        Use the returned tags for subsequent operations. OCC fragmentation
        can change the input tags. Call this before assigning physical groups
        or generating a mesh. Validation failures after fragmentation leave
        the session's geometry modified.

        Examples
        --------
        Imprint a point load so it becomes a node of the surface mesh.

        >>> from compas.geometry import Point, Polygon
        >>> from compas_gmsh import MeshingSession
        >>> panel = Polygon.from_rectangle([0, 0, 0], 2, 1)
        >>> with MeshingSession() as session:
        ...     _ = session.imprint(panel, {"load": Point(1, 0.5, 0)})
        ...     result = session.mesh_surface(size=0.5)
        >>> (node,) = result.sets["load"].nodes
        >>> result.nodes[node].tolist()
        [1.0, 0.5, 0.0]

        """
        model = self.model
        if model.get_physical_groups() or model.mesh.get_max_node_tag():
            raise RuntimeError("Imprint geometry before assigning physical groups or generating a mesh.")

        added: dict[int, tuple[_DimTag, ...]] = {}

        def resolve(inputs: GeometryInput | Sequence[_ImprintInput]) -> list[_DimTag]:
            """Resolve native tags and COMPAS geometry to OCC dimension-tag pairs.

            Reuse entities for identical COMPAS objects through the enclosing
            imprint call's object cache.

            Examples
            --------
            The same polygon can serve as both the domain and a named constraint.

            >>> panel = Polygon.from_rectangle([0, 0, 0], 1, 1)
            >>> with MeshingSession() as session:
            ...     _ = session.imprint(panel, {"panel": panel})
            ...     result = session.mesh_surface(size=0.5)
            >>> bool(result.sets["panel"].elements)
            True

            """
            entities: list[_DimTag] = []
            for item in inputs if isinstance(inputs, Sequence) else [inputs]:
                if isinstance(item, tuple):
                    entities.append(item)
                else:
                    if id(item) not in added:
                        added[id(item)] = self._add(item)
                    entities.extend(added[id(item)])
            return entities

        with self._adding_geometry():
            domain_entities = resolve(domains)
            constraint_entities = {name: resolve(items) for name, items in (constraints or {}).items()}
            tools = validate_imprint(model, domain_entities, constraint_entities)
        return imprint(model, domain_entities, constraint_entities, tools)

    def mesh_volume(
        self,
        *,
        size: float | None = None,
        sizing: MeshSizing | None = None,
        minimum_quality: float | None = None,
        family: VolumeFamily | None = None,
        method: Literal["transfinite"] | None = None,
    ) -> MeshResult:
        """Generate a mesh of the solids in the session.

        Parameters
        ----------
        size
            Optional upper bound on Gmsh's target size in geometry units.
        sizing
            Feature-based sizing settings. Supply at most one of `sizing`
            and `size`.
        minimum_quality
            Optional minimum shape score between zero and one.
        family
            Require linear tetrahedra (`"tet"`), hexahedra (`"hex"`), or prisms
            (`"prism"`). `"mixed"` allows these families and pyramids.
            `None` accepts the native Gmsh result.
        method
            `"transfinite"` automatically sizes structured grids on
            compatible blocks and requires all hexes. `None` uses the
            native mesh setup, including previously configured extrusions
            and transfinite curve divisions.

        Returns
        -------
        MeshResult
            A three-dimensional mesh detached from the session.

        Raises
        ------
        ValueError
            If the model is not three-dimensional or the options conflict.
        RuntimeError
            If the session is inactive, no volume elements are generated,
            or an element falls outside the selected family.
        MeshQualityError
            If a volume element is invalid or below `minimum_quality`.

        Notes
        -----
        Automatic transfinite meshing sets structured constraints on the
        native model for the lifetime of the session.

        Examples
        --------
        >>> from compas.geometry import Box
        >>> from compas_gmsh import MeshingSession
        >>> with MeshingSession() as session:
        ...     _ = session.add(Box(1))
        ...     result = session.mesh_volume(size=0.5, family="hex", method="transfinite")
        >>> (cells,) = [block for block in result.element_blocks if block.dimension == 3]
        >>> cells.connectivity.shape[1]
        8

        """
        if method is not None:
            if method != "transfinite":
                raise ValueError(f"Unknown volume meshing method {method!r}.")
            if family not in (None, "hex"):
                raise ValueError("Automatic transfinite volume meshing requires family='hex'.")
            family = "hex"
        return self._mesh(3, size, sizing, minimum_quality, family, method)

    def _require_active(self) -> None:
        """Raise `RuntimeError` when a native model operation has no active session.

        Examples
        --------
        >>> session = MeshingSession()
        >>> session._require_active()
        Traceback (most recent call last):
            ...
        RuntimeError: Use the Gmsh model inside its meshing session.

        """
        if not self._active:
            raise RuntimeError("Use the Gmsh model inside its meshing session.")

    @contextmanager
    def _adding_geometry(self) -> Generator[None]:
        """Remove newly created OCC entities if geometry preparation raises.

        Use this context for adding geometry to an active session. Record the
        existing entities before entering. On error, remove added entities,
        synchronize OCC, and propagate the error.

        Examples
        --------
        >>> with MeshingSession() as session:
        ...     try:
        ...         with session._adding_geometry():
        ...             _ = session._add(Point(1, 2, 3))
        ...             raise ValueError("Invalid input")
        ...     except ValueError:
        ...         remaining = session.model.occ.get_entities()
        >>> remaining
        []

        """
        occ = self.model.occ
        original = set(cast(list[_DimTag], occ.get_entities()))
        try:
            yield
        except Exception:
            added = set(cast(list[_DimTag], occ.get_entities())) - original
            if added:
                occ.remove(sorted(added, reverse=True))
                occ.synchronize()
            raise

    def _add(self, geometry: GeometryInput) -> tuple[_DimTag, ...]:
        """Add COMPAS geometry to OCC and return dimension-tag pairs.

        Use the polygon or primitive converter where available. Convert other
        COMPAS shapes and surfaces to BReps. For a BRep import, keep unique
        entities of the highest imported dimension. Use `_adding_geometry()`
        around calls that need cleanup on failure.

        Examples
        --------
        >>> with MeshingSession() as session:
        ...     ((dimension, tag),) = session._add(Point(0, 0, 0))
        >>> dimension
        0

        """
        if isinstance(geometry, Polygon):
            return ((2, self.add_polygon(geometry)),)
        if isinstance(geometry, (Point, Line, Polyline, Arc, Circle, Box, Cylinder, Sphere, Mesh, VolMesh)):
            return add_geometry(self.model.occ, geometry)
        if isinstance(geometry, (Shape, Surface)):
            geometry = geometry.to_brep()
        entities = self.import_brep(geometry)
        if not entities:
            raise ValueError("The BRep contains no importable geometry.")
        dimension = max(dim for dim, _ in entities)
        return tuple(dict.fromkeys(entity for entity in entities if entity[0] == dimension))

    def _mesh(self, dimension: int, size: float | None, sizing: MeshSizing | None, minimum_quality: float | None, family: str | None, method: str | None = None) -> MeshResult:
        """Generate the requested dimension and extract a detached mesh.

        Synchronize OCC, validate the size and family options, and generate
        the native mesh with temporary sizing and recombination settings.
        Check quality and the requested element family before returning the
        detached result.

        Examples
        --------
        >>> with MeshingSession() as session:
        ...     _ = session.add(Box(1))
        ...     result = session._mesh(3, size=0.5, sizing=None, minimum_quality=None, family="tet")
        >>> result.blocks(3)[0].connectivity.shape[1]
        4

        """
        model = self.model
        if minimum_quality is not None and not 0.0 <= minimum_quality <= 1.0:
            raise ValueError("Minimum quality must be between zero and one.")
        families = SURFACE_FAMILIES if dimension == 2 else VOLUME_FAMILIES
        if family is not None and family not in families:
            raise ValueError(f"Unknown {dimension}D element family {family!r}. Choose from {', '.join(families)}.")

        model.occ.synchronize()
        actual_dimension = cast(int, model.get_dimension())
        if actual_dimension != dimension:
            raise ValueError(f"Expected model dimension {dimension}, got {actual_dimension}.")

        with mesh_sizing(model, dimension, size, sizing), ExitStack() as restore:
            if dimension == 2 and family is not None:
                options = {"Mesh.RecombineAll": float(family != "triangle")}
                if family != "triangle":
                    options["Mesh.RecombinationAlgorithm"] = 3.0 if family == "quad" and method is None else 1.0
                if method == "subdivide":
                    options["Mesh.SubdivisionAlgorithm"] = 1.0
                set_option = cast(Callable[[str, float], None], gmsh.option.set_number)
                for option, value in options.items():
                    restore.callback(set_option, option, gmsh.option.get_number(option))
                    set_option(option, value)
            if method == "transfinite":
                model.mesh.set_transfinite_automatic()
            try:
                model.mesh.generate(dimension)
            except Exception as error:
                if dimension == 2 and family == "quad" and method is None:
                    raise RuntimeError(f"Full-quad recombination failed: {error}. Try method='subdivide'.") from error
                if method == "transfinite":
                    raise RuntimeError(f"Automatic transfinite meshing failed on this geometry: {error}") from error
                raise

        result = _extract_mesh(model, dimension, minimum_quality)
        if family is not None:
            unexpected = [block.name for block in result.element_blocks if block.dimension == dimension and block.element_type not in families[family]]
            if unexpected:
                detail = " Automatic transfinite meshing needs compatible block topology." if method == "transfinite" else ""
                if dimension == 2 and family == "quad" and method is None:
                    detail = " Try method='subdivide' to require quads by subdivision."
                raise RuntimeError(f"Requested element family {family!r}, but Gmsh generated {', '.join(unexpected)}.{detail}")
        return result


def mesh_surface(
    geometry: Polygon | Surface | Mesh | Brep | str | os.PathLike[str],
    *,
    size: float | None = None,
    sizing: MeshSizing | None = None,
    minimum_quality: float | None = None,
    family: SurfaceFamily | None = None,
    method: Literal["subdivide"] | None = None,
    holes: Sequence[Polygon] = (),
    constraints: Mapping[str, Point | Line | Polyline | Polygon] | None = None,
    tolerance: float | None = None,
) -> MeshResult:
    """Generate a finite element mesh of a planar or curved surface.

    Parameters
    ----------
    geometry
        A planar polygon, a COMPAS surface, a Mesh with planar faces, a surface
        BRep, or a path to a STEP file containing surfaces.
    size
        Optional upper bound on Gmsh's target size in geometry units.
    sizing
        Feature-based sizing settings. Supply at most one of `sizing`
        and `size`.
    minimum_quality
        Optional minimum shape score between zero and one. A failing mesh
        raises `MeshQualityError` with the detached result and diagnostics.
    family
        `"triangle"` for linear triangles, `"quad"` for linear quads, or
        `"mixed"` to recombine triangles and allow both. If `None`, use
        Gmsh's native settings.
    method
        `"subdivide"` subdivides the mesh into quads, with sizing applied
        before subdivision. With `None`, quad selection uses full-quad
        recombination.
    holes
        Polygonal openings in a planar polygon input. They must be contained
        by the outline and have disjoint interiors.
    constraints
        Named points, lines, polylines, or polygonal patches on a planar
        polygon input. Each constraint must lie entirely on the plate.
        Its mesh entities are available under the same name in `result.sets`.
    tolerance
        Absolute length tolerance for planar geometry and constraint coverage.
        Defaults to the COMPAS absolute tolerance. Inputs near the plate plane
        within this tolerance are projected onto it.

    Returns
    -------
    MeshResult
        The surface mesh and its lower-dimensional elements, including the
        named sets for prescribed constraints.

    Raises
    ------
    ValueError
        If meshing options conflict, a constraint or opening is invalid, or
        planar meshing options are supplied with a BRep or STEP input.
    RuntimeError
        If the result does not conform to the prescribed domains or family.
    MeshQualityError
        If any surface elements are invalid or fall below `minimum_quality`.

    Examples
    --------
    Mesh a plate with an opening and a named point load.

    >>> from compas.geometry import Point
    >>> from compas.geometry import Polygon
    >>> from compas_gmsh import mesh_surface
    >>> outline = Polygon.from_rectangle([0, 0, 0], 3, 2)
    >>> opening = Polygon.from_rectangle([0.5, 0.5, 0], 0.5, 0.5)
    >>> result = mesh_surface(outline, size=0.35, holes=[opening], constraints={"load": Point(2, 1, 0)})
    >>> (node,) = result.sets["load"].nodes
    >>> result.nodes[node].tolist()
    [2.0, 1.0, 0.0]

    """
    if holes or constraints or tolerance is not None:
        if not isinstance(geometry, Polygon):
            raise ValueError("Supply a planar COMPAS Polygon when using openings, constraints, or a geometry tolerance.")
        with MeshingSession() as session:
            return mesh_plate(
                session, geometry, holes, constraints or {}, size=size, sizing=sizing, minimum_quality=minimum_quality, family=family, method=method, tolerance=tolerance
            )

    with MeshingSession() as session:
        if isinstance(geometry, (str, os.PathLike)):
            session.import_step(geometry)
        elif isinstance(geometry, (Polygon, Surface, Mesh)):
            session.add(geometry)
        else:
            session.import_brep(geometry)
        return session.mesh_surface(size=size, sizing=sizing, minimum_quality=minimum_quality, family=family, method=method)


def mesh_volume(
    geometry: Shape | VolMesh | Brep | str | os.PathLike[str],
    *,
    size: float | None = None,
    sizing: MeshSizing | None = None,
    minimum_quality: float | None = None,
    family: VolumeFamily | None = None,
    method: Literal["transfinite"] | None = None,
    constraints: Mapping[str, Polygon] | None = None,
    tolerance: float | None = None,
) -> MeshResult:
    """Generate a finite element mesh of a solid.

    Parameters
    ----------
    geometry
        A solid COMPAS shape or BRep, a VolMesh with planar cell faces, or a
        path to a STEP file containing solids.
    size
        Optional upper bound on Gmsh's target size in geometry units.
    sizing
        Feature-based sizing settings. Supply at most one of `sizing`
        and `size`.
    minimum_quality
        Optional minimum shape score between zero and one. A failing mesh
        raises `MeshQualityError` with the detached result and diagnostics.
    family
        Require linear tetrahedra (`"tet"`), hexahedra (`"hex"`), or prisms
        (`"prism"`). `"mixed"` allows these families and pyramids.
        `None` accepts the native Gmsh result.
    method
        `"transfinite"` automatically sizes structured grids on compatible
        blocks and requires all hexes. For layered extrusion use a
        `MeshingSession`.
    constraints
        Named planar polygonal bearing patches on the exterior of the solid
        model. Read the corresponding outward-oriented facets with
        `result.face_owners(name)`.
    tolerance
        Absolute length tolerance for bearing patch planarity and mesh
        coverage. Defaults to the COMPAS absolute tolerance.

    Returns
    -------
    MeshResult
        The volume mesh and its lower-dimensional elements.

    Raises
    ------
    ValueError
        If meshing options conflict, the geometry is not a solid, or a
        bearing patch is invalid or does not lie on the exterior.
    RuntimeError
        If the element family is outside the selection or named mesh facets
        fail to cover a prescribed footprint within tolerance.
    MeshQualityError
        If any volume elements are invalid or fall below `minimum_quality`.

    Examples
    --------
    Mesh a COMPAS box with structured hexes and a named bearing face.

    >>> from compas.geometry import Box, Frame, Polygon
    >>> from compas_gmsh import mesh_volume
    >>> box = Box(1, frame=Frame([0.5, 0.5, 0.5]))
    >>> bearing = Polygon.from_rectangle([0, 0, 1], 1, 1)
    >>> result = mesh_volume(box, size=0.5, family="hex", method="transfinite", constraints={"bearing": bearing})
    >>> {len(side.nodes) for side in result.face_owners("bearing")}
    {4}

    """
    with MeshingSession() as session:
        if isinstance(geometry, (str, os.PathLike)):
            session.import_step(geometry)
        elif isinstance(geometry, (Shape, VolMesh)):
            session.add(geometry)
        else:
            session.import_brep(geometry)
        if constraints:
            return mesh_with_bearing_patches(session, constraints, size=size, sizing=sizing, minimum_quality=minimum_quality, family=family, method=method, tolerance=tolerance)
        return session.mesh_volume(size=size, sizing=sizing, minimum_quality=minimum_quality, family=family, method=method)


def _extract_mesh(model: type[gmsh.model], dimension: int, minimum_quality: float | None) -> MeshResult:
    """Detach a generated Gmsh mesh as a COMPAS result.

    Sort nodes and block rows by native tag, convert connectivity to
    zero-based node indices, and extract named sets and quality checks.
    Raise `RuntimeError` if the requested dimension has no elements
    and `MeshQualityError` if the generated mesh fails its checks.

    Examples
    --------
    >>> with MeshingSession() as session:
    ...     _ = session.add(Box(1))
    ...     _ = session.model.occ.synchronize()
    ...     _ = session.model.mesh.generate(3)
    ...     result = _extract_mesh(session.model, 3, minimum_quality=None)
    >>> result.dimension, result.nodes.shape[1]
    (3, 3)

    """
    tags, coordinates, _ = cast(tuple[Tags, Coordinates, Coordinates], model.mesh.get_nodes(returnParametricCoord=False))
    order = np.argsort(tags)
    node_tags = tags[order]
    nodes = coordinates.reshape(-1, 3)[order]
    nodes.setflags(write=False)
    node_tags.setflags(write=False)

    blocks: list[ElementBlock] = []
    block_indices: dict[int, int] = {}
    types, element_tags, connectivity = cast(_Elements, model.mesh.get_elements())
    for element_type, tags, node_tags_by_element in zip(types, element_tags, connectivity, strict=True):
        element_type = int(element_type)
        name, dim, degree, node_count, _, corner_count = model.mesh.get_element_properties(element_type)
        rows = np.argsort(tags)
        sorted_tags = tags[rows]
        indices = np.searchsorted(node_tags, node_tags_by_element.reshape(-1, node_count)[rows])
        sorted_tags.setflags(write=False)
        indices.setflags(write=False)
        block_indices[element_type] = len(blocks)
        blocks.append(ElementBlock(element_type, name, dim, degree, sorted_tags, indices, corner_count=int(corner_count)))

    if not any(block.dimension == dimension and len(block.tags) for block in blocks):
        raise RuntimeError(f"Gmsh generated no {dimension}D elements.")

    sets = _extract_sets(model, blocks, block_indices)
    quality = measure_quality(model.mesh, blocks, dimension, minimum_quality)
    result = MeshResult(dimension, nodes, node_tags, tuple(blocks), MappingProxyType(sets), quality)
    if not quality.passed:
        raise MeshQualityError(result, quality)
    return result


def _extract_sets(model: type[gmsh.model], blocks: list[ElementBlock], block_indices: dict[int, int]) -> dict[str, MeshSet]:
    """Translate named physical groups to node indices and element block rows.

    Use a generated model, blocks sorted by native element tag, and a
    mapping from native element type to block index. Ignore unnamed
    physical groups. Duplicate names raise `ValueError`.

    Examples
    --------
    >>> with MeshingSession() as session:
    ...     plate = Polygon.from_rectangle([0, 0, 0], 1, 1)
    ...     _ = session.imprint(plate, {"load": Point(0.5, 0.5, 0)})
    ...     result = session.mesh_surface(size=0.5)
    ...     indices = {block.element_type: index for index, block in enumerate(result.element_blocks)}
    ...     sets = _extract_sets(session.model, list(result.element_blocks), indices)
    >>> len(sets["load"].nodes)
    1

    """
    sets: dict[str, MeshSet] = {}
    for dimension, tag in cast(list[_DimTag], model.get_physical_groups()):
        name = model.get_physical_name(dimension, tag)
        if not name:
            continue
        if name in sets:
            raise ValueError(f"Physical group names must be unique across dimensions: {name!r}.")

        group_tags: dict[int, list[Tags]] = {}
        entities = cast(Iterable[int], model.get_entities_for_physical_group(dimension, tag))
        for entity in entities:
            types, element_tags, _ = cast(_Elements, model.mesh.get_elements(dimension, entity))
            for element_type, tags in zip(types, element_tags, strict=True):
                group_tags.setdefault(block_indices[int(element_type)], []).append(tags)

        elements: dict[int, Indices] = {}
        group_connectivity: list[Indices] = []
        for index, tags in group_tags.items():
            block = blocks[index]
            rows = np.searchsorted(block.tags, np.unique(np.concatenate(tags)))
            rows.setflags(write=False)
            elements[index] = rows
            group_connectivity.append(block.connectivity[rows].ravel())

        nodes = np.unique(np.concatenate(group_connectivity)) if group_connectivity else np.empty(0, dtype=np.intp)
        nodes.setflags(write=False)
        sets[name] = MeshSet(dimension, nodes, MappingProxyType(elements))

    return sets
