"""Inspect a reference mesh benchmark beside its original geometry."""

from argparse import ArgumentParser
from typing import Literal

import gmsh
from compas_desktop import SceneDocument
from compas_desktop import View
from compas_desktop import Viewer
from compas_desktop import ViewerConfig
from compas_desktop import ViewportConfig

from compas.colors import ColorDict
from compas.geometry import Box
from compas.geometry import Cylinder
from compas.geometry import Frame
from compas.geometry import Line
from compas.geometry import Point
from compas.geometry import Polygon
from compas.geometry import PolygonalSurface
from compas.geometry import Translation
from compas.scene import Scene
from compas_gmsh import MeshingSession
from compas_gmsh import MeshResult
from compas_gmsh import MeshSizing

# ----------------------------------------------------------------------------
# Geometry setup
# ----------------------------------------------------------------------------

Case = Literal["plate", "cylinder", "hex"]
Variant = Literal["frontal", "delaunay", "subdivision", "uniform", "local", "local-optimized", "transfinite"]
CASES: dict[Case, tuple[Variant, ...]] = {
    "plate": ("frontal", "delaunay", "subdivision"),
    "cylinder": ("uniform", "local", "local-optimized"),
    "hex": ("transfinite",),
}
PLATE = Polygon.from_rectangle([0, 0, 0], 8, 6)
OPENING = Polygon.from_rectangle([1, 1, 0], 1, 1)
PRESSURE = Polygon.from_rectangle([4, 2, 0], 2, 2)
LINE_SUPPORT = Line([3, 3, 0], [7, 3, 0])
POINT_LOAD = Point(3.5, 4, 0)
CYLINDER = Cylinder(radius=2, height=2, frame=Frame([0, 0, 1]))
BEARING = Polygon.from_rectangle([-0.5, -0.5, 2], 1, 1)
BOX = Box(1.0, frame=Frame([0.5, 0.5, 0.5]))


# ----------------------------------------------------------------------------
# Meshing helpers
# ----------------------------------------------------------------------------


def _plate(session: MeshingSession, variant: Variant) -> MeshResult:
    model = session.model
    outline = session.add_polygon(PLATE)
    opening = session.add_polygon(OPENING)
    domains, _ = model.occ.cut([(2, outline)], [(2, opening)])
    session.imprint(domains, {"pressure": PRESSURE, "line_support": LINE_SUPPORT, "point_load": POINT_LOAD})
    size = 0.22
    gmsh.option.set_number("Mesh.Algorithm", 5 if variant == "delaunay" else 6)
    if variant == "subdivision":
        return session.mesh_surface(size=2 * size, family="quad", method="subdivide")
    return session.mesh_surface(size=size, family="triangle")


def _cylinder(session: MeshingSession, variant: Variant) -> MeshResult:
    session.imprint(CYLINDER, {"bearing": BEARING})
    gmsh.option.set_number("Mesh.Algorithm3D", 11)
    size = 0.40
    if variant == "uniform":
        sizing = MeshSizing(background_size=size, minimum_size=size / 10, crease_angle=None, elements_per_circle=0)
        return session.mesh_volume(sizing=sizing, family="tet")
    if variant == "local-optimized":
        gmsh.option.set_number("Mesh.OptimizeThreshold", 0.6)
    sizing = MeshSizing(
        background_size=size,
        minimum_size=size / 10,
        crease_size=size / 3,
        elements_per_circle=24,
        local_sizes={"bearing": size / 3},
        transition_distance=0.8,
    )
    return session.mesh_volume(sizing=sizing, family="tet")


def _hex(session: MeshingSession, _variant: Variant) -> MeshResult:
    model = session.model
    ((_, volume),) = session.add(BOX)
    model.occ.synchronize()
    divisions = 20
    for _, curve in model.get_entities(1):
        model.mesh.set_transfinite_curve(curve, divisions + 1)
    for _, surface in model.get_entities(2):
        model.mesh.set_transfinite_surface(surface)
        model.mesh.set_recombine(2, surface)
    model.mesh.set_transfinite_volume(volume)
    return session.mesh_volume(family="hex")


def _mesh_case(case: Case, variant: Variant) -> MeshResult:
    mesher = {"plate": _plate, "cylinder": _cylinder, "hex": _hex}[case]
    with MeshingSession(f"benchmark-{case}") as session:
        gmsh.option.set_number("General.NumThreads", 1)
        return mesher(session, variant)


# ----------------------------------------------------------------------------
# Viewing helpers
# ----------------------------------------------------------------------------


def add_constrained_plate(scene: Scene, result: MeshResult, name: str) -> None:
    """Show the surface and its pressure, line support, and point load sets."""
    pressure = result.sets["pressure"].elements
    face_colors = ColorDict(default="CBD5E1")
    offset = 0
    for index, block in enumerate(result.element_blocks):
        if block.dimension == 2:
            for face in pressure.get(index, ()):
                face_colors[offset + int(face)] = "F3AC59"
            offset += len(block.tags)

    edge_colors = ColorDict(default="627082")
    for block, rows in result.sets["line_support"].elements.items():
        for first, second in result.element_blocks[block].connectivity[rows]:
            u, v = int(first), int(second)
            edge_colors[u, v] = "165CC7"
            edge_colors[v, u] = "165CC7"

    (load_node,) = result.sets["point_load"].nodes
    x, y, z = result.nodes[load_node]
    scene.add(result.to_mesh(), name=name, face_color=face_colors, edge_color=edge_colors, edge_width=0.8, show_edges=True, show_vertices=False)
    scene.add(Point(x, y, z), name="Point load", color="C82F51", point_size=12)


