"""Inspect the layers of a swept hexahedral or prismatic mesh."""

from _meshes import add_bearing_volume
from _meshes import load_example
from compas_desktop import SceneDocument
from compas_desktop import Viewer
from compas_desktop import ViewerConfig
from compas_desktop import ViewportConfig

from compas.scene import Scene

result, inputs = load_example("layered_solid")
(cells,) = [block for block in result.element_blocks if block.dimension == 3]
scene = Scene(f"Layered solid · {cells.name}")
add_bearing_volume(scene, result, inputs["box"], inputs["footprint"])

Viewer(SceneDocument(scene), config=ViewerConfig(viewport=ViewportConfig(show_grid=False))).show()
