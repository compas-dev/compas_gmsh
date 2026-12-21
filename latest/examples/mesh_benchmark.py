"""Compare Gmsh generation time and element quality on three FE geometries."""

import csv
import sys
from argparse import ArgumentParser
from collections.abc import Callable
from platform import machine
from platform import platform
from statistics import median
from time import perf_counter
from typing import Literal
from unittest.mock import patch

import gmsh
import numpy as np

from compas.geometry import Box
from compas.geometry import Cylinder
from compas.geometry import Frame
from compas.geometry import Line
from compas.geometry import Point
from compas.geometry import Polygon
from compas_gmsh import MeshingSession
from compas_gmsh import MeshQualityError
from compas_gmsh import MeshResult
from compas_gmsh import MeshSizing

# ----------------------------------------------------------------------------
# Setup
# ----------------------------------------------------------------------------

Case = Literal["plate", "cylinder", "hex"]
Variant = Literal["frontal", "delaunay", "subdivision", "uniform", "local", "local-optimized", "transfinite"]
CASES: dict[Case, tuple[Variant, ...]] = {
    "plate": ("frontal", "delaunay", "subdivision"),
    "cylinder": ("uniform", "local", "local-optimized"),
    "hex": ("transfinite",),
}
PLATE = Polygon.from_rectangle([0, 0, 0], 8, 6)
OPENING = Polygon.from_rectangle([1, 1, 0], 1, 1)
PRESSURE = Polygon.from_rectangle([4, 2, 0], 2, 2)
LINE_SUPPORT = Line([3, 3, 0], [7, 3, 0])
POINT_LOAD = Point(3.5, 4, 0)
CYLINDER = Cylinder(radius=2, height=2, frame=Frame([0, 0, 1]))
BEARING = Polygon.from_rectangle([-0.5, -0.5, 2], 1, 1)
BOX = Box(1.0, frame=Frame([0.5, 0.5, 0.5]))


# ----------------------------------------------------------------------------
# Meshing and timing helpers
# ----------------------------------------------------------------------------


def _plate(session: MeshingSession, variant: Variant, dense: bool) -> MeshResult:
    model = session.model
    outline = session.add_polygon(PLATE)
    opening = session.add_polygon(OPENING)
    domains, _ = model.occ.cut([(2, outline)], [(2, opening)])
    session.imprint(domains, {"pressure": PRESSURE, "line_support": LINE_SUPPORT, "point_load": POINT_LOAD})
    size = 0.031 if dense else 0.22
    gmsh.option.set_number("Mesh.Algorithm", 5 if variant == "delaunay" else 6)
    if variant == "subdivision":
        return session.mesh_surface(size=2 * size, family="quad", method="subdivide")
    return session.mesh_surface(size=size, family="triangle")


def _cylinder(session: MeshingSession, variant: Variant, dense: bool) -> MeshResult:
    session.imprint(CYLINDER, {"bearing": BEARING})
    gmsh.option.set_number("Mesh.Algorithm3D", 11)
    size = 0.10 if dense else 0.40
    if variant == "uniform":
        sizing = MeshSizing(background_size=size, minimum_size=size / 10, crease_angle=None, elements_per_circle=0)
        return session.mesh_volume(sizing=sizing, family="tet")
    if variant == "local-optimized":
        gmsh.option.set_number("Mesh.OptimizeThreshold", 0.6)
    sizing = MeshSizing(
        background_size=size,
        minimum_size=size / 10,
        crease_size=size / 3,
        elements_per_circle=24,
        local_sizes={"bearing": size / 3},
        transition_distance=0.8,
    )
    return session.mesh_volume(sizing=sizing, family="tet")


def _hex(session: MeshingSession, _variant: Variant, dense: bool) -> MeshResult:
    model = session.model
    ((_, volume),) = session.add(BOX)
    model.occ.synchronize()
    divisions = 100 if dense else 20
    for _, curve in model.get_entities(1):
        model.mesh.set_transfinite_curve(curve, divisions + 1)
    for _, surface in model.get_entities(2):
        model.mesh.set_transfinite_surface(surface)
        model.mesh.set_recombine(2, surface)
    model.mesh.set_transfinite_volume(volume)
    return session.mesh_volume(family="hex")


def _time[**Params, Output](function: Callable[Params, Output], timings: dict[str, float], stage: str) -> Callable[Params, Output]:
    def wrapped(*args: Params.args, **kwargs: Params.kwargs) -> Output:
        start = perf_counter()
        try:
            return function(*args, **kwargs)
        finally:
            timings[stage] += perf_counter() - start

    return wrapped


