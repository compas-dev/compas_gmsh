# Bearing facets on a STEP solid

Write an analytic box to a temporary STEP file and imprint a bearing footprint
on its top face. The headless script reads `result.face_owners("bearing")`
for the outward node order and the owning tetrahedron of each bearing face.
The Desktop script finds the faces with `volume.faces_where(sets="bearing")`
and uses `halfface_cell()` to display those cells separately.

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
python bearing.py
```

```{.python title="bearing.py"}
--8<-- "docs/examples/viewer/bearing.py"
```
