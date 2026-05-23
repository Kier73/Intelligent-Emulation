from __future__ import annotations

"""Test path bootstrap for the local vl_cpu_full package."""

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    # Math: prepending the repo root adds the local package directory to the
    # Python module search path, which makes import resolution deterministic.
    sys.path.insert(0, str(ROOT))
