# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## Unreleased

### Added

* Accept COMPAS geometry, `Mesh`, and `VolMesh` in meshing sessions, including COMPAS objects as named imprint constraints.
* Add mesh topology, dimension-filtered block, and block node accessors to `MeshResult`.
* Copy named set membership to the `sets` attributes of exported COMPAS meshes and volume meshes.

### Changed

* The `/latest/` documentation now tracks `main`, and the site defaults to `/stable/` for the latest release.
* Restored the table of contents on the API reference pages.
* Made the COMPAS Desktop examples runnable as standalone scripts.
* Used native `.brep` exchange for OCC-backed BReps, with STEP for other backends.
* Use `MeshResult.face_owners()` to find the cells and outward node order for a named face set. `facet_sides()` remains available for compatibility.
* **Breaking:** Replace `FacetSide` imports and type annotations with `FacetOwner`, the class returned by the face ownership methods.

### Removed


## [0.5.0] 2026-12-18

### Added

* Added real headless meshing, STEP import, option, cleanup, and installed-wheel verification.
* Added package typing with a `py.typed` marker and blocking Pyright checks.
* Added `mesh_surface`, `mesh_volume`, and `MeshingSession` for finite element meshing.
* Added a shared mesh result with typed connectivity and named physical groups.
* Added polygonal openings and conforming point, line, and area constraints for planar plate meshes.
* Added planar footprint validation against the requested tolerance using Shapely.
* Added COMPAS Desktop examples for inspecting plate constraints and tetrahedral cells.
* Added conforming OCC constraints on curved shells and solids, including exterior bearing patches and oriented tetrahedral facet sides.
* Added feature-based mesh sizing for CAD creases, curvature, and named constraint domains.
* Added element validity and shape reports with native element tags and a configurable shape threshold.
* Added linear element family selection, quad recombination and subdivision, and structured hex meshing.
* Added oriented facet ownership and COMPAS VolMesh conversion for linear tetrahedra, hexahedra, prisms, and pyramids.
* Added repeatable mesh benchmarks and COMPAS Desktop screenshots for the documentation examples.

### Changed

* Modernized the package contract for Python 3.12+, COMPAS 3, NumPy 1.26+, and the official Gmsh 5.x PyPI SDK.
* Enabled local volume mesh sizing with Gmsh 5's Parallel Delaunay mesher.
* Routed BRep import through the COMPAS STEP export contract with deterministic temporary-file cleanup.
* Updated local development to use a committed uv lock and thin Invoke task aliases.
* Updated the documentation to use strict, offline MkDocs builds and Markdown/NumPy docstrings.
* Updated the verified macOS ARM64 CI target to the supported macOS 15 runner.
* Updated CI and release workflows to use COMPAS Actions v2 and published COMPAS 3 dependencies.
* Label Dependabot security updates so they pass the changelog check.
* Consolidated CI support files and used the project's locked Pyright for wheel typing checks.
* Added a release PR workflow and PyPI trusted publishing for verified distributions.

### Removed

* Removed the `ShapeModel` and `CSGModel` APIs for standalone solid modeling.
* Removed `Model`, `MeshModel`, `MeshOptions`, and the element-by-element converters.
* Removed the duplicate Conda Gmsh environment and the ambiguous GPL-3.0 wrapper license file.


## [0.4.6] 2026-03-17

### Added

* Added `compas_gmsh.models.Model.find_points_within_distance_of_location`.
* Added `compas_gmsh.models.Model.find_points_within_horizontal_distance_of_location`.

### Changed

* Changed doc system to mkdocs.

### Removed


## [0.4.5] 2025-12-02

### Added

### Changed

* Fixed bug related to implicit healing of shapes in `compas_gmsh.models.mesh.MeshModel.generate`.

### Removed


## [0.4.4] 2025-06-24

### Added

* Added support for `.brep` files for easier exchange with OCC geometries.

### Changed

### Removed


## [0.4.3] 2025-06-13

### Added

* Added implementation for `compas_gmsh.models.Model.from_brep`.

### Changed

### Removed


## [0.4.2] 2024-05-13

### Added

### Changed

* Updated github workflows to latest version.

### Removed


## [0.4.1] 2022-10-07

### Added

### Changed

### Removed


## [0.4.0] 2022-10-07

### Added

* Added `compas_gmsh.models.Model.options.mesh.algorithm`.
* Added `compas_gmsh.models.Model.options.mesh.lmin`.
* Added `compas_gmsh.models.Model.options.mesh.lmax`.
* Added `compas_gmsh.models.Model.options.mesh.mesh_only_empty`.
* Added `compas_gmsh.models.Model.options.mesh.meshsize_extend_from_boundary`.
* Added `compas_gmsh.models.Model.options.mesh.meshsize_min`.
* Added `compas_gmsh.models.Model.options.mesh.meshsize_max`.
* Added `compas_gmsh.models.Model.options.mesh.meshsize_from_curvature`.
* Added `compas_gmsh.models.Model.options.mesh.meshsize_from_points`.
* Added `compas_gmsh.models.Model.options.mesh.min_nodes_circle`.
* Added `compas_gmsh.models.Model.options.mesh.min_nodes_curve`.
* Added `compas_gmsh.models.Model.from_step`.

### Changed

### Removed

* Removed `compas_gmsh.models.Model.mesh_lmin`.
* Removed `compas_gmsh.models.Model.mesh_lmax`.

