from pathlib import Path

import gmsh
import numpy as np
import pytest

from compas.geometry import Polygon
from compas_gmsh import MeshingSession
from compas_gmsh import mesh_surface
from compas_gmsh import mesh_volume


def test_surface_result_survives_session_exit() -> None:
    plate = Polygon.from_rectangle([0.0, 0.0, 0.0], 1.0, 1.0)
    result = mesh_surface(plate, size=0.2)

    assert not gmsh.is_initialized()
    assert result.dimension == 2
    assert result.nodes.ndim == 2 and result.nodes.shape[1] == 3
    assert result.nodes.dtype == np.float64
    assert not result.nodes.flags.writeable
    assert len(result.node_tags) == len(result.nodes)
    assert not result.node_tags.flags.writeable

    (triangles,) = result.blocks(2)
    assert triangles.order == 1
    assert triangles.connectivity.shape == (len(triangles.tags), 3)
    assert triangles.connectivity.dtype == np.intp
    assert triangles.connectivity.min() == 0
    assert triangles.connectivity.max() == len(result.nodes) - 1
    assert not triangles.connectivity.flags.writeable

    mesh = result.to_mesh()
    assert mesh.number_of_faces() == len(triangles.tags)
    assert mesh.number_of_vertices() == len(result.nodes)
    assert result.vertices() is result.nodes
    assert result.blocks() is result.element_blocks
    assert result.blocks(3) == result.cells() == ()
    assert result.faces() == tuple(tuple(row) for row in triangles.connectivity.tolist())
    edges = result.edges()
    assert not edges.flags.writeable
    assert set(map(tuple, edges.tolist())) == {tuple(sorted(edge)) for edge in mesh.edges()}
    assert len(edges) > sum(len(block.tags) for block in result.blocks(1))


def test_block_node_access_uses_result_indices_and_unique_coordinates() -> None:
    plate = Polygon.from_rectangle([0, 0, 0], 1, 1)
    result = mesh_surface(plate, size=0.25)
    (lines,) = result.blocks(1)
    block_index = result.element_blocks.index(lines)
    indices = result.block_node_indices(block_index)
    coordinates = result.block_nodes(lines)

    assert np.array_equal(indices, np.unique(lines.connectivity))
    assert np.array_equal(coordinates, result.vertices()[indices])
    assert len(indices) < len(result.vertices())
    assert not indices.flags.writeable and not coordinates.flags.writeable
    with pytest.raises(ValueError, match="does not belong"):
        result.block_nodes(mesh_surface(plate, size=0.3).blocks(2)[0])


def test_step_solid_returns_shared_tetrahedral_connectivity(tmp_path: Path) -> None:
    step = tmp_path / "box.step"
    with MeshingSession() as session:
        session.model.occ.add_box(0.0, 0.0, 0.0, 1.0, 1.0, 1.0)
        session.model.occ.synchronize()
        gmsh.write(str(step))
    original = step.read_bytes()

    result = mesh_volume(step, size=0.4)

    assert not gmsh.is_initialized()
    assert step.read_bytes() == original
    (tetrahedra,) = [block for block in result.element_blocks if block.dimension == 3]
    (boundary,) = [block for block in result.element_blocks if block.dimension == 2]
    assert tetrahedra.connectivity.shape == (len(tetrahedra.tags), 4)
    assert np.isfinite(result.nodes).all()
    assert set(boundary.connectivity.ravel()) <= set(tetrahedra.connectivity.ravel())
    with pytest.raises(ValueError, match="Only surface results"):
        result.to_mesh()


def test_quadratic_blocks_and_named_sets_preserve_full_connectivity() -> None:
    with MeshingSession() as session:
        model = session.model
        surface = model.occ.add_rectangle(0.0, 0.0, 0.0, 1.0, 1.0)
        model.occ.synchronize()
        edge = model.get_boundary([(2, surface)], oriented=False)[0][1]
        support_group = model.add_physical_group(1, [edge], name="support")
        model.add_physical_group(2, [surface], name="plate")
        gmsh.option.set_number("Mesh.ElementOrder", 2)
        result = session.mesh_surface()
        support_tags, _ = model.mesh.get_nodes_for_physical_group(1, support_group)

    support = result.sets["support"]
    plate = result.sets["plate"]
    ((edge_block, edge_rows),) = support.elements.items()
    ((plate_block, plate_rows),) = plate.elements.items()
    assert support.dimension == 1 and plate.dimension == 2
    assert result.element_blocks[edge_block].connectivity.shape[1] == 3
    triangles = result.element_blocks[plate_block]
    assert triangles.order == 2
    assert triangles.connectivity.shape == (len(plate_rows), 6)
    assert edge_rows.size > 0
    assert set(support.nodes) < set(plate.nodes)
    assert np.array_equal(support.nodes, np.unique(result.element_blocks[edge_block].connectivity[edge_rows]))
    assert np.array_equal(np.sort(support_tags), result.node_tags[support.nodes])
    assert not support.nodes.flags.writeable
    assert not edge_rows.flags.writeable
    assert triangles.corner_count == 3
    assert np.array_equal(result.block_node_indices(triangles), np.unique(triangles.connectivity))
    assert {len(face) for face in result.faces()} == {3}
    corners = set(triangles.connectivity[:, :3].ravel())
    assert set(result.edges().ravel()) == corners < set(result.block_node_indices(triangles))
    with pytest.raises(ValueError, match="first-order triangles or quadrilaterals"):
        result.to_mesh()


