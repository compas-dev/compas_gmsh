# Swept solid

Sweep a base surface into four layers of cells, then name the top surface as a
bearing region. Inspect the cells with `result.blocks(3)` and the outward
node order of the bearing faces with `result.face_owners("bearing")`.
The Viewer selects those faces by their `sets` attribute on the `VolMesh`.
Sweeping a triangular base produces the prisms shown here. Use `--family hex`
to sweep a quadrilateral base into hexahedra.

[![Original solid with its bearing region, four layers of swept prisms, and the cells at the top](../assets/images/viewer/layered_solid.png)](../assets/images/viewer/layered_solid.png)

## Headless script

```sh
uv run --locked python docs/examples/layered_solid.py --family prism
```

```{.python title="layered_solid.py"}
--8<-- "docs/examples/layered_solid.py"
```

## COMPAS Desktop script

```sh
python layered_solid.py --family prism
```

```{.python title="layered_solid.py"}
--8<-- "docs/examples/viewer/layered_solid.py"
```
