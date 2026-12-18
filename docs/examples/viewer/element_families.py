"""Compare Gmsh element families and a hexagonal tiling side by side."""

from math import pi

from _meshes import add_constrained_shell
from _meshes import run_example
from compas_desktop import SceneDocument
from compas_desktop import Viewer
from compas_desktop import ViewerConfig
from compas_desktop import ViewportConfig
from compas_desktop import WindowConfig

from compas.colors import ColorDict
from compas.geometry import Box
from compas.geometry import Rotation
from compas.geometry import Translation
from compas.scene import Group
from compas.scene import Scene
from compas.scene import TextAnnotation
from compas.tolerance import TOL
from compas_gmsh import MeshResult

CELL_COLORS = {4: "8BA8CB", 5: "7ABEB8", 6: "BAAAD7", 7: "F1A958"}


def add_label(scene: Scene, title: str, anchor: tuple[float, float, float]) -> None:
    """Center a label over a panel and scale it with the geometry."""
    scene.add_annotation(TextAnnotation(title, anchor, height=0.19, height_mode="world", horizontal_alignment="center"), color=None)


def add_volume_section(scene: Scene, result: MeshResult, name: str, parent: Group, midplane: float) -> None:
    """Expose cell faces on the near side of a centroid-based half section."""
    volume = result.to_volmesh()
    kept = {cell for cell in volume.cells() if volume.cell_centroid(cell).y > midplane + TOL.absolute}
    cell_colors = [CELL_COLORS[block.element_type] for block in result.element_blocks if block.dimension == 3 for _ in block.tags]
    face_colors = ColorDict()
    boundary = []
    for cell in sorted(kept):
        for face in volume.cell_faces(cell):
            if volume.halfface_opposite_cell(face) not in kept:
                boundary.append(face)
                face_colors[face] = cell_colors[cell]

    edges = [edge for face in boundary for edge in volume.halfface_halfedges(face)]
    scene.add(
        volume,
        parent=parent,
        name=name,
        face_keys=boundary,
        edge_keys=edges,
        show_faces=True,
        show_cells=False,
        face_color=face_colors,
        edge_color="405267",
        edge_width=1.2,
    )


inputs = run_example("element_families")
surfaces: dict[str, MeshResult] = inputs["surfaces"]
solids: dict[str, MeshResult] = inputs["solids"]
box: Box = inputs["box"]
scene = Scene("Meshing element families")
surface_row = scene.add_group("Surface meshes")
volume_row = scene.add_group("Volume meshes")

plate_rotation = Rotation.from_axis_and_angle([1, 0, 0], pi / 2)
plate_base, spacing = 2.1, 2.05
source = scene.add_group("Source plate", parent=surface_row, transformation=Translation.from_vector([0, 0, plate_base]) * plate_rotation)
scene.add(inputs["plate"], parent=source, name="Plate boundary", color="83BDB8", show_fill=False, boundary_width=2)
scene.add(inputs["pressure"], parent=source, name="Pressure footprint", color="F3AC59")
scene.add(inputs["line_support"], parent=source, name="Line support", color="165CC7", stroke_width=2.5)
scene.add(inputs["point_load"], parent=source, name="Point load", color="C82F51", point_size=12)
add_label(scene, "Source plate", (0.75, 0, 3.28))

for column, (label, result) in enumerate(surfaces.items(), start=1):
    x = column * spacing
    panel = scene.add_group(label, parent=surface_row, transformation=Translation.from_vector([x, 0, plate_base]) * plate_rotation)
    triangle_color = "82C8E7" if label == "Triangles + quads" else None
    add_constrained_shell(scene, result, label, parent=panel, triangle_color=triangle_color)
    add_label(scene, label, (x + 0.75, 0, 3.28))

hex_x = (1 + len(surfaces)) * spacing
hex_colors = ColorDict(default="83BDB8")
for face in inputs["clipped_cells"]:
    hex_colors[face] = "CBD5E1"
scene.add(
    inputs["hexagons"],
    parent=surface_row,
    name="Hexagonal tiling with clipped boundary cells",
    transformation=Translation.from_vector([hex_x, 0, plate_base]) * plate_rotation,
    face_color=hex_colors,
    edge_color="405267",
    edge_width=1.5,
    show_edges=True,
    show_vertices=False,
)
add_label(scene, "Hexagonal tiling", (hex_x + 0.75, 0, 3.28))

scene.add(box, parent=volume_row, name="Source solid", color="83BDB8", show_edges=True, edge_color="3B7772", edge_width=1.5)
add_label(scene, "Source solid", (0.75, 0.5, 1.42))
for column, (label, result) in enumerate(solids.items(), start=1):
    x = column * spacing
    panel = scene.add_group(label, parent=volume_row, transformation=Translation.from_vector([x, 0, 0]))
    add_volume_section(scene, result, label, panel, box.frame.point.y)
    add_label(scene, "Mixed · pyramids" if label == "Hexahedra + pyramids + tetrahedra" else label, (x + 0.75, 0.5, 1.42))

config = ViewerConfig(window=WindowConfig(width=1450, height=720), viewport=ViewportConfig(show_grid=False))
viewer = Viewer(SceneDocument(scene), config=config)
viewer.set_camera_position((7.65, -11.5, 6.25), (5.875, 0.35, 1.66))
viewer.show()
