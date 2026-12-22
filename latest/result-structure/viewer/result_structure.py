"""Illustrate the structure of a surface or volume MeshResult in COMPAS Desktop."""

from argparse import ArgumentParser
from math import radians

from compas_desktop import RenderMode
from compas_desktop import SceneDocument
from compas_desktop import View
from compas_desktop import Viewer
from compas_desktop import ViewerConfig
from compas_desktop import ViewportConfig
from compas_desktop import WindowConfig

from compas.colors import ColorDict
from compas.geometry import Box
from compas.geometry import Frame
from compas.geometry import Line
from compas.geometry import Point
from compas.geometry import Polygon
from compas.geometry import Rotation
from compas.geometry import Translation
from compas.scene import ArrowAnnotation
from compas.scene import Scene
from compas.scene import TextAnnotation
from compas_gmsh import MeshingSession
from compas_gmsh import MeshSizing
from compas_gmsh import mesh_surface

# ----------------------------------------------------------------------------
# Setup
# ----------------------------------------------------------------------------

parser = ArgumentParser(description=__doc__)
parser.add_argument("--view", choices=("surface", "volume"), default="surface")
options = parser.parse_args()

INK = "24334A"
MUTED = "526780"
EDGE = "70859C"
BLUE = "B9D7F0"
GREY = "E7EDF4"
AMBER = "F4BA64"
OCHRE = "8C480E"
TEAL = "00766F"
PINK = "AF2850"


def add_label(scene: Scene, text: str, x: float, y: float, *, height: float = 0.1, color: str = INK) -> None:
    """Anchor a screen-facing label to a point on the diagram."""
    scene.add_annotation(
        TextAnnotation(text, (x, y, 0), height=height, height_mode="world", horizontal_alignment="center", vertical_alignment="center"),
        color=color,
    )


# ----------------------------------------------------------------------------
# Surface result
# ----------------------------------------------------------------------------

if options.view == "surface":
    corners = [[0, 0, 0], [1.8, 0, 0], [1.8, 1.2, 0], [0, 1.2, 0]]
    constraints = {
        "pressure": Polygon(corners[:3]),
        "support": Line(corners[0], corners[3]),
        "load": Point(*corners[3]),
    }
    sizing = MeshSizing(background_size=3, minimum_size=3, elements_per_circle=0)
    result = mesh_surface(Polygon(corners), family="triangle", sizing=sizing, constraints=constraints)

    # The named patch selects one row of the triangular block.
    ((block_index, rows),) = result.sets["pressure"].elements.items()
    (pressure_row,) = rows
    (triangles,) = result.blocks(2)
    assert result.element_blocks[block_index] is triangles
    assert len(result.vertices()) == 4 and len(triangles.connectivity) == 2

    # Prepare display geometry

    mesh = result.to_mesh()
    assert list(mesh.faces_where(sets="pressure")) == [pressure_row]

    node_markers = []
    for index, (x, y, z) in enumerate(result.vertices()):
        marker = Point(x, y, z + 0.01)
        anchor = (x + (0.12 if x == 0 else -0.12), y + (0.15 if y == 0 else -0.15))
        node_markers.append((index, marker, anchor))
    row_centers = result.vertices()[triangles.connectivity].mean(axis=1)
    indices = triangles.connectivity[pressure_row].tolist()

    colors = ColorDict(default=GREY)
    for face in mesh.faces_where(sets="pressure"):
        colors[face] = AMBER
    supports = [mesh.edge_line(edge) for edge in mesh.edges_where(sets="support")]

    spacing = 2.45
    load_markers = [mesh.vertex_point(node) + [2 * spacing, 0, 0.02] for node in mesh.vertices_where(sets="load")]

    # Assemble the scene

    scene = Scene("Surface result structure")
    for column, title in enumerate(("Shared node table", "Element blocks", "Named sets on Mesh")):
        add_label(scene, title, spacing * column + 0.9, 1.58, height=0.15)

    # All connectivity points into this table.
    scene.add(mesh, name="Node coordinates", show_vertices=False, facecolor=GREY, edgecolor=EDGE, edgewidth=1.5)
    for index, marker, (x, y) in node_markers:
        scene.add(marker, name=f"Node {index}", color=INK, pointsize=10)
        add_label(scene, str(index), x, y, height=0.12)
    add_label(scene, "vertices()[i] gives XYZ", 0.9, -0.23, color=MUTED)
    add_label(scene, "node_tags[i] gives the Gmsh tag", 0.9, -0.41, color=MUTED)

    # The example has a single surface block with two rows.
    transform = Translation.from_vector([spacing, 0, 0])
    scene.add(mesh, name="Triangle block", transformation=transform, show_vertices=False, facecolor=BLUE, edgecolor=EDGE, edgewidth=1.5)
    for row, (x, y, _) in enumerate(row_centers):
        add_label(scene, f"row {row}", spacing + x, y)
    add_label(scene, f"blocks(2) selects block {block_index}", spacing + 0.9, -0.23, color=MUTED)
    add_label(scene, f"row {pressure_row} uses nodes {indices}", spacing + 0.9, -0.41, color=MUTED)

    # COMPAS queries select the exported vertices, edges, and faces by name.
    transform = Translation.from_vector([2 * spacing, 0, 0])
    scene.add(mesh, name="Pressure faces", transformation=transform, show_vertices=False, facecolor=colors, edgecolor=EDGE, edgewidth=1.5)
    overlay = Translation.from_vector([2 * spacing, 0, 0.01])
    for support in supports:
        scene.add(support, name="Support edge", transformation=overlay, color=TEAL, linewidth=4)
    for marker in load_markers:
        scene.add(marker, name="Load vertex", color=PINK, pointsize=13)
    add_label(scene, "load", 2 * spacing + 0.21, 1.04, color=PINK)
    add_label(scene, "support", 2 * spacing + 0.28, 0.47, color=TEAL)
    add_label(scene, "pressure", 2 * spacing + 1.21, 0.4, color=OCHRE)
    add_label(scene, 'faces_where(sets="pressure")', 2 * spacing + 0.9, -0.23, color=MUTED)
    add_label(scene, "returns matching face keys", 2 * spacing + 0.9, -0.41, color=MUTED)

