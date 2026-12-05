"""Per-scenario action status: explicit, ordered rules (no opaque score).

For one action in one scenario, with point estimate ``m``, conservative
envelope ``[L, U]`` and decision bounds ``[Ld, Ud]`` (the envelope, inflated
unless reliability is HIGHER):

1. any operator hard limit violated              -> REJECTED_CONSTRAINT
2. reliability INSUFFICIENT_SAMPLE / CONFIRMATION_REQUIRED -> INSUFFICIENT_EVIDENCE
3. ``U < 0`` (confidently harmful)               -> REJECTED_HARMFUL
4. ``m <= 0``                                    -> NO_BENEFIT_DETECTED
5. ``Ld <= 0``                                   -> POSSIBLE_BENEFIT
6. ``m < materiality``                           -> NEGLIGIBLE_BENEFIT
7. reliability HIGHER                            -> RECOMMENDED
8. otherwise                                     -> CONDITIONAL_RECOMMENDATION

Harm (rule 3) uses the un-inflated envelope, so the engine rejects on harm at
least as readily as it accepts benefit.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from causaltwin.optimization.config import DecisionPolicy
from causaltwin.optimization.uncertainty_policy import (
    CONFIRMATION_REQUIRED,
    HIGHER_RELIABILITY,
    INSUFFICIENT_SAMPLE,
)

RECOMMENDED = "RECOMMENDED"
CONDITIONAL = "CONDITIONAL_RECOMMENDATION"
POSSIBLE_BENEFIT = "POSSIBLE_BENEFIT"
NEGLIGIBLE_BENEFIT = "NEGLIGIBLE_BENEFIT"
NO_BENEFIT = "NO_BENEFIT_DETECTED"
REJECTED_HARMFUL = "REJECTED_HARMFUL"
REJECTED_CONSTRAINT = "REJECTED_CONSTRAINT"
INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
BASELINE = "BASELINE_OPTION"

POSITIVE = (RECOMMENDED, CONDITIONAL)
#: Order used when an action's status across scenarios must be summarised (worst first).
SEVERITY = (REJECTED_CONSTRAINT, REJECTED_HARMFUL, INSUFFICIENT_EVIDENCE, NO_BENEFIT, POSSIBLE_BENEFIT,
            NEGLIGIBLE_BENEFIT, CONDITIONAL, RECOMMENDED)

STATUS_RULES: dict[str, str] = {
    REJECTED_CONSTRAINT: "violates an operator-defined hard limit",
    INSUFFICIENT_EVIDENCE: "too few episodes, or reliability flags without the confirmation run",
    REJECTED_HARMFUL: "conservative upper bound of the risk reduction < 0 (confidently increases risk)",
    NO_BENEFIT: "point estimate of the risk reduction <= 0 (harm not established)",
    POSSIBLE_BENEFIT: "positive point estimate, but the decision lower bound is <= 0",
    NEGLIGIBLE_BENEFIT: "decision lower bound > 0 but point estimate below the materiality threshold",
    CONDITIONAL: "decision lower bound > 0 and material, but reliability is not HIGHER (or scenario uncertainty)",
    RECOMMENDED: "decision lower bound > 0, material, HIGHER reliability, all hard limits satisfied",
}


@dataclass(frozen=True)
class CellAssessment:
    scenario: str
    action_id: str
    status: str
    mean: float
    conservative_lower: float
    conservative_upper: float
    decision_lower: float
    decision_upper: float
    reliability: str
    reliability_flags: str
    n_episodes: int
    evidence_stage: str
    seed: int
    baseline_mean_risk: float
    intervened_mean_risk: float

    @property
    def possibly_harmful(self) -> bool:
        return self.mean < 0

    def as_dict(self) -> dict[str, Any]:
        return {**self.__dict__, "possibly_harmful": self.possibly_harmful}


def classify_cell(row: Any, policy: DecisionPolicy, constraints_ok: bool = True) -> CellAssessment:
    """Status of one action in one scenario from its evidence row (see module docstring)."""
    m, lo, hi = float(row["mean_risk_reduction"]), float(row["conservative_lower"]), float(row["conservative_upper"])
    dlo, dhi = float(row["decision_lower"]), float(row["decision_upper"])
    rel = str(row["reliability"])
    if not constraints_ok:
        status = REJECTED_CONSTRAINT
    elif rel in (INSUFFICIENT_SAMPLE, CONFIRMATION_REQUIRED):
        status = INSUFFICIENT_EVIDENCE
    elif hi < 0:
        status = REJECTED_HARMFUL
    elif m <= 0:
        status = NO_BENEFIT
    elif dlo <= 0:
        status = POSSIBLE_BENEFIT
    elif m < policy.materiality_risk_reduction:
        status = NEGLIGIBLE_BENEFIT
    elif rel == HIGHER_RELIABILITY:
        status = RECOMMENDED
    else:
        status = CONDITIONAL
    flags = row["reliability_flags"]
    return CellAssessment(
        scenario=str(row["scenario"]), action_id=str(row["action_id"]), status=status, mean=m,
        conservative_lower=lo, conservative_upper=hi, decision_lower=dlo, decision_upper=dhi, reliability=rel,
        reliability_flags="" if flags is None or pd.isna(flags) else str(flags), n_episodes=int(row["n_episodes"]),
        evidence_stage=str(row["evidence_stage"]), seed=int(row["seed"]),
        baseline_mean_risk=float(row["baseline_mean_risk"]), intervened_mean_risk=float(row["intervened_mean_risk"]),
    )


def worst_status(statuses: list[str]) -> str:
    return min(statuses, key=SEVERITY.index)
