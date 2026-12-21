# Element families

Compare triangle and quadrilateral meshes on the same constrained plate.
The lower row uses the same box for tetrahedra, structured and swept
hexahedra, swept prisms, and a mixed mesh with an amber pyramid transition.

The upper-right panel shows a COMPAS polygonal tiling. Green faces are regular
hexagons and grey faces are clipped at the boundary. The other mesh panels show
Gmsh elements with finite element connectivity and quality measurements.
The examples use `result.blocks(2)` and `result.blocks(3)` to check the
element families and `result.face_owners("interface")` to check the swept
solid's shared faces.

[![Element family gallery with the source plate and box at left, surface meshes above, and volume meshes below](../assets/images/viewer/element_families.png)](../assets/images/viewer/element_families.png)

## Headless script

```sh
uv run --locked python docs/examples/element_families.py
```

```{.python title="element_families.py"}
--8<-- "docs/examples/element_families.py"
```

## COMPAS Desktop script

```sh
python element_families.py
```

```{.python title="element_families.py"}
--8<-- "docs/examples/viewer/element_families.py"
```
