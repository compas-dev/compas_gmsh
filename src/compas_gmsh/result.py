# pyright: strict

"""Detached finite element meshes, named sets, and oriented facet ownership."""

from collections.abc import Iterator
from collections.abc import Mapping
from collections.abc import MutableMapping
from dataclasses import dataclass
from typing import TypeAlias
from typing import cast

import numpy as np
import numpy.typing as npt

from compas.datastructures import Mesh
from compas.datastructures import VolMesh

from ._elements import CELL_FACES
from ._elements import CELL_TYPES_BY_FAMILY
from ._elements import SURFACE_FAMILIES
from ._elements import polygon_area_vectors
from .quality import MeshQuality

Coordinates: TypeAlias = npt.NDArray[np.float64]
Indices: TypeAlias = npt.NDArray[np.intp]
Tags: TypeAlias = npt.NDArray[np.uint64]

__all__ = ["ElementBlock", "FacetOwner", "FacetSide", "MeshResult", "MeshSet"]


def _add_set(attributes: MutableMapping[str, object], name: str) -> None:
    """Record a set name on an exported entity, preserving insertion order.

    The attribute mapping must be writable and its existing `sets` value,
    if present, must be a list of names. Repeated names are stored once.

    Examples
    --------
    >>> attributes = {}
    >>> _add_set(attributes, "bearing")
    >>> _add_set(attributes, "bearing")
    >>> attributes["sets"]
    ['bearing']

    """
    names = cast(list[str], attributes.setdefault("sets", []))
    if name not in names:
        names.append(name)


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
    corner_count : int or None
        Number of primary nodes per element. The corner nodes come first in
        each connectivity row. `None` is allowed for manually created blocks.

    Examples
    --------
    >>> from compas.geometry import Polygon
    >>> from compas_gmsh import mesh_surface
    >>> result = mesh_surface(Polygon.from_rectangle([0, 0, 0], 1, 1), family="triangle")
    >>> (triangles,) = result.blocks(2)
    >>> triangles.order, triangles.connectivity.shape[1]
    (1, 3)

    """

    element_type: int
    name: str
    dimension: int
    order: int
    tags: Tags
    connectivity: Indices
    corner_count: int | None = None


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
class FacetOwner:
    """A cell's ownership of a facet, including its outward node order.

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

    Notes
    -----
    Each record describes a triangular or quadrilateral facet of a linear
    volume mesh. `FacetSide` is a compatibility alias for this class.

    Examples
    --------
    Read the cell reference and node count from an owner record.

    >>> from compas_gmsh import FacetOwner
    >>> owner = FacetOwner(facet=(1, 12), cell=(2, 25), local_face=0, nodes=(7, 8, 9))
    >>> owner_block, owner_row = owner.cell
    >>> owner_block, owner_row, len(owner.nodes)
    (2, 25, 3)

    """

    facet: tuple[int, int]
    cell: tuple[int, int]
    local_face: int
    nodes: tuple[int, ...]


FacetSide = FacetOwner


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
    Use `vertices()`, `edges()`, `faces()`, or `cells()` to read mesh geometry
    and topology. Use `to_mesh()` or `to_volmesh()` to build a separate COMPAS
    data structure for mesh editing.

    Examples
    --------
    Read the coordinates and native tags of the nodes of a surface element.

    >>> from compas.geometry import Polygon
    >>> from compas_gmsh import mesh_surface
    >>> result = mesh_surface(Polygon.from_rectangle([0, 0, 0], 1, 1), family="triangle")
    >>> (block,) = result.blocks(2)
    >>> indices = block.connectivity[0]
    >>> result.vertices()[indices].shape, result.node_tags[indices].shape
    ((3, 3), (3,))

    """

    dimension: int
    nodes: Coordinates
    node_tags: Tags
    element_blocks: tuple[ElementBlock, ...]
    sets: Mapping[str, MeshSet]
    quality: MeshQuality | None = None

    def blocks(self, dimension: int | None = None) -> tuple[ElementBlock, ...]:
        """Return element blocks of a topological dimension in result order.

        Parameters
        ----------
        dimension
            `0` for point elements, `1` for line elements, `2` for surface
            elements, or `3` for volume elements. `None` returns every block.

        Returns
        -------
        tuple[ElementBlock, ...]
            Matching blocks, with full connectivity in native Gmsh order.

        Examples
        --------
        >>> from compas.geometry import Polygon
        >>> from compas_gmsh import mesh_surface
        >>> result = mesh_surface(Polygon.from_rectangle([0, 0, 0], 1, 1), family="triangle")
        >>> (surface,) = result.blocks(2)
        >>> surface.dimension, surface.connectivity.shape[1]
        (2, 3)

        """
        if dimension is None:
            return self.element_blocks
        return tuple(block for block in self.element_blocks if block.dimension == dimension)

    def block_node_indices(self, block: int | ElementBlock) -> Indices:
        """Return the unique result node indices referenced by a block.

        Parameters
        ----------
        block
            An index in `element_blocks` or a block from this result.

        Returns
        -------
        numpy.ndarray
            Read-only indices in ascending result order, including higher-order
            nodes.

        Raises
        ------
        IndexError
            If the block index is out of range.
        ValueError
            If the block belongs to another result.

        Examples
        --------
        >>> from compas.geometry import Polygon
        >>> from compas_gmsh import mesh_surface
        >>> result = mesh_surface(Polygon.from_rectangle([0, 0, 0], 1, 1))
        >>> (surface,) = result.blocks(2)
        >>> result.block_node_indices(surface).tolist() == sorted(set(surface.connectivity.ravel()))
        True

        """
        if isinstance(block, ElementBlock):
            if block not in self.element_blocks:
                raise ValueError("The element block does not belong to this result.")
        else:
            block = self.element_blocks[block]
        indices = np.unique(block.connectivity)
        indices.setflags(write=False)
        return indices

    def block_nodes(self, block: int | ElementBlock) -> Coordinates:
        """Return the coordinates of the unique nodes referenced by a block.

        Parameters
        ----------
        block
            An index in `element_blocks` or a block from this result.

        Returns
        -------
        numpy.ndarray
            Read-only coordinates of shape `(n, 3)`, ordered by
            `block_node_indices(block)`.

        Examples
        --------
        >>> from compas.geometry import Polygon
        >>> from compas_gmsh import mesh_surface
        >>> result = mesh_surface(Polygon.from_rectangle([0, 0, 0], 1, 1))
        >>> (surface,) = result.blocks(2)
        >>> points = result.block_nodes(surface)
        >>> points.shape == (len(result.block_node_indices(surface)), 3)
        True

        """
        coordinates = self.nodes[self.block_node_indices(block)]
        coordinates.setflags(write=False)
        return coordinates

    def vertices(self) -> Coordinates:
        """Return the shared node coordinate array, indexed by mesh connectivity.

        Returns
        -------
        numpy.ndarray
            Coordinates of shape `(n, 3)`, including higher-order nodes.

        Examples
        --------
        >>> from compas.geometry import Polygon
        >>> from compas_gmsh import mesh_surface
        >>> result = mesh_surface(Polygon.from_rectangle([0, 0, 0], 1, 1))
        >>> (surface,) = result.blocks(2)
        >>> result.vertices()[surface.connectivity[0]].shape
        (3, 3)

        """
        return self.nodes

    def edges(self) -> Indices:
        """Return the unique mesh edges, including interior and embedded edges.

        Returns
        -------
        numpy.ndarray
            Read-only connectivity of shape `(n, 2)` into `vertices()`. Each
            undirected edge is represented by its two corner indices in
            ascending order. Use `blocks(1)` for explicit line elements with
            their original connectivity.

        Examples
        --------
        >>> from compas.geometry import Polygon
        >>> from compas_gmsh import mesh_surface
        >>> result = mesh_surface(Polygon.from_rectangle([0, 0, 0], 1, 1))
        >>> edge = result.edges()[0]
        >>> result.vertices()[edge].shape
        (2, 3)

        """
        edges = {tuple(sorted((int(row[0]), int(row[1])))) for block in self.blocks(1) for row in block.connectivity}
        for face in self._face_corners():
            edges.update((min(u, v), max(u, v)) for u, v in zip(face, (*face[1:], face[0])))
        indices = np.asarray(sorted(edges), dtype=np.intp).reshape(-1, 2)
        indices.setflags(write=False)
        return indices

    def faces(self) -> tuple[tuple[int, ...], ...]:
        """Return the unique mesh faces, including internal volume interfaces.

        Returns
        -------
        tuple[tuple[int, ...], ...]
            Corner loops indexing `vertices()`. Explicit surface elements take
            precedence when a face also belongs to a cell. Shared cell faces
            appear once. Use `face_owners()` for winding relative to owners
            and `blocks(2)` for full surface element connectivity.

        Examples
        --------
        >>> from compas.geometry import Polygon
        >>> from compas_gmsh import mesh_surface
        >>> result = mesh_surface(Polygon.from_rectangle([0, 0, 0], 1, 1), family="triangle")
        >>> face = result.faces()[0]
        >>> result.vertices()[list(face)].shape
        (3, 3)

        """
        faces: dict[tuple[int, ...], tuple[int, ...]] = {}
        for face in self._face_corners():
            faces.setdefault(tuple(sorted(face)), face)
        return tuple(faces.values())

    def cells(self) -> tuple[tuple[int, ...], ...]:
        """Return volume cell connectivity in block and row order.

        Returns
        -------
        tuple[tuple[int, ...], ...]
            Node indices into `vertices()` in native element order. Rows may
            have different lengths and include higher-order nodes. Surface
            results return an empty tuple.

        Examples
        --------
        >>> from compas.geometry import Box
        >>> from compas_gmsh import mesh_volume
        >>> result = mesh_volume(Box(1), size=0.5, family="tet")
        >>> cell = result.cells()[0]
        >>> result.vertices()[list(cell)].shape
        (4, 3)

        """
        return tuple(tuple(row) for block in self.blocks(3) for row in block.connectivity.tolist())

    def _face_corners(self) -> Iterator[tuple[int, ...]]:
        """Yield the corner loop of each explicit surface and cell face.

        Emit explicit surface elements first. Cell loops follow the local face
        order for the native cell family. Shared faces can occur multiple times.
        Higher-order nodes are omitted.

        Examples
        --------
        >>> from compas.geometry import Polygon
        >>> from compas_gmsh import mesh_surface
        >>> result = mesh_surface(Polygon.from_rectangle([0, 0, 0], 1, 1), family="triangle")
        >>> len(next(result._face_corners()))
        3

        """
        for block in self.blocks(2):
            count = block.corner_count
            if count is None and block.order > 1:
                count = {"Triangle": 3, "Quadrilateral": 4}.get(block.name.partition(" ")[0])
                if count is None:
                    raise ValueError(f"Corner count is required for {block.name!r}.")
            for row in block.connectivity[:, :count].tolist():
                yield tuple(row)

        for block in self.blocks(3):
            element_type = CELL_TYPES_BY_FAMILY.get(block.name.partition(" ")[0], block.element_type)
            if element_type not in CELL_FACES:
                raise ValueError(f"Face topology is unavailable for {block.name!r}.")
            for row in block.connectivity.tolist():
                for face in CELL_FACES[element_type]:
                    yield tuple(row[index] for index in face)

    def face_owners(self, name: str) -> tuple[FacetOwner, ...]:
        """Find the cells that own the faces in a named set.

        Parameters
        ----------
        name
            Name of a surface set of linear triangles or quadrilaterals.

        Returns
        -------
        tuple[FacetOwner, ...]
            A flat tuple for the whole set. Each exterior face contributes
            one record, and each interior face contributes two. The nodes
            in each record are ordered so the normal points out of its cell.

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

        >>> from compas.geometry import Box, Frame, Polygon
        >>> from compas_gmsh import mesh_volume
        >>> box = Box(1, frame=Frame([0.5, 0.5, 0.5]))
        >>> footprint = Polygon.from_rectangle([0.25, 0.25, 1], 0.5, 0.5)
        >>> result = mesh_volume(box, size=0.4, family="tet", constraints={"bearing": footprint})
        >>> owner = result.face_owners("bearing")[0]
        >>> block, row = owner.cell
        >>> set(owner.nodes) <= set(result.element_blocks[block].connectivity[row])
        True

        """
        group = self.sets[name]
        if self.dimension != 3 or group.dimension != 2 or not group.elements:
            raise ValueError("Face ownership requires a nonempty surface set in a volume mesh.")

        cells = [(index, block) for index, block in enumerate(self.element_blocks) if block.dimension == 3]
        if not cells or any(block.element_type not in CELL_FACES or block.order != 1 for _, block in cells):
            raise ValueError("Face ownership requires linear tetrahedra, hexahedra, prisms, or pyramids.")

        facets: dict[tuple[int, ...], tuple[int, int]] = {}
        for index, rows in group.elements.items():
            block = self.element_blocks[index]
            if block.element_type not in SURFACE_FAMILIES["mixed"] or block.order != 1:
                raise ValueError("Face ownership requires linear triangles or quadrilaterals.")
            for row in rows:
                key = tuple(sorted(int(node) for node in block.connectivity[row]))
                if key in facets:
                    raise RuntimeError(f"Facet set {name!r} contains duplicate mesh faces.")
                facets[key] = (index, int(row))

        owners_by_facet: dict[tuple[int, int], list[FacetOwner]] = {facet: [] for facet in facets.values()}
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
                    owners_by_facet[facet].append(FacetOwner(facet, (index, int(row)), local_face, nodes))

        for facet, owners in owners_by_facet.items():
            if not 1 <= len(owners) <= 2:
                raise RuntimeError(f"Facet {facet} in set {name!r} has {len(owners)} owning cells.")
            if len(owners) == 2:
                first, second = owners
                offset = second.nodes.index(first.nodes[0])
                reverse = tuple(second.nodes[(offset - i) % len(second.nodes)] for i in range(len(second.nodes)))
                if reverse != first.nodes:
                    raise RuntimeError(f"Facet {facet} in set {name!r} has inconsistent owner orientations.")

        return tuple(owner for owners in owners_by_facet.values() for owner in owners)

    def facet_sides(self, name: str) -> tuple[FacetOwner, ...]:
        """Return `face_owners(name)` using the original method name.

        Pass a named face set. The returned records contain the outward node
        order for each owning cell.

        Examples
        --------
        >>> from compas.geometry import Box, Polygon
        >>> from compas_gmsh import mesh_volume
        >>> footprint = Polygon.from_rectangle([-0.25, -0.25, 0.5], 0.5, 0.5)
        >>> result = mesh_volume(Box(1), size=0.35, constraints={"bearing": footprint})
        >>> result.facet_sides("bearing")[0].cell == result.face_owners("bearing")[0].cell
        True

        """
        return self.face_owners(name)

    def to_mesh(self) -> Mesh:
        """Convert a linear triangular or quadrilateral surface to a COMPAS mesh.

        Returns
        -------
        Mesh
            An independent mesh with the two-dimensional element connectivity.
            Face keys follow the concatenated rows of the surface blocks in
            result order. Vertex keys index the result's nodes. Unused
            vertices are omitted. Named sets are stored as lists of names in
            the `sets` attribute on the corresponding vertices, edges, and faces.

        Raises
        ------
        ValueError
            If the result is a volume mesh or contains a higher-order or
            unsupported surface element.

        Examples
        --------
        Query a named support using the exported edge attributes.

        >>> from compas.geometry import Line
        >>> from compas.geometry import Polygon
        >>> from compas_gmsh import mesh_surface
        >>> outline = Polygon.from_rectangle([0, 0, 0], 1, 1)
        >>> support = Line([0, 0, 0], [1, 0, 0])
        >>> result = mesh_surface(outline, size=0.4, constraints={"support": support}, family="quad", method="subdivide")
        >>> mesh = result.to_mesh()
        >>> bool(list(mesh.edges_where(sets="support")))
        True

        """
        if self.dimension != 2:
            raise ValueError("Only surface results can be converted to a COMPAS Mesh.")

        faces: list[list[int]] = []
        for block in self.blocks(2):
            if block.order != 1 or block.connectivity.shape[1] not in (3, 4):
                raise ValueError("A COMPAS Mesh requires first-order triangles or quadrilaterals.")
            faces.extend(block.connectivity.tolist())

        mesh = Mesh.from_vertices_and_faces(self.nodes, faces)
        mesh.remove_unused_vertices()
        self._copy_sets(mesh)
        return mesh

    def to_volmesh(self) -> VolMesh:
        """Convert supported linear volume elements to a COMPAS VolMesh.

        Returns
        -------
        VolMesh
            A volume mesh of tetrahedra, hexahedra, prisms, or pyramids.
            Cell keys follow the concatenated rows of the volume blocks in
            result order. Vertex keys index the original result's nodes.
            Named sets are stored as lists of names in the `sets` attribute
            on the corresponding vertices, edges, faces, and cells. Both
            halffaces of an interior face share its set membership.

        Raises
        ------
        ValueError
            If the result is a surface mesh or contains an unsupported or
            higher-order volume element.

        Examples
        --------
        >>> from compas.geometry import Box
        >>> from compas_gmsh import mesh_volume
        >>> result = mesh_volume(Box(1), size=0.5, family="hex", method="transfinite")
        >>> volume = result.to_volmesh()
        >>> (cell,) = list(volume.cells())[:1]
        >>> len(volume.cell_vertices(cell))
        8

        """
        if self.dimension != 3:
            raise ValueError("Only volume results can be converted to a COMPAS VolMesh.")

        cells: list[list[list[int]]] = []
        for block in self.blocks(3):
            if block.element_type not in CELL_FACES or block.order != 1:
                raise ValueError("A COMPAS VolMesh requires linear tetrahedra, hexahedra, prisms, or pyramids.")
            faces = CELL_FACES[block.element_type]
            cells.extend([[int(row[i]) for i in face] for face in faces] for row in block.connectivity)
        mesh = VolMesh.from_vertices_and_cells(self.nodes.tolist(), cells)
        self._copy_sets(mesh)
        return mesh

    def _copy_sets(self, mesh: Mesh | VolMesh) -> None:
        """Copy named memberships onto a COMPAS export of this result.

        The exported vertices must use the result's node indices. Mesh face
        keys and VolMesh cell keys must follow the order of the top-dimensional
        blocks. Edge and volume face memberships are matched by connectivity.

        Examples
        --------
        >>> from compas.geometry import Point, Polygon
        >>> from compas_gmsh import mesh_surface
        >>> outline = Polygon.from_rectangle([0, 0, 0], 1, 1)
        >>> result = mesh_surface(outline, constraints={"load": Point(0.5, 0.5, 0)})
        >>> faces = [row for block in result.blocks(2) for row in block.connectivity.tolist()]
        >>> mesh = Mesh.from_vertices_and_faces(result.nodes, faces)
        >>> result._copy_sets(mesh)
        >>> len(list(mesh.vertices_where(sets="load")))
        1

        """
        if not self.sets:
            return

        # Faces of a Mesh and cells of a VolMesh follow the order of the top-dimensional blocks.
        offsets: dict[int, int] = {}
        offset = 0
        for index, block in enumerate(self.element_blocks):
            if block.dimension == self.dimension:
                offsets[index] = offset
                offset += len(block.connectivity)
        element_attributes = mesh.face_attributes if isinstance(mesh, Mesh) else mesh.cell_attributes
        volume_faces: dict[tuple[int, ...], int | None] = {}

        for name, group in self.sets.items():
            for node in group.nodes:
                vertex = int(node)
                if mesh.has_vertex(vertex):
                    _add_set(mesh.vertex_attributes(vertex), name)

            for block_index, rows in group.elements.items():
                block = self.element_blocks[block_index]
                if block_index in offsets:
                    for row in rows:
                        _add_set(element_attributes(offsets[block_index] + int(row)), name)
                elif block.dimension == 1 and block.order == 1 and block.connectivity.shape[1] == 2:
                    for u, v in block.connectivity[rows].tolist():
                        if mesh.has_vertex(u) and v in mesh.vertex_neighbors(u):
                            _add_set(mesh.edge_attributes((u, v)), name)
                elif isinstance(mesh, VolMesh) and block.dimension == 2 and block.order == 1:
                    for row in block.connectivity[rows].tolist():
                        corners = tuple(sorted(row))
                        if corners not in volume_faces:
                            volume_faces[corners] = _find_volume_face(mesh, corners)
                        face = volume_faces[corners]
                        if face is not None:
                            _add_set(mesh.face_attributes(face), name)


def _find_volume_face(mesh: VolMesh, corners: tuple[int, ...]) -> int | None:
    """Find a VolMesh halfface with the given sorted corner keys.

    Return either halfface for an interior face, or `None` if no
    face has exactly that set of vertices.

    Examples
    --------
    >>> from compas.geometry import Box
    >>> from compas_gmsh import mesh_volume
    >>> volume = mesh_volume(Box(1), size=0.5, family="tet").to_volmesh()
    >>> face = volume.halffaces_on_boundaries()[0]
    >>> corners = tuple(sorted(volume.halfface_vertices(face)))
    >>> _find_volume_face(volume, corners) == face
    True

    """
    vertex = corners[0]
    if not mesh.has_vertex(vertex):
        return None
    return next((face for face in mesh.vertex_halffaces(vertex) if tuple(sorted(mesh.halfface_vertices(face))) == corners), None)
