# pyright: strict

"""Strict typing consumer for the installed wheel."""

from collections.abc import Mapping
from pathlib import Path
from typing import assert_type

import numpy as np
import numpy.typing as npt

from compas.datastructures import Mesh
from compas.datastructures import VolMesh
from compas.geometry import Point
from compas.geometry import Polygon
from compas_gmsh import ElementBlock
from compas_gmsh import ElementQuality
from compas_gmsh import FacetOwner
from compas_gmsh import FacetSide
from compas_gmsh import MeshResult
from compas_gmsh import MeshSet
from compas_gmsh import MeshSizing
from compas_gmsh import mesh_surface
from compas_gmsh import mesh_volume


def consume(plate: Polygon, step: Path) -> None:
    """Consume representative public return types without source access."""
    surface = assert_type(mesh_surface(plate, sizing=MeshSizing(0.25, local_sizes={"load": 0.1}), constraints={"load": Point(0.5, 0.5, 0.0)}), MeshResult)
    assert_type(surface.to_mesh(), Mesh)
    assert_type(surface.nodes, npt.NDArray[np.float64])
    assert_type(surface.node_tags, npt.NDArray[np.uint64])
    assert surface.quality is not None
    assert_type(surface.quality.blocks, tuple[ElementQuality, ...])
    volume = assert_type(mesh_volume(step, family="hex", method="transfinite", constraints={"bearing": plate}), MeshResult)
    assert_type(volume.element_blocks, tuple[ElementBlock, ...])
    assert_type(volume.element_blocks[0].connectivity, npt.NDArray[np.intp])
    assert_type(volume.sets, Mapping[str, MeshSet])
    assert_type(volume.sets["load"].elements, Mapping[int, npt.NDArray[np.intp]])
    assert_type(volume.face_owners("bearing"), tuple[FacetOwner, ...])
    assert_type(volume.facet_sides("bearing"), tuple[FacetSide, ...])
    assert_type(volume.to_volmesh(), VolMesh)
