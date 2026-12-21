"""Refine a solid at creases, curved surfaces, and a named bearing patch."""

from compas.geometry import Cylinder
from compas.geometry import Frame
from compas.geometry import Polygon
from compas_gmsh import MeshingSession
from compas_gmsh import MeshSizing

# ----------------------------------------------------------------------------
# Setup
# ----------------------------------------------------------------------------

cylinder = Cylinder(radius=2, height=2, frame=Frame([0, 0, 1]))
footprint = Polygon.from_rectangle([-0.5, -0.5, 2], 1, 1)

# ----------------------------------------------------------------------------
# Processing
# ----------------------------------------------------------------------------

with MeshingSession("bearing cylinder") as session:
    session.imprint(cylinder, {"bearing": footprint})

    sizing = MeshSizing(
        background_size=0.75,
        minimum_size=0.02,
        crease_size=0.08,
        elements_per_circle=24,
        local_sizes={"bearing": 0.2},
        transition_distance=0.8,
    )
    result = session.mesh_volume(sizing=sizing)

# ----------------------------------------------------------------------------
# Checks and results
# ----------------------------------------------------------------------------

print(len(result.face_owners("bearing")), "bearing facets")
assert result.quality is not None
for measurements in result.quality.blocks:
    block = result.element_blocks[measurements.block_index]
    print(block.name, len(block.tags), "elements, minimum shape score", float(measurements.shape.min()))
