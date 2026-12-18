"""Inspect a reference mesh benchmark beside its original geometry."""

from argparse import ArgumentParser
from typing import cast

from _meshes import add_bearing_volume
from _meshes import add_constrained_shell
from _meshes import add_source_group
from _meshes import run_example
from compas_desktop import SceneDocument
from compas_desktop import View
from compas_desktop import Viewer
from compas_desktop import ViewerConfig
from compas_desktop import ViewportConfig

from compas.geometry import PolygonalSurface
from compas.scene import Scene
from compas_gmsh import MeshResult

benchmark = run_example("mesh_benchmark")
cases: dict[str, tuple[str, ...]] = benchmark["CASES"]
parser = ArgumentParser(description=__doc__)
parser.add_argument("--case", choices=tuple(cases), default="plate")
parser.add_argument("--variant", help="A benchmark variant for the selected case.")
args = parser.parse_args()
defaults = {"plate": "frontal", "cylinder": "local", "hex": "transfinite"}
variant = args.variant or defaults[args.case]
if variant not in cases[args.case]:
    parser.error(f"--variant must be one of {', '.join(cases[args.case])} for --case {args.case}")

result = cast(MeshResult, benchmark["_mesh_case"](args.case, variant, False, 1))
scene = Scene(f"Mesh benchmark · {args.case} · {variant}")
if args.case == "cylinder":
    add_bearing_volume(scene, result, benchmark["CYLINDER"], benchmark["BEARING"])
else:
    source = add_source_group(scene, result)
    if args.case == "plate":
        scene.add(benchmark["PLATE"], parent=source, name="Plate outline", color="83BDB8", show_fill=False, boundary_width=2)
        scene.add(benchmark["OPENING"], parent=source, name="Opening", color="83BDB8", show_fill=False, boundary_width=2)
        scene.add(benchmark["PRESSURE"], parent=source, name="Pressure footprint", color="F3AC59")
        scene.add(benchmark["LINE_SUPPORT"], parent=source, name="Line support", color="165CC7", stroke_width=2.5)
        scene.add(benchmark["POINT_LOAD"], parent=source, name="Point load", color="C82F51", point_size=12)
        add_constrained_shell(scene, result, variant, edge_width=0.8)
    else:
        scene.add(benchmark["BOX"], parent=source, name="Source box", color="83BDB8", show_edges=True)
        # This single block has no embedded surfaces or interior interfaces.
        faces = [face for block in result.element_blocks if block.dimension == 2 for face in block.connectivity.tolist()]
        boundary = PolygonalSurface(result.nodes.tolist(), faces)
        scene.add(boundary, name="Structured hex boundary", color="60A8BE", edge_color="284D59", show_edges=True)

print(f"{sum(len(block.tags) for block in result.element_blocks if block.dimension == result.dimension):,} elements")
if result.quality is not None:
    print(f"Minimum shape score {min(float(block.shape.min()) for block in result.quality.blocks):.3f}")

viewer = Viewer(SceneDocument(scene), config=ViewerConfig(viewport=ViewportConfig(show_grid=False)))
if args.case == "plate":
    viewer.set_view(View.TOP)
viewer.show()
