"""Display the geometry and mesh results from the headless examples."""

from pathlib import Path
from runpy import run_path
from typing import Any
from typing import cast

from compas.colors import ColorDict
from compas.geometry import Box
from compas.geometry import Brep
from compas.geometry import Cylinder
from compas.geometry import Point
from compas.geometry import Polygon
from compas.geometry import Translation
from compas.scene import Group
from compas.scene import Scene
from compas_gmsh import MeshResult


def run_example(example: str) -> dict[str, Any]:
    """Run a headless example and return its module variables."""
    script = Path(__file__).resolve().parents[1] / f"{example}.py"
    return run_path(str(script))


def load_example(example: str) -> tuple[MeshResult, dict[str, Any]]:
    """Run the headless script and return its mesh result and source variables."""
    source = run_example(example)
    return cast(MeshResult, source["result"]), source


def add_source_group(scene: Scene, result: MeshResult) -> Group:
    """Place the source geometry to the left of the mesh in the scene."""
    x = result.nodes[:, 0]
    offset = 1.3 * float(x.max() - x.min())
    return scene.add_group("Source geometry", transformation=Translation.from_vector([-offset, 0, 0]))


def add_constrained_shell(scene: Scene, result: MeshResult, name: str, *, parent: Group | None = None, triangle_color: str | None = None, edge_width: float = 1.5) -> None:
    """Show the surface and its pressure, line support, and point load sets."""
    pressure = result.sets["pressure"].elements
    face_colors = ColorDict(default="CBD5E1")
    offset = 0
    for index, block in enumerate(result.element_blocks):
        if block.dimension == 2:
            if triangle_color is not None and block.connectivity.shape[1] == 3:
                for face in range(len(block.tags)):
                    face_colors[offset + face] = triangle_color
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
    scene.add(result.to_mesh(), parent=parent, name=name, face_color=face_colors, edge_color=edge_colors, edge_width=edge_width, show_edges=True, show_vertices=False)
    scene.add(Point(x, y, z), parent=parent, name="Point load", color="C82F51", point_size=12)


def add_bearing_volume(scene: Scene, result: MeshResult, solid: Box | Brep | Cylinder, footprint: Polygon) -> None:
    """Show the source solid and footprint, the bearing facets, and their owners."""
    source = add_source_group(scene, result)
    solid_style = {"color": "83BDB8", "show_edges": True, "edge_color": "3B7772", "edge_width": 1.5}
    if isinstance(solid, Cylinder):
        solid_style["u_resolution"] = 64
    scene.add(solid, parent=source, name="Unmeshed solid", **solid_style)
    scene.add(footprint, parent=source, name="Bearing footprint", color="F3AC59", show_fill=False, boundary_width=2.5)

    volume = result.to_volmesh()
    sides = result.facet_sides("bearing")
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

    # These examples have one volume block, whose rows become the cell keys.
    owners = sorted({side.cell[1] for side in sides})
    owner_edges = [edge for cell in owners for edge in volume.cell_edges(cell)]
    x = result.nodes[:, 0]
    scene.add(
        volume,
        name="Cells owning the bearing facets",
        transformation=Translation.from_vector([1.3 * float(x.max() - x.min()), 0, 0]),
        cell_keys=owners,
        edge_keys=owner_edges,
        show_faces=False,
        show_cells=True,
        color="E8AB72",
        edge_color="65452B",
        edge_width=1,
    )
