# Examples

## Headless meshing

- [`plate.py`](examples/plate.py) meshes a plate with an opening and named load and support domains.
- [`tets.py`](examples/tets.py) generates a tetrahedral solid mesh.
- [`brep_cleanup.py`](examples/brep_cleanup.py) demonstrates deterministic cleanup for BRep import.

## COMPAS Desktop

Run these scripts from the repository root in an environment with `compas_gmsh` and `compas_desktop` available.

- [`viewer/plate.py`](examples/viewer/plate.py) opens a top view of the constrained plate. Amber faces mark the pressure footprint, blue element edges mark the line support, and the red node marks the point load.
- [`viewer/tetrahedra.py`](examples/viewer/tetrahedra.py) shows the full tetrahedral solid beside the cells whose centroids lie in one half. Rotate the view to inspect the triangular faces exposed by the selection.

```sh
python docs/examples/viewer/plate.py
python docs/examples/viewer/tetrahedra.py
```
