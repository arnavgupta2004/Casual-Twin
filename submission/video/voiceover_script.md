# CausalTwin — *The Wrong Fix*: voiceover script

Final narration as recorded. Timecodes are film time (start of each spoken line) taken from `source/data/timeline.json`.

- **Voice:** Kokoro-82M `am_michael`, speed 1.0. This is a synthetic text-to-speech voice, run locally; no real person's voice was cloned.
- **Length:** 427 words in 199.6 s of speech, about 128 words per minute while speaking (numbers count as one word). The film runs 4:20.9.
- **Spoken numbers:** the TTS input spells numbers out (for example "zero point four two two"); the subtitles keep numerals. Both texts are in `source/data/narration.json`.

## 01. The Hook  ·  0:00.00–0:15.00

- `0:00.90` The compressor is overheating.
- `0:03.48` The obvious response: increase the coolant.
- `0:06.70` But under a cooling blockage, that intervention can make the system more dangerous.

## 02. The Problem  ·  0:14.50–0:33.11

- `0:15.20` Most monitoring systems focus on predicting that something is going wrong.
- `0:20.54` But prediction alone does not tell an engineer which intervention will actually improve the situation.
- `0:27.37` Correlation can be misleading, especially when a system contains feedback.

## 03. Introducing CausalTwin  ·  0:32.51–1:00.95

- `0:34.51` CausalTwin is a causal digital twin of an industrial compressor cooling loop.
- `0:40.33` It models sixteen variables across five operating scenarios, using explicit nonlinear structural equations, lagged dynamics and a feedback controller.
- `0:51.52` Everything you will see is synthetic: a model built to be tested against a known ground truth.

## 04. From Observation to Causal Discovery  ·  1:00.45–1:27.90

- `1:01.05` First, the twin generates structured telemetry.
- `1:04.83` PCMCI+ then searches it for lagged and contemporaneous relationships.
- `1:11.18` But discovered relationships are not automatically accepted as causal truth.
- `1:16.64` Scored against the model's known graph, the benchmark finds most true links, and also exposes false positives and orientation uncertainty.

## 05. The Causal Turn  ·  1:27.40–1:57.26

- `1:28.00` One result shows why causal reasoning matters.
- `1:31.53` Coolant command and outlet temperature are strongly positively correlated: a Spearman coefficient near plus 0.98.
- `1:40.53` Yet the controller raises the command because temperature has already risen.
- `1:45.86` So CausalTwin stops observing, and intervenes. The do-operator replaces the controller's equation and forces the command.

## 06. Intervention Evidence  ·  1:56.76–2:20.62

- `1:57.36` Each experiment is paired.
- `1:59.40` Baseline and intervention share the same random disturbances, so the difference is the effect of the action itself.
- `2:07.20` CausalTwin estimates total effects, quantifies their uncertainty, audits candidate edges, and compares actions by their measured effect on the model's failure risk.

## 07. Real Product Demonstration  ·  2:20.02–3:02.69

- `2:27.02` Now the decision reaches the operator.
- `2:30.63` Under cooling blockage, CausalTwin selects cleaning the heat exchanger.
- `2:36.32` Across 400 independent confirmation episodes, the estimated absolute risk reduction is 0.422, with a decision lower bound of 0.385.
- `2:49.80` The recommendation remains conditional, because its reliability diagnostics are reduced, and the console says so.

## 08. The Wrong Fix Revealed  ·  3:02.69–3:31.29

- `3:03.29` And here is the twist.
- `3:05.76` Forcing the coolant command to 100% does cool the outlet.
- `3:11.83` But the blocked exchanger pushes coolant pressure above the model's 3-bar reference, and failure risk rises by about 0.21.
- `3:22.18` CausalTwin rejects it as harmful, and points to the intervention that addresses the underlying fault.

## 09. Scenario-Aware Decisions  ·  3:30.89–3:57.03

- `3:31.59` The right decision also depends on context.
- `3:34.81` Robust mode protects against the weakest plausible scenario.
- `3:40.15` Weighted mode uses probabilities supplied by the operator: here, an illustrative sixty-forty.
- `3:48.26` And when no action has a material benefit, as in normal operation, CausalTwin recommends nothing at all.

## 10. Proof of Execution  ·  3:56.53–4:11.61

- `3:57.33` It is built on a tested Python and FastAPI backend and a React and TypeScript console, and it is publicly deployed.
- `4:05.92` Every recommendation arrives with its evidence and its limitations.

## 11. Closing  ·  4:10.91–4:20.90

- `4:12.51` CausalTwin.
- `4:14.30` Don't just predict the failure. Understand what changes it.
