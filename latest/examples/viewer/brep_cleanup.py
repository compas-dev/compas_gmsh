"""Inspect the mesh of an imported BRep after the Gmsh runtime has closed."""

from _meshes import add_bearing_volume
from _meshes import load_example
from compas_desktop import SceneDocument
from compas_desktop import Viewer
from compas_desktop import ViewerConfig
from compas_desktop import ViewportConfig

from compas.scene import Scene

result, inputs = load_example("brep_cleanup")
scene = Scene("Imported BRep")
add_bearing_volume(scene, result, inputs["brep"], inputs["footprint"])

Viewer(SceneDocument(scene), config=ViewerConfig(viewport=ViewportConfig(show_grid=False))).show()
