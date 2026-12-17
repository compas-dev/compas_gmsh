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

    `block_index` identifies the block in the mesh result. `minimum_jacobian`
    and `shape` follow that block's element row order and contain Gmsh's
    `minDetJac` and `minSICN` values, respectively. `invalid_tags` contains
    Gmsh element tags with nonpositive or nonfinite metrics.
    `below_threshold_tags` contains valid elements below the requested shape
    threshold.

    """

    block_index: int
    minimum_jacobian: _Measures
    shape: _Measures
    invalid_tags: _Tags
    below_threshold_tags: _Tags


@dataclass(frozen=True, eq=False)
class MeshQuality:
    """Quality measurements grouped by element type and order.

    `minimum_shape` is the optional shape threshold used for this mesh.
    `blocks` contains measurements for the requested dimension.

    """

    minimum_shape: float | None
    blocks: tuple[ElementQuality, ...]

    @property
    def passed(self) -> bool:
        """Whether every measured element meets the validity and shape checks."""
        return all(not len(block.invalid_tags) and not len(block.below_threshold_tags) for block in self.blocks)


class MeshQualityError(RuntimeError):
    """A generated mesh failed its element validity or shape checks.

    Parameters
    ----------
    result
        The detached mesh result, available for inspection on the exception.
    report
        The measurements and failing Gmsh element tags.

    """

    def __init__(self, result: "MeshResult", report: MeshQuality) -> None:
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
    """Evaluate Gmsh element metrics in the same order as the result blocks."""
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
