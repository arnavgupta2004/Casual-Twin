"""Nonlinear CI testing for PCMCI+: GPDC and (pilot only) CMIknn.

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


def build_cmiknn_test(config: PCMCIPlusConfig) -> Any:
    """CMIknn (k-nearest-neighbour conditional mutual information) with a local shuffle test.

    Pilot diagnostic only: cost grows quickly with sample size and with
    ``sig_samples`` (one CMI estimate per shuffle). ``workers=1`` avoids CPU
    oversubscription; the seed makes the shuffle null reproducible.

    ``sig_blocklength`` is set explicitly: unconditional tests use a block shuffle, and
    Tigramite 5.2.10.1 estimates the block length with ``np.corrcoef(..., ddof=0)``,
    which numpy >= 2.5 rejects. A fixed block length (default 10 steps, of the order of
    the plant's thermal time constants) avoids that code path.

    ``null_fit``: with the purely empirical shuffle p-value ``(count + 1) / (sig_samples + 1)``
    the smallest attainable p is ``1 / (sig_samples + 1)``; if that exceeds ``pc_alpha`` no link
    can ever be significant. Fitting a normal distribution to the shuffle null (Tigramite's
    ``null_fit="normal"``) allows smaller p-values; the empirical form is refused when it cannot
    reach ``pc_alpha``.
    """
    if config.cmiknn_null_fit is None and 1.0 / (config.cmiknn_sig_samples + 1) > config.pc_alpha:
        raise ValueError(
            f"empirical shuffle p-values cannot go below 1/({config.cmiknn_sig_samples}+1) > pc_alpha="
            f"{config.pc_alpha}; raise cmiknn_sig_samples or use cmiknn_null_fit='normal'"
        )
    from tigramite.independence_tests.cmiknn import CMIknn

    return CMIknn(knn=config.cmiknn_knn, shuffle_neighbors=config.cmiknn_shuffle_neighbors,
                  significance="shuffle_test", sig_samples=config.cmiknn_sig_samples, transform="ranks",
                  workers=1, seed=config.seed, sig_blocklength=config.cmiknn_sig_blocklength,
                  null_fit=config.cmiknn_null_fit)


def run_pcmciplus_gpdc(data: Any, config: PCMCIPlusConfig | None = None, preprocessing: Any = None) -> Any:
    """Convenience wrapper: PCMCI+ with the GPDC test."""
    from dataclasses import replace

    from causaltwin.discovery.config import PreprocessingConfig
    from causaltwin.discovery.pcmci_plus import run_pcmciplus

    cfg = replace(config or PCMCIPlusConfig(), test="gpdc")
    return run_pcmciplus(data, cfg, preprocessing or PreprocessingConfig())
