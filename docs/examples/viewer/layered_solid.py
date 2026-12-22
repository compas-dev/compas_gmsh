"""Inspect the layers of a swept hexahedral or prismatic mesh."""

from argparse import ArgumentParser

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
# Prepare display geometry
# ----------------------------------------------------------------------------

(cells,) = result.blocks(3)
x = result.vertices()[:, 0]
offset = 1.3 * float(x.max() - x.min())

volume = result.to_volmesh()
bearing_faces = list(volume.faces_where(sets="bearing"))

boundary = volume.halffaces_on_boundaries()
boundary_edges = [edge for face in boundary for edge in volume.halfface_halfedges(face)]
face_colors = ColorDict(default="CBD5E1")
for face in bearing_faces:
    face_colors[face] = "F3AC59"

bearing_cells = {volume.halfface_cell(face) for face in bearing_faces}
owners = sorted(cell for cell in bearing_cells if cell is not None)
owner_edges = [edge for cell in owners for edge in volume.cell_edges(cell)]

# ----------------------------------------------------------------------------
# Viewing
# ----------------------------------------------------------------------------

scene = Scene(f"Layered solid · {cells.name}")
source = scene.add_group("Source geometry", transformation=Translation.from_vector([-offset, 0, 0]))
scene.add(box, parent=source, name="Unmeshed solid", color="83BDB8", show_edges=True, edgecolor="3B7772", edgewidth=1.5)
scene.add(footprint, parent=source, name="Bearing footprint", color="F3AC59", show_fill=False, boundarywidth=2.5)

scene.add(
    volume,
    name="Solid with bearing facets",
    facekeys=boundary,
    edgekeys=boundary_edges,
    show_faces=True,
    show_cells=False,
    facecolor=face_colors,
    edgecolor="627082",
    edgewidth=1,
)

scene.add(
    volume,
    name="Cells owning the bearing facets",
    transformation=Translation.from_vector([offset, 0, 0]),
    cellkeys=owners,
    edgekeys=owner_edges,
    show_faces=False,
    show_cells=True,
    color="E8AB72",
    edgecolor="65452B",
    edgewidth=1,
)

Viewer(SceneDocument(scene), config=ViewerConfig(viewport=ViewportConfig(show_grid=False))).show()
