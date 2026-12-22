"""Inspect a plate's load and support sets in COMPAS Desktop."""

from argparse import ArgumentParser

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
from compas.geometry import Translation
from compas.scene import Scene
from compas_gmsh import mesh_surface

# ----------------------------------------------------------------------------
# Setup
# ----------------------------------------------------------------------------

parser = ArgumentParser(description=__doc__)
parser.add_argument("--family", choices=("triangle", "quad", "mixed"), default="triangle")
options = parser.parse_args()

plate = Polygon.from_rectangle([0, 0, 0], 8, 6)
opening = Polygon.from_rectangle([1, 1, 0], 1, 1)
footprint = Polygon.from_rectangle([4, 2, 0], 2, 2)
point_load = Point(3.5, 4, 0)
line_support = Line([3, 3, 0], [7, 3, 0])

# ----------------------------------------------------------------------------
# Processing
# ----------------------------------------------------------------------------

result = mesh_surface(
    plate,
    size=0.35,
    family=options.family,
    holes=[opening],
    constraints={
        "point_load": point_load,
        "line_support": line_support,
        "pressure": footprint,
    },
)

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

scene = Scene("Constrained plate")
source = scene.add_group("Source geometry", transformation=Translation.from_vector([-offset, 0, 0]))
scene.add(plate, parent=source, name="Plate boundary", color="83BDB8", show_fill=False, boundarywidth=2)
scene.add(opening, parent=source, name="Opening", color="83BDB8", show_fill=False, boundarywidth=2)
scene.add(footprint, parent=source, name="Pressure footprint", color="F3AC59", boundarywidth=2)
scene.add(line_support, parent=source, name="Line support", color="165CC7", linewidth=2.5)
scene.add(point_load, parent=source, name="Point load", color="C82F51", pointsize=12)

scene.add(mesh, name="Plate mesh", facecolor=face_colors, edgecolor=edge_colors, edgewidth=1.5, show_edges=True, show_vertices=False)
scene.add(load_marker, name="Point load", color="C82F51", pointsize=12)

config = ViewerConfig(viewport=ViewportConfig(initial_view=View.TOP, initial_render_mode=RenderMode.FLAT, show_grid=False))
Viewer(SceneDocument(scene), config=config).show()
