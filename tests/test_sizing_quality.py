import gmsh
import numpy as np
import numpy.typing as npt
import pytest

from compas.geometry import Line
from compas.geometry import Point
from compas.geometry import Polygon
from compas_gmsh import MeshQualityError
from compas_gmsh import MeshResult
from compas_gmsh import MeshSizing
from compas_gmsh import MeshingSession
from compas_gmsh import mesh_surface
from compas_gmsh.session import _extract_mesh


def surface_edges(result: MeshResult) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
    """Return the edge midpoints and lengths of a triangular surface mesh."""
    (triangles,) = [block.connectivity for block in result.element_blocks if block.dimension == 2]
    first = result.nodes[triangles]
    second = np.roll(first, 1, axis=1)
    return (first + second) / 2, np.linalg.norm(first - second, axis=2)


def folded_shell(sizing: MeshSizing) -> MeshResult:
    """Mesh two rectangular faces joined at a right angle."""
    with MeshingSession() as session:
        horizontal = session.add_polygon(Polygon.from_rectangle([0, 0, 0], 4, 3))
        vertical = session.add_polygon(Polygon([[0, 0, 0], [4, 0, 0], [4, 0, 3], [0, 0, 3]]))
        session.imprint([(2, horizontal), (2, vertical)])
        return session.mesh_surface(sizing=sizing)


def test_crease_sizing_refines_the_fold_and_preserves_the_far_boundary() -> None:
    plain = folded_shell(MeshSizing(0.7, crease_angle=None, elements_per_circle=0))
    refined = folded_shell(MeshSizing(0.7, crease_size=0.18, elements_per_circle=0, transition_distance=1.0))
    plain_points, plain_lengths = surface_edges(plain)
    points, lengths = surface_edges(refined)

    fold = np.isclose(points[..., 1], 0.0) & np.isclose(points[..., 2], 0.0)
    plain_fold = np.isclose(plain_points[..., 1], 0.0) & np.isclose(plain_points[..., 2], 0.0)
    far = np.isclose(points[..., 1], 3.0)
    plain_far = np.isclose(plain_points[..., 1], 3.0)
    assert np.median(lengths[fold]) < 0.5 * np.median(plain_lengths[plain_fold])
    assert np.median(lengths[far]) == pytest.approx(np.median(plain_lengths[plain_far]))


def test_coplanar_faces_with_opposite_winding_do_not_form_a_crease() -> None:
    with MeshingSession() as session:
        first = session.add_polygon(Polygon.from_rectangle([0, 0, 0], 2, 1))
        second_outline = Polygon.from_rectangle([2, 0, 0], 2, 1)
        second = session.add_polygon(Polygon(second_outline.points[::-1]))
        session.imprint([(2, first), (2, second)])
        result = session.mesh_surface(sizing=MeshSizing(0.6, crease_size=0.1, elements_per_circle=0))
    points, lengths = surface_edges(result)
    assert np.median(lengths[np.isclose(points[..., 0], 2.0)]) > 0.3


def test_curvature_sizing_refines_a_circular_rim() -> None:
    counts: list[int] = []
    for resolution in (0, 24):
        with MeshingSession() as session:
            model = session.model
            cylinder = model.occ.add_cylinder(0, 0, 0, 0, 0, 3, 1)
            model.occ.synchronize()
            faces = model.get_boundary([(3, cylinder)], oriented=False)
            model.occ.remove([(3, cylinder)])
            model.occ.remove([face for face in faces if model.get_type(*face) != "Cylinder"], recursive=True)
            result = session.mesh_surface(sizing=MeshSizing(0.8, crease_angle=None, elements_per_circle=resolution))
        counts.append(int(np.count_nonzero(np.isclose(result.nodes[:, 2], 0.0))))
    assert counts[1] >= 2 * counts[0] > 0


