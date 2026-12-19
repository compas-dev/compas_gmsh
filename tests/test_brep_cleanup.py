import shutil
from pathlib import Path
from typing import cast

import gmsh
import pytest
from compas.geometry import Box
from compas.geometry import Brep
from compas_gmsh import MeshingSession
from compas_gmsh import mesh_volume


class StepExporter:
    """Small duck-typed STEP exporter used to isolate file ownership."""

    def __init__(self, source: Path) -> None:
        self.source = source
        self.exported_path: Path | None = None

    def to_step(self, filepath: Path) -> None:
        self.exported_path = Path(filepath)
        shutil.copyfile(self.source, self.exported_path)


class StepOnlyExporter(StepExporter):
    def to_brep(self, filepath: Path) -> None:
        raise NotImplementedError


class NativeBrepExporter:
    def __init__(self, source: Path) -> None:
        self.source = source
        self.exported_path: Path | None = None

    def to_brep(self, filepath: Path) -> None:
        self.exported_path = filepath
        shutil.copyfile(self.source, filepath)

    def to_step(self, filepath: Path) -> None:
        pytest.fail("The native BREP exporter should be used instead of STEP.")


class InvalidStepExporter:
    """STEP exporter that produces input rejected by Gmsh."""

    def __init__(self) -> None:
        self.exported_path: Path | None = None

    def to_step(self, filepath: Path) -> None:
        self.exported_path = Path(filepath)
        self.exported_path.write_text("not a STEP file", encoding="utf-8")


@pytest.mark.parametrize("exporter_class", [StepExporter, StepOnlyExporter])
def test_from_brep_removes_intermediate_after_success(exporter_class: type[StepExporter]) -> None:
    exporter = exporter_class(Path(__file__).parent / "fixtures" / "line.step")

    with MeshingSession() as session:
        imported = session.import_brep(cast(Brep, exporter))
        assert any(dimension == 1 for dimension, _ in imported)
        assert exporter.exported_path is not None
        assert not exporter.exported_path.parent.exists()


def test_import_native_brep_preserves_solid_and_cleans_up(tmp_path: Path) -> None:
    path = tmp_path / "box.brep"
    with MeshingSession() as session:
        session.model.occ.add_box(2, 3, 4, 2, 3, 4)
        session.model.occ.synchronize()
        gmsh.write(str(path))

    exporter = NativeBrepExporter(path)
    with MeshingSession() as session:
        imported = session.import_brep(cast(Brep, exporter))
        assert {dimension for dimension, _ in imported} == {0, 1, 2, 3}
        (volume,) = [tag for dimension, tag in imported if dimension == 3]
        assert session.model.occ.get_mass(3, volume) == pytest.approx(24.0)
        assert session.model.occ.get_center_of_mass(3, volume) == pytest.approx((3, 4.5, 6))
        assert session.mesh_volume(size=1).dimension == 3

    assert exporter.exported_path is not None
    assert exporter.exported_path.suffix == ".brep"
    assert not exporter.exported_path.parent.exists()


def test_import_invalid_native_brep_cleans_up_without_step(tmp_path: Path) -> None:
    path = tmp_path / "invalid.brep"
    path.write_text("invalid geometry", encoding="utf-8")
    exporter = NativeBrepExporter(path)

    with pytest.raises(Exception, match="(?i)brep"):
        mesh_volume(cast(Brep, exporter))

    assert exporter.exported_path is not None
    assert not exporter.exported_path.parent.exists()
    assert not gmsh.is_initialized()


@pytest.mark.parametrize("backend", ["compas_occ", "compas_occt"])
def test_import_wrapped_occ_shape_uses_native_brep(backend: str, monkeypatch: pytest.MonkeyPatch) -> None:
    occ = pytest.importorskip(f"{backend}.brep")
    native = occ.OCCBrep.from_box(Box(1)).native_brep
    brep = Brep(native_brep=native)

    def fail_step_export(self: Brep, filepath: Path) -> None:
        pytest.fail("An OCC shape wrapped in a COMPAS Brep should use its backend's BREP writer.")

    monkeypatch.setattr(Brep, "to_step", fail_step_export)
    result = mesh_volume(brep, size=0.5)
    assert result.dimension == 3
    assert not gmsh.is_initialized()


def test_from_brep_removes_intermediate_and_finalizes_after_failure() -> None:
    exporter = InvalidStepExporter()

    with pytest.raises(Exception):
        mesh_volume(cast(Brep, exporter))

    assert exporter.exported_path is not None
    assert not exporter.exported_path.parent.exists()
    assert not gmsh.is_initialized()
