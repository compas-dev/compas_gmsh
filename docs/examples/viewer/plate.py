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
# Viewing
# ----------------------------------------------------------------------------

scene = Scene("Constrained plate")
x = result.nodes[:, 0]
offset = 1.3 * float(x.max() - x.min())
source = scene.add_group("Source geometry", transformation=Translation.from_vector([-offset, 0, 0]))
scene.add(plate, parent=source, name="Plate boundary", color="83BDB8", show_fill=False, boundary_width=2)
scene.add(opening, parent=source, name="Opening", color="83BDB8", show_fill=False, boundary_width=2)
scene.add(footprint, parent=source, name="Pressure footprint", color="F3AC59", boundary_width=2)
scene.add(line_support, parent=source, name="Line support", color="165CC7", stroke_width=2.5)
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
scene.add(result.to_mesh(), name="Plate mesh", face_color=face_colors, edge_color=edge_colors, edge_width=1.5, show_edges=True, show_vertices=False)
scene.add(Point(x, y, z), name="Point load", color="C82F51", point_size=12)

config = ViewerConfig(viewport=ViewportConfig(initial_view=View.TOP, initial_render_mode=RenderMode.FLAT, show_grid=False))
Viewer(SceneDocument(scene), config=config).show()
