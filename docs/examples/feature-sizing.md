# Feature-based mesh sizing

Use `MeshSizing` to refine a cylinder at its rims, around its curved wall, and
on a named bearing footprint. Compare the smaller elements in those regions
with the coarser mesh farther away. The terminal reports the number of bearing
facets and the minimum element shape score.

[![Analytic cylinder beside a tetrahedral mesh refined at the rims and bearing footprint](../assets/images/viewer/feature_sizing.png)](../assets/images/viewer/feature_sizing.png)

## Headless script

```sh
uv run --locked python docs/examples/feature_sizing.py
```

```{.python title="feature_sizing.py"}
--8<-- "docs/examples/feature_sizing.py"
```

## COMPAS Desktop script

```sh
python docs/examples/viewer/feature_sizing.py
```

```{.python title="viewer/feature_sizing.py"}
--8<-- "docs/examples/viewer/feature_sizing.py"
```
