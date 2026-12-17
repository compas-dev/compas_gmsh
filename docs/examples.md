# Examples

## Headless meshing

- [`plate.py`](examples/plate.py) meshes a plate with an opening and named load and support domains.
- [`curved_shell.py`](examples/curved_shell.py) imprints a point, an arc, and a curved patch into a cylindrical shell.
- [`tets.py`](examples/tets.py) generates a tetrahedral solid mesh.
- [`bearing.py`](examples/bearing.py) imprints an exterior bearing patch on a STEP solid and reports the oriented facets and their owners.
- [`feature_sizing.py`](examples/feature_sizing.py) refines a cylinder around its creases, curved wall, and bearing patch, then reports element quality.
- [`brep_cleanup.py`](examples/brep_cleanup.py) demonstrates deterministic cleanup for BRep import.

## COMPAS Desktop

Run these scripts from the repository root in an environment with `compas_gmsh` and `compas_desktop` available.

- [`viewer/plate.py`](examples/viewer/plate.py) opens a top view of the constrained plate. Amber faces mark the pressure footprint, blue element edges mark the line support, and the red node marks the point load.
- [`viewer/tetrahedra.py`](examples/viewer/tetrahedra.py) shows the full tetrahedral solid beside the cells whose centroids lie in one half. Rotate the view to inspect the triangular faces exposed by the selection.

```sh
python docs/examples/viewer/plate.py
python docs/examples/viewer/tetrahedra.py
```
