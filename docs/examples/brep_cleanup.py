"""Import a BRep while deterministically finalizing the Gmsh runtime."""

from compas.geometry import Box
from compas.geometry import Brep
from compas_gmsh import mesh_volume

brep = Brep.from_box(Box(1.0))
result = mesh_volume(brep)
(tetrahedra,) = [block for block in result.element_blocks if block.dimension == 3]
print(len(tetrahedra.connectivity))
