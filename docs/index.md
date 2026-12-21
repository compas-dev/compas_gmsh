# COMPAS Gmsh

![Finite element mesh of a plate](assets/images/plate.png)

`compas_gmsh` generates finite element meshes for COMPAS using the official
[Gmsh](https://gmsh.info/) Python SDK.

The package supports:

- planar and solid mesh generation;
- COMPAS geometry, `Mesh`, and `VolMesh` as meshing inputs;
- node, edge, face, cell, and dimension-filtered element block accessors;
- named mesh sets and outward-oriented face ownership;
- conversion of supported first-order elements to COMPAS `Mesh` and `VolMesh` with searchable `sets` attributes;
- STEP file import and COMPAS BRep import; and
- direct access to the underlying Gmsh model, mesh, and OCC APIs for advanced meshing workflows.

All automated runtime checks are headless. The wrapper does not open the Gmsh
GUI or bundle the Gmsh SDK.

See [How mesh results are structured](api/result-structure.md) for diagrams and
the accessor reference.
