"""Phase 3: interventional causal evidence (pulse responses, action effects, edge audit).

This package runs controlled ``do()`` experiments on the digital twin and
estimates paired effects with episode-level uncertainty. It never reads the
ground-truth graph: only :mod:`causaltwin.evaluation` does that.

Three quantities are kept apart throughout:

* observational association (correlation in observed telemetry);
* total interventional effect (what changes after setting X; all causal paths);
* direct causal effect (one structural edge). This package does not estimate it,
  and never labels a total effect as direct.
"""

from causaltwin.estimation.action_catalog import ACTIONS, ActionTemplate, get_action
from causaltwin.estimation.config import (
    ActionStudyConfig,
    AssociationConfig,
    CalibrationConfig,
    InferenceConfig,
    PulseStudyConfig,
)
from causaltwin.estimation.effect_estimators import (
    action_effects_table,
    pulse_response_table,
    scenario_heterogeneity,
)
from causaltwin.estimation.response_studies import (
    calibrate_levels,
    run_action_study,
    run_pulse_study,
)
from causaltwin.estimation.uncertainty import paired_summary

__all__ = [
    "ACTIONS",
    "ActionStudyConfig",
    "ActionTemplate",
    "AssociationConfig",
    "CalibrationConfig",
    "InferenceConfig",
    "PulseStudyConfig",
    "action_effects_table",
    "calibrate_levels",
    "get_action",
    "paired_summary",
    "pulse_response_table",
    "run_action_study",
    "run_pulse_study",
    "scenario_heterogeneity",
]
