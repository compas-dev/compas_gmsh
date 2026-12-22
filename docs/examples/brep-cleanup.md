# BRep import and cleanup

Pass a COMPAS BRep directly to `mesh_volume()`. The wrapper exchanges the
native Open CASCADE geometry through a temporary `.brep` file and finalizes Gmsh before returning.
Use `result.blocks(3)` to read the tetrahedral connectivity.
The Viewer displays the original BRep, the detached `VolMesh`, and the cells
found using its `bearing` face set.

[![Original BRep beside the imported tetrahedral mesh with a bearing patch and its owning cells](../assets/images/viewer/brep_cleanup.png)](../assets/images/viewer/brep_cleanup.png)

Run both scripts in a Python environment with a COMPAS BRep backend such as
`compas_occt` or `compas_occ`.

## Headless script

```sh
python docs/examples/brep_cleanup.py
```

```{.python title="brep_cleanup.py"}
--8<-- "docs/examples/brep_cleanup.py"
```

## COMPAS Desktop script

```sh
python brep_cleanup.py
```

```{.python title="brep_cleanup.py"}
--8<-- "docs/examples/viewer/brep_cleanup.py"
```
