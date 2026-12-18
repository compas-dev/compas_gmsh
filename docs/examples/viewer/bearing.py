"""Inspect the exterior bearing facets on a STEP solid and their owning cells."""

from _meshes import add_bearing_volume
from _meshes import load_example
from compas_desktop import SceneDocument
from compas_desktop import Viewer
from compas_desktop import ViewerConfig
from compas_desktop import ViewportConfig

from compas.scene import Scene

result, inputs = load_example("bearing")
scene = Scene("Bearing on a STEP solid")
add_bearing_volume(scene, result, inputs["box"], inputs["footprint"])

Viewer(SceneDocument(scene), config=ViewerConfig(viewport=ViewportConfig(show_grid=False))).show()
