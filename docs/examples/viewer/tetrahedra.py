"""Display a tetrahedral solid and its interior cells in COMPAS Desktop."""

from compas_desktop import SceneDocument
from compas_desktop import Viewer
from compas_desktop import ViewerConfig
from compas_desktop import ViewportConfig

from compas.datastructures import VolMesh
from compas.geometry import Translation
from compas.scene import Scene
from compas_gmsh import MeshingSession

with MeshingSession("box") as session:
    session.model.occ.add_box(0.0, 0.0, 0.0, 3.0, 2.0, 1.5)
    result = session.mesh_volume(size=0.45)

(tetrahedra,) = [block for block in result.element_blocks if block.dimension == 3]
# Gmsh's positively oriented tetrahedra give these outward face loops.
cells = [[[b, c, d], [a, d, c], [a, b, d], [a, c, b]] for a, b, c, d in tetrahedra.connectivity.tolist()]
volume = VolMesh.from_vertices_and_cells(result.nodes, cells)

half_cells = [cell for cell in volume.cells() if volume.cell_centroid(cell).x < 1.5]
half_edges = [edge for cell in half_cells for edge in volume.cell_edges(cell)]

scene = Scene("Tetrahedral solid")
scene.add(volume, name="Full solid", color="60A8BE", edge_color="284D59", edge_width=1)
scene.add(
    volume,
    name="Cells in one half",
    transformation=Translation.from_vector([4.7, 0, 0]),
    cell_keys=half_cells,
    edge_keys=half_edges,
    show_faces=False,
    show_cells=True,
    color="E8AB72",
    edge_color="65452B",
    edge_width=1,
)

Viewer(SceneDocument(scene), config=ViewerConfig(viewport=ViewportConfig(show_grid=False))).show()
