"""Generate a connected tetrahedral mesh of an OCC box."""

from compas_gmsh import MeshingSession

with MeshingSession("box") as session:
    session.model.occ.add_box(0.0, 0.0, 0.0, 1.0, 1.0, 1.0)
    result = session.mesh_volume(size=0.25)

(tetrahedra,) = [block for block in result.element_blocks if block.dimension == 3]
print(len(result.nodes), len(tetrahedra.connectivity))