# ----------------------------------------------------------------------------
# Volume result
# ----------------------------------------------------------------------------

else:
    left = Box(1, frame=Frame([-0.5, 0, 0], [1, 0, 0], [0, 1, 0]))
    right = Box(1, frame=Frame([0.5, 0, 0], [1, 0, 0], [0, 1, 0]))
    interface = Polygon([[0, -0.5, -0.5], [0, 0.5, -0.5], [0, 0.5, 0.5], [0, -0.5, 0.5]])
    sizing = MeshSizing(background_size=1, minimum_size=1, elements_per_circle=0, crease_angle=None)
    with MeshingSession() as session:
        _ = session.imprint([left, right], {"interface": interface})
        result = session.mesh_volume(sizing=sizing, family="hex", method="transfinite")

    owners = result.face_owners("interface")
    assert len(owners) == 2
    assert owners[0].facet == owners[1].facet
    assert set(owners[0].nodes) == set(owners[1].nodes)

    # Prepare display geometry

    volume = result.to_volmesh()
    assert volume.number_of_cells() == 2
    (face,) = volume.faces_where(sets="interface")
    first = volume.halfface_cell(face)
    opposite = volume.halfface_opposite_cell(face)

    rotation = Rotation.from_axis_and_angle([1, 0, 0], radians(49)) * Rotation.from_axis_and_angle([0, 0, 1], radians(-34))
    center = 3.18

    # Separate the cells and prepare each FacetOwner's outward normal arrow.
    owner_displays = []
    for owner in owners:
        _, row = owner.cell
        centroid = volume.cell_centroid(row)
        label_x = center + (-0.85 if centroid.x < 0 else 0.85)
        projected = centroid.transformed(rotation)
        transform = Translation.from_vector([label_x - projected.x, -projected.y, -projected.z]) * rotation
        polygon = Polygon(result.vertices()[list(owner.nodes)].tolist())
        edges = volume.cell_edges(row)
        start = polygon.centroid
        end = start + polygon.normal * 0.32
        arrow = ArrowAnnotation(start.transformed(transform), end.transformed(transform))
        owner_displays.append((owner, polygon, edges, transform, arrow, label_x))

    # Assemble the scene

    scene = Scene("Volume result structure")

    # The joined cells have one geometric face in the interface set.
    scene.add(
        volume,
        name="Shared interface face",
        transformation=rotation,
        show_cells=False,
        show_faces=True,
        facekeys=[face],
        edgecolor=EDGE,
        facecolor=AMBER,
        edgewidth=2,
    )
    add_label(scene, "One shared face", 0, 1.27, height=0.15)
    add_label(scene, f"faces_where returns face key {face}", 0, -1.15, color=MUTED)
    add_label(scene, f"Adjacent VolMesh cells {first} and {opposite}", 0, -1.33, color=MUTED)

    add_label(scene, "Two outward owners", center, 1.27, height=0.15)
    for owner, polygon, edges, transform, arrow, label_x in owner_displays:
        block, row = owner.cell
        scene.add(
            volume,
            name=f"Owner block {block} row {row}",
            transformation=transform,
            show_cells=False,
            show_faces=False,
            edgekeys=edges,
            edgecolor=EDGE,
            edgewidth=2,
        )
        scene.add(polygon, name=f"Owner {row} outward face", transformation=transform, color=AMBER, boundarywidth=1.5)
        scene.add_annotation(arrow, color=OCHRE)
        add_label(scene, f"cell = ({block}, {row})", label_x, -1.15, color=MUTED)
        add_label(scene, f"nodes = {owner.nodes}", label_x, -1.33, color=MUTED)

# ----------------------------------------------------------------------------
# Viewing
# ----------------------------------------------------------------------------

config = ViewerConfig(
    window=WindowConfig(width=1480, height=700),
    viewport=ViewportConfig(initial_view=View.TOP, initial_render_mode=RenderMode.FLAT, background=(1, 1, 1), show_grid=False),
)
Viewer(SceneDocument(scene), config=config).show()
