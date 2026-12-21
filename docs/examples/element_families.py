"""Compare Gmsh element families and a hexagonal tiling on two geometries."""

from math import ceil
from math import isclose
from math import sqrt
from typing import Literal

from shapely.geometry import Polygon as PlanarPolygon
from shapely.geometry.polygon import orient

from compas.datastructures import Mesh
from compas.geometry import Box
from compas.geometry import Frame
from compas.geometry import Line
from compas.geometry import Point
from compas.geometry import Polygon
from compas_gmsh import MeshingSession
from compas_gmsh import MeshResult
from compas_gmsh import MeshSizing
from compas_gmsh import SurfaceFamily
from compas_gmsh import mesh_surface

# ----------------------------------------------------------------------------
# Meshing helpers
# ----------------------------------------------------------------------------


def _hexagonal_plate(outline: Polygon, side: float) -> tuple[Mesh, list[int]]:
    """Clip a regular honeycomb to the XY plate and keep the clipped face keys."""
    domain = PlanarPolygon([(point.x, point.y) for point in outline.points])
    xmin, ymin, xmax, ymax = domain.bounds
    dx, dy = side / 2, sqrt(3) * side / 2
    # Integer offsets make neighboring hexagons share exactly the same corners.
    corners = ((2, 0), (1, 1), (-1, 1), (-2, 0), (-1, -1), (1, -1))
    polygons: list[list[tuple[float, float, float]]] = []
    boundary: list[int] = []
    for column in range(ceil((xmax - xmin) / (3 * dx)) + 1):
        for row in range(-1, ceil((ymax - ymin) / (2 * dy)) + 1):
            cx, cy = 3 * column, 2 * row + column % 2
            hexagon = PlanarPolygon([(xmin + (cx + x) * dx, ymin + (cy + y) * dy) for x, y in corners])
            cell = domain.intersection(hexagon)
            if isinstance(cell, PlanarPolygon) and cell.area > 0:
                if not cell.equals(hexagon):
                    boundary.append(len(polygons))
                polygons.append([(x, y, 0.0) for x, y in orient(cell).exterior.coords[:-1]])

    mesh = Mesh.from_polygons(polygons, precision=12)
    return mesh, boundary


def mesh_box(box: Box, family: Literal["tet", "hex"]) -> MeshResult:
    """Mesh the box with unstructured tetrahedra or structured hexes."""
    with MeshingSession() as session:
        session.add(box)
        return session.mesh_volume(size=0.35, family=family, method="transfinite" if family == "hex" else None)


def mesh_layers(box: Box, family: Literal["hex", "prism", "mixed"]) -> MeshResult:
    """Sweep the box base and, for the mixed case, connect it to an unstructured region."""
    with MeshingSession() as session:
        model = session.model
        x, y, z = box.corner(0)
        base = model.occ.add_rectangle(x, y, z, box.xsize, box.ysize)
        layers = 2 if family == "mixed" else 4
        height = box.zsize * layers / 4
        interface, *_ = model.occ.extrude([(2, base)], 0, 0, height, numElements=[layers], recombine=True)
        if family == "mixed":
            model.occ.extrude([interface], 0, 0, box.zsize - height)

        model.occ.synchronize()
        if family != "prism":
            for _, edge in model.get_boundary([(2, base)], oriented=False):
                model.mesh.set_transfinite_curve(edge, 5)
            model.mesh.set_transfinite_surface(base)
            model.mesh.set_recombine(2, base)
        if family == "mixed":
            model.add_physical_group(2, [interface[1]], name="interface")
        result = session.mesh_volume(size=0.35, family=family)

    if family == "mixed":
        sides = result.face_owners("interface")
        assert len(sides) == 2 * len({side.facet for side in sides})
    return result


# ----------------------------------------------------------------------------
# Surface setup
# ----------------------------------------------------------------------------

plate = Polygon.from_rectangle([0, 0, 0], 1.5, 1)
pressure = Polygon([[0.65, 0.27, 0], [1.28, 0.35, 0], [1.15, 0.76, 0]])
line_support = Line([0.15, 0.12, 0], [0.88, 0.12, 0])
point_load = Point(0.42, 0.68, 0)
constraints = {"pressure": pressure, "line_support": line_support, "point_load": point_load}

surface_cases: tuple[tuple[str, SurfaceFamily, Literal["subdivide"] | None], ...] = (
    ("Triangles", "triangle", None),
    ("Quads · recombined", "quad", None),
    ("Quads · subdivided", "quad", "subdivide"),
    ("Triangles + quads", "mixed", None),
)
sizing = MeshSizing(background_size=0.2)

# ----------------------------------------------------------------------------
# Surface processing
# ----------------------------------------------------------------------------

surfaces = {label: mesh_surface(plate, sizing=sizing, constraints=constraints, family=family, method=method) for label, family, method in surface_cases}
hexagons, clipped_cells = _hexagonal_plate(plate, side=0.11)

# ----------------------------------------------------------------------------
# Tiling checks
# ----------------------------------------------------------------------------

assert hexagons.is_valid() and hexagons.is_manifold()
assert isclose(hexagons.area, plate.area)
assert {len(hexagons.face_vertices(face)) for face in set(hexagons.faces()) - set(clipped_cells)} == {6}

# ----------------------------------------------------------------------------
# Solid setup
# ----------------------------------------------------------------------------

box = Box(1.5, 1, 1, frame=Frame([0.75, 0.5, 0.5]))

# ----------------------------------------------------------------------------
# Solid processing
# ----------------------------------------------------------------------------

solids = {
    "Tetrahedra": mesh_box(box, "tet"),
    "Structured hexahedra": mesh_box(box, "hex"),
    "Swept hexahedra": mesh_layers(box, "hex"),
    "Prisms · swept": mesh_layers(box, "prism"),
    "Hexahedra + pyramids + tetrahedra": mesh_layers(box, "mixed"),
}

# ----------------------------------------------------------------------------
# Element family checks
# ----------------------------------------------------------------------------

assert {block.element_type for block in surfaces["Triangles + quads"].element_blocks if block.dimension == 2} == {2, 3}
assert {block.element_type for block in solids["Hexahedra + pyramids + tetrahedra"].element_blocks if block.dimension == 3} == {4, 5, 7}

# ----------------------------------------------------------------------------
# Results
# ----------------------------------------------------------------------------

for label, result in (surfaces | solids).items():
    counts = ", ".join(f"{len(block.tags)} × {block.name}" for block in result.element_blocks if block.dimension == result.dimension)
    print(label, counts, sep="  ")
print(f"Hexagonal tiling  {hexagons.number_of_faces() - len(clipped_cells)} regular hexagons, {len(clipped_cells)} clipped boundary cells")
