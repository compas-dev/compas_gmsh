"""Mesh a plate with an opening and named load and support domains."""

from argparse import ArgumentParser

from compas.geometry import Line
from compas.geometry import Point
from compas.geometry import Polygon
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
# Results
# ----------------------------------------------------------------------------

mesh = result.to_mesh()
print(mesh.number_of_vertices(), mesh.number_of_faces())
for name, group in result.sets.items():
    print(name, len(group.nodes))
