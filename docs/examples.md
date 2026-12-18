# Examples

Each COMPAS Desktop script runs its headless counterpart and places the source geometry to the left of the resulting mesh.

For a side-by-side comparison, run [`viewer/element_families.py`](examples/viewer/element_families.py). The upper row compares triangles, mixed triangles and quads, and quads made by recombination or subdivision on the same constrained plate. The last panel shows a hexagonal tiling of the plate outline. Green faces are regular six-sided polygons, and grey faces are clipped at the boundary. The lower row shows tetrahedra, structured and swept hexahedra, swept prisms, and a mixed mesh with an amber pyramid transition. Both source shapes are at the left.

The hexagonal tiling is a COMPAS polygon mesh. The named FEA constraints and Gmsh element quality scores apply to the finite element meshes in the other panels.

[![COMPAS Desktop gallery of source geometry, triangles, quads, hexagonal tiling, and five volume meshing options](assets/images/viewer/element_families.png)](assets/images/viewer/element_families.png)

| Headless script | Desktop script | What to inspect |
| --- | --- | --- |
| [`element_families.py`](examples/element_families.py) | [`viewer/element_families.py`](examples/viewer/element_families.py) | Compare all supported element families and methods in one scene. |
| [`plate.py`](examples/plate.py) | [`viewer/plate.py`](examples/viewer/plate.py) | Compare the plate and opening boundaries, pressure polygon, support line, and load point with their mesh counterparts. `--family quad` recombines the surface into quads. |
| [`curved_shell.py`](examples/curved_shell.py) | [`viewer/curved_shell.py`](examples/viewer/curved_shell.py) | Compare the trimmed cylindrical faces, support arc, and load point with the imprinted mesh. `--family quad` subdivides the surface into quads. |
| [`tets.py`](examples/tets.py) | [`viewer/tetrahedra.py`](examples/viewer/tetrahedra.py) | Compare the analytic box with the full volume mesh and the cells whose centroids lie in one half. `--family hex` uses a structured grid. |
| [`layered_solid.py`](examples/layered_solid.py) | [`viewer/layered_solid.py`](examples/viewer/layered_solid.py) | Compare the solid with four layers of hexahedra (`--family hex`) or prisms (`--family prism`). The cells that own the bearing facets are shown separately. |
| [`bearing.py`](examples/bearing.py) | [`viewer/bearing.py`](examples/viewer/bearing.py) | Compare the box used to write the STEP solid and its bearing polygon with the amber facets and their owning tetrahedra. |
| [`feature_sizing.py`](examples/feature_sizing.py) | [`viewer/feature_sizing.py`](examples/viewer/feature_sizing.py) | Compare the analytic cylinder and bearing polygon with the local element sizes around the rims, wall, and bearing patch. The terminal reports the minimum shape score. |
| [`brep_cleanup.py`](examples/brep_cleanup.py) | [`viewer/brep_cleanup.py`](examples/viewer/brep_cleanup.py) | Compare the original BRep and bearing polygon with the mesh, bearing facets, and owning tetrahedra after Gmsh has finalized. |
| [`mesh_benchmark.py`](examples/mesh_benchmark.py) | [`viewer/mesh_benchmark.py`](examples/viewer/mesh_benchmark.py) | Inspect the [mesh benchmark](benchmarks.md) geometries and reference meshes. |

## Desktop screenshots

Each screenshot opens at full size.

<div class="grid cards" markdown>

-   **Constrained plate**

    [![Plate outline with hole, point load, line support and pressure patch beside the triangular mesh](assets/images/viewer/plate.png)](assets/images/viewer/plate.png)

-   **Curved shell with quads**

    [![Original cylindrical shell surfaces beside an imprinted quadrilateral surface mesh](assets/images/viewer/curved_shell.png)](assets/images/viewer/curved_shell.png)

-   **Tetrahedral box**

    [![Source box, full tetrahedral mesh and one half of the interior cells](assets/images/viewer/tetrahedra.png)](assets/images/viewer/tetrahedra.png)

-   **Structured hexahedral box**

    [![Source box, full hexahedral mesh and one half of the structured grid](assets/images/viewer/structured_hex.png)](assets/images/viewer/structured_hex.png)

-   **Swept prisms**

    [![Original solid with its bearing patch, a swept prismatic mesh and the bearing cells](assets/images/viewer/layered_solid.png)](assets/images/viewer/layered_solid.png)

-   **Bearing facets**

    [![Analytical box with bearing footprint beside the tetrahedral mesh and its bearing cells](assets/images/viewer/bearing.png)](assets/images/viewer/bearing.png)

-   **Feature sizing**

    [![Analytical cylinder beside the mesh with local refinement at the boundary rims and bearing patch](assets/images/viewer/feature_sizing.png)](assets/images/viewer/feature_sizing.png)

-   **BRep import and cleanup**

    [![Original BRep box beside its imported and meshed solid, with bearing facets and their owning cells](assets/images/viewer/brep_cleanup.png)](assets/images/viewer/brep_cleanup.png)

</div>

## Run the Viewer examples

Run the scripts from the repository root in an environment with `compas_gmsh` and `compas_desktop`. Use the COMPAS version or branch specified by your Desktop installation. The curved shell and BRep previews also require `compas_occ` with its Open CASCADE bindings.

```sh
python docs/examples/viewer/element_families.py
python docs/examples/viewer/plate.py --family quad
python docs/examples/viewer/curved_shell.py --family quad
python docs/examples/viewer/tetrahedra.py --family hex
python docs/examples/viewer/layered_solid.py --family prism
```
