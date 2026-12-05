# Phase 2 results: causal discovery on observed telemetry

Every number in this document comes from one benchmark run:

```bash
python scripts/benchmark_discovery.py --episodes-per-scenario 50 --seed 42
```

* Run with `--workers 8` on a 10-core Apple-silicon laptop with 16 GB of memory.
* Python 3.12.11, tigramite 5.2.10.1, causal-learn 0.1.4.8, scikit-learn 1.9.1, dcor 0.7.
* Started 2026-12-04 14:56 UTC; finished after 605.6 minutes.
* **90 of 90 cells completed. None failed.**
* The raw outputs are committed in [`discovery_artifacts/benchmark_seed42_e50/`](discovery_artifacts/benchmark_seed42_e50/).
  `all_cells.csv` has one row per cell.

The method, the metric definitions (including SHD) and the assumptions are in
[`discovery_methodology.md`](discovery_methodology.md). The scoring target is the 14-variable
induced ground truth: **19 contemporaneous edges and 11 lag-1 edges** (9 autoregressive plus
`outlet_temperature → coolant_command` and `operating_load → bearing_wear`). The two-slice
baselines are scored against a **49-edge** two-slice graph.

> These are results on a synthetic twin. Discovery saw observed telemetry only; the ground truth
> was loaded afterwards, by the evaluation package.

---

## 1. Headline

The primary run used PCMCI+ with ParCorr, 250 episodes (50 per scenario), 180,000 time points,
pc_alpha 0.005 and BH-FDR at 0.005.

| | True | Predicted | TP | FP | FN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Contemporaneous skeleton | 19 | 31 | 17 | 14 | 2 | 0.55 | 0.89 | 0.68 |
| Lag 1 (directed) | 11 | 52 | 10 | 42 | 1 | 0.19 | 0.91 | 0.32 |

**Orientation of the 17 true contemporaneous adjacencies:**
* 5 correct, 3 reversed, 1 unoriented (`o-o`) and 8 conflicting (`x-x`).
* Orientation coverage is 9/17 = 0.47.
* Orientation accuracy among the oriented edges is 5/8 = 0.63.

**SHD = 71.** That is 14 + 2 contemporaneous skeleton errors, 12 true adjacencies not oriented
exactly, and 42 + 1 lag-1 errors.

**What it gets right.**
* Recall is high: all 9 autoregressive links are found.
* 17 of 19 contemporaneous adjacencies are found.
* The lagged `operating_load → bearing_wear` edge is found.

**What it gets wrong.**
* Precision is poor, especially at lag 1: **37 false cross-variable links and 5 false
  self-links.**
* Contemporaneous orientation is mostly unresolved or conflicting.
* The controller's lagged input, `outlet_temperature(t-1) → coolant_command(t)`, is missed.
  Instead, PCMCI+ attaches `coolant_command` to proxies of the outlet temperature:
  `effective_coolant_flow`, `inlet_temperature` and `operating_load` at lag 1.
* Two contemporaneous edges are missed: `operating_load → bearing_temperature` and
  `bearing_wear → vibration`. The second appears in only 1 of 20 episode subsamples, so it is a weak
  effect in this data.

**Reversed edges.**
* `blockage_index → effective_coolant_flow`
* `coolant_command → coolant_pressure`
* `effective_coolant_flow → coolant_pressure`

**False self-links.** `coolant_pressure`, `effective_coolant_flow`, `heat_generation`,
`motor_current` and `vibration`. None of these has its own lag in its structural equation. They
are measured with noise, and their parents are strongly autocorrelated.

**FDR pruning** removed 1 contemporaneous and 1 lag-1 link. The unpruned graph has SHD 73,
contemporaneous precision 0.53 and lag-1 precision 0.19.

**Reproducibility.** The noise ×1 cell is an independent re-run of the primary configuration. It
reproduced every count exactly.

## 2. The main finding: false positives are bias, not noise

Four experiments point the same way.

* **More data makes precision worse.** See the sample-size table in §5. From 10 to 100 episodes
  per scenario, contemporaneous recall is flat (0.74–0.95). Contemporaneous precision falls from
  0.64–0.71 to 0.46–0.47. Lag-1 false positives rise from 19–26 to 46–49. A consistent method
  with a correctly specified test would converge to the truth as data grows. Here the extra power
  is spent detecting real but non-causal residual dependence.
