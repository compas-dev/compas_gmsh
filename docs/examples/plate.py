"""Mesh a plate with an opening and named load and support domains."""

from compas.geometry import Line
from compas.geometry import Point
from compas.geometry import Polygon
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
print(mesh.number_of_vertices(), mesh.number_of_faces())
for name, group in result.sets.items():
    print(name, len(group.nodes))
