# Tutorial

## Mesh a plate

```python
from compas.geometry import Polygon
from compas_gmsh import mesh_surface

plate = Polygon.from_rectangle([0.0, 0.0, 0.0], 1.0, 1.0)
result = mesh_surface(plate, size=0.2)
```

`size` is an upper bound on the Gmsh target size in the geometry's length
units. `result.vertices()` returns the shared XYZ coordinate table, and
`result.node_tags` gives the native Gmsh tag for each row. Each element block
groups one Gmsh element type and order. Its connectivity uses zero-based
indices into the coordinate table in native local node order. Use
`result.blocks(2)` for the surface blocks and `result.blocks(1)` for the
line element blocks along boundaries and constraints.

## Pass connectivity to an FE backend

Use the coordinate array and the element blocks of the analysis dimension
as the solver input. Keep the lower-dimensional blocks and named sets
available for boundary conditions and loads.

```python
nodes = result.vertices()
blocks = result.blocks(result.dimension)
connectivity_by_type = {block.element_type: block.connectivity for block in blocks}
first_block_indices = result.block_node_indices(blocks[0])
first_block_nodes = result.block_nodes(blocks[0])
```

The node table and connectivity are read-only. `block_node_indices()`
returns the unique indices used by the selected block in ascending order.
`block_nodes()` returns their coordinates in the same order. Connectivity
still indexes the shared table `nodes`. A backend that expects a block-local
node table needs remapped connectivity. Both accessors accept an
`ElementBlock` or its index in `result.element_blocks`.

Use `result.edges()` and `result.faces()` for unique corner connectivity,
including interior edges and faces. `result.cells()` keeps the full volume
element connectivity in block and row order. For mesh editing and adjacency
queries, use `result.to_mesh()` for a COMPAS surface mesh or
`result.to_volmesh()` for a COMPAS volume mesh. See
[How mesh results are structured](api/result-structure.md) for the returned
keys and examples of face ownership.

## Mesh a plate with load and support domains

Use `holes` for polygonal openings and `constraints` for named regions on a
planar COMPAS `Polygon`. Points become mesh nodes. Lines and polylines become
chains of element edges. Polygonal patches contain whole surface elements.
Crossing constraints share the mesh nodes at their intersections. Names carry
over to `result.sets` when the regions are split by the mesher.

```python
from compas.geometry import Line, Point, Polygon
from compas_gmsh import mesh_surface

plate = Polygon.from_rectangle([0, 0, 0], 8, 6)
opening = Polygon.from_rectangle([1, 1, 0], 1, 1)
pressure_footprint = Polygon.from_rectangle([4, 2, 0], 2, 2)
plate_result = mesh_surface(
    plate,
    size=0.4,
    holes=[opening],
    constraints={
        "point_load": Point(3.5, 4, 0),
        "line_support": Line([3, 3, 0], [7, 3, 0]),
        "pressure": pressure_footprint,
    },
)

plate_mesh = plate_result.to_mesh()
(load_vertex,) = plate_mesh.vertices_where(sets="point_load")
support_edges = list(plate_mesh.edges_where(sets="line_support"))
pressure_faces = list(plate_mesh.faces_where(sets="pressure"))
```

The plate outline determines the surface orientation. Constraints may touch or
follow the plate or opening boundaries and must be fully covered by the modeled
plate. The caller supplies the pressure footprint and assigns the load values in
the FE model. Mesh indices belong to an individual result, so use the names to
retrieve the sets again after remeshing.

## Add geometry and constraints in a session

Use `session.add(geometry)` to add COMPAS objects and then call
`session.mesh_surface()` or `session.mesh_volume()`. A `Mesh` supplies faceted
surfaces and a `VolMesh` supplies volumes with shared cell interfaces. Use
planar faces for both data structures.

When you have named constraints, pass the domain and the COMPAS constraint
objects together to `session.imprint()` before meshing.

```python
from compas.geometry import Line, Point, Polygon
from compas_gmsh import MeshingSession

panel = Polygon.from_rectangle([0, 0, 0], 2, 1)
with MeshingSession() as session:
    session.imprint(
        panel,
        {
            "load": Point(1, 0.5, 0),
            "support": Line([0, 0, 0], [0, 1, 0]),
        },
    )
    result = session.mesh_surface(size=0.25)

load_nodes = result.sets["load"].nodes
load_points = result.vertices()[load_nodes]
```

