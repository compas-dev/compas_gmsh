# Constrained plate

Mesh a plate with an opening and a point load, line support, and pressure
footprint. The mesh contains a red node at the point load, blue edges along
the support, and amber faces covering the pressure footprint. The headless script
counts the nodes in `result.sets`. The Desktop script selects the exported
`Mesh` entities with `vertices_where()`, `edges_where()`, and `faces_where()`
using their `sets` attributes.

[![Plate outline and load regions beside the conforming triangle mesh](../assets/images/viewer/plate.png)](../assets/images/viewer/plate.png)

Add `--family quad` to either command to try full-quad recombination.

## Headless script

```sh
uv run --locked python docs/examples/plate.py
```

```{.python title="plate.py"}
--8<-- "docs/examples/plate.py"
```

## COMPAS Desktop script

```sh
python plate.py
```

```{.python title="plate.py"}
--8<-- "docs/examples/viewer/plate.py"
```
