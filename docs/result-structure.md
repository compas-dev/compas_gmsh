# How mesh results are structured

The meshing functions and session methods return a [`MeshResult`](api/result.md#compas_gmsh.MeshResult).
It contains the node table, native element connectivity, named sets, and
quality measurements. The result remains available after the session closes.

## Nodes, element blocks, and named sets

[![A four-node plate shown as a numbered node table, two triangle rows in one block, and three colored named sets on the exported Mesh](assets/images/viewer/result-surface.png)](assets/images/viewer/result-surface.png)

Each node has a zero-based index and an original Gmsh tag. For index `i`,
`result.vertices()[i]` contains its XYZ coordinates and `result.node_tags[i]`
contains its tag. Every connectivity entry uses the index into that same
coordinate table.

An [`ElementBlock`](api/result.md#compas_gmsh.ElementBlock) groups elements of
one Gmsh type and order. The illustrated plate has a block of two triangles
in addition to its line and point blocks. Triangle row `0` references nodes
`[1, 2, 3]`. Its full element reference is `(1, 0)`, the index in
`result.element_blocks` and the row within that block.

The `pressure` [`MeshSet`](api/result.md#compas_gmsh.MeshSet) refers to that
triangle through `group.elements[1]`. Its `nodes` array refers to
`[1, 2, 3]` in the shared coordinate table. A set can span multiple blocks.
Use the set name to find the corresponding entities after remeshing, since
the indices and tags can change.

```python
group = result.sets["pressure"]
for block_index, rows in group.elements.items():
    block = result.element_blocks[block_index]
    connectivity = block.connectivity[rows]
    element_points = result.vertices()[connectivity]

mesh = result.to_mesh()
pressure_faces = list(mesh.faces_where(sets="pressure"))
support_edges = list(mesh.edges_where(sets="support"))
load_vertices = list(mesh.vertices_where(sets="load"))
```

In the illustration, amber marks the pressure face, green marks the support
edge, and pink marks the load vertex. A vertex can carry several memberships
in its `sets` list.

## Shared faces and their owners

[![Two hexahedra sharing one amber interface face, then separated to show the two opposite outward normals and the node order for each owning cell](assets/images/viewer/result-volume.png)](assets/images/viewer/result-volume.png)

The joined cells share one face. In the exported `VolMesh`, the face query
yields one face key. The associated halfface gives the first cell, and its
opposite halfface gives the second cell. The two halffaces share the
`sets` attribute.

```python
volume = result.to_volmesh()
for face in volume.faces_where(sets="interface"):
    first_cell = volume.halfface_cell(face)
    other_cell = volume.halfface_opposite_cell(face)
```

`result.face_owners("interface")` returns two
[`FacetOwner`](api/result.md#compas_gmsh.FacetOwner) records for this interface
element. The separated view shows how `owner.nodes` winds in opposite
directions for the two cells, so each arrow points out of its own cell.
`owner.facet` and `owner.cell` are both `(block_index, row_index)` references
in the result. `owner.local_face` gives the face slot within the owning cell.
An exterior face has one owner record.

## Choose an accessor

| What you need | Accessor | What you get |
| --- | --- | --- |
| The current CAD or Gmsh model | `session.model` | Native model API inside the active session |
| Mesh coordinates and native node identifiers | `result.vertices()`, `result.node_tags` | An `(n, 3)` coordinate array and the aligned Gmsh tags |
| Mesh topology | `result.edges()`, `result.faces()`, `result.cells()` | Unique edges and faces by corner indices, plus full cell connectivity in block and row order |
| Native element rows, including higher-order connectivity | `result.blocks(dimension)` | An ordered tuple of matching element blocks |
| The nodes used by a particular block | `result.block_node_indices(block)`, `result.block_nodes(block)` | Unique node indices or their corresponding XYZ coordinates in result order |
| A named domain or constraint | `result.sets[name]` | Node indices and element row arrays keyed by original block index |
| A named face and the outward node order for each owning cell | `result.face_owners(name)` | A tuple of owner records, with one record for each face–cell pair |
| COMPAS topology with selectable named regions | `result.to_mesh()`, `result.to_volmesh()` | A `Mesh` or `VolMesh` with `sets` attributes on the matching entities |
| Keys in an exported set | `vertices_where(sets=name)`, `edges_where(sets=name)`, `faces_where(sets=name)`, `cells_where(sets=name)` | Iterators over matching COMPAS keys, with cell queries available on `VolMesh` |
| Element validity and shape scores | `result.quality` | Measurements indexed by element block, with failing Gmsh tags |

`blocks(dimension)` selects point (`0`), line (`1`), surface (`2`), or
volume (`3`) element blocks. Use `blocks()` to get all blocks in the same
order as `element_blocks`. References from sets, face owners, and quality
reports use that original order. Exported `Mesh` face keys and `VolMesh`
cell keys follow the concatenated rows of their exported blocks.

## Open the illustrations in COMPAS Desktop

Copy the standalone script into `result_structure.py`, then run one of these
commands in the COMPAS Desktop environment.

```sh
python result_structure.py --view surface
python result_structure.py --view volume
```

```{.python title="result_structure.py"}
--8<-- "docs/result-structure/viewer/result_structure.py"
```