The same call accepts an existing shell BRep and constraints that follow the
shell geometry. The names carry through to `result.sets` after meshing.

The [cylindrical shell example](examples/curved_shell.py) imprints a point and an
arc together with a cylindrical pressure patch. The point and arc meet at a
shared mesh node.

## Mesh a solid

Pass a COMPAS solid such as `Box` or `Cylinder`, a solid `Brep`, a `VolMesh`, or
a STEP path to `mesh_volume()`. For a COMPAS BRep,
the package uses a temporary Open CASCADE `.brep` file if the backend
supports that export. Other backends use STEP. The temporary file is
removed even if import fails.

```python
from compas.geometry import Box
from compas_gmsh import mesh_volume

result = mesh_volume(Box(2, 1, 1), size=0.25)
for block in result.blocks(3):
    print(block.name, len(block.connectivity), len(result.block_node_indices(block)))
```

## Apply a bearing patch to a solid boundary

Pass a mapping of names to planar COMPAS polygons in `constraints`. Each
polygon must lie on the exterior of the solid. `face_owners()` returns a tuple
of `FacetSide` records. Each record identifies the face element and its owning
volume element by block index and row index. Its node loop winds outward
from the owning cell, regardless of the polygon's winding.

```python
from compas.geometry import Box, Polygon
from compas_gmsh import mesh_volume

bearing_footprint = Polygon.from_rectangle([-0.25, -0.25, 0.5], 0.5, 0.5)
bearing_result = mesh_volume(Box(1), size=0.35, constraints={"bearing": bearing_footprint})
for owner in bearing_result.face_owners("bearing"):
    block_index, cell_row = owner.cell
    cell = bearing_result.element_blocks[block_index].connectivity[cell_row]
    face_points = bearing_result.vertices()[list(owner.nodes)]
```

The [STEP bearing example](examples/bearing.md) runs the same workflow with
a STEP input. For adjacent solids, imprint the volumes together and name
their shared surface before meshing. Each interior face element contributes
two owner records, with a node loop oriented outward from each cell. Each
exterior face element contributes one record.

## Find named sets on a COMPAS mesh

`to_mesh()` and `to_volmesh()` copy named set membership to a `sets` list
attribute on the corresponding vertices, edges, faces, and volume cells.
Use the COMPAS attribute filters to select these entities by set name.
An entity can belong to several sets. Read the full list for a face with
`face_attribute(face, "sets")`. Membership is copied wherever the named
entities exist in the exported topology.

```python
# On the solid with a bearing patch
volume = bearing_result.to_volmesh()
bearing_faces = list(volume.faces_where(sets="bearing"))
bearing_cells = {volume.halfface_cell(face) for face in bearing_faces}
```

An interior face appears once in `faces_where()` and shares its attributes
across both halffaces. Use `halfface_opposite_cell(face)` to find the cell on
the other side, or `cells_where(sets=name)` to select cells in a named volume
group. Use `result.sets[name]` when you need the native block and row indices,
and `result.face_owners(name)` when you need each owning cell's outward node
order.

## Choose an element family

Use `family="triangle"` or `family="quad"` to require that family in the
surface mesh. With `family="mixed"`, Gmsh recombines triangles where it can
and can return both triangles and quads. The named sets and planar footprint
checks work with either family.

Hexagons are six-sided surface polygons. The [element families example](examples/element-families.md)
includes a COMPAS hexagonal tiling beside the Gmsh surface meshes. In the
volume API, `family="hex"` selects hexahedra, which are cells with six
quadrilateral faces.

```python
result = mesh_surface(plate, size=0.4, family="quad", holes=[opening], constraints={"pressure": pressure_footprint})
mesh = result.to_mesh()
```

Quad selection uses full-quad recombination by default. On curved or periodic
CAD faces that this algorithm cannot handle, use `family="quad", method="subdivide"`.
Subdivision applies after the initial meshing, so its final elements will
generally be smaller than the requested size.

For solids with compatible block topology, use `family="hex", method="transfinite"`
to size a structured hex mesh. Compatible edge divisions can propagate
refinement across the block. For exact counts, set the curve divisions
through `session.model.mesh` before calling `session.mesh_volume(family="hex")`.

```python
result = mesh_volume("block.step", size=0.25, family="hex", method="transfinite")
volume = result.to_volmesh()
```

