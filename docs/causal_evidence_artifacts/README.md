# Phase 3 compact artifacts

These are copies of the outputs of `python scripts/run_causal_evidence.py`, run with the default
arguments: seeds 2026 (pulse), 3030 (actions), 7001 (calibration) and 4040 (bootstrap). The run is
fully deterministic, and rerunning it reproduces these files.

Two outputs are not committed because of their size. Regenerate them locally in
`data/generated/causal_evidence/`.
* `interventional_response_matrix.csv` (about 8 MB, both views). A latent-view copy with the main
  columns is committed instead as `interventional_response_matrix_latent.csv.gz`. In this design the
  observed view has identical statuses.
* `bootstrap_intervals.csv` (about 2 MB). The bootstrap CIs are also columns of the matrix and of
  `action_effects.csv`.

Files whose names contain `reference_validation`, and `evaluation_summary.json`, come from the
evaluation layer. They use the ground-truth graph and must never feed back into estimation.

Paths in `run_metadata.json` are relative to the repository root.
Interpretation: [`../causal_effect_results.md`](../causal_effect_results.md).
