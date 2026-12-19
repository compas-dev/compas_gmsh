"""Inspect the imprinted load and support sets of a cylindrical shell."""

from argparse import ArgumentParser
from math import pi

from compas_desktop import SceneDocument
from compas_desktop import Viewer
from compas_desktop import ViewerConfig
from compas_desktop import ViewportConfig
from compas_occ.brep import OCCBrep
from compas_occ.brep import OCCBrepEdge

from compas.colors import ColorDict
from compas.geometry import Arc
from compas.geometry import Brep
from compas.geometry import Circle
from compas.geometry import Frame
from compas.geometry import Point
from compas.geometry import Translation
from compas.geometry import Vector
from compas.scene import Scene
from compas_gmsh import MeshingSession


def cylindrical_face(session: MeshingSession, profile: Arc, height: float) -> tuple[int, int]:
    """Create the lateral OCC face for a sector starting at the positive X axis."""
    model = session.model
    x, y, z = profile.center
    volume = model.occ.add_cylinder(x, y, z, 0, 0, height, profile.radius, angle=profile.end_angle)
    model.occ.synchronize()
    faces = model.get_boundary([(3, volume)], oriented=False)
    (lateral,) = [face for face in faces if model.get_type(*face) == "Cylinder"]
    model.occ.remove([(3, volume)])
    model.occ.remove([face for face in faces if face != lateral], recursive=True)
    return lateral


def extrude_arc(profile: Arc, height: float) -> Brep:
    """Build an exact trimmed cylindrical face from the original arc."""
    circle = Circle(profile.radius, frame=profile.frame)
    edge = OCCBrepEdge.from_circle(circle, params=(profile.start_angle, profile.end_angle))
    face = OCCBrep.from_extrusion(edge, Vector(0, 0, height), cap_ends=False)
    return Brep.from_native(face.native_brep)


parser = ArgumentParser(description=__doc__)
parser.add_argument("--family", choices=("triangle", "quad", "mixed"), default="triangle")
options = parser.parse_args()

radius, height = 1.0, 2.0
shell_profile = Arc(radius, 0, pi)
pressure_profile = Arc(radius, 0, pi / 3)
line_support = Arc(radius, 0.1, 2.9, frame=Frame([0, 0, height / 2]))
point_load = Point(0, radius, height / 2)

with MeshingSession("curved shell") as session:
    shell = cylindrical_face(session, shell_profile, height)
    patch = cylindrical_face(session, pressure_profile, height)
    occ = session.model.occ
    x, y, z = line_support.center
    arc = (1, occ.add_circle(x, y, z, line_support.radius, angle1=line_support.start_angle, angle2=line_support.end_angle))
    point = (0, occ.add_point(point_load.x, point_load.y, point_load.z))
    session.imprint([shell], {"point_load": [point], "line_support": [arc], "pressure": [patch]})
    result = session.mesh_surface(size=0.25, family=options.family, method="subdivide" if options.family == "quad" else None)

scene = Scene("Constrained cylindrical shell")
x = result.nodes[:, 0]
offset = 1.3 * float(x.max() - x.min())
source = scene.add_group("Source geometry", transformation=Translation.from_vector([-offset, 0, 0]))
shell_brep = extrude_arc(shell_profile, height)
pressure_brep = extrude_arc(pressure_profile, height)
scene.add(shell_brep, parent=source, name="Cylindrical surface", color="83BDB8", show_edges=True, edge_color="3B7772", edge_width=1.5)
scene.add(pressure_brep, parent=source, name="Pressure patch", show_fill=False, show_edges=True, edge_color="F3AC59", edge_width=2.5)
scene.add(line_support, parent=source, name="Support arc", color="165CC7", stroke_width=2.5)
scene.add(point_load, parent=source, name="Point load", color="C82F51", point_size=12)

pressure = result.sets["pressure"].elements
face_colors = ColorDict(default="CBD5E1")
face_offset = 0
for index, block in enumerate(result.element_blocks):
    if block.dimension == 2:
        for face in pressure.get(index, ()):
            face_colors[face_offset + int(face)] = "F3AC59"
        face_offset += len(block.tags)

edge_colors = ColorDict(default="627082")
for block, rows in result.sets["line_support"].elements.items():
    for first, second in result.element_blocks[block].connectivity[rows]:
        u, v = int(first), int(second)
        edge_colors[u, v] = "165CC7"
        edge_colors[v, u] = "165CC7"

(load_node,) = result.sets["point_load"].nodes
x, y, z = result.nodes[load_node]
scene.add(result.to_mesh(), name="Cylindrical shell mesh", face_color=face_colors, edge_color=edge_colors, edge_width=1.5, show_edges=True, show_vertices=False)
scene.add(Point(x, y, z), name="Point load", color="C82F51", point_size=12)

viewer = Viewer(SceneDocument(scene), config=ViewerConfig(viewport=ViewportConfig(show_grid=False)))
viewer.set_camera_position((-2.2, -4.0, 2.8), (0, 0.5, 1))
viewer.fit_scene()
viewer.show()