The [layered solid example](examples/layered_solid.py) passes layer counts to the
native Gmsh extrusion API in `MeshingSession`. A recombined sweep of triangles
creates prisms, and a sweep of quads creates hexes. Set `family="prism"` or
`family="hex"` to check the result. `family="mixed"` accepts the linear
tetrahedra, hexahedra, prisms, and pyramids from a native volume workflow.
Family checks apply to elements of the requested dimension and raise an error
when Gmsh returns an element outside the selection. Named surface sets can
give the outward-oriented triangle or quad of each owning linear volume cell.

## Size elements around features

Use `MeshSizing` in place of `size` to control the background size, refinement
around CAD features, and sizes on named constraints. For example, pass the
following settings to `mesh_volume()` or `session.mesh_volume()` after naming
a bearing patch `bearing`.

```python
from compas_gmsh import MeshSizing

sizing = MeshSizing(
    background_size=0.75,
    minimum_size=0.12,
    crease_angle=30.0,
    crease_size=0.28,
    elements_per_circle=24,
    local_sizes={"bearing": 0.2},
    transition_distance=0.8,
)
```

Crease detection samples the normal angle between CAD faces that share an
edge. Curvature sizing uses the target number of elements per full turn.
Named regions and detected creases use their target size on the geometry and
transition toward the background size with distance. The finest applicable
target takes precedence, bounded by the minimum and background sizes. Set
`crease_angle=None` to disable crease refinement or `elements_per_circle=0`
to disable curvature sizing. See the [runnable sizing example](examples/feature_sizing.py).

Managed local sizing uses its own Gmsh background field. In a native session,
choose it or supply your own size fields. For volume meshes, managed local
fields work with Gmsh's Delaunay, HXT, and Parallel Delaunay algorithms.

## Check element quality

The [mesh benchmarks](benchmarks.md) show how to compare shape scores,
constraint resolution, and timing across meshing methods.

Every generated mesh has a `result.quality` report for its requested
dimension. The report groups minimum Jacobian determinants and shape scores
by element block, in the same row order as the block's Gmsh element tags.
Invalid elements raise `MeshQualityError`. An optional `minimum_quality`
between zero and one also rejects elements below that shape score.

```python
from compas_gmsh import MeshQualityError, mesh_volume

try:
    result = mesh_volume("block.step", size=0.35, minimum_quality=0.25)
except MeshQualityError as error:
    for measurements in error.report.blocks:
        block = error.result.element_blocks[measurements.block_index]
        print(block.name, measurements.invalid_tags, measurements.below_threshold_tags)
```

The report concerns element geometry. Assess the accuracy of an FE result
with a mesh convergence study for the response of interest.

## Access the native Gmsh model

Use `session.model` for advanced Gmsh operations such as setting up a manual
transfinite mesh or controlling the layers of a sweep. The `mesh_surface()`
and `mesh_volume()` functions manage a session internally.

### Why a context manager?

Gmsh's Python API uses one runtime per process. Native calls share the current
model and process-wide options. Geometry creation, constraint imprinting,
and mesh generation need to work on that same live model.

The `with` block gives those operations an explicit lifetime. On entry,
`MeshingSession` initializes Gmsh and creates a fresh model. On exit, it
finalizes Gmsh even if geometry setup or meshing raises an exception. This
lets the next job start with a fresh runtime and default options.

Only one managed session can be active per process. Entering a nested session
or starting one while another library owns the Gmsh runtime raises
`RuntimeError` and leaves the running job intact. Independent jobs can run
in separate processes.

Use the native model and mesh commands inside the block. The returned
`MeshResult` owns its coordinates, connectivity, named sets, and quality
measurements, so you can pass it to an FE backend or a Viewer after Gmsh has
closed.

### Build a model and read its named sets

```python
from compas.geometry import Polygon
from compas_gmsh import MeshingSession

plate = Polygon.from_rectangle([0, 0, 0], 1, 1)
with MeshingSession("plate") as session:
    session.imprint(plate, {"plate": plate})
    result = session.mesh_surface(size=0.2)

plate_set = result.sets["plate"]
plate_points = result.vertices()[plate_set.nodes]
for block_index, rows in plate_set.elements.items():
    plate_elements = result.element_blocks[block_index].connectivity[rows]
```

Use unique names across all physical groups you want in the result. Each
set indexes its own elements and nodes in the shared result. Element order
and boundary connectivity follow Gmsh's conventions. Use geometry in the
same coordinate system and length units throughout the model.
