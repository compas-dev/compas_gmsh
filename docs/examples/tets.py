"""Generate a connected tetrahedral mesh of an OCC box."""

from argparse import ArgumentParser

from compas.geometry import Box
from compas.geometry import Frame
from compas_gmsh import MeshingSession

parser = ArgumentParser(description="Mesh a box with tetrahedra or structured hexahedra.")
parser.add_argument("--family", choices=("tet", "hex"), default="tet")
options = parser.parse_args()

box = Box(1.0, frame=Frame([0.5, 0.5, 0.5]))
with MeshingSession("box") as session:
    x, y, z = box.corner(0)
    session.model.occ.add_box(x, y, z, box.xsize, box.ysize, box.zsize)
    result = session.mesh_volume(size=0.25, family=options.family, method="transfinite" if options.family == "hex" else None)

(cells,) = [block for block in result.element_blocks if block.dimension == 3]
print(cells.name, len(cells.connectivity), "cells", len(result.nodes), "nodes")
