"""Imprint a bearing footprint on a STEP solid and inspect its owning cells."""

from pathlib import Path
from tempfile import TemporaryDirectory

import gmsh

from compas.geometry import Box
from compas.geometry import Frame
from compas.geometry import Polygon
from compas_gmsh import MeshingSession
from compas_gmsh import mesh_volume

# ----------------------------------------------------------------------------
# Setup
# ----------------------------------------------------------------------------

box = Box(2, 2, 1, frame=Frame([1, 1, 0.5]))

# ----------------------------------------------------------------------------
# Processing
# ----------------------------------------------------------------------------

with TemporaryDirectory(prefix="compas-gmsh-bearing-") as directory:
    step = Path(directory) / "block.step"
    with MeshingSession("bearing block") as session:
        session.add(box)
        session.model.occ.synchronize()
        gmsh.write(str(step))

    footprint = Polygon.from_rectangle([0.5, 0.5, 1], 1, 1)
    result = mesh_volume(step, size=0.35, constraints={"bearing": footprint})

# ----------------------------------------------------------------------------
# Results
# ----------------------------------------------------------------------------

sides = result.facet_sides("bearing")
print(len(sides), "outward-oriented bearing facets")
print(sides[0])
