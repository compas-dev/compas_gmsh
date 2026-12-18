# pyright: strict

"""Detached finite element meshes, named sets, and oriented facet ownership."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TypeAlias

import numpy as np
import numpy.typing as npt

from compas.datastructures import Mesh
from compas.datastructures import VolMesh

from ._elements import CELL_FACES
from ._elements import SURFACE_FAMILIES
from ._elements import polygon_area_vectors
from .quality import MeshQuality

Coordinates: TypeAlias = npt.NDArray[np.float64]
Indices: TypeAlias = npt.NDArray[np.intp]
Tags: TypeAlias = npt.NDArray[np.uint64]

__all__ = ["ElementBlock", "FacetSide", "MeshResult", "MeshSet"]


@dataclass(frozen=True, eq=False)
class ElementBlock:
    """Elements of one Gmsh type with their original node ordering.

    Attributes
    ----------
    element_type : int
        Native Gmsh element type number.
    name : str
        Native Gmsh element name.
    dimension : int
        Topological dimension of the element family.
    order : int
        Polynomial order of the element.
    tags : numpy.ndarray
        One native Gmsh element tag per connectivity row.
    connectivity : numpy.ndarray
        One row per element. Column values are zero-based indices into
        `MeshResult.nodes` in Gmsh order, including higher-order nodes.

    Examples
    --------
    >>> from compas.geometry import Polygon
    >>> from compas_gmsh import mesh_surface
    >>> result = mesh_surface(Polygon.from_rectangle([0, 0, 0], 1, 1), family="triangle")
    >>> (triangles,) = [block for block in result.element_blocks if block.dimension == 2]
    >>> triangles.order, triangles.connectivity.shape[1]
    (1, 3)

    """

    element_type: int
    name: str
    dimension: int
    order: int
    tags: Tags
    connectivity: Indices


@dataclass(frozen=True, eq=False)
class MeshSet:
    """Mesh entities belonging to a named Gmsh physical group.

    Attributes
    ----------
    dimension : int
        Dimension of the CAD entities in the physical group.
    nodes : numpy.ndarray
        Zero-based indices into the result's node table.
    elements : Mapping[int, numpy.ndarray]
        Element block indices mapped to the selected row indices within
        each block. Both index levels are zero-based.

    Examples
    --------
    >>> from compas.geometry import Line
    >>> from compas.geometry import Polygon
    >>> from compas_gmsh import mesh_surface
    >>> plate = Polygon.from_rectangle([0, 0, 0], 2, 1)
    >>> support = Line([0.25, 0.5, 0], [1.75, 0.5, 0])
    >>> result = mesh_surface(plate, size=0.4, constraints={"support": support})
    >>> group = result.sets["support"]
    >>> group.dimension
    1
    >>> ((index, rows),) = group.elements.items()
    >>> result.element_blocks[index].connectivity[rows].shape[1]
    2

    """

    dimension: int
    nodes: Indices
    elements: Mapping[int, Indices]


@dataclass(frozen=True)
class FacetSide:
    """One side of a triangular or quadrilateral facet in a linear volume mesh.

    Attributes
    ----------
    facet : tuple[int, int]
        Element block index and row index of the surface facet.
    cell : tuple[int, int]
        Element block index and row index of the owning volume cell.
    local_face : int
        Zero-based face index within the owning cell. For tetrahedra, it
        equals the index of the opposite node. For other cells it follows
        the Gmsh face order, with triangular faces before quadrilaterals.
    nodes : tuple[int, ...]
        Zero-based node indices in a loop whose right-hand normal points
        away from the owning cell.

    Examples
    --------
    Read the indices of one side returned by `MeshResult.facet_sides()`.

    >>> from compas_gmsh import FacetSide
    >>> side = FacetSide(facet=(1, 12), cell=(2, 25), local_face=0, nodes=(7, 8, 9))
    >>> owner_block, owner_row = side.cell
    >>> owner_block, owner_row, len(side.nodes)
    (2, 25, 3)

    """

    facet: tuple[int, int]
    cell: tuple[int, int]
    local_face: int
    nodes: tuple[int, ...]


@dataclass(frozen=True, eq=False)
class MeshResult:
    """A finite element mesh detached from the Gmsh runtime.

    Attributes
    ----------
    dimension : int
        Dimension requested for meshing.
    nodes : numpy.ndarray
        Shape `(n, 3)`. Node coordinates in the input coordinate system and
        length units.
    node_tags : numpy.ndarray
        One native Gmsh node tag per row of `nodes`.
    element_blocks : tuple[ElementBlock, ...]
        Element blocks of the requested dimension and any lower-dimensional
        elements in the generated model.
    sets : Mapping[str, MeshSet]
        Named groups of node and element indices.
    quality : MeshQuality or None
        Validity and shape measurements for the requested dimension. `None`
        is allowed for results constructed without measurements.

    Notes
    -----
    The meshing functions return read-only arrays and mappings. Indices are
    local to a single result and can change when the geometry is remeshed.
    An FE adapter can read coordinates, connectivity, and named sets from
    this result. Use `to_mesh()` or `to_volmesh()` to build a separate COMPAS
    data structure for topology queries or mesh editing.

    Examples
    --------
    Read the coordinates and native tags of the nodes of a surface element.

    >>> from compas.geometry import Polygon
    >>> from compas_gmsh import mesh_surface
    >>> result = mesh_surface(Polygon.from_rectangle([0, 0, 0], 1, 1), family="triangle")
    >>> block = next(block for block in result.element_blocks if block.dimension == 2)
    >>> indices = block.connectivity[0]
    >>> result.nodes[indices].shape, result.node_tags[indices].shape
    ((3, 3), (3,))

    """

    dimension: int
    nodes: Coordinates
    node_tags: Tags
    element_blocks: tuple[ElementBlock, ...]
    sets: Mapping[str, MeshSet]
    quality: MeshQuality | None = None

    def facet_sides(self, name: str) -> tuple[FacetSide, ...]:
        """Find the owning cells and outward winding of a named facet set.

        Parameters
        ----------
        name
            Name of a surface set of linear triangles or quadrilaterals.

        Returns
        -------
        tuple[FacetSide, ...]
            One side per exterior facet and two opposite sides per interior
            interface facet.

        Raises
        ------
        KeyError
            If the set name does not exist.
        ValueError
            If this is not a volume result, the set is empty or is not a
            surface set, or the facet or volume elements are unsupported.
        RuntimeError
            If facets are duplicated, have invalid ownership, or have
            inconsistent owner orientations.

        Notes
        -----
        Supported owners are first-order tetrahedra, hexahedra, prisms,
        and pyramids. The result uses element block and row indices.

        Examples
        --------
        Find the tetrahedra that own the facets of a bearing patch.

        >>> from compas.geometry import Polygon
        >>> from compas_gmsh import MeshingSession
        >>> footprint = Polygon.from_rectangle([0.25, 0.25, 1], 0.5, 0.5)
        >>> with MeshingSession() as session:
        ...     box = (3, session.model.occ.add_box(0, 0, 0, 1, 1, 1))
        ...     patch = (2, session.add_polygon(footprint))
        ...     _ = session.imprint([box], {"bearing": [patch]})
        ...     result = session.mesh_volume(size=0.4, family="tet")
        >>> side = result.facet_sides("bearing")[0]
        >>> block, row = side.cell
        >>> set(side.nodes) <= set(result.element_blocks[block].connectivity[row])
        True

        """
        group = self.sets[name]
        if self.dimension != 3 or group.dimension != 2 or not group.elements:
            raise ValueError("Facet sides require a nonempty surface set in a volume mesh.")

        cells = [(index, block) for index, block in enumerate(self.element_blocks) if block.dimension == 3]
        if not cells or any(block.element_type not in CELL_FACES or block.order != 1 for _, block in cells):
            raise ValueError("Facet sides require linear tetrahedra, hexahedra, prisms, or pyramids.")

        facets: dict[tuple[int, ...], tuple[int, int]] = {}
        for index, rows in group.elements.items():
            block = self.element_blocks[index]
            if block.element_type not in SURFACE_FAMILIES["mixed"] or block.order != 1:
                raise ValueError("Facet sides require linear triangles or quadrilaterals.")
            for row in rows:
                key = tuple(sorted(int(node) for node in block.connectivity[row]))
                if key in facets:
                    raise RuntimeError(f"Facet set {name!r} contains duplicate mesh faces.")
                facets[key] = (index, int(row))

        sides: dict[tuple[int, int], list[FacetSide]] = {facet: [] for facet in facets.values()}
        for index, block in cells:
            candidates = np.flatnonzero(np.count_nonzero(np.isin(block.connectivity, group.nodes), axis=1) >= 3)
            for row in candidates:
                cell = block.connectivity[row]
                for local_face, corners in enumerate(CELL_FACES[block.element_type]):
                    nodes = tuple(int(cell[i]) for i in corners)
                    facet = facets.get(tuple(sorted(nodes)))
                    if facet is None:
                        continue
                    points = self.nodes[list(nodes)]
                    (normal,) = polygon_area_vectors(points[np.newaxis])
                    toward_cell = (self.nodes[cell] - points[0]).mean(axis=0) - (points - points[0]).mean(axis=0)
                    orientation = float(normal @ toward_cell)
                    if not np.isfinite(orientation) or orientation == 0.0:
                        raise RuntimeError(f"Facet set {name!r} touches a degenerate cell.")
                    if orientation > 0.0:
                        nodes = (nodes[0], *nodes[:0:-1])
                    sides[facet].append(FacetSide(facet, (index, int(row)), local_face, nodes))

        for facet, owners in sides.items():
            if not 1 <= len(owners) <= 2:
                raise RuntimeError(f"Facet {facet} in set {name!r} has {len(owners)} owning cells.")
            if len(owners) == 2:
                first, second = owners
                offset = second.nodes.index(first.nodes[0])
                reverse = tuple(second.nodes[(offset - i) % len(second.nodes)] for i in range(len(second.nodes)))
                if reverse != first.nodes:
                    raise RuntimeError(f"Facet {facet} in set {name!r} has inconsistent owner orientations.")

        return tuple(side for owners in sides.values() for side in owners)

    def to_mesh(self) -> Mesh:
        """Convert a linear triangular or quadrilateral surface to a COMPAS mesh.

        Returns
        -------
        Mesh
            An independent mesh with the two-dimensional element connectivity.
            Face keys follow the concatenated rows of the surface blocks in
            result order. Vertex keys index the result's nodes. Unused
            vertices are omitted.

        Raises
        ------
        ValueError
            If the result is a volume mesh or contains a higher-order or
            unsupported surface element.

        Examples
        --------
        >>> from compas.geometry import Polygon
        >>> from compas_gmsh import mesh_surface
        >>> outline = Polygon.from_rectangle([0, 0, 0], 1, 1)
        >>> result = mesh_surface(outline, size=0.4, family="quad", method="subdivide")
        >>> mesh = result.to_mesh()
        >>> {len(mesh.face_vertices(face)) for face in mesh.faces()}
        {4}

        """
        if self.dimension != 2:
            raise ValueError("Only surface results can be converted to a COMPAS Mesh.")

        faces: list[list[int]] = []
        for block in self.element_blocks:
            if block.dimension != 2:
                continue
            if block.order != 1 or block.connectivity.shape[1] not in (3, 4):
                raise ValueError("A COMPAS Mesh requires first-order triangles or quadrilaterals.")
            faces.extend(block.connectivity.tolist())

        mesh = Mesh.from_vertices_and_faces(self.nodes, faces)
        mesh.remove_unused_vertices()
        return mesh

    def to_volmesh(self) -> VolMesh:
        """Convert supported linear volume elements to a COMPAS VolMesh.

        Returns
        -------
        VolMesh
            A volume mesh of tetrahedra, hexahedra, prisms, or pyramids.
            Cell keys follow the concatenated rows of the volume blocks in
            result order. Vertex keys index the original result's nodes.

        Raises
        ------
        ValueError
            If the result is a surface mesh or contains an unsupported or
            higher-order volume element.

        Examples
        --------
        >>> from compas_gmsh import MeshingSession
        >>> with MeshingSession() as session:
        ...     _ = session.model.occ.add_box(0, 0, 0, 1, 1, 1)
        ...     result = session.mesh_volume(size=0.5, family="hex", method="transfinite")
        >>> volume = result.to_volmesh()
        >>> (cell,) = list(volume.cells())[:1]
        >>> len(volume.cell_vertices(cell))
        8

        """
        if self.dimension != 3:
            raise ValueError("Only volume results can be converted to a COMPAS VolMesh.")

        cells: list[list[list[int]]] = []
        for block in self.element_blocks:
            if block.dimension != 3:
                continue
            if block.element_type not in CELL_FACES or block.order != 1:
                raise ValueError("A COMPAS VolMesh requires linear tetrahedra, hexahedra, prisms, or pyramids.")
            faces = CELL_FACES[block.element_type]
            cells.extend([[int(row[i]) for i in face] for face in faces] for row in block.connectivity)
        return VolMesh.from_vertices_and_cells(self.nodes.tolist(), cells)
