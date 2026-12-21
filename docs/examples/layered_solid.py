"""Sweep a surface into a solid mesh of hexahedra or prisms."""

from argparse import ArgumentParser

from compas.geometry import Box
from compas.geometry import Frame
from compas.geometry import Polygon
from compas_gmsh import MeshingSession

# ----------------------------------------------------------------------------
# Setup
# ----------------------------------------------------------------------------

parser = ArgumentParser(description=__doc__)
parser.add_argument("--family", choices=("hex", "prism"), default="hex")
options = parser.parse_args()

box = Box(2, 2, 1, frame=Frame([1, 1, 0.5]))
base = Polygon.from_rectangle([0, 0, 0], box.xsize, box.ysize)
footprint = Polygon.from_rectangle([0, 0, box.zsize], box.xsize, box.ysize)

# ----------------------------------------------------------------------------
# Processing
# ----------------------------------------------------------------------------

with MeshingSession("Layered solid") as session:
    model = session.model
    bottom = session.add_polygon(base)
    top, *_ = model.occ.extrude([(2, bottom)], 0, 0, box.zsize, numElements=[4], recombine=True)
    model.occ.synchronize()
    if options.family == "hex":
        for _, edge in model.get_boundary([(2, bottom)], oriented=False):
            model.mesh.set_transfinite_curve(edge, 7)
        model.mesh.set_transfinite_surface(bottom)
        model.mesh.set_recombine(2, bottom)

    model.add_physical_group(2, [top[1]], name="bearing")
    result = session.mesh_volume(size=0.3, family=options.family)

# ----------------------------------------------------------------------------
# Results
# ----------------------------------------------------------------------------

(cells,) = [block for block in result.element_blocks if block.dimension == 3]
print(cells.name, len(cells.tags), "cells in four layers")
print(len(result.facet_sides("bearing")), "outward-oriented bearing facets")
