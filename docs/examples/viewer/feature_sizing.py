"""Inspect feature-based refinement on a cylindrical solid."""

from compas_desktop import SceneDocument
from compas_desktop import Viewer
from compas_desktop import ViewerConfig
from compas_desktop import ViewportConfig

from compas.colors import ColorDict
from compas.geometry import Cylinder
from compas.geometry import Frame
from compas.geometry import Polygon
from compas.geometry import Translation
from compas.scene import Scene
from compas_gmsh import MeshingSession
from compas_gmsh import MeshSizing

# ----------------------------------------------------------------------------
# Setup
# ----------------------------------------------------------------------------

cylinder = Cylinder(radius=2, height=2, frame=Frame([0, 0, 1]))
footprint = Polygon.from_rectangle([-0.5, -0.5, 2], 1, 1)

# ----------------------------------------------------------------------------
# Processing
# ----------------------------------------------------------------------------

with MeshingSession("bearing cylinder") as session:
    session.imprint(cylinder, {"bearing": footprint})

    sizing = MeshSizing(
        background_size=0.75,
        minimum_size=0.02,
        crease_size=0.08,
        elements_per_circle=24,
        local_sizes={"bearing": 0.2},
        transition_distance=0.8,
    )
    result = session.mesh_volume(sizing=sizing)

# ----------------------------------------------------------------------------
# Prepare display geometry
# ----------------------------------------------------------------------------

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

scene = Scene("Feature-based mesh sizing")
source = scene.add_group("Source geometry", transformation=Translation.from_vector([-offset, 0, 0]))
scene.add(cylinder, parent=source, name="Unmeshed solid", color="83BDB8", show_edges=True, edgecolor="3B7772", edgewidth=1.5, uresolution=64)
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
