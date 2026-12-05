"""Synthetic sustained-intervention templates.

Each template is a hard intervention ``do(variable = value)`` applied from an
onset step to the end of the episode. They are *synthetic* stand-ins for
maintenance or operating actions; their semantics are exactly those of the
Phase 1 do-operator:

* The variable's structural equation is replaced by the constant for every
  step of the window. Its own dynamics (degradation, controller logic) stop
  acting on it; everything downstream reads the forced value through its own
  unchanged equations.
* Upstream variables are untouched.

No costs, prices or downtime are attached to any template. Cost-aware
ranking is out of scope for Phase 3.
"""

from __future__ import annotations

from dataclasses import dataclass

from causaltwin.simulator.do_operator import Intervention
from causaltwin.simulator.variables import VARIABLE_INDEX


@dataclass(frozen=True)
class ActionTemplate:
    """A sustained hard intervention ``do(variable = value)`` from the onset step to the episode end."""

    action_id: str
    variable: str
    value: float
    description: str
    semantics: str

    def intervention(self, onset: int) -> Intervention:
        return Intervention(self.variable, self.value, onset, None)

    def notation(self, onset: int) -> str:
        return self.intervention(onset).describe()


ACTIONS: tuple[ActionTemplate, ...] = (
    ActionTemplate(
        "CLEAN_EXCHANGER", "blockage_index", 0.03,
        "Heat-exchanger fouling held at 3% of flow area.",
        "Replaces the fouling-progression equation by a constant: blockage stays at 0.03 for the rest of the "
        "episode (an idealised, instantaneous and permanent cleaning).",
    ),
    ActionTemplate(
        "REPLACE_PUMP", "pump_efficiency", 0.95,
        "Coolant pump hydraulic efficiency held at 0.95.",
        "Replaces the pump-degradation equation by a constant 0.95 (an idealised pump swap with no further wear).",
    ),
    ActionTemplate(
        "REPLACE_BEARING", "bearing_wear", 0.05,
        "Bearing wear index held at 0.05.",
        "Replaces the wear-progression equation by a constant 0.05 (an idealised bearing replacement with no "
        "further wear during the episode).",
    ),
    ActionTemplate(
        "REDUCE_LOAD_065", "operating_load", 0.65,
        "Compressor duty fixed at 65% of rated throughput.",
        "Replaces the load-tracking equation by a constant 0.65. Production loss is not modelled.",
    ),
    ActionTemplate(
        "REDUCE_LOAD_050", "operating_load", 0.50,
        "Compressor duty fixed at 50% of rated throughput.",
        "Replaces the load-tracking equation by a constant 0.50. Production loss is not modelled.",
    ),
    ActionTemplate(
        "COOLANT_COMMAND_090", "coolant_command", 0.90,
        "Coolant pump command forced to 0.90.",
        "Overrides the automatic cooling controller: the command is held at 0.90 and no longer responds to "
        "outlet temperature. This is NOT a change of the controller's setpoint.",
    ),
    ActionTemplate(
        "COOLANT_COMMAND_100", "coolant_command", 1.00,
        "Coolant pump command forced to 1.00 (maximum).",
        "Overrides the automatic cooling controller: the command is held at its maximum and no longer responds "
        "to outlet temperature. This is NOT a change of the controller's setpoint.",
    ),
)

ACTION_INDEX: dict[str, ActionTemplate] = {a.action_id: a for a in ACTIONS}


def get_action(action_id: str) -> ActionTemplate:
    """The template called ``action_id``."""
    try:
        return ACTION_INDEX[action_id]
    except KeyError as exc:
        raise KeyError(f"unknown action '{action_id}'; valid: {', '.join(ACTION_INDEX)}") from exc


def validate_catalog() -> None:
    """Every template targets an intervenable variable with a value inside its physical range."""
    for a in ACTIONS:
        spec = VARIABLE_INDEX[a.variable]
        if not spec.intervenable:
            raise ValueError(f"{a.action_id}: {a.variable} is not intervenable")
        if not spec.valid_min <= a.value <= spec.valid_max:
            raise ValueError(f"{a.action_id}: {a.value} outside [{spec.valid_min}, {spec.valid_max}]")


validate_catalog()
