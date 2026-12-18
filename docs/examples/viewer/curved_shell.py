"""Inspect the imprinted load and support sets of a cylindrical shell."""

from _meshes import add_constrained_shell
from _meshes import add_source_group
from _meshes import load_example
from compas_desktop import SceneDocument
from compas_desktop import Viewer
from compas_desktop import ViewerConfig
from compas_desktop import ViewportConfig
from compas_occ.brep import OCCBrep
from compas_occ.brep import OCCBrepEdge

from compas.geometry import Arc
from compas.geometry import Brep
from compas.geometry import Circle
from compas.geometry import Vector
from compas.scene import Scene


def extrude_arc(profile: Arc, height: float) -> Brep:
    """Build an exact trimmed cylindrical face from the original arc."""
    circle = Circle(profile.radius, frame=profile.frame)
    edge = OCCBrepEdge.from_circle(circle, params=(profile.start_angle, profile.end_angle))
    face = OCCBrep.from_extrusion(edge, Vector(0, 0, height), cap_ends=False)
    return Brep.from_native(face.native_brep)


result, inputs = load_example("curved_shell")
scene = Scene("Constrained cylindrical shell")
source = add_source_group(scene, result)
shell = extrude_arc(inputs["shell_profile"], inputs["height"])
pressure = extrude_arc(inputs["pressure_profile"], inputs["height"])
scene.add(shell, parent=source, name="Cylindrical surface", color="83BDB8", show_edges=True, edge_color="3B7772", edge_width=1.5)
scene.add(pressure, parent=source, name="Pressure patch", show_fill=False, show_edges=True, edge_color="F3AC59", edge_width=2.5)
scene.add(inputs["line_support"], parent=source, name="Support arc", color="165CC7", stroke_width=2.5)
scene.add(inputs["point_load"], parent=source, name="Point load", color="C82F51", point_size=12)
add_constrained_shell(scene, result, "Cylindrical shell mesh")

viewer = Viewer(SceneDocument(scene), config=ViewerConfig(viewport=ViewportConfig(show_grid=False)))
viewer.set_camera_position((-2.2, -4.0, 2.8), (0, 0.5, 1))
viewer.fit_scene()
viewer.show()
