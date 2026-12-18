"""Inspect a plate's load and support sets in COMPAS Desktop."""

from _meshes import add_constrained_shell
from _meshes import add_source_group
from _meshes import load_example
from compas_desktop import RenderMode
from compas_desktop import SceneDocument
from compas_desktop import View
from compas_desktop import Viewer
from compas_desktop import ViewerConfig
from compas_desktop import ViewportConfig

from compas.scene import Scene

result, inputs = load_example("plate")
scene = Scene("Constrained plate")
source = add_source_group(scene, result)
scene.add(inputs["plate"], parent=source, name="Plate boundary", color="83BDB8", show_fill=False, boundary_width=2)
scene.add(inputs["opening"], parent=source, name="Opening", color="83BDB8", show_fill=False, boundary_width=2)
scene.add(inputs["footprint"], parent=source, name="Pressure footprint", color="F3AC59", boundary_width=2)
scene.add(inputs["line_support"], parent=source, name="Line support", color="165CC7", stroke_width=2.5)
scene.add(inputs["point_load"], parent=source, name="Point load", color="C82F51", point_size=12)
add_constrained_shell(scene, result, "Plate mesh")

config = ViewerConfig(viewport=ViewportConfig(initial_view=View.TOP, initial_render_mode=RenderMode.FLAT, show_grid=False))
Viewer(SceneDocument(scene), config=config).show()
