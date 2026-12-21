"""Headless smoke test for an installed distribution."""

from compas.geometry import Point
from compas.geometry import Polygon
from compas_gmsh import FacetOwner
from compas_gmsh import FacetSide
from compas_gmsh import MeshingSession
from compas_gmsh import MeshSizing
from compas_gmsh import mesh_surface

plate = Polygon.from_rectangle([0.0, 0.0, 0.0], 1.0, 1.0)
surface = mesh_surface(plate, sizing=MeshSizing(0.25, local_sizes={"load": 0.1}), constraints={"load": Point(0.5, 0.5, 0.0)})
assert surface.to_mesh().number_of_faces() > 0
assert len(surface.sets["load"].nodes) == 1
assert surface.quality is not None and surface.quality.passed

with MeshingSession("installed-wheel") as session:
    box = session.model.occ.add_box(0.0, 0.0, 0.0, 1.0, 1.0, 1.0)
    footprint = Polygon.from_rectangle([0.25, 0.25, 1.0], 0.5, 0.5)
    patch = session.add_polygon(footprint)
    session.imprint([(3, box)], {"bearing": [(2, patch)]})
    volume = session.mesh_volume(size=0.5)

assert any(block.dimension == 3 and block.connectivity.shape[1] == 4 for block in volume.element_blocks)
owners = volume.face_owners("bearing")
assert owners and isinstance(owners[0], FacetOwner)
assert FacetSide is FacetOwner
assert volume.facet_sides("bearing") == owners
