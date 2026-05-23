from __future__ import annotations

import sys
from pathlib import Path


A_INFRA = Path(__file__).resolve().parents[1]
WORKSPACE = A_INFRA.parent


def _insert(path: Path) -> None:
    # Math: sys.path is treated as an ordered search vector; inserting each
    # substrate once makes tests runnable from any workspace coordinate.
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)


for candidate in (
    A_INFRA,
    A_INFRA / "vl_OS Full",
    WORKSPACE / "VL_Dev Folder" / "vl_CPU Full",
    WORKSPACE / "VL_Dev Folder" / "vl_GPU Full",
    WORKSPACE / "VL_Dev Folder" / "C_AGI",
    WORKSPACE / "VL_Dev Folder" / "CHIP",
):
    _insert(candidate)