def test_mesh_conforms_to_inset_surface() -> None:
    with MeshingSession() as session:
        model = session.model
        plate = model.occ.add_rectangle(0.0, 0.0, 0.0, 1.0, 1.0)
        patch = model.occ.add_rectangle(0.25, 0.25, 0.0, 0.5, 0.5)
        _, fragments_by_input = model.occ.fragment([(2, plate)], [(2, patch)])
        (inside,) = fragments_by_input[1]
        (outside,) = set(fragments_by_input[0]) - {inside}
        model.occ.synchronize()
        first_boundary = model.get_boundary([inside], oriented=False)
        second_boundary = model.get_boundary([outside], oriented=False)
        shared_curves = set(first_boundary).intersection(second_boundary)
        assert len(shared_curves) == 4
        model.add_physical_group(1, [curve for _, curve in shared_curves], name="interface")
        model.add_physical_group(2, [inside[1]], name="inside")
        model.add_physical_group(2, [outside[1]], name="outside")
        result = session.mesh_surface()

    shared_nodes = set(result.sets["interface"].nodes)
    assert shared_nodes
    assert set(result.sets["inside"].nodes) & set(result.sets["outside"].nodes) == shared_nodes


def test_session_recovers_after_failure_and_resets_options() -> None:
    session = MeshingSession()
    with pytest.raises(ValueError, match="Expected model dimension 3"):
        with session:
            session.model.occ.add_rectangle(0.0, 0.0, 0.0, 1.0, 1.0)
            gmsh.option.set_number("Mesh.ElementOrder", 2)
            session.mesh_volume()

    assert not gmsh.is_initialized()
    with pytest.raises(RuntimeError, match="inside its meshing session"):
        session.mesh_surface()

    with MeshingSession("another-model") as session:
        assert session.model.get_current() == "another-model"
        assert gmsh.option.get_number("Mesh.ElementOrder") == 1.0
        session.model.occ.add_rectangle(0.0, 0.0, 0.0, 1.0, 1.0)
        before = gmsh.option.get_number("Mesh.MeshSizeMax")
        assert session.mesh_surface(size=0.2).nodes.size > 0
        assert gmsh.option.get_number("Mesh.MeshSizeMax") == before


def test_active_session_and_external_runtime_are_preserved() -> None:
    with MeshingSession("owner") as owner:
        with pytest.raises(RuntimeError, match="session is already active"):
            with MeshingSession("nested"):
                pytest.fail("A nested session should fail before entering.")
        assert owner.model.get_current() == "owner"

    gmsh.initialize(readConfigFiles=False)
    try:
        gmsh.model.add("external")
        with pytest.raises(RuntimeError, match="native Gmsh runtime is already active"):
            with MeshingSession("managed"):
                pytest.fail("A session should never take ownership of a native runtime.")
        assert gmsh.model.get_current() == "external"
    finally:
        gmsh.finalize()


def test_smaller_target_size_increases_resolution() -> None:
    plate = Polygon.from_rectangle([0.0, 0.0, 0.0], 1.0, 1.0)
    coarse = mesh_surface(plate, size=0.4)
    fine = mesh_surface(plate, size=0.1)
    assert len(fine.nodes) > len(coarse.nodes)
    with pytest.raises(ValueError, match="positive finite length"):
        mesh_surface(plate, size=float("nan"))


def test_incompatible_surface_polygon_is_rejected() -> None:
    polygon = Polygon([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 1.0, 1.0], [0.0, 1.0, 0.0]])
    with pytest.raises(ValueError, match="must be planar"):
        mesh_surface(polygon)
