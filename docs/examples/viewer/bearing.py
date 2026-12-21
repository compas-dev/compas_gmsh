"""Inspect the exterior bearing facets on a STEP solid and their owning cells."""

from pathlib import Path
from tempfile import TemporaryDirectory

import gmsh
from compas_desktop import SceneDocument
from compas_desktop import Viewer
from compas_desktop import ViewerConfig
from compas_desktop import ViewportConfig

from compas.colors import ColorDict
from compas.geometry import Box
from compas.geometry import Frame
from compas.geometry import Polygon
from compas.geometry import Translation
from compas.scene import Scene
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
# Viewing
# ----------------------------------------------------------------------------

scene = Scene("Bearing on a STEP solid")
x = result.nodes[:, 0]
offset = 1.3 * float(x.max() - x.min())
source = scene.add_group("Source geometry", transformation=Translation.from_vector([-offset, 0, 0]))
scene.add(box, parent=source, name="Unmeshed solid", color="83BDB8", show_edges=True, edge_color="3B7772", edge_width=1.5)
scene.add(footprint, parent=source, name="Bearing footprint", color="F3AC59", show_fill=False, boundary_width=2.5)

volume = result.to_volmesh()
sides = result.facet_sides("bearing")
bearing_faces = {frozenset(side.nodes) for side in sides}

boundary = volume.halffaces_on_boundaries()
boundary_edges = [edge for face in boundary for edge in volume.halfface_halfedges(face)]
face_colors = ColorDict(default="CBD5E1")
for face in boundary:
    if frozenset(volume.halfface_vertices(face)) in bearing_faces:
        face_colors[face] = "F3AC59"

scene.add(
    volume,
    name="Solid with bearing facets",
    face_keys=boundary,
    edge_keys=boundary_edges,
    show_faces=True,
    show_cells=False,
    face_color=face_colors,
    edge_color="627082",
    edge_width=1,
)

# The volume block rows become the VolMesh cell keys.
owners = sorted({side.cell[1] for side in sides})
owner_edges = [edge for cell in owners for edge in volume.cell_edges(cell)]
scene.add(
    volume,
    name="Cells owning the bearing facets",
    transformation=Translation.from_vector([offset, 0, 0]),
    cell_keys=owners,
    edge_keys=owner_edges,
    show_faces=False,
    show_cells=True,
    color="E8AB72",
    edge_color="65452B",
    edge_width=1,
)

Viewer(SceneDocument(scene), config=ViewerConfig(viewport=ViewportConfig(show_grid=False))).show()
