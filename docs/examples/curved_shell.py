"""Mesh a cylindrical shell with conforming point, curve, and patch domains."""

from argparse import ArgumentParser
from math import pi

from compas.geometry import Arc
from compas.geometry import Frame
from compas.geometry import Point
from compas_gmsh import MeshingSession

# ----------------------------------------------------------------------------
# Geometry helper
# ----------------------------------------------------------------------------


def cylindrical_face(session: MeshingSession, profile: Arc, height: float) -> tuple[int, int]:
    """Create the lateral OCC face for a sector starting at the positive X axis."""
    model = session.model
    x, y, z = profile.center
    volume = model.occ.add_cylinder(x, y, z, 0, 0, height, profile.radius, angle=profile.end_angle)
    model.occ.synchronize()
    faces = model.get_boundary([(3, volume)], oriented=False)
    (lateral,) = [face for face in faces if model.get_type(*face) == "Cylinder"]
    model.occ.remove([(3, volume)])
    model.occ.remove([face for face in faces if face != lateral], recursive=True)
    return lateral


# ----------------------------------------------------------------------------
# Setup
# ----------------------------------------------------------------------------

parser = ArgumentParser(description=__doc__)
parser.add_argument("--family", choices=("triangle", "quad", "mixed"), default="triangle")
options = parser.parse_args()

radius, height = 1.0, 2.0
shell_profile = Arc(radius, 0, pi)
pressure_profile = Arc(radius, 0, pi / 3)
line_support = Arc(radius, 0.1, 2.9, frame=Frame([0, 0, height / 2]))
point_load = Point(0, radius, height / 2)

# ----------------------------------------------------------------------------
# Processing
# ----------------------------------------------------------------------------

with MeshingSession("curved shell") as session:
    shell = cylindrical_face(session, shell_profile, height)
    patch = cylindrical_face(session, pressure_profile, height)
    session.imprint([shell], {"point_load": point_load, "line_support": line_support, "pressure": [patch]})
    result = session.mesh_surface(size=0.25, family=options.family, method="subdivide" if options.family == "quad" else None)

# ----------------------------------------------------------------------------
# Results
# ----------------------------------------------------------------------------

for name, group in result.sets.items():
    print(name, len(group.nodes))
