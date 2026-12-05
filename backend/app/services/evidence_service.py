"""Adapter for the Phase 3 evidence endpoints; all computation is in ``causaltwin.estimation``."""

from __future__ import annotations

from causaltwin.estimation.action_catalog import get_action
from causaltwin.estimation.config import ActionStudyConfig, InferenceConfig
from causaltwin.estimation.effect_estimators import CI_NOTE, action_effects_table
from causaltwin.estimation.response_studies import run_action_study
from causaltwin.simulator.scenarios import get_scenario

from app.core.config import Settings
from app.schemas.evidence import ActionStudyRequest, ActionStudyResponse
from app.services.simulator_service import RequestTooLargeError

VALIDITY_WARNING = (
    "Synthetic-model result: this is the effect of a hard do() intervention inside the CausalTwin structural "
    "causal model. It is conditional on the model's equations and is not evidence that a physical compressor "
    "would respond the same way. No costs are included."
)


def action_study(request: ActionStudyRequest, settings: Settings) -> ActionStudyResponse:
    if request.n_episodes > settings.max_episodes:
        raise RequestTooLargeError(f"n_episodes={request.n_episodes} exceeds the limit of {settings.max_episodes}")
    action = get_action(request.action_id)  # KeyError -> 422 via handler
    cfg = ActionStudyConfig(seed=request.seed, episodes_per_scenario=request.n_episodes)
    run = run_action_study(request.scenario.value, action.action_id, cfg)
    window = (cfg.evaluation_start, cfg.evaluation_end)
    inference = InferenceConfig(bootstrap_replicates=request.bootstrap_replicates)
    effects, _ = action_effects_table([run], inference, window)
    row = effects[effects["scenario"] == request.scenario.value].iloc[0]
    return ActionStudyResponse(
        scenario=request.scenario.value,
        scenario_description=get_scenario(request.scenario).description,
        action_id=action.action_id,
        intervention=action.notation(cfg.onset),
        intervention_description=action.description,
        intervention_semantics=action.semantics,
        evaluation_window=list(window),
        n_episodes=int(row["n_episodes"]),
        seed=request.seed,
        baseline_risk=float(row["baseline_mean_risk"]),
        intervened_risk=float(row["intervened_mean_risk"]),
        absolute_risk_reduction=float(row["absolute_risk_reduction"]),
        relative_risk_reduction=None if row["relative_risk_reduction"] is None else float(row["relative_risk_reduction"]),
        ci95_low=row["ci95_low"], ci95_high=row["ci95_high"],
        bootstrap_ci95_low=float(row["bootstrap_ci95_low"]), bootstrap_ci95_high=float(row["bootstrap_ci95_high"]),
        effect_direction=str(row["effect_direction"]),
        effect_type=str(row["effect_type"]),
        uncertainty_note=CI_NOTE,
        validity_warning=VALIDITY_WARNING,
    )
