from __future__ import annotations

import sys
from pathlib import Path


VL_CONTINUITY = Path(__file__).resolve().parents[1]


def _insert(path: Path) -> None:
    # Math: sys.path is an ordered basis for module resolution; inserting the
    # VL_Continuity coordinate makes local imports invariant to pytest cwd.
    text = str(path)
    if text not in sys.path:
        sys.path.insert(0, text)


_insert(VL_CONTINUITY)
