"""Inspect the imprinted load and support sets of a cylindrical shell."""

from argparse import ArgumentParser
from math import cos
from math import pi
from math import sin

from compas_desktop import SceneDocument
from compas_desktop import Viewer
from compas_desktop import ViewerConfig
from compas_desktop import ViewportConfig

from compas.colors import ColorDict
from compas.geometry import Arc
from compas.geometry import Brep
from compas.geometry import Cylinder
from compas.geometry import Frame
from compas.geometry import Plane
from compas.geometry import Point
from compas.geometry import Translation
from compas.scene import Scene
from compas_gmsh import MeshingSession

# ----------------------------------------------------------------------------
# Geometry helper
# ----------------------------------------------------------------------------


def cylindrical_face(solid: Brep) -> Brep:
    """Extract the trimmed cylindrical face as a surface BRep."""
    (face,) = [face for face in solid.faces if face.is_cylinder]
    return Brep.from_native(face.native_face)


# ----------------------------------------------------------------------------
# Setup
# ----------------------------------------------------------------------------

parser = ArgumentParser(description=__doc__)
parser.add_argument("--family", choices=("triangle", "quad", "mixed"), default="triangle")
options = parser.parse_args()

radius, height = 1.0, 2.0
cylinder = Brep.from_cylinder(Cylinder(radius, height, frame=Frame([0, 0, height / 2])))
shell_sector = cylinder.trimmed(Plane([0, 0, 0], [0, -1, 0]))
pressure_angle = pi / 3
pressure_sector = shell_sector.trimmed(Plane([0, 0, 0], [-sin(pressure_angle), cos(pressure_angle), 0]))
shell_brep = cylindrical_face(shell_sector)
pressure_brep = cylindrical_face(pressure_sector)
line_support = Arc(radius, 0.1, 2.9, frame=Frame([0, 0, height / 2]))
point_load = Point(0, radius, height / 2)

# ----------------------------------------------------------------------------
# Processing
# ----------------------------------------------------------------------------

with MeshingSession("curved shell") as session:
    session.imprint(shell_brep, {"point_load": point_load, "line_support": line_support, "pressure": pressure_brep})
    result = session.mesh_surface(size=0.25, family=options.family, method="subdivide" if options.family == "quad" else None)

# ----------------------------------------------------------------------------
# Prepare display geometry
# ----------------------------------------------------------------------------

x = result.vertices()[:, 0]
offset = 1.3 * float(x.max() - x.min())

mesh = result.to_mesh()
face_colors = ColorDict(default="CBD5E1")
for face in mesh.faces_where(sets="pressure"):
    face_colors[face] = "F3AC59"

edge_colors = ColorDict(default="627082")
for u, v in mesh.edges_where(sets="line_support"):
    edge_colors[u, v] = "165CC7"
    edge_colors[v, u] = "165CC7"

(load_node,) = mesh.vertices_where(sets="point_load")
load_marker = mesh.vertex_point(load_node)

# ----------------------------------------------------------------------------
# Viewing
# ----------------------------------------------------------------------------

scene = Scene("Constrained cylindrical shell")
source = scene.add_group("Source geometry", transformation=Translation.from_vector([-offset, 0, 0]))
scene.add(shell_brep, parent=source, name="Cylindrical surface", color="83BDB8", show_edges=True, edgecolor="3B7772", edgewidth=1.5)
scene.add(pressure_brep, parent=source, name="Pressure patch", show_fill=False, show_edges=True, edgecolor="F3AC59", edgewidth=2.5)
scene.add(line_support, parent=source, name="Support arc", color="165CC7", linewidth=2.5)
scene.add(point_load, parent=source, name="Point load", color="C82F51", pointsize=12)

scene.add(mesh, name="Cylindrical shell mesh", facecolor=face_colors, edgecolor=edge_colors, edgewidth=1.5, show_edges=True, show_vertices=False)
scene.add(load_marker, name="Point load", color="C82F51", pointsize=12)

viewer = Viewer(SceneDocument(scene), config=ViewerConfig(viewport=ViewportConfig(show_grid=False)))
viewer.set_camera_position((-2.2, -4.0, 2.8), (0, 0.5, 1))
viewer.fit_scene()
viewer.show()
