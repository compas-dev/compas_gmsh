import numpy as np
import pytest

from compas.geometry import Line
from compas.geometry import Point
from compas.geometry import Polygon
from compas.geometry import Polyline
from compas_gmsh import SurfaceFamily
from compas_gmsh import mesh_surface


@pytest.mark.parametrize("size", [0.6, 0.3])
@pytest.mark.parametrize("family", [None, "quad"])
def test_plate_constraints_are_mesh_entities_at_different_resolutions(size: float, family: SurfaceFamily | None) -> None:
    plate = Polygon.from_rectangle([0, 0, 0], 8, 6)
    opening = Polygon.from_rectangle([1, 1, 0], 1, 1)
    footprint = Polygon.from_rectangle([4, 2, 0], 2, 2)
    point = Point(5, 3, 0)
    support = Line([3, 3, 0], [7, 3, 0])
    crossline = Polyline([[5, 1, 0], [5, 3, 0], [6, 5, 0]])
    result = mesh_surface(
        plate,
        size=size,
        family=family,
        holes=[opening],
        constraints={"point": point, "support": support, "crossline": crossline, "pressure": footprint, "opening edge": opening.lines[0]},
    )

    ((surface_index, surface),) = [(index, block) for index, block in enumerate(result.element_blocks) if block.dimension == 2]
    faces = surface.connectivity
    corners = 4 if family == "quad" else 3
    assert faces.shape[1] == corners
    coords = result.nodes[faces]
    xs, ys = coords[..., 0], coords[..., 1]
    areas = 0.5 * (xs * np.roll(ys, -1, axis=1) - ys * np.roll(xs, -1, axis=1)).sum(axis=1)

    assert set(result.sets) == {"point", "support", "crossline", "pressure", "opening edge"}
    assert areas.sum() == pytest.approx(47.0)
    centers = coords.mean(axis=1)
    assert not np.any(((centers[:, :2] > 1.0) & (centers[:, :2] < 2.0)).all(axis=1))

    (point_node,) = result.sets["point"].nodes
    assert np.allclose(result.nodes[point_node], list(point))
    assert set(result.sets["support"].nodes) & set(result.sets["crossline"].nodes) == {point_node}
    assert point_node in result.sets["pressure"].nodes
    assert point_node in faces

    pressure_rows = result.sets["pressure"].elements[surface_index]
    assert areas[pressure_rows].sum() == pytest.approx(4.0)
    assert np.all(coords[pressure_rows, :, :2] >= np.asarray([4, 2]) - 1e-9)
    assert np.all(coords[pressure_rows, :, :2] <= np.asarray([6, 4]) + 1e-9)

    plate_edges = {frozenset((face[index - 1], face[index])) for face in faces for index in range(corners)}
    for name, reference in [("support", support.length), ("crossline", crossline.length), ("opening edge", 1.0)]:
        ((block, rows),) = result.sets[name].elements.items()
        edges = result.element_blocks[block].connectivity[rows]
        assert all(frozenset(edge) in plate_edges for edge in edges)
        segments = result.nodes[edges]
        assert np.linalg.norm(segments[:, 1] - segments[:, 0], axis=1).sum() == pytest.approx(reference)


def test_plate_projects_to_its_plane_and_keeps_the_outline_winding() -> None:
    plate = Polygon([[2, 0, 0], [2, 4, 0], [2, 4, 3], [2, 0, 3]])
    patch = Polygon([[2, 1, 1], [2, 1, 2], [2, 3, 2], [2, 3, 1]])
    result = mesh_surface(plate, constraints={"pressure": patch, "point": Point(2.0000005, 0.5, 0.5)}, tolerance=1e-6)

    (element_block,) = [block for block in result.element_blocks if block.dimension == 2]
    coordinates = result.nodes[element_block.connectivity]
    normals = np.cross(coordinates[:, 1] - coordinates[:, 0], coordinates[:, 2] - coordinates[:, 0])
    assert np.all(normals[:, 0] > 0.0)
    assert np.allclose(result.nodes[result.sets["point"].nodes][0], [2, 0.5, 0.5])


def test_overlapping_area_sets_keep_their_full_footprints() -> None:
    plate = Polygon.from_rectangle([0, 0, 0], 6, 4)
    first = Polygon.from_rectangle([1, 1, 0], 3, 2)
    second = Polygon.from_rectangle([3, 1, 0], 2, 2)
    result = mesh_surface(plate, constraints={"first": first, "second": second})

    ((block, first_rows),) = result.sets["first"].elements.items()
    ((_, second_rows),) = result.sets["second"].elements.items()
    points = result.nodes[result.element_blocks[block].connectivity]
    areas = np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0])[:, 2] / 2.0
    assert areas[first_rows].sum() == pytest.approx(6.0)
    assert areas[second_rows].sum() == pytest.approx(4.0)
    assert areas[np.intersect1d(first_rows, second_rows)].sum() == pytest.approx(2.0)


@pytest.mark.parametrize(
    "constraint",
    [
        Point(5, 2, 0),
        Point(2, 2, 0.01),
        Point(1.5, 1.5, 0),
        Line([0, 1.5, 0], [4, 1.5, 0]),
        Line([3, 2, 0], [5, 2, 0]),
        Polygon.from_rectangle([0, 0, 0], 3, 3),
        Polygon.from_rectangle([3, 3, 0], 2, 2),
    ],
)
def test_off_domain_constraints_are_rejected_by_name(constraint: Point | Line | Polygon) -> None:
    plate = Polygon.from_rectangle([0, 0, 0], 4, 4)
    opening = Polygon.from_rectangle([1, 1, 0], 1, 1)
    with pytest.raises(ValueError, match="Constraint 'load'"):
        mesh_surface(plate, holes=[opening], constraints={"load": constraint})


def test_openings_with_overlapping_interiors_are_rejected() -> None:
    plate = Polygon.from_rectangle([0, 0, 0], 5, 4)
    opening = Polygon.from_rectangle([1, 1, 0], 2, 2)
    overlap = Polygon.from_rectangle([2, 1, 0], 2, 2)
    with pytest.raises(ValueError, match="Opening 2"):
        mesh_surface(plate, holes=[opening, overlap])


@pytest.mark.parametrize("offset", [3e-9, 5e-8])
def test_outside_constraint_is_rejected_even_within_occ_snap_distance(offset: float) -> None:
    plate = Polygon.from_rectangle([0, 0, 0], 4, 4)
    line = Line([0, -offset, 0], [4, -offset, 0])
    with pytest.raises(ValueError, match="Constraint 'load'"):
        mesh_surface(plate, constraints={"load": line}, tolerance=1e-9)


def test_self_intersecting_footprint_is_rejected_before_meshing() -> None:
    plate = Polygon.from_rectangle([0, 0, 0], 5, 4)
    footprint = Polygon([[1, 1, 0], [3, 3, 0], [1, 3, 0], [4, 1, 0]])
    with pytest.raises(ValueError, match="Constraint 'pressure'"):
        mesh_surface(plate, constraints={"pressure": footprint})