def _mesh_case(case: Case, variant: Variant, dense: bool, threads: int) -> MeshResult:
    mesher = {"plate": _plate, "cylinder": _cylinder, "hex": _hex}[case]
    with MeshingSession(f"benchmark-{case}") as session:
        gmsh.option.set_number("General.NumThreads", threads)
        return mesher(session, variant, dense)


# ----------------------------------------------------------------------------
# Constraint checks
# ----------------------------------------------------------------------------


def _check_plate_constraints(result: MeshResult) -> None:
    nodes = result.vertices()
    (load_node,) = result.sets["point_load"].nodes
    assert np.allclose(nodes[load_node], list(POINT_LOAD))
    line_length = 0.0
    for block, rows in result.sets["line_support"].elements.items():
        points = nodes[result.element_blocks[block].connectivity[rows]]
        line_length += float(np.linalg.norm(points[:, 1] - points[:, 0], axis=1).sum())
    pressure_area = 0.0
    for block, rows in result.sets["pressure"].elements.items():
        points = nodes[result.element_blocks[block].connectivity[rows]]
        x, y = points[:, :, 0], points[:, :, 1]
        pressure_area += float(np.abs((x * np.roll(y, -1, axis=1) - y * np.roll(x, -1, axis=1)).sum(axis=1)).sum() / 2)
    assert np.isclose(line_length, LINE_SUPPORT.length) and np.isclose(pressure_area, PRESSURE.area)


# ----------------------------------------------------------------------------
# Processing and checks
# ----------------------------------------------------------------------------


def _trial(case: Case, variant: Variant, dense: bool, threads: int) -> dict[str, float]:
    timings = {"generate_s": 0.0, "quality_s": 0.0}
    start = perf_counter()
    try:
        with (
            patch.object(gmsh.model.mesh, "generate", _time(gmsh.model.mesh.generate, timings, "generate_s")),
            patch.object(gmsh.model.mesh, "get_element_qualities", _time(gmsh.model.mesh.get_element_qualities, timings, "quality_s")),
        ):
            result = _mesh_case(case, variant, dense, threads)
    except MeshQualityError as error:
        result = error.result
    timings["total_s"] = perf_counter() - start
    assert result.quality is not None
    scores = np.concatenate([report.shape for report in result.quality.blocks])
    invalid = sum(len(report.invalid_tags) for report in result.quality.blocks)
    if case == "plate":
        _check_plate_constraints(result)
    if case == "hex":
        assert len(scores) == (100 if dense else 20) ** 3

    measurements = {
        "elements": len(scores),
        **timings,
        "shape_p05": float(np.percentile(scores, 5)),
        "shape_min": float(np.min(scores)),
        "invalid": invalid,
    }
    if case == "cylinder":
        sides = result.face_owners("bearing")
        points = result.vertices()[np.asarray([side.nodes for side in sides])]
        edges = np.linalg.norm(points - np.roll(points, -1, axis=1), axis=2)
        area = np.linalg.norm(np.cross(points[:, 1] - points[:, 0], points[:, 2] - points[:, 0]), axis=1).sum() / 2
        assert np.isclose(area, 1.0)
        measurements["bearing_edge_median"] = float(np.median(edges))
    return measurements


# ----------------------------------------------------------------------------
# Run trials and report results
# ----------------------------------------------------------------------------


def _main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=("all", *CASES), default="all")
    parser.add_argument("--scale", choices=("reference", "dense"), default="reference")
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--trials", type=int, default=3)
    args = parser.parse_args()
    if args.threads < 1 or args.trials < 1:
        parser.error("--threads and --trials must be positive")

    fields: tuple[str, ...] = (
        "platform",
        "architecture",
        "gmsh",
        "case",
        "variant",
        "scale",
        "threads",
        "trials",
        "elements",
        "generate_s",
        "quality_s",
        "total_s",
        "shape_p05",
        "shape_min",
        "invalid",
        "bearing_edge_median",
    )
    writer: csv.DictWriter[str] = csv.DictWriter(sys.stdout, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for case, variants in CASES.items():
        if args.case not in ("all", case):
            continue
        for variant in variants:
            trials = [_trial(case, variant, args.scale == "dense", args.threads) for _ in range(args.trials)]
            summary = {key: f"{median(trial[key] for trial in trials):.9g}" for key in trials[0] if key != "invalid"}
            writer.writerow(
                dict(
                    platform=platform(),
                    architecture=machine(),
                    gmsh=gmsh.__version__,
                    case=case,
                    variant=variant,
                    scale=args.scale,
                    threads=args.threads,
                    trials=args.trials,
                    invalid=max(int(trial["invalid"]) for trial in trials),
                    **summary,
                )
            )
            sys.stdout.flush()


if __name__ == "__main__":
    _main()
