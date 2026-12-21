# Volume mesh of a box

Mesh an analytic box with tetrahedra. `result.blocks(3)` selects the volume
element blocks and `result.vertices()` returns their shared node table.
The Viewer uses `result.to_volmesh()` to display the full mesh and the cells
with centroids in one half of the box.

[![Analytic box, full tetrahedral mesh, and half of the cells](../assets/images/viewer/tetrahedra.png)](../assets/images/viewer/tetrahedra.png)

Add `--family hex` to either command to build a structured hexahedral grid
with transfinite meshing.

[![Analytic box, full hexahedral mesh, and half of the structured grid](../assets/images/viewer/structured_hex.png)](../assets/images/viewer/structured_hex.png)

## Headless script

```sh
uv run --locked python docs/examples/tets.py
```

```{.python title="tets.py"}
--8<-- "docs/examples/tets.py"
```

## COMPAS Desktop script

```sh
python tetrahedra.py
```

```{.python title="tetrahedra.py"}
--8<-- "docs/examples/viewer/tetrahedra.py"
```
