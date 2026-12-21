import gmsh
import numpy as np
import pytest

from compas_gmsh import MeshingSession
from compas_gmsh import VolumeFamily


@pytest.mark.parametrize(("family", "volume_type", "cap_nodes"), [("hex", 5, 4), ("prism", 6, 3)])
def test_layered_solids_have_conforming_bearing_facets(family: VolumeFamily, volume_type: int, cap_nodes: int) -> None:
    with MeshingSession() as session:
        model = session.model
        base = model.occ.add_rectangle(0, 0, 0, 1, 1)
        top, *_ = model.occ.extrude([(2, base)], 0, 0, 1, numElements=[2], recombine=True)
        model.occ.synchronize()
        if family == "hex":
            for _, edge in model.get_boundary([(2, base)], oriented=False):
                model.mesh.set_transfinite_curve(edge, 4)
            model.mesh.set_transfinite_surface(base)
            model.mesh.set_recombine(2, base)
        model.add_physical_group(2, [top[1]], name="bearing")
        result = session.mesh_volume(size=0.35, family=family)

    (cells,) = [block for block in result.element_blocks if block.dimension == 3]
    assert cells.element_type == volume_type
    assert result.quality is not None and result.quality.passed
    volume = result.to_volmesh()
    assert volume.number_of_cells() == len(cells.tags)
    sides = result.face_owners("bearing")
    assert len(sides) == sum(len(rows) for rows in result.sets["bearing"].elements.values()) > 0
    assert {len(side.nodes) for side in sides} == {cap_nodes}
    assert all(set(side.nodes) <= set(volume.cell_vertices(side.cell[1])) for side in sides)
    positions = result.nodes[np.asarray([side.nodes for side in sides])]
    assert np.allclose(positions[..., 2], 1)
    assert np.all(np.cross(positions[:, 1] - positions[:, 0], positions[:, 2] - positions[:, 0])[:, 2] > 0)


def test_mixed_family_accepts_native_tetrahedra_and_prisms() -> None:
    with MeshingSession() as session:
        model = session.model
        base = model.occ.add_rectangle(0, 0, 0, 1, 1)
        _, swept, *_ = model.occ.extrude([(2, base)], 0, 0, 1, numElements=[2], recombine=True)
        box = (3, model.occ.add_box(2, 0, 0, 1, 1, 1))
        model.occ.synchronize()
        boundary = model.get_boundary([swept, box], oriented=False)
        model.add_physical_group(2, [tag for _, tag in boundary], name="boundary")
        model.add_physical_group(3, [swept[1]], name="swept")
        model.add_physical_group(3, [box[1]], name="box")
        result = session.mesh_volume(size=0.4, family="mixed")
        with pytest.raises(RuntimeError, match="Requested element family 'hex'"):
            session.mesh_volume(size=0.4, family="hex")

    blocks = [block for block in result.element_blocks if block.dimension == 3]
    assert {block.element_type for block in blocks} == {4, 6}
    sides = result.face_owners("boundary")
    assert {result.element_blocks[side.cell[0]].element_type for side in sides} == {4, 6}
    assert {len(side.nodes) for side in sides} == {3, 4}
    assert len(sides) == sum(len(rows) for rows in result.sets["boundary"].elements.values())
    volume = result.to_volmesh()
    assert volume.number_of_cells() == sum(len(block.tags) for block in blocks)
    assert {frozenset(volume.halfface_vertices(face)) for face in volume.faces_where(sets="boundary")} == {frozenset(side.nodes) for side in sides}
    for name in ("swept", "box"):
        expected = {frozenset(row) for index, rows in result.sets[name].elements.items() for row in result.element_blocks[index].connectivity[rows]}
        assert expected
        assert {frozenset(volume.cell_vertices(cell)) for cell in volume.cells_where(sets=name)} == expected
    (first, second) = blocks
    assert set(volume.cell_vertices(len(first.tags))) == set(second.connectivity[0])
    assert result.cells() == tuple(tuple(row) for block in blocks for row in block.connectivity.tolist())
    faces = {frozenset(face) for face in result.faces()}
    assert len(faces) == len(result.faces())
    assert faces == {frozenset(volume.halfface_vertices(face)) for face in volume.halffaces()}
    assert len(faces) > sum(len(block.tags) for block in result.blocks(2))
    assert {tuple(edge) for edge in result.edges().tolist()} == {tuple(sorted(edge)) for edge in volume.edges()}


def test_quad_family_restores_recombination_options() -> None:
    with MeshingSession() as session:
        model = session.model
        model.occ.add_rectangle(0, 0, 0, 1, 1)
        gmsh.option.set_number("Mesh.RecombinationAlgorithm", 0)
        result = session.mesh_surface(size=0.3, family="quad", method="subdivide")
        assert gmsh.option.get_number("Mesh.RecombineAll") == 0
        assert gmsh.option.get_number("Mesh.RecombinationAlgorithm") == 0
        assert gmsh.option.get_number("Mesh.SubdivisionAlgorithm") == 0
        model.mesh.clear()
        native = session.mesh_surface(size=0.3)

    assert {block.element_type for block in result.element_blocks if block.dimension == 2} == {3}
    assert {block.element_type for block in native.element_blocks if block.dimension == 2} == {2}
