"""Common entry point for discovery methods.

Every method takes :class:`EpisodeData` (observed telemetry only) and returns a
:class:`DiscoveryResult`. Nothing here, or anywhere in
:mod:`causaltwin.discovery`, may import :mod:`causaltwin.simulator` or
:mod:`causaltwin.evaluation`; ``tests/test_discovery_separation.py`` enforces it.
"""

from __future__ import annotations

from causaltwin.discovery.config import PCMCIPlusConfig, PreprocessingConfig, StaticBaselineConfig
from causaltwin.discovery.data_adapter import EpisodeData
from causaltwin.discovery.result_schemas import DiscoveryResult

METHODS = ("pcmci-plus", "pc", "ges")


def discover(
    data: EpisodeData,
    method: str = "pcmci-plus",
    pcmci: PCMCIPlusConfig | None = None,
    preprocessing: PreprocessingConfig | None = None,
    static: StaticBaselineConfig | None = None,
) -> DiscoveryResult:
    """Dispatch to PCMCI+ (ParCorr/GPDC) or a two-slice static baseline."""
    if method == "pcmci-plus":
        from causaltwin.discovery.pcmci_plus import run_pcmciplus

        return run_pcmciplus(data, pcmci or PCMCIPlusConfig(), preprocessing or PreprocessingConfig())
    if method in ("pc", "ges"):
        from dataclasses import replace

        from causaltwin.discovery.static_baselines import run_static_baseline

        return run_static_baseline(data, replace(static or StaticBaselineConfig(), method=method))
    raise ValueError(f"unknown method {method!r}; choose from {METHODS}")
