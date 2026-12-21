"""Constrained finite element meshing for COMPAS using Gmsh."""

from .quality import ElementQuality
from .quality import MeshQuality
from .quality import MeshQualityError
from .result import ElementBlock
from .result import FacetOwner
from .result import FacetSide
from .result import MeshResult
from .result import MeshSet
from .session import MeshingSession
from .session import SurfaceFamily
from .session import VolumeFamily
from .session import mesh_surface
from .session import mesh_volume
from .sizing import MeshSizing

__author__ = ["tom van mele"]
__copyright__ = "Block Research Group - ETH Zurich"
__license__ = "MIT License"
__email__ = "van.mele@arch.ethz.ch"
__version__ = "0.5.0"


__all__ = [
    "ElementBlock",
    "ElementQuality",
    "FacetOwner",
    "FacetSide",
    "MeshQuality",
    "MeshQualityError",
    "MeshResult",
    "MeshSet",
    "MeshSizing",
    "MeshingSession",
    "SurfaceFamily",
    "VolumeFamily",
    "mesh_surface",
    "mesh_volume",
]
