"""Phase 4: scenario-aware intervention recommendation and optimisation.

Decides among the seven Phase 3 action templates (plus no intervention) from
saved interventional evidence. Strictly separated from evaluation: nothing in
this package imports the ground-truth graph or reads evaluation-only files.

Layers:

* :mod:`.evidence_loader`     — validated Phase 3 / Phase 4 evidence packages
* :mod:`.action_evaluation`   — independent screening + adaptive confirmation experiments
* :mod:`.uncertainty_policy`  — episode diagnostics, conservative envelope, reliability
* :mod:`.risk_constraints`    — model-alarm warnings, operator hard limits
* :mod:`.scenario_policy`     — per-scenario action status rules
* :mod:`.robust_optimizer`    — known / maximin / probability-weighted objectives
* :mod:`.cost_model`, :mod:`.pareto` — operator burden (never invented)
* :mod:`.recommendation_engine`, :mod:`.explanation` — decision + evidence trace
"""

from causaltwin.optimization.config import (
    NO_INTERVENTION,
    VALIDITY_STATEMENT,
    DecisionPolicy,
    ExperimentConfig,
    ReliabilityThresholds,
)
from causaltwin.optimization.evidence_loader import (
    EvidenceError,
    OptimizationPackage,
    load_optimization_package,
    load_phase3_evidence,
)
from causaltwin.optimization.recommendation_engine import recommend
from causaltwin.optimization.schemas import (
    ActionCost,
    CostProfile,
    DecisionRequest,
    HardLimit,
    InputValidationError,
    ScenarioSpec,
)

__all__ = [
    "NO_INTERVENTION", "VALIDITY_STATEMENT", "ActionCost", "CostProfile", "DecisionPolicy", "DecisionRequest",
    "EvidenceError", "ExperimentConfig", "HardLimit", "InputValidationError", "OptimizationPackage",
    "ReliabilityThresholds", "ScenarioSpec", "load_optimization_package", "load_phase3_evidence", "recommend",
]
