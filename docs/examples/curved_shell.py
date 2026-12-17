"""Mesh a cylindrical shell with conforming point, curve, and patch domains."""

from math import pi

from compas_gmsh import MeshingSession


def cylindrical_face(session: MeshingSession, angle: float) -> tuple[int, int]:
    """Create the lateral OCC face of a cylinder sector."""
    model = session.model
    volume = model.occ.add_cylinder(0, 0, 0, 0, 0, 2, 1, angle=angle)
    model.occ.synchronize()
    faces = model.get_boundary([(3, volume)], oriented=False)
    (lateral,) = [face for face in faces if model.get_type(*face) == "Cylinder"]
    model.occ.remove([(3, volume)])
    model.occ.remove([face for face in faces if face != lateral], recursive=True)
    return lateral


with MeshingSession("curved shell") as session:
    shell = cylindrical_face(session, pi)
    patch = cylindrical_face(session, pi / 3)
    occ = session.model.occ
    arc = (1, occ.add_circle(0, 0, 1, 1, angle1=0.1, angle2=2.9))
    point = (0, occ.add_point(0, 1, 1))
    session.imprint([shell], {"point_load": [point], "line_support": [arc], "pressure": [patch]})
    result = session.mesh_surface(size=0.25)

for name, group in result.sets.items():
    print(name, len(group.nodes))
