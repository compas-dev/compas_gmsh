# Examples

Choose an example to see its mesh, read the code, and run it with or without COMPAS Desktop.

## Desktop screenshots

<div class="grid cards" markdown>

-   [Element families](element-families.md)

    [![Surface and volume element families side by side](../assets/images/viewer/element_families.png)](element-families.md)

-   [Constrained plate](plate.md)

    [![Triangular plate mesh with an opening and named constraints](../assets/images/viewer/plate.png)](plate.md)

-   [Curved shell](curved-shell.md)

    [![Cylindrical shell with a quadrilateral mesh](../assets/images/viewer/curved_shell.png)](curved-shell.md)

-   [Volume mesh of a box](volume-box.md)

    [![Tetrahedral box mesh and a cutaway](../assets/images/viewer/tetrahedra.png)](volume-box.md)

-   [Swept solid](layered-solid.md)

    [![Four layers of swept prisms and their bearing cells](../assets/images/viewer/layered_solid.png)](layered-solid.md)

-   [Bearing facets on a STEP solid](bearing.md)

    [![Bearing facets and their tetrahedral owners](../assets/images/viewer/bearing.png)](bearing.md)

-   [Feature-based mesh sizing](feature-sizing.md)

    [![Cylinder refined at its rims and bearing patch](../assets/images/viewer/feature_sizing.png)](feature-sizing.md)

-   [BRep import and cleanup](brep-cleanup.md)

    [![Original BRep next to its meshed solid](../assets/images/viewer/brep_cleanup.png)](brep-cleanup.md)

-   [Mesh benchmarks](../benchmarks.md)

    [![Original box beside a structured hexahedral benchmark mesh](../assets/images/viewer/benchmark_hex.png)](../benchmarks.md)

</div>

## Run the Viewer examples

Run the commands from the repository root. The headless examples use the
[project environment](../installation.md#development). For the Viewer scripts,
use a Python environment with `compas_gmsh`, `compas_desktop`, and the COMPAS
version required by your Desktop installation. The curved shell Viewer and
both BRep import scripts also require `compas_occ` with its Open CASCADE bindings.

Keep the repository directory structure when running a Viewer script. It
loads the corresponding headless script through the [shared Viewer helper](viewer/_meshes.py).
