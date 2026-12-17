# Tutorial

## Mesh a plate

```python
from compas.geometry import Polygon
from compas_gmsh import mesh_surface

plate = Polygon.from_rectangle([0.0, 0.0, 0.0], 1.0, 1.0)
result = mesh_surface(plate, size=0.2)
mesh = result.to_mesh()
```

`size` is an upper bound on the Gmsh target size, in the geometry's length
units. Each row in `result.nodes` contains three coordinates. Each block in
`result.element_blocks` contains the elements of one Gmsh type. Its connectivity
uses zero-based indices into `result.nodes` in native Gmsh node order. The result
includes boundary elements alongside the plate triangles. `result.node_tags`
gives the native Gmsh tag for each node row. `to_mesh()` converts
first-order triangular and quadrilateral surface results to a COMPAS `Mesh`.

## Mesh a solid

Pass a STEP path or a COMPAS BRep to `mesh_volume()`. A BRep needs a working
STEP exporter such as COMPAS OCC. The package removes the intermediate STEP
file after import, including on error.

```python
from compas_gmsh import mesh_volume

result = mesh_volume("solid.step", size=0.25)
for block in result.element_blocks:
    if block.dimension == 3:
        print(block.name, len(block.connectivity))
```

## Access the native Gmsh model

Use `MeshingSession` when you need to build geometry, establish physical
groups, or configure meshing with native Gmsh calls. Gmsh state belongs to
one session at a time. The geometry and mesh live inside the `with` block.
The returned coordinates, connectivity, and named sets remain readable after
the session closes.

```python
from compas_gmsh import MeshingSession

with MeshingSession("plate") as session:
    model = session.model
    plate = model.occ.add_rectangle(0.0, 0.0, 0.0, 1.0, 1.0)
    model.occ.synchronize()
    model.add_physical_group(2, [plate], name="plate")
    result = session.mesh_surface(size=0.2)

plate_set = result.sets["plate"]
plate_points = result.nodes[plate_set.nodes]
for block_index, rows in plate_set.elements.items():
    plate_elements = result.element_blocks[block_index].connectivity[rows]
```

Use unique names across all physical groups you want in the result. Each
set indexes its own elements and nodes in the shared result. Element order
and boundary connectivity follow Gmsh's conventions. Use geometry in the
same coordinate system and length units throughout the model.
