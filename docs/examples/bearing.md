# Bearing facets on a STEP solid

Write an analytic box to a temporary STEP file and imprint a bearing footprint
on its top face. After meshing, `facet_sides("bearing")` identifies each
outward-oriented facet and its owning tetrahedron. The Viewer highlights the
footprint facets and displays those cells separately.

[![STEP source box with its bearing footprint beside the tetrahedral mesh and bearing cells](../assets/images/viewer/bearing.png)](../assets/images/viewer/bearing.png)

## Headless script

```sh
uv run --locked python docs/examples/bearing.py
```

```{.python title="bearing.py"}
--8<-- "docs/examples/bearing.py"
```

## COMPAS Desktop script

```sh
python docs/examples/viewer/bearing.py
```

```{.python title="viewer/bearing.py"}
--8<-- "docs/examples/viewer/bearing.py"
```
