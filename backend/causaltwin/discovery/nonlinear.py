"""Nonlinear CI testing for PCMCI+: GPDC (Gaussian-process regression + distance correlation).

GPDC regresses the conditioning set out of X and Y with a Gaussian process
(scikit-learn) and tests the residuals with distance correlation. Each test
costs roughly O(T^3) for the GP fit, so runs are capped by
``PCMCIPlusConfig.gpdc_max_samples``; use a few episodes and/or a contiguous
time window. The distance-correlation null distribution is not analytic;
Tigramite simulates it once per sample size on first use (``sig_samples``
permutations), which is included in the measured runtime.
"""

from __future__ import annotations

import importlib.util
from typing import Any

from causaltwin.discovery.config import PCMCIPlusConfig

REQUIRED_MODULES = ("sklearn", "dcor", "tigramite")


def gpdc_available() -> tuple[bool, list[str]]:
    """Whether GPDC's dependencies are importable (and which are missing)."""
    missing = [m for m in REQUIRED_MODULES if importlib.util.find_spec(m) is None]
    return (not missing, missing)


def build_gpdc_test(config: PCMCIPlusConfig, sig_samples: int = 500) -> Any:
    ok, missing = gpdc_available()
    if not ok:
        raise ImportError(f"GPDC needs {missing}; install the 'discovery' extra")
    from tigramite.independence_tests.gpdc import GPDC

    return GPDC(significance="analytic", sig_samples=sig_samples, seed=config.seed)


def run_pcmciplus_gpdc(data: Any, config: PCMCIPlusConfig | None = None, preprocessing: Any = None) -> Any:
    """Convenience wrapper: PCMCI+ with the GPDC test."""
    from dataclasses import replace

    from causaltwin.discovery.config import PreprocessingConfig
    from causaltwin.discovery.pcmci_plus import run_pcmciplus

    cfg = replace(config or PCMCIPlusConfig(), test="gpdc")
    return run_pcmciplus(data, cfg, preprocessing or PreprocessingConfig())
