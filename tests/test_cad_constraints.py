from math import pi
from pathlib import Path
from typing import Literal

import gmsh
import numpy as np
import pytest

from compas.geometry import Arc
from compas.geometry import Frame
from compas.geometry import Point
from compas.geometry import Polygon
from compas_gmsh import MeshSizing
from compas_gmsh import MeshingSession
from compas_gmsh import SurfaceFamily
from compas_gmsh import mesh_volume


def cylindrical_surface(session: MeshingSession, angle: float) -> tuple[int, int]:
    """Construct only the lateral face of an OCC cylinder sector."""
    model = session.model
    volume = model.occ.add_cylinder(0, 0, 0, 0, 0, 2, 1, angle=angle)
    model.occ.synchronize()
    faces = model.get_boundary([(3, volume)], oriented=False)
    (lateral,) = [face for face in faces if model.get_type(*face) == "Cylinder"]
    model.occ.remove([(3, volume)])
    model.occ.remove([face for face in faces if face != lateral], recursive=True)
    return lateral


@pytest.mark.parametrize(("family", "method", "corners"), [(None, None, 3), ("quad", "subdivide", 4)])
def test_curved_shell_point_curve_and_area_share_the_shell_mesh(family: SurfaceFamily | None, method: Literal["subdivide"] | None, corners: int) -> None:
    with MeshingSession() as session:
        shell = cylindrical_surface(session, pi)
        patch = cylindrical_surface(session, pi / 3)
        curve = Arc(1, 0.1, 2.9, frame=Frame([0, 0, 1]))
        point = Point(0, 1, 1)

        domains = session.imprint([shell], {"point": point, "curve": curve, "patch": [patch]})
        assert len(domains[shell]) == 2
        result = session.mesh_surface(size=0.3, family=family, method=method)

    ((block, faces),) = [(index, block.connectivity) for index, block in enumerate(result.element_blocks) if block.dimension == 2]
    assert faces.shape[1] == corners
    (point_node,) = result.sets["point"].nodes
    assert np.allclose(result.nodes[point_node], [0, 1, 1])
    assert point_node in result.sets["curve"].nodes
    assert point_node in faces

    shell_edges = {frozenset((face[i - 1], face[i])) for face in faces for i in range(corners)}
    for line_block, rows in result.sets["curve"].elements.items():
        assert all(frozenset(edge) in shell_edges for edge in result.element_blocks[line_block].connectivity[rows])
    patch_nodes = result.nodes[faces[result.sets["patch"].elements[block]]]
    assert np.allclose(np.linalg.norm(patch_nodes[..., :2], axis=-1), 1.0)
    assert np.max(np.arctan2(patch_nodes[..., 1], patch_nodes[..., 0])) == pytest.approx(pi / 3)
    assert np.max(np.arctan2(result.nodes[..., 1], result.nodes[..., 0])) == pytest.approx(pi)


@pytest.fixture
def solid_step(tmp_path: Path) -> Path:
    """Write an OCC box to a temporary STEP file."""
    filepath = tmp_path / "box.step"
    with MeshingSession() as session:
        session.model.occ.add_box(0, 0, 0, 2, 2, 1)
        session.model.occ.synchronize()
        gmsh.write(str(filepath))
    return filepath


def test_step_bearing_patch_has_outward_facets_and_tetrahedral_owners(solid_step: Path) -> None:
    original = solid_step.read_bytes()
    rectangle = Polygon.from_rectangle([0.5, 0.5, 1], 1, 1)
    reverse_winding = Polygon(rectangle.points[::-1])
    result = mesh_volume(solid_step, size=0.4, constraints={"bearing": reverse_winding})

    sides = result.face_owners("bearing")
    assert result.facet_sides("bearing") == sides
    assert sides and len({side.facet for side in sides}) == len(sides)
    volume = result.to_volmesh()
    bearing_faces = list(volume.faces_where(sets="bearing"))
    assert {frozenset(volume.halfface_vertices(face)) for face in bearing_faces} == {frozenset(side.nodes) for side in sides}
    assert {volume.halfface_cell(face) for face in bearing_faces} == {side.cell[1] for side in sides}
    assert solid_step.read_bytes() == original
    points = result.nodes[np.asarray([side.nodes for side in sides])]
    cross = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])
    assert np.allclose(points[:, :, 2], 1.0)
    assert np.all(cross[:, 2] > 0.0)
    assert cross[:, 2].sum() / 2 == pytest.approx(1.0)

    for side in sides:
        cell = result.element_blocks[side.cell[0]].connectivity[side.cell[1]]
        facet = result.element_blocks[side.facet[0]].connectivity[side.facet[1]]
        assert set(side.nodes) == set(facet) == set(np.delete(cell, side.local_face))
        assert result.nodes[cell[side.local_face], 2] < 1.0


@pytest.mark.parametrize("position", [[0.5, 0.5, 0.5], [1.5, 0.5, 1]])
def test_bearing_patch_must_be_wholly_on_the_exterior(solid_step: Path, position: list[float]) -> None:
    foot = Polygon.from_rectangle(position, 1, 1)
    with pytest.raises(ValueError, match="'bearing'"):
        mesh_volume(solid_step, size=0.4, constraints={"bearing": foot})


