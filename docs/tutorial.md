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
footprint = Polygon.from_rectangle([4, 2, 0], 2, 2)
mesh = mesh_surface(
    plate,
    size=0.4,
    holes=[opening],
    constraints={
        "point_load": Point(3.5, 4, 0),
        "line_support": Line([3, 3, 0], [7, 3, 0]),
        "pressure": footprint,
    },
)

(load_node,) = mesh.sets["point_load"].nodes
for block_index, rows in mesh.sets["pressure"].elements.items():
    pressure_faces = mesh.element_blocks[block_index].connectivity[rows]
```

The plate outline determines the surface orientation. Constraints may touch or
follow the plate or opening boundaries and must be fully covered by the modeled
plate. The caller supplies the pressure footprint and assigns the load values in
the FE model. Mesh indices belong to an individual result, so use the names to
retrieve the sets again after remeshing.

## Imprint constraints on a curved shell

Create or import the shell and its constraints as OCC entities in a `MeshingSession`.
Use `session.imprint(domains, constraints)` before meshing. Both arguments use
Gmsh dimension and tag pairs. Curves and patches must follow the actual shell
geometry. The method resolves the new entity tags after fragmentation and
registers each named group for use through `result.sets`.

The [cylindrical shell example](examples/curved_shell.py) imprints a point and an
arc together with a cylindrical pressure patch. The point and arc meet at a
shared mesh node.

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

## Apply a bearing patch to a solid boundary

Pass a mapping of names to planar COMPAS polygons in `constraints`. Each
polygon must lie on the exterior of the solid. `facet_sides()` gives the
element-block and row indices of each facet and its owning tetrahedron. The
node order gives a normal pointing away from the owning tetrahedron, regardless
of the polygon's winding.

```python
from compas.geometry import Polygon
from compas_gmsh import mesh_volume

footprint = Polygon.from_rectangle([0.5, 0.5, 1.0], 1.0, 1.0)
result = mesh_volume("block.step", size=0.35, constraints={"bearing": footprint})
for side in result.facet_sides("bearing"):
    block_index, cell_row = side.cell
    cell = result.element_blocks[block_index].connectivity[cell_row]
    facet_points = result.nodes[list(side.nodes)]
```

The [STEP bearing example](examples/bearing.py) builds the input solid and
runs the full workflow. For adjacent solids, imprint the volumes together
before meshing and tag their shared CAD surface as a physical group. Its
facets share the same nodes and have two sides, each oriented outward from
its own cell. This lets the FE adapter select the required side by cell.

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
