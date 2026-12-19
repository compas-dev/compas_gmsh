"""Gmsh linear element types and their outward-oriented volume faces."""

from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from .result import Coordinates

# Preserve the opposite-node index as the tetrahedron's local face index.
# The remaining face numbering follows Gmsh, with triangular faces first.
CELL_FACES: dict[int, tuple[tuple[int, ...], ...]] = {
    4: ((1, 2, 3), (0, 3, 2), (0, 1, 3), (0, 2, 1)),
    5: ((0, 3, 2, 1), (0, 1, 5, 4), (0, 4, 7, 3), (1, 2, 6, 5), (2, 3, 7, 6), (4, 5, 6, 7)),
    6: ((0, 2, 1), (3, 4, 5), (0, 1, 4, 3), (0, 3, 5, 2), (1, 2, 5, 4)),
    7: ((0, 1, 4), (3, 0, 4), (1, 2, 4), (2, 3, 4), (0, 3, 2, 1)),
}
CELL_TYPES_BY_FAMILY = {"Tetrahedron": 4, "Hexahedron": 5, "Prism": 6, "Pyramid": 7}
SURFACE_FAMILIES = {"triangle": frozenset({2}), "quad": frozenset({3}), "mixed": frozenset({2, 3})}
VOLUME_FAMILIES = {"tet": frozenset({4}), "hex": frozenset({5}), "prism": frozenset({6}), "mixed": frozenset(CELL_FACES)}


def polygon_area_vectors(points: "Coordinates") -> "Coordinates":
    """Return signed area vectors for a batch of ordered polygon vertices."""
    local = points - points[:, :1]
    return 0.5 * np.cross(local, np.roll(local, -1, axis=1)).sum(axis=1)