def test_named_point_line_and_area_target_sizes() -> None:
    plate = Polygon.from_rectangle([0, 0, 0], 12, 8)
    constraints = {
        "point": Point(2, 2, 0),
        "support": Line([8, 2, 0], [10, 2, 0]),
        "pressure": Polygon.from_rectangle([5, 3, 0], 1.5, 1.5),
    }
    baseline = mesh_surface(plate, size=0.75, constraints=constraints)
    result = mesh_surface(
        plate,
        constraints=constraints,
        sizing=MeshSizing(0.75, crease_angle=None, elements_per_circle=0, local_sizes={"point": 0.18, "support": 0.22, "pressure": 0.21}),
    )
    points, lengths = surface_edges(result)
    baseline_points, baseline_lengths = surface_edges(baseline)
    around_point = np.linalg.norm(points - [2, 2, 0], axis=-1) < 0.55
    baseline_around_point = np.linalg.norm(baseline_points - [2, 2, 0], axis=-1) < 0.55
    assert np.median(lengths[around_point]) < 0.75 * np.median(baseline_lengths[baseline_around_point])
    assert len(result.sets["support"].nodes) > len(baseline.sets["support"].nodes)
    assert len(result.sets["pressure"].nodes) > len(baseline.sets["pressure"].nodes)


def test_sizing_restores_options_and_fields_after_failed_generation(monkeypatch: pytest.MonkeyPatch) -> None:
    with MeshingSession() as session:
        session.add_polygon(Polygon.from_rectangle([0, 0, 0], 2, 1))
        session.model.occ.synchronize()
        surface = session.model.get_entities(2)[0][1]
        session.model.add_physical_group(2, [surface], name="plate")
        gmsh.option.set_number("Mesh.MeshSizeMax", 0.8)
        gmsh.option.set_number("Mesh.MeshSizeFactor", 0.75)

        def fail_generation(dimension: int) -> None:
            assert dimension == 2
            assert len(gmsh.model.mesh.field.list()) > 0
            assert gmsh.option.get_number("Mesh.MeshSizeMax") == pytest.approx(0.6)
            raise RuntimeError("mesh generation failed")

        monkeypatch.setattr(gmsh.model.mesh, "generate", fail_generation)
        with pytest.raises(RuntimeError, match="mesh generation failed"):
            session.mesh_surface(sizing=MeshSizing(0.6, local_sizes={"plate": 0.2}))

        assert not len(gmsh.model.mesh.field.list())
        assert gmsh.option.get_number("Mesh.MeshSizeMax") == pytest.approx(0.8)
        assert gmsh.option.get_number("Mesh.MeshSizeFactor") == pytest.approx(0.75)


def test_quality_report_and_failure_keep_native_element_tags() -> None:
    plate = Polygon.from_rectangle([0, 0, 0], 2, 1)
    result = mesh_surface(plate, size=0.3)
    assert result.quality is not None and result.quality.passed
    (measurements,) = result.quality.blocks
    assert len(measurements.shape) == len(result.element_blocks[measurements.block_index].tags)
    assert np.all(measurements.minimum_jacobian > 0.0)
    assert not measurements.shape.flags.writeable

    with pytest.raises(MeshQualityError, match="below the shape threshold") as raised:
        mesh_surface(plate, size=0.3, minimum_quality=1.0)
    error = raised.value
    assert not gmsh.is_initialized()
    assert error.result.quality is error.report
    (measurements,) = error.report.blocks
    tags = error.result.element_blocks[measurements.block_index].tags
    assert len(measurements.below_threshold_tags) > 0
    assert np.array_equal(measurements.below_threshold_tags, tags[measurements.shape < 1.0])
    assert not len(measurements.invalid_tags)


def test_inverted_tetrahedron_is_invalid_even_without_a_shape_threshold() -> None:
    with MeshingSession() as session:
        model = session.model
        volume = model.add_discrete_entity(3)
        model.mesh.add_nodes(3, volume, [1, 2, 3, 4], [0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1])
        model.mesh.add_elements_by_type(volume, 4, [17], [1, 3, 2, 4])
        with pytest.raises(MeshQualityError, match=r"1 invalid \(tags \[17\]\)") as raised:
            _extract_mesh(model, 3, minimum_quality=None)
    (measurements,) = raised.value.report.blocks
    assert measurements.invalid_tags.tolist() == [17]
    assert measurements.minimum_jacobian[0] < 0.0
