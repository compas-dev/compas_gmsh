"""Generate a planar mesh and convert it to a COMPAS mesh."""

from compas.geometry import Polygon
from compas_gmsh import mesh_surface

plate = Polygon.from_rectangle([0.0, 0.0, 0.0], 1.0, 1.0)
result = mesh_surface(plate, size=0.2)
mesh = result.to_mesh()
print(mesh.number_of_vertices(), mesh.number_of_faces())