* **Edge stability does not filter the false positives.** In 20 half-size episode subsamples, 57
  edges are *stable*, meaning they appear in at least 80% of resamples. Only 26 of those 57 are
  true. Both the true and the false edges are reproducible, so this is systematic error, not
  sampling variance.
* **Measurement noise drives part of it.**
  * Multiplying sensor noise by 2 and by 4 raises SHD from 71 to 86 and then 100.
  * The ORACLE ablation runs on latent states without measurement noise. Lag-1 false positives
    drop from 42 to 23 and SHD drops to 47.
  * Why: a noisy observed parent is an imperfect proxy for the true one. Its own history, and its
    neighbours' histories, then carry information the noisy measurement does not. This is a
    violation of causal sufficiency at the level of the measured variables.
* **Linearity is a second likely driver.** The structural equations are nonlinear. These are
  saturating, logistic and multiplicative terms, for example heat ∝ current × load. ParCorr
  removes only the linear part of each conditioning set, so residual nonlinear dependence shows up
  as extra edges. The GPDC comparison in §6 is consistent with this but too small to prove it.

Even the ORACLE run has 23 lag-1 false positives. Measurement noise is therefore not the whole
story: linearity and near-determinism also contribute.

## 3. Per-scenario versus pooled

| Data (PCMCI+ ParCorr) | Episodes | Samples | SHD | Contemp. P / R | Lag-1 P / R | Lag-1 FP | Orient. cov. / acc. |
|---|---:|---:|---:|---|---|---:|---|
| NORMAL_OPERATION | 50 | 36,000 | 42 | 0.72 / 0.95 | 0.26 / 0.91 | 28 | 0.72 / 1.00 |
| COOLING_BLOCKAGE | 50 | 36,000 | 38 | 0.76 / 0.84 | 0.30 / 0.91 | 23 | 0.81 / 0.77 |
| PUMP_DEGRADATION | 50 | 36,000 | 39 | 0.74 / 0.89 | 0.30 / 1.00 | 26 | 0.71 / 1.00 |
| BEARING_WEAR | 50 | 36,000 | 38 | 0.78 / 0.95 | 0.36 / 0.91 | 18 | 0.33 / 0.83 |
| OVERLOAD_CONDITION | 50 | 36,000 | 49 | 0.62 / 0.95 | 0.29 / 1.00 | 27 | 0.44 / 1.00 |
| **Pooled (primary)** | 250 | 180,000 | 71 | 0.55 / 0.89 | 0.19 / 0.91 | 42 | 0.47 / 0.63 |
| Pooled, 10 episodes/scenario (2 seeds) | 50 | 36,000 | 39 / 46 | 0.64–0.71 / 0.74–0.90 | 0.26–0.32 / 0.82 | 19 / 26 | 0.59–0.71 / 0.80–0.90 |

* At equal sample size (36,000), the pooled data and the single-scenario data score about the same:
  SHD 39–46 pooled versus 38–49 per scenario. Mixing scenarios is not the main cause of the
  primary run's lower precision. The main cause is the five-fold larger sample (§2).
* No scenario is clearly easiest. OVERLOAD_CONDITION has the most contemporaneous false positives
  (11). BEARING_WEAR has the fewest lag-1 false positives (18), but also the lowest orientation
  coverage (0.33).
* Per-scenario runs need far less time than one pooled run: 129–1,181 s each versus 8,112 s.

## 4. Orientation

* Of the 9 unresolved true adjacencies in the primary run, 8 are `x-x` conflicts.
* They cluster around the near-deterministic thermal block:
  * `heat_generation` with `motor_current` and `operating_load`;
  * `outlet_temperature` with `heat_generation`, `inlet_temperature` and `effective_coolant_flow`;
  * `operating_load` with `motor_current` and `vibration`;
  * `outlet_temperature` with `bearing_temperature`.
* In this block, collider tests disagree depending on the separating set. That is expected when a
  child is almost a deterministic function of its parents (methodology §10).
* Orientation accuracy among oriented edges ranges from 0.50 to 1.00 across cells. The
  denominators are small (3–13 oriented edges), so treat these numbers as indicative only.

## 5. Sample size (pooled, independent seeds, 2 replicates per size)

