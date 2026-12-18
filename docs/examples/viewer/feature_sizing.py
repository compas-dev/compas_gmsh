"""Inspect feature-based refinement on a cylindrical solid."""

from _meshes import add_bearing_volume
from _meshes import load_example
from compas_desktop import SceneDocument
from compas_desktop import Viewer
from compas_desktop import ViewerConfig
from compas_desktop import ViewportConfig

from compas.scene import Scene

result, inputs = load_example("feature_sizing")
scene = Scene("Feature-based mesh sizing")
add_bearing_volume(scene, result, inputs["cylinder"], inputs["footprint"])

Viewer(SceneDocument(scene), config=ViewerConfig(viewport=ViewportConfig(show_grid=False))).show()
