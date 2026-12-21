"""Import a BRep while deterministically finalizing the Gmsh runtime."""

from compas.geometry import Box
from compas.geometry import Brep
from compas.geometry import Polygon
from compas_gmsh import mesh_volume

# ----------------------------------------------------------------------------
# Setup
# ----------------------------------------------------------------------------

brep = Brep.from_box(Box(1.0))
footprint = Polygon.from_rectangle([-0.25, -0.25, 0.5], 0.5, 0.5)

# ----------------------------------------------------------------------------
# Processing
# ----------------------------------------------------------------------------

result = mesh_volume(brep, constraints={"bearing": footprint})

# ----------------------------------------------------------------------------
# Results
# ----------------------------------------------------------------------------

(tetrahedra,) = [block for block in result.element_blocks if block.dimension == 3]
print(len(tetrahedra.connectivity))
print(len(result.face_owners("bearing")), "bearing facets")