| Episodes / scenario | Samples | SHD | Contemp. TP / FP / FN | Contemp. P | Lag-1 TP / FP | Lag-1 P | Discovery time (s) | Peak RSS (MB) |
|---:|---:|---|---|---|---|---|---|---|
| 10 | 36,000 | 39, 46 | 14/8/5, 17/7/2 | 0.64, 0.71 | 9/19, 9/26 | 0.32, 0.26 | 118, 215 | 244, 262 |
| 25 | 90,000 | 54, 57 | 17/10/2, 17/10/2 | 0.63, 0.63 | 9/30, 9/34 | 0.23, 0.21 | 2,147, 1,628 | 441, 432 |
| 50 | 180,000 | 60, 62 | 17/12/2, 18/13/1 | 0.59, 0.58 | 9/33, 9/36 | 0.21, 0.20 | 4,946, 5,351 | 577, 650 |
| 100 | 360,000 | 84, 80 | 17/19/2, 17/20/2 | 0.47, 0.46 | 10/49, 9/46 | 0.17, 0.16 | 31,161, 31,678 | 1,792, 1,706 |

* Recall saturates by 25 episodes per scenario.
* Every added episode beyond that mostly adds false positives (§2).
* Run time grows much faster than linearly, because more links become significant and the
  conditioning sets grow.

## 6. Measurement noise, windows, differencing, alpha, ORACLE

All rows use the pooled data with 50 episodes per scenario and the primary settings, unless the
row label says otherwise.

| Cell | Samples | SHD | Contemp. TP / FP / FN | Contemp. P / R | Lag-1 TP / FP | Lag-1 P | Time (s) |
|---|---:|---:|---|---|---|---:|---:|
| Noise ×1 (= primary) | 180,000 | 71 | 17/14/2 | 0.55 / 0.89 | 10/42 | 0.19 | 7,567 |
| Noise ×2 | 180,000 | 86 | 17/20/2 | 0.46 / 0.89 | 11/51 | 0.18 | 19,967 |
| Noise ×4 | 180,000 | 100 | 16/28/3 | 0.36 / 0.84 | 10/58 | 0.15 | 31,117 |
| Window early (t 0–240) | 60,000 | 58 | 17/10/2 | 0.63 / 0.89 | 10/38 | 0.21 | 5,488 |
| Window middle (t 240–480) | 60,000 | 47 | 15/7/4 | 0.68 / 0.79 | 10/26 | 0.28 | 1,013 |
| Window late (t 480–720) | 60,000 | 43 | 15/10/4 | 0.60 / 0.79 | 9/19 | 0.32 | 1,890 |
| First differences | 179,750 | 42 | 12/6/7 | 0.67 / 0.63 | 10/20 | 0.33 | 3,639 |
| **ORACLE**: latent states, no measurement noise | 180,000 | 47 | 14/10/5 | 0.58 / 0.74 | 10/23 | 0.30 | 5,392 |

**Noise.** Each doubling of sensor noise adds about 6–8 contemporaneous and 7–9 lag-1 false
positives. Recall barely changes. Run time grows about 4× from ×1 to ×4.

**Windows.**
* The early window (start-up transients) yields twice as many lag-1 false positives as the late
  window. Its run time is also 3–5× longer.
* The later windows have fewer false positives but lose 2 contemporaneous true edges.
* Non-stationarity within an episode matters.

**First differencing.**
* SHD is the lowest of any configuration (42), but only because it predicts much less: 18
  contemporaneous edges against 31.
* Contemporaneous recall falls to 0.63: 7 true edges lost, including slow health states whose
  differences are almost pure noise.
* This is a different trade-off, not an improvement. It is reported separately and not used as
  the primary configuration.

**ORACLE** (diagnostic only, never a result).
* Removing measurement noise halves the lag-1 false positives.
* But contemporaneous recall *drops* to 0.74 (5 FN). Without sensor noise, several children become
  near-deterministic functions of their parents. Faithfulness then fails in finite samples, the
  near-determinism effect in methodology §10.
* Per-edge detail was not kept for this cell, so we cannot name the 5 FN edges. This explanation is
  therefore a hypothesis.

**pc_alpha / FDR** (report-only; the primary alpha was chosen on development seed 1001 by AIC):

| pc_alpha | BH-FDR: SHD, contemp. P, lag-1 P | No FDR: SHD, contemp. P, lag-1 P | Time with FDR (s) |
|---:|---|---|---:|
| 0.001 | 63, 0.63, 0.19 | 66, 0.59, 0.18 | 3,455 |
| **0.005 (selected)** | 71, 0.55, 0.19 | 73, 0.53, 0.19 | 5,467 |
| 0.01 | 72, 0.55, 0.17 | 77, 0.52, 0.16 | 6,176 |
| 0.05 | 80, 0.49, 0.18 | 88, 0.43, 0.17 | 15,082 |

