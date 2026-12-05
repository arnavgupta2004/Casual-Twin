"""Reasoning trace generated only from the structured decision.

Every sentence is filled from numbers and labels already in the decision; no
claim is added that the evidence does not contain. In particular no sentence
asserts a direct causal edge: risk effects are total effects of a sustained
intervention.
"""

from __future__ import annotations

from typing import Any

from causaltwin.optimization.scenario_policy import STATUS_RULES

_MODE_TEXT = {
    "known": "the diagnosed scenario {s}",
    "robust": "the worst case over the plausible scenarios {s}",
    "weighted": "the probability-weighted scenarios {s}",
}


def _fmt(x: float | None) -> str:
    return "n/a" if x is None else f"{x:+.4f}"


def _cell_line(c: dict[str, Any]) -> str:
    return (f"{c['action_id']} in {c['scenario']}: risk reduction {_fmt(c['mean'])} "
            f"(conservative envelope [{_fmt(c['conservative_lower'])}, {_fmt(c['conservative_upper'])}], "
            f"decision bounds [{_fmt(c['decision_lower'])}, {_fmt(c['decision_upper'])}]; "
            f"{c['n_episodes']} paired episodes, {c['evidence_stage']} seed {c['seed']}; "
            f"reliability {c['reliability']}{' (' + c['reliability_flags'] + ')' if c['reliability_flags'] else ''}; "
            f"status {c['status']})")


def build_trace(d: dict[str, Any]) -> list[str]:
    """Ordered, human-readable reasoning steps for decision ``d``."""
    t: list[str] = []
    scen = ", ".join(d["scenarios"])
    t.append(f"Mode: {d['scenario_mode']}. Actions were evaluated for {_MODE_TEXT[d['scenario_mode']].format(s=scen)}."
             + (f" Operator probabilities: {d['scenario_probabilities']} (source: {d['probability_source']})."
                if d.get("scenario_probabilities") else ""))
    t.append(f"Candidates: {len(d['ranking'])} tested action templates plus no intervention "
             f"(excluded by operator: {d['excluded_actions'] or 'none'}). The search is over this finite set only.")
    t.append("Primary evidence: independent sustained-action experiments (paired baseline vs do(action)), "
             f"objective = {d['objective_name']}. Discovery edges and pulse responses are supplementary context only.")
    sel = d.get("selected_action")
    agg = d.get("selected_aggregate")
    if agg:
        for c in agg["per_scenario"]:
            t.append("Selected-action evidence: " + _cell_line(c))
        if d["scenario_mode"] == "robust":
            mat = d["policy"]["materiality_risk_reduction"]
            material = [c["scenario"] for c in agg["per_scenario"] if c["status"] in ("RECOMMENDED",
                                                                                      "CONDITIONAL_RECOMMENDATION")]
            negligible = [c["scenario"] for c in agg["per_scenario"] if c["scenario"] not in material]
            worst = agg["worst_case_decision_lower"]
            t.append(f"Worst case for {sel}: {agg['worst_case_scenario']} with decision lower bound {_fmt(worst)}. "
                     f"The decision lower bound is positive in every listed scenario (no scenario is made worse); "
                     f"the benefit is material (>= {mat:g}) in {material}"
                     + (f" and below materiality in {negligible}" if negligible else "") + ". "
                     + ("The guaranteed worst-case benefit is therefore small; the choice is driven by the "
                        "scenarios where it is material." if worst < mat else "The worst-case benefit is material."))
        if d["scenario_mode"] == "weighted":
            t.append(f"Expected risk reduction {_fmt(agg['expected_mean'])}, expected decision lower bound "
                     f"{_fmt(agg['expected_decision_lower'])}; worst scenario {agg['worst_case_scenario']} "
                     f"({_fmt(agg['worst_case_mean'])}).")
        if agg["possibly_harmful_scenarios"]:
            t.append(f"Caution: negative point estimate in {agg['possibly_harmful_scenarios']}.")
    for alt in d["alternatives"]:
        if alt["action_id"] == sel:
            continue
        why = STATUS_RULES.get(alt["status"], alt["status"])
        extra = ""
        if alt.get("harmful_scenarios"):
            extra = f"; confidently harmful in {alt['harmful_scenarios']}"
        elif alt.get("non_positive_scenarios") and d["scenario_mode"] != "known":
            extra = f"; not supported in {alt['non_positive_scenarios']}"
        if alt["status"] in ("RECOMMENDED", "CONDITIONAL_RECOMMENDATION"):
            why = f"eligible but lower objective ({_fmt(alt['objective'])})"
        t.append(f"{alt['action_id']}: {alt['status']} — {why} (objective {_fmt(alt['objective'])}{extra}).")
    for w in d["model_warnings"]:
        t.append(f"Model warning for {w['action_id']} in {w['scenario']}: {w['variable']} window mean "
                 f"{w['baseline_mean']:.4g} -> {w['intervened_mean']:.4g} {w['unit']} vs synthetic risk-model "
                 f"reference {w['model_reference']:g} ({w['code']}, {w['kind']}); not a certified safety limit.")
    hc = d["hard_constraints"]
    t.append("Hard limits: " + ("none configured; no operating limit was assumed." if not hc["configured"] else
             f"{hc['n_limits']} operator limit(s) enforced; rejected actions: {hc['rejected_actions'] or 'none'}."))
    t.append("Costs: " + (d["cost"]["reason"] if not d["cost"]["cost_optimization_available"]
                          else f"operator utility used (source: {d['cost']['source']}); see 'utility'."))
    if d["decision"] in ("RECOMMENDED", "CONDITIONAL_RECOMMENDATION"):
        rule = {"known": STATUS_RULES[d["decision"]],
                "robust": "robust rule: decision lower bound > 0 in every listed scenario and material in at least "
                          "one" + ("; every cell HIGHER reliability" if d["decision"] == "RECOMMENDED" else
                                   "; at least one cell is below HIGHER reliability or only negligible"),
                "weighted": "weighted rule: no confident harm or limit violation in any scenario with p > 0, "
                            "expected decision lower bound > 0 and expected benefit material"}[d["scenario_mode"]]
        t.append(f"Decision {d['decision']}: {sel} has the highest {d['objective_name']} among eligible actions "
                 f"({_fmt(d['decision_lower_bound'])}). {rule[0].upper()}{rule[1:]}.")
    else:
        t.append(f"Decision {d['decision']}: no tested action meets the recommendation rules for this request. "
                 + d.get("abstention_reason", ""))
    t.append("Causal claim: total effect of a sustained hard intervention on window-mean failure_risk in the "
             "synthetic model; no direct causal edge to failure_risk is claimed.")
    t.append("Validity: " + d["validity_warning"])
    return t
