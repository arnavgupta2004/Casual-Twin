"""Operator inputs of the decision engine: scenario mode, cost profile and hard limits.

Plain dataclasses with explicit validation (the API layer mirrors them in
Pydantic). Nothing here has defaults that stand in for real-world facts:
costs, probabilities and limits exist only if an operator supplies them.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Literal

from causaltwin.estimation.config import SCENARIOS
from causaltwin.optimization.config import ACTION_IDS, PROBABILITY_SUM_TOLERANCE
from causaltwin.simulator.variables import VARIABLE_INDEX

ScenarioMode = Literal["known", "robust", "weighted"]
COST_FIELDS: tuple[str, ...] = ("direct_cost", "downtime_minutes", "production_loss_units", "operator_defined_burden")


class InputValidationError(ValueError):
    """An operator input is malformed; no recommendation is produced."""


def _finite_nonneg(name: str, v: float | None) -> None:
    if v is None:
        return
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v) or v < 0:
        raise InputValidationError(f"{name} must be a finite number >= 0 (got {v!r})")


# ---------------------------------------------------------------------------------------------
# Scenario specification
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ScenarioSpec:
    """Which scenario(s) the decision is for.

    * ``known``: exactly one diagnosed scenario.
    * ``robust``: a set of plausible scenarios; worst case is optimised.
    * ``weighted``: operator-supplied probabilities (with their documented source).
    """

    mode: ScenarioMode
    scenarios: tuple[str, ...]
    probabilities: dict[str, float] | None = None
    probability_source: str | None = None

    def __post_init__(self) -> None:
        if self.mode not in ("known", "robust", "weighted"):
            raise InputValidationError(f"unknown scenario mode {self.mode!r}")
        unknown = [s for s in self.scenarios if s not in SCENARIOS]
        if unknown:
            raise InputValidationError(f"unknown scenarios {unknown}; valid: {', '.join(SCENARIOS)}")
        if len(set(self.scenarios)) != len(self.scenarios):
            raise InputValidationError("scenarios must not repeat")
        if self.mode == "known" and len(self.scenarios) != 1:
            raise InputValidationError("known mode needs exactly one scenario")
        if self.mode == "robust" and len(self.scenarios) < 1:
            raise InputValidationError("robust mode needs at least one scenario")
        if self.mode == "weighted":
            self._validate_probabilities()
        elif self.probabilities is not None:
            raise InputValidationError("probabilities are only accepted in weighted mode")

    def _validate_probabilities(self) -> None:
        p = self.probabilities
        if not p:
            raise InputValidationError("weighted mode needs operator-supplied scenario probabilities")
        if not self.probability_source or not self.probability_source.strip():
            raise InputValidationError("weighted mode needs probability_source (operator or documented diagnostic)")
        unknown = [s for s in p if s not in SCENARIOS]
        if unknown:
            raise InputValidationError(f"probabilities reference unknown scenarios {unknown}")
        if set(p) != set(self.scenarios):
            raise InputValidationError("scenarios and probability keys must match")
        for s, v in p.items():
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
                raise InputValidationError(f"probability of {s} is not a finite number")
            if v < 0:
                raise InputValidationError(f"probability of {s} is negative")
        total = sum(p.values())
        if abs(total - 1.0) > PROBABILITY_SUM_TOLERANCE:
            raise InputValidationError(f"probabilities sum to {total!r}, not 1 (tolerance {PROBABILITY_SUM_TOLERANCE})")

    @classmethod
    def known(cls, scenario: str) -> ScenarioSpec:
        return cls("known", (scenario,))

    @classmethod
    def robust(cls, scenarios: tuple[str, ...] | list[str]) -> ScenarioSpec:
        return cls("robust", tuple(scenarios))

    @classmethod
    def weighted(cls, probabilities: dict[str, float], source: str) -> ScenarioSpec:
        return cls("weighted", tuple(probabilities), dict(probabilities), source)


# ---------------------------------------------------------------------------------------------
# Hard limits (operator-defined, enforced) — never invented
# ---------------------------------------------------------------------------------------------

LimitStatistic = Literal["any_episode_peak", "window_mean"]


@dataclass(frozen=True)
class HardLimit:
    """An engineer-supplied operating limit on one variable.

    ``statistic`` = ``any_episode_peak`` (default): violated if the variable's
    extreme over the evaluation window, in any simulated episode under the
    action, crosses the limit. ``window_mean``: violated if the upper (lower)
    confidence bound of the window mean crosses it.
    """

    variable: str
    unit: str
    source: str
    rationale: str
    maximum: float | None = None
    minimum: float | None = None
    statistic: LimitStatistic = "any_episode_peak"

    def __post_init__(self) -> None:
        spec = VARIABLE_INDEX.get(self.variable)
        if spec is None or self.variable in ("failure_event",):
            raise InputValidationError(f"hard limit on unknown variable {self.variable!r}")
        if self.unit != spec.unit:
            raise InputValidationError(f"{self.variable} is measured in {spec.unit!r}, not {self.unit!r}")
        if self.maximum is None and self.minimum is None:
            raise InputValidationError(f"hard limit on {self.variable} needs a maximum or a minimum")
        for name, v in (("maximum", self.maximum), ("minimum", self.minimum)):
            if v is not None and (not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v)):
                raise InputValidationError(f"{self.variable} {name} must be finite")
        if self.maximum is not None and self.minimum is not None and self.minimum >= self.maximum:
            raise InputValidationError(f"{self.variable}: minimum must be below maximum")
        if not self.source.strip() or not self.rationale.strip():
            raise InputValidationError(f"hard limit on {self.variable} needs a source and a rationale")
        if self.statistic not in ("any_episode_peak", "window_mean"):
            raise InputValidationError(f"unknown limit statistic {self.statistic!r}")


# ---------------------------------------------------------------------------------------------
# Cost / burden profile (operator-defined) — never invented
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ActionCost:
    """Operator-supplied burden of one action. Every field is optional."""

    action_id: str
    direct_cost: float | None = None
    downtime_minutes: float | None = None
    production_loss_units: float | None = None
    operator_defined_burden: float | None = None
    cost_source: str | None = None
    assumptions: str | None = None
    last_updated: str | None = None

    def __post_init__(self) -> None:
        if self.action_id not in ACTION_IDS:
            raise InputValidationError(f"cost profile names unknown action {self.action_id!r}")
        for f in COST_FIELDS:
            _finite_nonneg(f"{self.action_id}.{f}", getattr(self, f))


@dataclass(frozen=True)
class CostProfile:
    """Operator burden data plus the units that make the numbers comparable.

    Units are profile-wide: every ``direct_cost`` is in ``currency``, every
    ``production_loss_units`` in ``production_unit``, every
    ``operator_defined_burden`` in ``burden_unit``. ``downtime_minutes`` is in
    minutes by definition. A field that is present for any action requires its
    unit to be declared.
    """

    entries: tuple[ActionCost, ...]
    source: str
    currency: str | None = None
    production_unit: str | None = None
    burden_unit: str | None = None
    weights: dict[str, float] | None = None

    def __post_init__(self) -> None:
        if not self.source or not self.source.strip():
            raise InputValidationError("cost profile needs a source")
        ids = [e.action_id for e in self.entries]
        if len(ids) != len(set(ids)):
            raise InputValidationError("cost profile lists an action more than once")
        units = {"direct_cost": self.currency, "production_loss_units": self.production_unit,
                 "operator_defined_burden": self.burden_unit}
        for f, unit in units.items():
            if any(getattr(e, f) is not None for e in self.entries) and not (unit and unit.strip()):
                raise InputValidationError(f"{f} values are given but their unit is not declared")
        if self.weights is not None:
            allowed = {"risk", *COST_FIELDS}
            bad = set(self.weights) - allowed
            if bad:
                raise InputValidationError(f"unknown utility weights {sorted(bad)}; allowed: {sorted(allowed)}")
            for k, v in self.weights.items():
                _finite_nonneg(f"weight {k}", v)
            if "risk" not in self.weights or self.weights["risk"] <= 0:
                raise InputValidationError("utility weights need an explicit positive 'risk' weight")

    def entry(self, action_id: str) -> ActionCost | None:
        return next((e for e in self.entries if e.action_id == action_id), None)

    def complete_fields(self, action_ids: tuple[str, ...] | list[str]) -> list[str]:
        """Cost fields with a value for every one of ``action_ids``."""
        out = []
        for f in COST_FIELDS:
            if all((e := self.entry(a)) is not None and getattr(e, f) is not None for a in action_ids):
                out.append(f)
        return out

    def unit_of(self, f: str) -> str:
        return {"direct_cost": self.currency or "", "downtime_minutes": "min",
                "production_loss_units": self.production_unit or "",
                "operator_defined_burden": self.burden_unit or ""}[f]

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> CostProfile:
        try:
            entries = tuple(ActionCost(**e) for e in d.get("entries", []))
        except TypeError as exc:
            raise InputValidationError(f"malformed cost entry: {exc}") from exc
        known = {"entries", "source", "currency", "production_unit", "burden_unit", "weights"}
        extra = set(d) - known
        if extra:
            raise InputValidationError(f"unknown cost-profile fields {sorted(extra)}")
        return cls(entries=entries, source=d.get("source", ""), currency=d.get("currency"),
                   production_unit=d.get("production_unit"), burden_unit=d.get("burden_unit"),
                   weights=d.get("weights"))


@dataclass(frozen=True)
class DecisionRequest:
    """Everything the engine needs to make one decision."""

    scenario: ScenarioSpec
    hard_limits: tuple[HardLimit, ...] = ()
    cost_profile: CostProfile | None = None
    excluded_actions: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        bad = set(self.excluded_actions) - set(ACTION_IDS)
        if bad:
            raise InputValidationError(f"unknown excluded actions {sorted(bad)}")