* Contemporaneous recall is 0.89 at every alpha.
* Lower alpha only removes false positives, so 0.001 would have scored better.
* We did not switch to 0.001: choosing alpha by its score against the ground truth would leak the
  answer into the method.
* The AIC criterion prefers denser graphs at this sample size, as the methodology predicted.
* BH pruning helps a little at every alpha (2–8 fewer SHD).

## 7. Nonlinear test: GPDC versus ParCorr on identical data

GPDC is slow, so this comparison uses small subsets. Each replicate takes 1 episode per scenario,
steps 300–500, for 1,000 samples in total. Replicates 0 and 1 use different seeds.

| Replicate | Test | SHD | Contemp. TP / FP / FN | Contemp. P / R | Lag-1 TP / FP | Lag-1 P | Time (s) | Peak RSS (MB) |
|---|---|---:|---|---|---|---:|---:|---:|
| 0 | GPDC | 21 | 9/2/10 | 0.82 / 0.47 | 10/4 | 0.71 | 1,379 | 353 |
| 0 | ParCorr | 24 | 7/0/12 | 1.00 / 0.37 | 10/5 | 0.67 | 0.9 | 139 |
| 1 | GPDC | 21 | 10/1/9 | 0.91 / 0.53 | 10/4 | 0.71 | 1,423 | 354 |
| 1 | ParCorr | 23 | 6/0/13 | 1.00 / 0.32 | 10/4 | 0.71 | 0.8 | 139 |

* At 1,000 samples both tests are power-limited, and both find only a third to half of the
  contemporaneous skeleton.
* GPDC finds 2–4 more true contemporaneous edges for 1–2 more false ones.
* The two tests make different lag-1 errors:
  * GPDC: 1 false self-link and 3 false cross-links in each replicate;
  * ParCorr: 4 false self-links and 0–1 false cross-links.
* GPDC was about 1,500 times slower here. A full-size GPDC run is not feasible on this machine.
* With 2 replicates this is suggestive, not conclusive. It is consistent with linearity being part
  of the false-positive story at large sample sizes.

## 8. Two-slice baselines: PC and GES (one transition per episode, t = 359 → 360)

These baselines use 28 features, `[t-1]` and `[t]` for each variable, with one row per episode.
Their sample size is therefore the episode count (50 or 200 per scenario), not hundreds of
thousands of points. The ground truth has 49 two-slice edges: 19 in the previous slice, 19 in the
current slice and 11 crossing slices.

Pooled and per-scenario summary (*all* block):

| Data | Method | Rows | SHD | Pred. | TP / FP / FN | P / R / F1 | Cross-slice TP / FP | Current-slice TP / FP | Orient. cov. / acc. | Time (s) |
|---|---|---:|---:|---:|---|---|---|---|---|---:|
| Pooled | PC + tiers | 250 | 44 | 19 | 13/6/36 | 0.68 / 0.27 / 0.38 | 9/6 | 2/0 | 0.85 / 1.00 | 2.4 |
| Pooled | PC | 250 | 54 | 19 | 13/6/36 | 0.68 / 0.27 / 0.38 | 9/6 | 2/0 | 0.15 / 0.50 | 1.9 |
| Pooled | GES | 250 | 80 | 70 | 28/42/21 | 0.40 / 0.57 / 0.47 | 10/29 | 12/10 | 0.82 / 0.48 | 10.8 |
| Pooled | PC + tiers | 1,000 | 44 | 24 | 17/7/32 | 0.71 / 0.35 / 0.47 | 10/7 | 3/0 | 0.71 / 1.00 | 3.4 |
| Pooled | PC | 1,000 | 54 | 24 | 17/7/32 | 0.71 / 0.35 / 0.47 | 10/7 | 3/0 | 0.12 / 1.00 | 3.5 |
| Pooled | GES | 1,000 | 119 | 111 | 31/80/18 | 0.28 / 0.63 / 0.39 | 11/52 | 9/13 | 0.81 / 0.40 | 91.8 |
| Per scenario (5 cells, range) | PC + tiers | 200 | 38–45 | 20–25 | 15–20 / 2–6 | 0.71–0.91 / 0.31–0.41 | 9–10 / 2–6 | 2–5 / 0 | 0.72–0.89 / 0.69–1.00 | 1.7–2.1 |
| Per scenario (5 cells, range) | GES | 200 | 51–75 | 62–76 | 28–36 / 22–43 | 0.41–0.56 / 0.57–0.73 | 9–11 / 22–30 | 7–14 / 5–9 | 0.89–0.94 / 0.56–0.81 | 2.9–8.3 |

