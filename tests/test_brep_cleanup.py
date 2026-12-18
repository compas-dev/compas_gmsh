import shutil
from pathlib import Path
from typing import cast

import gmsh
import pytest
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


class InvalidStepExporter:
    """STEP exporter that produces input rejected by Gmsh."""

    def __init__(self) -> None:
        self.exported_path: Path | None = None

    def to_step(self, filepath: Path) -> None:
        self.exported_path = Path(filepath)
        self.exported_path.write_text("not a STEP file", encoding="utf-8")


def test_from_brep_removes_intermediate_after_success() -> None:
    exporter = StepExporter(Path(__file__).parent / "fixtures" / "line.step")

    with MeshingSession() as session:
        imported = session.import_brep(cast(Brep, exporter))
        assert any(dimension == 1 for dimension, _ in imported)
        assert exporter.exported_path is not None
        assert not exporter.exported_path.parent.exists()


def test_from_brep_removes_intermediate_and_finalizes_after_failure() -> None:
    exporter = InvalidStepExporter()

    with pytest.raises(Exception):
        mesh_volume(cast(Brep, exporter))

    assert exporter.exported_path is not None
    assert not exporter.exported_path.parent.exists()
    assert not gmsh.is_initialized()
