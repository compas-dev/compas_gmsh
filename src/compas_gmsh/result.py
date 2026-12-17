# pyright: strict

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TypeAlias

import numpy as np
import numpy.typing as npt

from compas.datastructures import Mesh

Coordinates: TypeAlias = npt.NDArray[np.float64]
Indices: TypeAlias = npt.NDArray[np.intp]
Tags: TypeAlias = npt.NDArray[np.uint64]

__all__ = ["ElementBlock", "FacetSide", "MeshResult", "MeshSet"]

_TETRAHEDRON_FACES = ((1, 2, 3), (0, 3, 2), (0, 1, 3), (0, 2, 1))


@dataclass(frozen=True, eq=False)
class ElementBlock:
    """Elements of one Gmsh type with their original node ordering.

    `element_type` is the Gmsh element type number and `name` is its Gmsh name.
    `dimension` and `order` describe the reference element. `tags` contains
    the native element identifiers, one per row of `connectivity`.
    Connectivity contains zero-based indices into `MeshResult.nodes` and
    includes all nodes of higher-order elements.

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

    `dimension` describes the geometry in the group. `nodes` contains
    zero-based indices into the result's node table. `elements` maps
    zero-based block indices to the row indices of the selected elements.

    """

    dimension: int
    nodes: Indices
    elements: Mapping[int, Indices]


@dataclass(frozen=True)
class FacetSide:
    """One side of a triangular facet in a tetrahedral mesh.

    `facet` and `cell` are pairs of element block index and row index in the
    mesh result. `local_face` is the zero-based index of the opposite node
    in the owning tetrahedron's connectivity. `nodes` is ordered so the
    right-hand normal points away from that tetrahedron.

    """

    facet: tuple[int, int]
    cell: tuple[int, int]
    local_face: int
    nodes: tuple[int, int, int]


@dataclass(frozen=True, eq=False)
class MeshResult:
    """A finite element mesh detached from the Gmsh runtime.

    `dimension` is the dimension requested for meshing. `nodes` is an
    `(n, 3)` array in the input geometry's coordinate system and length
    units. `node_tags` gives the native Gmsh identifier for each row of
    `nodes`. `element_blocks` includes lower-dimensional boundary elements
    as well as elements of the requested dimension. `sets` maps names to
    groups of nodes and elements.

    The meshing functions return read-only arrays and mappings. Indices are
    local to a single result and can change when the geometry is remeshed.

    """

    dimension: int
    nodes: Coordinates
    node_tags: Tags
    element_blocks: tuple[ElementBlock, ...]
    sets: Mapping[str, MeshSet]

    def facet_sides(self, name: str) -> tuple[FacetSide, ...]:
        """Find the owning cells and outward winding of a named facet set.

        Parameters
        ----------
        name
            Name of a triangular surface set in a first-order tetrahedral mesh.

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
            If the set or the volume element family is unsupported.
        RuntimeError
            If the facets do not have valid tetrahedral owners.

        """
        group = self.sets[name]
        if self.dimension != 3 or group.dimension != 2 or not group.elements:
            raise ValueError("Facet sides require a nonempty surface set in a volume mesh.")

        cells = [(index, block) for index, block in enumerate(self.element_blocks) if block.dimension == 3]
        if not cells or any(block.order != 1 or block.connectivity.shape[1] != 4 for _, block in cells):
            raise ValueError("Facet sides require first-order tetrahedral cells.")

        facets: dict[tuple[int, ...], tuple[int, int]] = {}
        for index, rows in group.elements.items():
            block = self.element_blocks[index]
            if block.order != 1 or block.connectivity.shape[1] != 3:
                raise ValueError("Facet sides require first-order triangular surface elements.")
            for row in rows:
                key = tuple(sorted(int(node) for node in block.connectivity[row]))
                if key in facets:
                    raise RuntimeError(f"Facet set {name!r} contains duplicate mesh triangles.")
                facets[key] = (index, int(row))

        sides: dict[tuple[int, int], list[FacetSide]] = {facet: [] for facet in facets.values()}
        for index, block in cells:
            candidates = np.flatnonzero(np.count_nonzero(np.isin(block.connectivity, group.nodes), axis=1) >= 3)
            for row in candidates:
                tetrahedron = block.connectivity[row]
                for local_face, (i, j, k) in enumerate(_TETRAHEDRON_FACES):
                    a, b, c = int(tetrahedron[i]), int(tetrahedron[j]), int(tetrahedron[k])
                    facet = facets.get(tuple(sorted((a, b, c))))
                    if facet is None:
                        continue
                    normal = np.cross(self.nodes[b] - self.nodes[a], self.nodes[c] - self.nodes[a])
                    orientation = float(normal @ (self.nodes[tetrahedron[local_face]] - self.nodes[a]))
                    if not np.isfinite(orientation) or orientation == 0.0:
                        raise RuntimeError(f"Facet set {name!r} touches a degenerate tetrahedron.")
                    nodes = (a, c, b) if orientation > 0.0 else (a, b, c)
                    sides[facet].append(FacetSide(facet, (index, int(row)), local_face, nodes))

        for facet, owners in sides.items():
            if not 1 <= len(owners) <= 2:
                raise RuntimeError(f"Facet {facet} in set {name!r} has {len(owners)} owning tetrahedra.")
            if len(owners) == 2:
                first, second = owners
                offset = second.nodes.index(first.nodes[0])
                if second.nodes[(offset + 1) % 3] == first.nodes[1]:
                    raise RuntimeError(f"Facet {facet} in set {name!r} has tetrahedra on the same side.")

        return tuple(side for owners in sides.values() for side in owners)

    def to_mesh(self) -> Mesh:
        """Convert a linear triangular or quadrilateral surface to a COMPAS mesh.

        Returns
        -------
        Mesh
            An independent mesh with the two-dimensional element connectivity.

        Raises
        ------
        ValueError
            If the result is a volume mesh or contains a higher-order or
            unsupported surface element.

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
