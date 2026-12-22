"""Display a meshed solid and its interior cells in COMPAS Desktop."""

from argparse import ArgumentParser

from compas_desktop import SceneDocument
from compas_desktop import Viewer
from compas_desktop import ViewerConfig
from compas_desktop import ViewportConfig

from compas.geometry import Box
from compas.geometry import Frame
from compas.geometry import Translation
from compas.scene import Scene
from compas.tolerance import TOL
from compas_gmsh import MeshingSession

# ----------------------------------------------------------------------------
# Setup
# ----------------------------------------------------------------------------

parser = ArgumentParser(description="Mesh a box with tetrahedra or structured hexahedra.")
parser.add_argument("--family", choices=("tet", "hex"), default="tet")
options = parser.parse_args()

box = Box(1.0, frame=Frame([0.5, 0.5, 0.5]))

# ----------------------------------------------------------------------------
# Processing
# ----------------------------------------------------------------------------

with MeshingSession("box") as session:
    session.add(box)
    result = session.mesh_volume(size=0.25, family=options.family, method="transfinite" if options.family == "hex" else None)

# ----------------------------------------------------------------------------
# Prepare display geometry
# ----------------------------------------------------------------------------

volume = result.to_volmesh()

x = result.vertices()[:, 0]
midpoint = float((x.min() + x.max()) / 2)
half_cells = [cell for cell in volume.cells() if volume.cell_centroid(cell).x < midpoint - TOL.absolute]
half_edges = [edge for cell in half_cells for edge in volume.cell_edges(cell)]

(cells,) = result.blocks(3)
offset = 1.3 * float(x.max() - x.min())

# ----------------------------------------------------------------------------
# Viewing
# ----------------------------------------------------------------------------

scene = Scene(f"Solid mesh · {cells.name}")
source = scene.add_group("Source geometry", transformation=Translation.from_vector([-offset, 0, 0]))
scene.add(box, parent=source, name="Unmeshed box", color="83BDB8", show_edges=True, edgecolor="3B7772", edgewidth=1.5)
scene.add(volume, name="Full solid", color="60A8BE", edgecolor="284D59", edgewidth=1)
scene.add(
    volume,
    name="Cells in one half",
    transformation=Translation.from_vector([1.5, 0, 0]),
    cellkeys=half_cells,
    edgekeys=half_edges,
    show_faces=False,
    show_cells=True,
    color="E8AB72",
    edgecolor="65452B",
    edgewidth=1,
)

Viewer(SceneDocument(scene), config=ViewerConfig(viewport=ViewportConfig(show_grid=False))).show()
