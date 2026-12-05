"""Read-only bundled resources and writable portable workspace."""
import os
from pathlib import Path
import sys

RESOURCE_ROOT=Path(__file__).resolve().parent


def workspace():
    default=(Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else RESOURCE_ROOT)/'workspace'
    path=Path(os.environ.get('CH3_WORKSPACE',str(default))).expanduser().resolve()
    path.mkdir(parents=True,exist_ok=True)
    return path


VERSION='1.0.0'
