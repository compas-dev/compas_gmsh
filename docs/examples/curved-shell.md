# Curved shell

Imprint a point load, a support arc, and a pressure patch onto a cylindrical
shell before meshing. The view shows the original trimmed surfaces beside the
mesh. The Desktop script queries the exported `Mesh` by set name. The blue
edges follow the support arc, the red node marks the point load, and amber faces
cover the pressure patch.

[![Trimmed cylindrical shell beside its imprinted quadrilateral mesh](../assets/images/viewer/curved_shell.png)](../assets/images/viewer/curved_shell.png)

The commands reproduce the quad mesh in the screenshot by subdivision. Choose
`--family triangle` to see the triangulated version.

## Headless script

```sh
uv run --locked python docs/examples/curved_shell.py --family quad
```

```{.python title="curved_shell.py"}
--8<-- "docs/examples/curved_shell.py"
```

## COMPAS Desktop script

The Desktop script trims a cylinder through `compas.geometry.Brep` and uses
the curved face for meshing and display. Run it with a COMPAS BRep backend
such as `compas_occt` or `compas_occ`.

```sh
python curved_shell.py --family quad
```

```{.python title="curved_shell.py"}
--8<-- "docs/examples/viewer/curved_shell.py"
```
