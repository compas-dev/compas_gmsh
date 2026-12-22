"""Compare Gmsh element families and a hexagonal tiling side by side."""

from math import ceil
from math import isclose
from math import pi
from math import sqrt
from typing import Literal

from compas_desktop import SceneDocument
from compas_desktop import Viewer
from compas_desktop import ViewerConfig
from compas_desktop import ViewportConfig
from compas_desktop import WindowConfig
from shapely.geometry import Polygon as PlanarPolygon
from shapely.geometry.polygon import orient

from compas.colors import ColorDict
from compas.datastructures import Mesh
from compas.datastructures import VolMesh
from compas.geometry import Box
from compas.geometry import Frame
from compas.geometry import Line
from compas.geometry import Point
from compas.geometry import Polygon
from compas.geometry import Rotation
from compas.geometry import Translation
from compas.scene import Scene
from compas.scene import TextAnnotation
from compas.tolerance import TOL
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
# Display geometry helpers
# ----------------------------------------------------------------------------


def prepare_constrained_plate(result: MeshResult, *, triangle_color: str | None = None) -> tuple[Mesh, ColorDict, ColorDict, Point]:
    """Build the surface mesh, set colors, and point load marker."""
    mesh = result.to_mesh()
    face_colors = ColorDict(default="CBD5E1")
    if triangle_color is not None:
        for face in mesh.faces():
            if len(mesh.face_vertices(face)) == 3:
                face_colors[face] = triangle_color
    for face in mesh.faces_where(sets="pressure"):
        face_colors[face] = "F3AC59"

    edge_colors = ColorDict(default="627082")
    for u, v in mesh.edges_where(sets="line_support"):
        edge_colors[u, v] = "165CC7"
        edge_colors[v, u] = "165CC7"

    (load_node,) = mesh.vertices_where(sets="point_load")
    return mesh, face_colors, edge_colors, mesh.vertex_point(load_node)


CELL_COLORS = {4: "8BA8CB", 5: "7ABEB8", 6: "BAAAD7", 7: "F1A958"}


def prepare_volume_section(result: MeshResult, midplane: float) -> tuple[VolMesh, list[int], list[tuple[int, int]], ColorDict]:
    """Select the exposed faces and edges of a centroid-based half section."""
    volume = result.to_volmesh()
    kept = {cell for cell in volume.cells() if volume.cell_centroid(cell).y > midplane + TOL.absolute}
    cell_colors = [CELL_COLORS[block.element_type] for block in result.blocks(3) for _ in block.tags]
    face_colors = ColorDict()
    boundary = []
    for cell in sorted(kept):
        for face in volume.cell_faces(cell):
            if volume.halfface_opposite_cell(face) not in kept:
                boundary.append(face)
                face_colors[face] = cell_colors[cell]

    edges = [edge for face in boundary for edge in volume.halfface_halfedges(face)]
    return volume, boundary, edges, face_colors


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

assert {block.element_type for block in surfaces["Triangles + quads"].blocks(2)} == {2, 3}
assert {block.element_type for block in solids["Hexahedra + pyramids + tetrahedra"].blocks(3)} == {4, 5, 7}

# ----------------------------------------------------------------------------
# Prepare display geometry
# ----------------------------------------------------------------------------

plate_displays = {}
for label, result in surfaces.items():
    triangle_color = "82C8E7" if label == "Triangles + quads" else None
    plate_displays[label] = prepare_constrained_plate(result, triangle_color=triangle_color)

volume_displays = {label: prepare_volume_section(result, box.frame.point.y) for label, result in solids.items()}

hex_colors = ColorDict(default="83BDB8")
for face in clipped_cells:
    hex_colors[face] = "CBD5E1"

plate_rotation = Rotation.from_axis_and_angle([1, 0, 0], pi / 2)
plate_base, spacing = 2.1, 2.05
hex_x = (1 + len(plate_displays)) * spacing

# ----------------------------------------------------------------------------
# Viewing
# ----------------------------------------------------------------------------


def add_label(scene: Scene, title: str, anchor: tuple[float, float, float]) -> None:
    """Center a label over a panel and scale it with the geometry."""
    scene.add_annotation(TextAnnotation(title, anchor, height=0.19, height_mode="world", horizontal_alignment="center"), color=None)


scene = Scene("Meshing element families")
surface_row = scene.add_group("Surface meshes")
volume_row = scene.add_group("Volume meshes")

source = scene.add_group("Source plate", parent=surface_row, transformation=Translation.from_vector([0, 0, plate_base]) * plate_rotation)
scene.add(plate, parent=source, name="Plate boundary", color="83BDB8", show_fill=False, boundarywidth=2)
scene.add(pressure, parent=source, name="Pressure footprint", color="F3AC59")
scene.add(line_support, parent=source, name="Line support", color="165CC7", linewidth=2.5)
scene.add(point_load, parent=source, name="Point load", color="C82F51", pointsize=12)
add_label(scene, "Source plate", (0.75, 0, 3.28))

for column, (label, (mesh, face_colors, edge_colors, load_marker)) in enumerate(plate_displays.items(), start=1):
    x = column * spacing
    panel = scene.add_group(label, parent=surface_row, transformation=Translation.from_vector([x, 0, plate_base]) * plate_rotation)
    scene.add(mesh, parent=panel, name=label, facecolor=face_colors, edgecolor=edge_colors, edgewidth=1.5, show_edges=True, show_vertices=False)
    scene.add(load_marker, parent=panel, name="Point load", color="C82F51", pointsize=12)
    add_label(scene, label, (x + 0.75, 0, 3.28))

scene.add(
    hexagons,
    parent=surface_row,
    name="Hexagonal tiling with clipped boundary cells",
    transformation=Translation.from_vector([hex_x, 0, plate_base]) * plate_rotation,
    facecolor=hex_colors,
    edgecolor="405267",
    edgewidth=1.5,
    show_edges=True,
    show_vertices=False,
)
add_label(scene, "Hexagonal tiling", (hex_x + 0.75, 0, 3.28))

scene.add(box, parent=volume_row, name="Source solid", color="83BDB8", show_edges=True, edgecolor="3B7772", edgewidth=1.5)
add_label(scene, "Source solid", (0.75, 0.5, 1.42))
for column, (label, (volume, boundary, edges, face_colors)) in enumerate(volume_displays.items(), start=1):
    x = column * spacing
    panel = scene.add_group(label, parent=volume_row, transformation=Translation.from_vector([x, 0, 0]))
    scene.add(
        volume,
        parent=panel,
        name=label,
        facekeys=boundary,
        edgekeys=edges,
        show_faces=True,
        show_cells=False,
        facecolor=face_colors,
        edgecolor="405267",
        edgewidth=1.2,
    )
    add_label(scene, "Mixed · pyramids" if label == "Hexahedra + pyramids + tetrahedra" else label, (x + 0.75, 0.5, 1.42))

config = ViewerConfig(window=WindowConfig(width=1450, height=720), viewport=ViewportConfig(show_grid=False))
viewer = Viewer(SceneDocument(scene), config=config)
viewer.set_camera_position((7.65, -11.5, 6.25), (5.875, 0.35, 1.66))
viewer.show()