def add_bearing_volume(scene: Scene, result: MeshResult) -> None:
    """Show the bearing facets and their owning cells beside the cylinder."""
    x = result.nodes[:, 0]
    offset = 1.3 * float(x.max() - x.min())
    source = scene.add_group("Source geometry", transformation=Translation.from_vector([-offset, 0, 0]))
    scene.add(CYLINDER, parent=source, name="Unmeshed solid", color="83BDB8", show_edges=True, edge_color="3B7772", edge_width=1.5, u_resolution=64)
    scene.add(BEARING, parent=source, name="Bearing footprint", color="F3AC59", show_fill=False, boundary_width=2.5)

    volume = result.to_volmesh()
    sides = result.face_owners("bearing")
    bearing_faces = {frozenset(side.nodes) for side in sides}

    boundary = volume.halffaces_on_boundaries()
    boundary_edges = [edge for face in boundary for edge in volume.halfface_halfedges(face)]
    face_colors = ColorDict(default="CBD5E1")
    for face in boundary:
        if frozenset(volume.halfface_vertices(face)) in bearing_faces:
            face_colors[face] = "F3AC59"

    scene.add(
        volume,
        name="Solid with bearing facets",
        face_keys=boundary,
        edge_keys=boundary_edges,
        show_faces=True,
        show_cells=False,
        face_color=face_colors,
        edge_color="627082",
        edge_width=1,
    )

    # The volume block rows become the VolMesh cell keys.
    owners = sorted({side.cell[1] for side in sides})
    owner_edges = [edge for cell in owners for edge in volume.cell_edges(cell)]
    scene.add(
        volume,
        name="Cells owning the bearing facets",
        transformation=Translation.from_vector([offset, 0, 0]),
        cell_keys=owners,
        edge_keys=owner_edges,
        show_faces=False,
        show_cells=True,
        color="E8AB72",
        edge_color="65452B",
        edge_width=1,
    )


# ----------------------------------------------------------------------------
# Choose a benchmark case
# ----------------------------------------------------------------------------

parser = ArgumentParser(description=__doc__)
parser.add_argument("--case", choices=tuple(CASES), default="plate")
parser.add_argument("--variant", help="A benchmark variant for the selected case.")
args = parser.parse_args()
defaults = {"plate": "frontal", "cylinder": "local", "hex": "transfinite"}
variant = args.variant or defaults[args.case]
if variant not in CASES[args.case]:
    parser.error(f"--variant must be one of {', '.join(CASES[args.case])} for --case {args.case}")

# ----------------------------------------------------------------------------
# Processing
# ----------------------------------------------------------------------------

result = _mesh_case(args.case, variant)

# ----------------------------------------------------------------------------
# Prepare the scene
# ----------------------------------------------------------------------------

scene = Scene(f"Mesh benchmark · {args.case} · {variant}")
if args.case == "cylinder":
    add_bearing_volume(scene, result)
else:
    x = result.nodes[:, 0]
    offset = 1.3 * float(x.max() - x.min())
    source = scene.add_group("Source geometry", transformation=Translation.from_vector([-offset, 0, 0]))
    if args.case == "plate":
        scene.add(PLATE, parent=source, name="Plate outline", color="83BDB8", show_fill=False, boundary_width=2)
        scene.add(OPENING, parent=source, name="Opening", color="83BDB8", show_fill=False, boundary_width=2)
        scene.add(PRESSURE, parent=source, name="Pressure footprint", color="F3AC59")
        scene.add(LINE_SUPPORT, parent=source, name="Line support", color="165CC7", stroke_width=2.5)
        scene.add(POINT_LOAD, parent=source, name="Point load", color="C82F51", point_size=12)
        add_constrained_plate(scene, result, variant)
    else:
        scene.add(BOX, parent=source, name="Source box", color="83BDB8", show_edges=True)
        # This single block has no embedded surfaces or interior interfaces.
        faces = [face for block in result.element_blocks if block.dimension == 2 for face in block.connectivity.tolist()]
        boundary = PolygonalSurface(result.nodes.tolist(), faces)
        scene.add(boundary, name="Structured hex boundary", color="60A8BE", edge_color="284D59", show_edges=True)

# ----------------------------------------------------------------------------
# Results
# ----------------------------------------------------------------------------

print(f"{sum(len(block.tags) for block in result.element_blocks if block.dimension == result.dimension):,} elements")
if result.quality is not None:
    print(f"Minimum shape score {min(float(block.shape.min()) for block in result.quality.blocks):.3f}")

# ----------------------------------------------------------------------------
# Viewing
# ----------------------------------------------------------------------------

viewer = Viewer(SceneDocument(scene), config=ViewerConfig(viewport=ViewportConfig(show_grid=False)))
if args.case == "plate":
    viewer.set_view(View.TOP)
viewer.show()
