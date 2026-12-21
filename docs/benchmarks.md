# Mesh benchmarks

The [benchmark script](benchmarks/mesh_benchmark.py) exercises mesh generation,
element quality checks, and named constraints through the same APIs used by the
examples. It writes one CSV row per configuration.

## Run the trials

```sh
uv run --locked python docs/benchmarks/mesh_benchmark.py
uv run --locked python docs/benchmarks/mesh_benchmark.py --scale dense --threads 8 --trials 3 > mesh-benchmark.csv
```

The default reference run uses one thread and three trials. Use `--case plate`,
`--case cylinder`, or `--case hex` to run a single geometry. To measure thread
scaling, repeat the same case and scale with different values of `--threads`.

- **Generation** is the time spent in Gmsh's mesh generator, including its mesh optimization.
- **Quality** is the time Gmsh spends measuring `minDetJac` and `minSICN`.
- **Total** includes CAD setup, generation, quality checks, and extraction
  into `MeshResult`. The shape statistics and geometry checks run after this
  timer stops. Viewer rendering and conversions to `Mesh` or `VolMesh` are outside the trial.
- **Shape p05** is the score at or below which about 5% of the elements fall.
  Higher is better within the same element family. **Minimum** reports the worst
  shape score. **Invalid** reports the largest invalid-element count across the repeats.

The CSV reports medians across the repeats for counts, timings, and shape
statistics. Check element counts and the resolution at loads when comparing
methods. For a solver comparison, repeat at several resolutions and check
convergence of the quantities of interest.

## What to inspect

The screenshots show the reference cases from the [COMPAS Desktop script](#compas-desktop-script).
Save that code block as `mesh_benchmark.py` and run it in the
[COMPAS Desktop environment](examples/index.md#run-the-viewer-examples).

### Constrained plate

Compare Frontal-Delaunay and Delaunay on the same plate and target size, then
try the all-quad subdivision route. Its initial target is twice the triangle
target because subdivision splits the initial elements. The script checks
the point-load coordinates, the support-line length, and the pressure area.

```sh
python mesh_benchmark.py --case plate --variant frontal
```

[![Source plate with an opening, point load, line support and pressure patch beside the reference triangle mesh](assets/images/viewer/benchmark_plate.png)](assets/images/viewer/benchmark_plate.png)

### Cylinder with a bearing patch

Compare uniform sizing with refinement at the rims, curved wall, and named
bearing patch. The `local-optimized` variant keeps the local size settings and
raises the Gmsh tetrahedral optimization threshold to 0.6. Compare shape p05,
the worst shape score, and the median bearing-facet edge length. The script
also checks that the bearing facets cover the unit-square footprint.
It reads the outward node loops through `result.face_owners("bearing")`.
The Desktop view selects the bearing faces through their `sets` attribute on
the exported `VolMesh`.

```sh
python mesh_benchmark.py --case cylinder --variant local
```

[![Analytical cylinder beside the locally refined tetrahedral mesh and its amber bearing cells](assets/images/viewer/benchmark_cylinder.png)](assets/images/viewer/benchmark_cylinder.png)

### Structured hexahedral box

The unit box uses 20 divisions per edge in the reference run and 100 in the
dense run, giving exactly 8,000 and 1,000,000 cells. This isolates structured
generation and quality-check costs on regular elements.

```sh
python mesh_benchmark.py --case hex
```

[![Original box beside the exterior quads of its structured hexahedral mesh](assets/images/viewer/benchmark_hex.png)](assets/images/viewer/benchmark_hex.png)

## Sample results

These are medians of three dense runs with Gmsh 5.0.0 on Apple Silicon macOS,
with eight Gmsh threads requested. Every run had zero invalid elements.

| Trial | Elements | Generation (s) | Quality (s) | Total (s) | Shape p05 | Shape minimum |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Plate · Frontal-Delaunay | 115,640 | 0.186 | 0.098 | 0.315 | 0.979 | 0.775 |
| Plate · Delaunay | 131,192 | 0.202 | 0.111 | 0.349 | 0.868 | 0.649 |
| Plate · Quad subdivision | 58,600 | 0.785 | 0.085 | 0.893 | 0.872 | 0.624 |
| Cylinder · Uniform | 100,612 | 0.115 | 0.052 | 0.188 | 0.508 | 0.268 |
| Cylinder · Local refinement | 207,633 | 0.290 | 0.109 | 0.444 | 0.505 | 0.291 |
| Cylinder · Local refinement + optimization | 199,511 | 0.379 | 0.104 | 0.527 | 0.666 | 0.312 |
| Box · Structured hexahedra | 1,000,000 | 1.286 | 4.922 | 6.557 | 1.000 | 1.000 |

On the plate, Frontal-Delaunay produced the better-shaped triangle mesh at
the requested size. The cylinder's median bearing edge length fell from 0.100
to 0.033 with local refinement. Stronger optimization improved the cylinder's
shape p05 from 0.505 to 0.666 at the same bearing resolution. For the million
hexahedra, quality measurement took about three quarters of the total time.

## Headless script

```{.python title="mesh_benchmark.py"}
--8<-- "docs/benchmarks/mesh_benchmark.py"
```

## COMPAS Desktop script

```{.python title="mesh_benchmark.py"}
--8<-- "docs/benchmarks/viewer/mesh_benchmark.py"
```
