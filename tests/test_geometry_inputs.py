import numpy as np
import pytest

from compas.datastructures import Mesh
from compas.datastructures import VolMesh
from compas.geometry import Box
from compas.geometry import Frame
from compas.geometry import Point
from compas.geometry import Polygon
from compas.geometry import Polyline
from compas_gmsh import MeshingSession
from compas_gmsh import mesh_surface
from compas_gmsh import mesh_volume


def test_imprint_compas_panel_and_named_constraints() -> None:
    panel = Polygon.from_rectangle([0, 0, 0], 2, 1)
    support = Polyline([[0.25, 0.25, 0], [0.25, 0.5, 0], [0.25, 0.75, 0]])
    with MeshingSession() as session:
        session.imprint(panel, {"plate": panel, "support": support, "load": Point(0.25, 0.5, 0)})
        result = session.mesh_surface(size=0.3)

    (load,) = result.sets["load"].nodes
    assert load in result.sets["support"].nodes
    assert np.allclose(result.nodes[load], [0.25, 0.5, 0])
    support_points = result.nodes[result.sets["support"].nodes]
    assert np.allclose(support_points[:, 0], 0.25)
    assert np.ptp(support_points[:, 1]) == pytest.approx(0.5)
    assert len(result.sets["plate"].nodes) == len(result.nodes)

    mesh = result.to_mesh()
    assert set(mesh.faces_where(sets="plate")) == set(mesh.faces())
    assert list(mesh.vertices_where(sets="load")) == [load]
    assert set(mesh.vertices_where(sets="support")) == set(result.sets["support"].nodes)
    assert set(mesh.vertex_attribute(int(load), "sets")) == {"plate", "load", "support"}
    support_edges = {frozenset(edge) for edge in mesh.edges_where(sets="support")}
    assert support_edges == {frozenset(edge) for index, rows in result.sets["support"].elements.items() for edge in result.element_blocks[index].connectivity[rows]}


def test_invalid_imprint_leaves_existing_geometry_intact() -> None:
    panel = Polygon.from_rectangle([0, 0, 0], 2, 1)
    with MeshingSession() as session:
        existing = session.add(panel)
        with pytest.raises(ValueError, match="nonempty name"):
            session.imprint(existing, {"": Point(1, 0.5, 0)})
        assert session.model.get_entities(0) == session.model.occ.get_entities(0)
        assert len(session.model.get_entities(0)) == 4
        session.imprint(existing, {"load": Point(1, 0.5, 0)})
        assert "load" in session.mesh_surface(size=0.4).sets


def test_volume_meshing_accepts_a_rotated_compas_box() -> None:
    box = Box(2, 3, 4, frame=Frame([4, 5, 6], [0, 1, 0], [0, 0, 1]))
    result = mesh_volume(box, size=0.75, family="hex", method="transfinite")
    assert set(block.element_type for block in result.element_blocks if block.dimension == 3) == {5}
    assert np.allclose(result.nodes.min(axis=0), [2, 4, 4.5])
    assert np.allclose(result.nodes.max(axis=0), [6, 6, 7.5])


def test_surface_remeshing_reuses_mesh_edge_nodes() -> None:
    vertices = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [2, 0, 0], [2, 1, 0]]
    mesh = Mesh.from_vertices_and_faces(vertices, [[0, 1, 2, 3], [1, 4, 5, 2]])
    result = mesh_surface(mesh, size=0.25)
    faces = result.to_mesh()
    coordinates = result.nodes
    interface_edges = [(u, v) for u, v in faces.edges() if np.allclose(coordinates[[u, v], 0], 1)]
    assert interface_edges
    assert all(None not in faces.edge_faces((u, v)) for u, v in interface_edges)


def test_volume_remeshing_reuses_volmesh_cell_interfaces() -> None:
    vertices = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1], [2, 0, 0], [2, 1, 0], [2, 0, 1], [2, 1, 1]]
    left = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
    right = [[1, 2, 9, 8], [5, 10, 11, 6], [1, 8, 10, 5], [8, 9, 11, 10], [9, 2, 6, 11], [2, 1, 5, 6]]
    volmesh = VolMesh.from_vertices_and_cells(vertices, [left, right])

    result = mesh_volume(volmesh, size=0.4, family="tet")
    volume = result.to_volmesh()
    interface_faces = [face for face in volume.halffaces() if np.allclose(result.nodes[volume.halfface_vertices(face), 0], 1)]
    assert interface_faces
    assert all(volume.halfface_opposite_cell(face) is not None for face in interface_faces)
