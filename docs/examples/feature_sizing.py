"""Refine a solid at creases, curved surfaces, and a named bearing patch."""

from compas.geometry import Cylinder
from compas.geometry import Frame
from compas.geometry import Polygon
from compas_gmsh import MeshingSession
from compas_gmsh import MeshSizing

cylinder = Cylinder(radius=2, height=2, frame=Frame([0, 0, 1]))
with MeshingSession("bearing cylinder") as session:
    base = cylinder.start
    axis = cylinder.end - base
    volume = (3, session.model.occ.add_cylinder(base.x, base.y, base.z, axis.x, axis.y, axis.z, cylinder.radius))
    footprint = Polygon.from_rectangle([-0.5, -0.5, 2], 1, 1)
    patch = (2, session.add_polygon(footprint))
    session.imprint([volume], {"bearing": [patch]})

    sizing = MeshSizing(
        background_size=0.75,
        minimum_size=0.02,
        crease_size=0.08,
        elements_per_circle=24,
        local_sizes={"bearing": 0.2},
        transition_distance=0.8,
    )
    result = session.mesh_volume(sizing=sizing)

print(len(result.facet_sides("bearing")), "bearing facets")
assert result.quality is not None
for measurements in result.quality.blocks:
    block = result.element_blocks[measurements.block_index]
    print(block.name, len(block.tags), "elements, minimum shape score", float(measurements.shape.min()))
