from __future__ import annotations

"""Import bootstrap for the shared VL CPU substrate."""

import importlib
import importlib.util
import sys
from pathlib import Path


def ensure_vl_cpu_full() -> None:
    # Math: the OS and emulation layers must share one CPU codon basis.  This
    # function reopens that basis from either an extracted sibling package or
    # the emulation monolith's in-memory module graph.
    last_error: ModuleNotFoundError | None = None
    try:
        importlib.import_module("vl_cpu_full.cpu")
        return
    except ModuleNotFoundError as exc:
        # Math: failed basis lookup is retained as provenance for the eventual
        # bootstrap error instead of being erased.
        last_error = exc

    workspace_root = Path(__file__).resolve().parents[2]
    project_root = workspace_root.parent if workspace_root.name == "A_Infra" else workspace_root
    extracted_candidates = (
        workspace_root / "vl_CPU Full",
        project_root / "VL_Dev Folder" / "vl_CPU Full",
    )
    for extracted_cpu in extracted_candidates:
        # Math: CPU substrate discovery is a finite ordered union of package
        # coordinate patches that are isomorphic under the vl_cpu_full module id.
        if extracted_cpu.exists() and str(extracted_cpu) not in sys.path:
            sys.path.insert(0, str(extracted_cpu))
            try:
                importlib.import_module("vl_cpu_full.cpu")
                return
            except ModuleNotFoundError as exc:
                # Math: each failed package coordinate is retained as provenance
                # for the eventual bootstrap error.
                last_error = exc

    monolith_path = workspace_root / "VL_Emulation_Monolith" / "VL_Emulation_Monolith_V0_1_0.py"
    if not monolith_path.exists():
        raise ModuleNotFoundError(
            "vl_cpu_full is unavailable; expected an extracted 'vl_CPU Full' sibling "
            f"or emulation monolith at {monolith_path}"
        ) from last_error

    module_key = "_vl_os_cpu_bootstrap_emulation"
    module = sys.modules.get(module_key)
    if module is None:
        spec = importlib.util.spec_from_file_location(module_key, monolith_path)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load emulation monolith from {monolith_path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_key] = module
        spec.loader.exec_module(module)
    module.install()
    importlib.import_module("vl_cpu_full.cpu")
