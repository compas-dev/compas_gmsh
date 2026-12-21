# pyright: strict, reportMissingTypeStubs=false, reportUnknownMemberType=false

"""Element validity and shape diagnostics for generated FE meshes."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING
from typing import cast

import gmsh
import numpy as np
import numpy.typing as npt

if TYPE_CHECKING:
    from .result import ElementBlock
    from .result import MeshResult

__all__ = ["ElementQuality", "MeshQuality", "MeshQualityError"]

_Measures = npt.NDArray[np.float64]
_Tags = npt.NDArray[np.uint64]


@dataclass(frozen=True, eq=False)
class ElementQuality:
    """Quality measurements for one block of the requested mesh dimension.

    Attributes
    ----------
    block_index : int
        Zero-based index into `MeshResult.element_blocks`.
    minimum_jacobian : numpy.ndarray
        Gmsh's `minDetJac` measurement for each element, in block row order.
    shape : numpy.ndarray
        Gmsh's `minSICN` shape measurement for each element, in block row order.
    invalid_tags : numpy.ndarray
        Native Gmsh element tags with nonpositive or nonfinite measurements.
    below_threshold_tags : numpy.ndarray
        Native Gmsh element tags for valid elements below the requested shape
        threshold. Empty if a threshold was omitted.

    Examples
    --------
    >>> from compas.geometry import Polygon
    >>> from compas_gmsh import mesh_surface
    >>> result = mesh_surface(Polygon.from_rectangle([0, 0, 0], 1, 1), size=0.5)
    >>> (measurements,) = result.quality.blocks
    >>> elements = result.element_blocks[measurements.block_index]
    >>> len(measurements.shape) == len(elements.tags)
    True

    """

    block_index: int
    minimum_jacobian: _Measures
    shape: _Measures
    invalid_tags: _Tags
    below_threshold_tags: _Tags


@dataclass(frozen=True, eq=False)
class MeshQuality:
    """Quality measurements grouped by element type and order.

    Attributes
    ----------
    minimum_shape : float or None
        Minimum acceptable shape score, if a threshold was requested.
    blocks : tuple[ElementQuality, ...]
        Measurements for the element blocks in the requested mesh dimension.

    Examples
    --------
    >>> from compas.geometry import Polygon
    >>> from compas_gmsh import mesh_surface
    >>> outline = Polygon.from_rectangle([0, 0, 0], 1, 1)
    >>> result = mesh_surface(outline, size=0.5, minimum_quality=0.1)
    >>> result.quality.minimum_shape
    0.1
    >>> result.quality.passed
    True

    """

    minimum_shape: float | None
    blocks: tuple[ElementQuality, ...]

    @property
    def passed(self) -> bool:
        """Check whether every measured element passes the quality checks.

        Returns
        -------
        bool
            True if every block is free of invalid elements and every valid
            element meets the shape threshold, if one was supplied.

        Examples
        --------
        >>> from compas.geometry import Polygon
        >>> from compas_gmsh import mesh_surface
        >>> result = mesh_surface(Polygon.from_rectangle([0, 0, 0], 1, 1), size=0.5)
        >>> result.quality.passed
        True

        """
        return all(not len(block.invalid_tags) and not len(block.below_threshold_tags) for block in self.blocks)


class MeshQualityError(RuntimeError):
    """A generated mesh failed its element validity or shape checks.

    Parameters
    ----------
    result
        The detached mesh result, available for inspection on the exception.
    report
        The measurements and failing Gmsh element tags.

    Examples
    --------
    Inspect a detached mesh that fails a strict shape threshold.

    >>> from compas.geometry import Polygon
    >>> from compas_gmsh import MeshQualityError
    >>> from compas_gmsh import mesh_surface
    >>> triangle = Polygon([[0, 0, 0], [2, 0, 0], [0, 0.5, 0]])
    >>> try:
    ...     _ = mesh_surface(triangle, size=0.5, minimum_quality=1.0)
    ... except MeshQualityError as error:
    ...     print(error.report.passed, error.result.dimension)
    False 2

    """

    def __init__(self, result: "MeshResult", report: MeshQuality) -> None:
        """Attach a detached mesh and summarize the failing element tags.

        Pass the result and its quality report so the caller can inspect both
        even after the native model has been finalized.

        Examples
        --------
        >>> from compas.geometry import Polygon
        >>> from compas_gmsh import MeshingSession
        >>> triangle = Polygon([[0, 0, 0], [2, 0, 0], [0, 0.5, 0]])
        >>> with MeshingSession() as session:
        ...     _ = session.add(triangle)
        ...     result = session.mesh_surface(size=0.5)
        ...     report = measure_quality(session.model.mesh, result.element_blocks, 2, 1.0)
        >>> error = MeshQualityError(result, report)
        >>> error.result is result, error.report.passed
        (True, False)

        """
        self.result = result
        self.report = report
        details: list[str] = []
        for block in report.blocks:
            name = result.element_blocks[block.block_index].name
            if len(block.invalid_tags):
                details.append(f"{name}: {len(block.invalid_tags)} invalid (tags {block.invalid_tags[:5].tolist()})")
            if len(block.below_threshold_tags):
                details.append(f"{name}: {len(block.below_threshold_tags)} below the shape threshold (tags {block.below_threshold_tags[:5].tolist()})")
        super().__init__("Mesh quality checks failed. " + ". ".join(details))


def measure_quality(mesh: type[gmsh.model.mesh], blocks: Sequence["ElementBlock"], dimension: int, minimum_shape: float | None) -> MeshQuality:
    """Evaluate Gmsh element quality in detached block order.

    Read `minDetJac` and `minSICN` from the generated mesh for each nonempty
    block of the selected dimension. Return a report containing native tags
    for invalid elements and valid elements below the optional shape threshold.

    Examples
    --------
    >>> from compas.geometry import Polygon
    >>> from compas_gmsh import MeshingSession
    >>> with MeshingSession() as session:
    ...     _ = session.add(Polygon.from_rectangle([0, 0, 0], 1, 1))
    ...     result = session.mesh_surface(size=0.5)
    ...     report = measure_quality(session.model.mesh, result.element_blocks, 2, 0.1)
    >>> report.minimum_shape, report.passed
    (0.1, True)

    """
    quality: list[ElementQuality] = []
    for index, block in enumerate(blocks):
        if block.dimension != dimension or not len(block.tags):
            continue
        jacobian = cast(_Measures, mesh.get_element_qualities(block.tags, "minDetJac"))
        shape = cast(_Measures, mesh.get_element_qualities(block.tags, "minSICN"))
        valid = np.isfinite(jacobian) & np.isfinite(shape) & (jacobian > 0.0) & (shape > 0.0)
        invalid_tags = block.tags[~valid]
        below_threshold_tags = block.tags[valid & (shape < minimum_shape)] if minimum_shape is not None else block.tags[:0]
        for array in (jacobian, shape, invalid_tags, below_threshold_tags):
            array.setflags(write=False)
        quality.append(ElementQuality(index, jacobian, shape, invalid_tags, below_threshold_tags))
    return MeshQuality(minimum_shape, tuple(quality))
