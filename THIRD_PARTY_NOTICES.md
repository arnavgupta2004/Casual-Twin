# Third-party dependency notice

CausalTwin **does not vendor, copy or redistribute** the source code of any package below. They are
installed from PyPI as ordinary dependencies and imported at runtime.

**Project license status.** This repository has no `LICENSE` file yet, and no project-wide license is
assigned here. Choose one deliberately, bearing in mind the GPL note below.

## Runtime and API dependencies (`backend/requirements.txt`)

| Package | Version | License |
|---|---|---|
| numpy | 2.5.5 | BSD-3-Clause (plus bundled 0BSD / MIT / Zlib / CC0 parts) |
| pandas | 3.1.2 | BSD-3-Clause |
| scipy | 1.18.1 | BSD-3-Clause |
| fastapi | 0.165.1 | MIT |
| uvicorn | 0.55.0 | BSD-3-Clause |
| pydantic | 2.14.4 | MIT |
| pydantic-settings | 2.16.4 | MIT |
| pytest (dev) | 9.2.0 | MIT |
| httpx (dev) | 0.29.0 | BSD-3-Clause |

## Phase 2 causal-discovery extra (`backend/requirements-discovery.txt`, `pip install -e "backend[discovery]"`)

| Package | Version | License | Used for |
|---|---|---|---|
| **tigramite** | 5.2.10.1 | **GPL-3.0-or-later** | PCMCI+, ParCorr, GPDC |
| causal-learn | 0.1.4.8 | MIT | PC (Fisher-z) and GES (BIC) baselines |
| scikit-learn | 1.9.1 | BSD-3-Clause | Gaussian-process regression inside GPDC |
| dcor | 0.7 | MIT | distance correlation inside GPDC |

These four also pulled in the following transitive dependencies (versions as installed):

* numba 0.68.1 (BSD-2-Clause)
* llvmlite 0.50.0 (BSD-2-Clause AND Apache-2.0 WITH LLVM-exception)
* statsmodels 0.15.0 (BSD-3-Clause)
* networkx 3.7 (BSD-3-Clause)
* matplotlib 3.11.2 (matplotlib license, PSF-based)
* joblib 1.6.0 (BSD-3-Clause)
* threadpoolctl 3.8.0 (BSD-3-Clause)
* narwhals 2.30.0 (MIT)
* momentchi2 0.1.8 (MIT)
* pydot 4.0.1 (MIT)
* graphviz 0.21 (MIT)
* tqdm 4.70.1 (MPL-2.0 AND MIT)
* patsy 1.0.3 (BSD-2-Clause)
* formulaic 1.2.2 (MIT)
* array-api-compat 1.16.0 (MIT)
* interface-meta 2.0.1 (MIT)
* wrapt 2.5.2 (BSD-2-Clause)
* six 1.17.0 (MIT)

## GPL note (Tigramite)

Tigramite is licensed GPL-3.0-or-later. CausalTwin keeps it isolated:

* The discovery code only imports it at runtime (`causaltwin/discovery/pcmci_plus.py`,
  `nonlinear.py`). No Tigramite source is included in this repository.
* It is an optional extra, not a dependency of the API runtime. The simulator, the API and the
  Phase 1 tests run without it.

Distributing a combined work (for example, a packaged application that bundles Tigramite) may
bring GPL obligations. Review this before choosing CausalTwin's own license or distributing
binaries. This notice is not legal advice.
