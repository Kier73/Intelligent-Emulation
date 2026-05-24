"""API_VLI prototype package marker.

The live integration surface lives in ``A_Infra/api_vli_bridge.py`` so the
prototype crawler/membrane modules can remain importable without performing
network or account side effects.
"""

__all__ = ["API_VLI", "Interstice", "MEMBRANE"]
