# COMPAS Gmsh

![Finite element mesh of a plate](assets/images/plate.png)

`compas_gmsh` generates finite element meshes for COMPAS using the official
[Gmsh](https://gmsh.info/) Python SDK.

The package supports:

- planar and solid mesh generation;
- conversion of Gmsh meshes to COMPAS data structures;
- STEP import, including temporary STEP exchange from a COMPAS BRep; and
- direct access to the underlying Gmsh model, mesh, and OCC APIs for advanced meshing workflows.

All automated runtime checks are headless. The wrapper does not open the Gmsh
GUI or bundle the Gmsh SDK.