def test_bearing_patch_can_drive_local_volume_sizing(solid_step: Path) -> None:
    footprint = Polygon.from_rectangle([0.5, 0.5, 1], 1, 1)
    uniform = mesh_volume(solid_step, size=0.5, constraints={"bearing": footprint})
    sizing = MeshSizing(0.5, crease_angle=None, elements_per_circle=0, local_sizes={"bearing": 0.18})
    refined = mesh_volume(solid_step, sizing=sizing, minimum_quality=0.05, constraints={"bearing": footprint})

    assert len(refined.face_owners("bearing")) > 2 * len(uniform.face_owners("bearing"))
    assert refined.quality is not None and refined.quality.minimum_shape == 0.05


@pytest.mark.parametrize("method", [None, "transfinite"])
def test_imprinted_solids_share_interface_nodes_and_opposite_face_owners(method: Literal["transfinite"] | None) -> None:
    with MeshingSession() as session:
        model = session.model
        left = (3, model.occ.add_box(0, 0, 0, 1, 1, 1))
        right = (3, model.occ.add_box(1, 0, 0, 1, 1, 1))
        domains = session.imprint([left, right])
        left_faces = set(model.get_boundary(domains[left], oriented=False))
        right_faces = set(model.get_boundary(domains[right], oriented=False))
        ((_, interface),) = left_faces & right_faces
        model.add_physical_group(3, [tag for _, tag in domains[left]], name="left")
        model.add_physical_group(3, [tag for _, tag in domains[right]], name="right")
        model.add_physical_group(2, [interface], name="interface")
        curve = model.get_boundary([(2, interface)], oriented=False)[0][1]
        model.add_physical_group(1, [curve], name="interface_edge")
        result = session.mesh_volume(size=0.35, method=method)

    group = result.sets["interface"]
    assert set(result.sets["left"].nodes) & set(result.sets["right"].nodes) == set(group.nodes)
    assert np.allclose(result.nodes[group.nodes, 0], 1.0)
    sides = result.face_owners("interface")
    assert sides and len(sides) == 2 * sum(len(rows) for rows in group.elements.values())
    assert {len(side.nodes) for side in sides} == {4 if method else 3}
    volume = result.to_volmesh()
    interface_faces = list(volume.faces_where(sets="interface"))
    assert len(interface_faces) * 2 == len(sides)
    left_cells = set(volume.cells_where(sets="left"))
    right_cells = set(volume.cells_where(sets="right"))
    assert left_cells and right_cells and left_cells.isdisjoint(right_cells)
    assert left_cells | right_cells == set(volume.cells())
    for face in interface_faces:
        opposite = volume.halfface_opposite_halfface(face)
        assert opposite is not None
        assert volume.face_attribute(opposite, "sets") == ["interface"]
        owners = {volume.halfface_cell(face), volume.halfface_cell(opposite)}
        assert owners & left_cells and owners & right_cells
    assert set(volume.vertices_where(sets="interface")) == set(group.nodes)
    interface_edges = {frozenset(edge) for edge in volume.edges_where(sets="interface_edge")}
    assert interface_edges == {frozenset(edge) for index, rows in result.sets["interface_edge"].elements.items() for edge in result.element_blocks[index].connectivity[rows]}
    for left_side, right_side in zip(sides[::2], sides[1::2], strict=True):
        assert left_side.facet == right_side.facet
        assert left_side.cell != right_side.cell
        assert set(left_side.nodes) == set(right_side.nodes)
        a, b, c = result.nodes[list(left_side.nodes[:3])]
        d, e, f = result.nodes[list(right_side.nodes[:3])]
        assert np.allclose(np.cross(b - a, c - a), -np.cross(e - d, f - d))


def test_transfinite_step_box_with_a_named_bearing_face(solid_step: Path) -> None:
    footprint = Polygon.from_rectangle([0, 0, 1], 2, 2)
    result = mesh_volume(solid_step, size=0.6, family="hex", method="transfinite", constraints={"bearing": footprint})
    (cells,) = [block for block in result.element_blocks if block.dimension == 3]
    assert cells.connectivity.shape[1] == 8
    assert result.quality is not None and result.quality.passed
    sides = result.face_owners("bearing")
    assert sides and {len(side.nodes) for side in sides} == {4}
    points = result.nodes[np.asarray([side.nodes for side in sides])]
    assert np.allclose(points[..., 2], 1)
    assert np.all(np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])[:, 2] > 0)


def test_imprint_rejects_overlapping_volume_domains() -> None:
    with MeshingSession() as session:
        occ = session.model.occ
        first = (3, occ.add_box(0, 0, 0, 1, 1, 1))
        second = (3, occ.add_box(0.5, 0, 0, 1, 1, 1))
        with pytest.raises(ValueError, match="disjoint interiors"):
            session.imprint([first, second])
