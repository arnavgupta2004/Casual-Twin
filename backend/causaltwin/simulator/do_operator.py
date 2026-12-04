"""The do-operator: specification and validation of hard interventions.

``do(X = x)`` over the timestep window ``[start_step, end_step)`` replaces the
structural equation of ``X`` by the constant ``x`` for every timestep in the
window. Nothing else in the model changes: parents of ``X`` keep evolving,
and children of ``X`` read the forced value through their own unchanged
equations. If ``X`` has dynamics, it resumes its own mechanism after the
window, starting from the forced value.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from causaltwin.simulator.variables import INTERVENABLE_VARIABLES, VARIABLE_INDEX


class InterventionError(ValueError):
    """Raised for an invalid intervention specification."""


@dataclass(frozen=True)
class Intervention:
    """A hard intervention ``do(variable = value)`` on recorded steps ``[start_step, end_step)``.

    Attributes:
        variable: Name of the intervened variable.
        value: Constant the variable is forced to, in the variable's own unit.
        start_step: First recorded timestep at which the intervention is active.
        end_step: First recorded timestep at which it is no longer active
            (``None`` = until the end of the episode).
    """

    variable: str
    value: float
    start_step: int = 0
    end_step: int | None = None

    def active_mask(self, n_steps: int) -> NDArray[np.bool_]:
        """Boolean mask over recorded steps where the intervention is active."""
        mask = np.zeros(n_steps, dtype=bool)
        end = n_steps if self.end_step is None else min(self.end_step, n_steps)
        mask[self.start_step : end] = True
        return mask

    def describe(self) -> str:
        """Human-readable ``do(...)`` notation."""
        window = f"t in [{self.start_step}, {'end' if self.end_step is None else self.end_step})"
        return f"do({self.variable} = {self.value:g}) for {window}"


def validate_interventions(interventions: Sequence[Intervention], n_steps: int) -> None:
    """Check variables, values and windows of a joint intervention.

    Raises:
        InterventionError: with a message naming the offending intervention.
    """
    windows: dict[str, list[tuple[int, int]]] = {}
    for iv in interventions:
        if iv.variable not in VARIABLE_INDEX:
            raise InterventionError(
                f"Unknown intervention variable '{iv.variable}'. "
                f"Intervenable variables: {', '.join(INTERVENABLE_VARIABLES)}"
            )
        spec = VARIABLE_INDEX[iv.variable]
        if not spec.intervenable:
            raise InterventionError(
                f"'{iv.variable}' is an outcome and cannot be intervened on. "
                f"Intervenable variables: {', '.join(INTERVENABLE_VARIABLES)}"
            )
        if not np.isfinite(iv.value) or not (spec.valid_min <= iv.value <= spec.valid_max):
            raise InterventionError(
                f"do({iv.variable} = {iv.value}) is outside the physical range "
                f"[{spec.valid_min}, {spec.valid_max}] {spec.unit}"
            )
        if iv.start_step < 0 or iv.start_step >= n_steps:
            raise InterventionError(
                f"start_step {iv.start_step} for '{iv.variable}' must be in [0, {n_steps - 1}]"
            )
        end = n_steps if iv.end_step is None else iv.end_step
        if end <= iv.start_step:
            raise InterventionError(
                f"end_step {iv.end_step} for '{iv.variable}' must be greater than start_step {iv.start_step}"
            )
        for other_start, other_end in windows.get(iv.variable, []):
            if iv.start_step < other_end and other_start < end:
                raise InterventionError(f"overlapping interventions on '{iv.variable}'")
        windows.setdefault(iv.variable, []).append((iv.start_step, end))