The 50-episode-per-scenario per-scenario cells are in `static_baselines.csv`. PC + tiers scored
SHD 40–44 and precision 0.75–0.88 there.

* **PC with temporal tiers** is conservative. Precision is 0.68–0.91 and it recovers 9–10 of the
  11 cross-slice edges. But it finds only 1–5 of the 19 current-slice edges, so recall is low
  (0.24–0.41).
* The tiers forbid `[t] → [t-1]` edges. That is the only orientation help PC gets, and it is why
  PC + tiers orients 71–89% of its true edges against 0–40% without tiers.
* **GES** has the opposite profile: higher recall (0.41–0.73) but many false positives, and it
  gets worse on the larger pooled sample (SHD 119, 80 FP). The BIC score treats the scenario mix
  and the nonlinearities as extra edges.
* Neither baseline is competitive with PCMCI+ on the contemporaneous skeleton. One transition per
  episode discards about 99.9% of the time points, and the baselines are included as a reference,
  not a contender.

## 9. Edge stability (20 half-size subsamples of the primary episodes)

| | Stable (≥ 80%) | Unstable (20–80%) | Rare (< 20%) |
|---|---:|---:|---:|
| Lag 0: true / false | 17 / 7 | 0 / 4 | 1 / 5 |
| Lag 1: true / false | 9 / 24 | 0 / 15 | 0 / 8 |

* **All 17 true contemporaneous adjacencies and all 9 true autoregressive links found by the
  primary run are stable.**
* **Two true edges are not robust:**
  * the lagged `operating_load → bearing_wear` appears in the full-data run but in none of the
    20 half-size subsamples;
  * `bearing_wear → vibration` is rare (1 of 20 subsamples).
* **Stability is necessary, not sufficient.** 31 of the 57 stable edges are false, and 24 of those
  are at lag 1.
* **Filtering the primary graph to stable edges** would remove 25 of its 56 false positives.
  * Contemporaneous: 7 removed; precision rises from 0.55 to 17/24 = 0.71 at the same recall.
  * Lag 1: 18 removed; precision rises from 0.19 to 9/33 = 0.27, but the true
    `operating_load → bearing_wear` is lost, so recall falls from 0.91 to 0.82.
  * It helps, but it cannot remove the systematic false positives.
* **Orientation is also stable for the clear cases.** For example, `bearing_wear → bearing_temperature`
  goes forward in 95% of resamples. Most other contemporaneous edges are `x-x` or `o-o` in most
  resamples.
* Across the 20 subsamples (125 episodes each), SHD is 52.8 ± 4.0, contemporaneous precision
  0.65 ± 0.02 and lag-1 precision 0.23 ± 0.02.

## 10. Run time and memory

* The total wall time was 605.6 minutes with 8 worker processes. BLAS was single-threaded in
  every worker.
* The machine was shared. During the first hour other software pushed the load average to about
  240, and workers got 55–60% of a core. Afterwards they got 85–98%. The times above are
  therefore conservative and only roughly comparable between cells.
* **The primary pooled run** took 8,112 s of discovery time with a peak RSS of 703 MB.
* **The largest cells** were the 100-episode runs (about 8.7 h each, 1.7–1.8 GB) and noise ×4
  (8.6 h, 1.1 GB).
* **GPDC** needs about 1,400 s for 1,000 samples. That rules it out above a few thousand samples
  on this machine. The code enforces a `gpdc_max_samples` cap (default 2,500).
* **PC and GES** take 1.5–11 s per cell, except pooled GES at 1,000 rows (92 s).
* **The pc_alpha selection** took 263 s on 36,000 development samples.

## 11. What this means for Phase 3

* The **skeleton is usable**. True edges are reliably found and stable, so PCMCI+ gives Phase 3 a
  superset of the true parents.
* The **graph is not usable as-is for effect estimation**. Treating every discovered lag-1 edge as
  causal would add 42 spurious adjusters or effects.
* **Orientation is the weak point.** Phase 3 should treat unresolved contemporaneous edges as
  unknown, and could resolve them with interventional data from the simulator's do-operator.
  That would be an interventional step and must be labelled as such.
* The cheapest observational improvements, which have not been tried, are:
  * a measurement-error-aware or nonlinear CI test, for example CMIknn on subsets;
  * per-scenario discovery with an edge-union or vote;
  * a stability filter;
  * tighter alpha chosen on development data with a criterion other than AIC.
