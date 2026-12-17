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

__all__ = ["ElementBlock", "MeshResult", "MeshSet"]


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
