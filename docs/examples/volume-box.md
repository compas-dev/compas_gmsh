# Volume mesh of a box

Mesh an analytic box with tetrahedra. The Viewer shows the unmeshed box, the
full mesh, and the cells with centroids in one half of the box so you can
inspect the interior.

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
python docs/examples/viewer/tetrahedra.py
```

```{.python title="viewer/tetrahedra.py"}
--8<-- "docs/examples/viewer/tetrahedra.py"
```
