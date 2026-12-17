"""Inspect a plate's load and support sets in COMPAS Desktop."""

from compas_desktop import RenderMode
from compas_desktop import SceneDocument
from compas_desktop import View
from compas_desktop import Viewer
from compas_desktop import ViewerConfig
from compas_desktop import ViewportConfig

from compas.colors import ColorDict
from compas.geometry import Line
from compas.geometry import Point
from compas.geometry import Polygon
from compas.scene import Scene
from compas_gmsh import mesh_surface

plate = Polygon.from_rectangle([0, 0, 0], 8, 6)
opening = Polygon.from_rectangle([1, 1, 0], 1, 1)
footprint = Polygon.from_rectangle([4, 2, 0], 2, 2)
result = mesh_surface(
    plate,
    size=0.4,
    holes=[opening],
    constraints={
        "point_load": Point(3.5, 4, 0),
        "line_support": Line([3, 3, 0], [7, 3, 0]),
        "pressure": footprint,
    },
)
mesh = result.to_mesh()

# This plate has one triangular face block. Its rows give the COMPAS face keys.
(pressure_faces,) = result.sets["pressure"].elements.values()
face_colors = ColorDict(default="CBD5E1")
for face in pressure_faces:
    face_colors[int(face)] = "F3AC59"

edge_colors = ColorDict(default="627082")
for block, rows in result.sets["line_support"].elements.items():
    for first, second in result.element_blocks[block].connectivity[rows]:
        u, v = int(first), int(second)
        edge_colors[u, v] = "165CC7"
        edge_colors[v, u] = "165CC7"

(load_node,) = result.sets["point_load"].nodes
x, y, z = result.nodes[load_node]

scene = Scene("Constrained plate")
scene.add(mesh, name="Plate mesh", face_color=face_colors, edge_color=edge_colors, edge_width=1.5, show_edges=True, show_vertices=False)
scene.add(Point(x, y, z), name="Point load", color="C82F51", point_size=12)

config = ViewerConfig(viewport=ViewportConfig(initial_view=View.TOP, initial_render_mode=RenderMode.FLAT, show_grid=False))
Viewer(SceneDocument(scene), config=config).show()
