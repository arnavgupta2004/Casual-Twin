# Phase 5: CausalTwin Causal Intelligence Console

The console is a React + TypeScript single-page application in `frontend/`. It puts the Phase 1–4
engine in front of an operator. It reads everything it shows from the FastAPI backend. Where no
response exists, it shows an explicit empty, loading or error state. It has no mock data, no cached
fallback, no chatbot and no generated explanations.

> All intervention effects shown are conditional on the synthetic structural causal model. They are
> not real-equipment safety certifications.

**Live console:** <https://causal-twin.onrender.com> ([public deployment](#7-public-deployment)).

![Decision console, known scenario](screenshots/02_console_known_blockage.jpg)

---

## 1. Architecture

```
frontend/src/
├── api/            transport only
│   ├── client.ts     fetch wrapper, base URL, ApiError (network | validation 422 | unavailable 503 | …)
│   └── endpoints.ts  CausalTwinApi: one typed method per backend route
├── domain/         pure TypeScript, no React (unit-tested)
│   ├── types.ts      response/request types copied field-for-field from backend/app/schemas
│   ├── request.ts    DecisionConfig → validated RecommendRequest; weighted-input parsing; policy limits
│   ├── evidence.ts   selectors over a RecommendResponse (cells per action, flags per scenario)
│   ├── alternatives.ts ranked rows + the no-intervention baseline row
│   ├── trace.ts      groups the backend reasoning_trace into stages (text kept verbatim)
│   ├── sensitivity.ts default-vs-modified policy comparison
│   ├── meta.ts       labels, tones and plain-language meanings of statuses, flags, warning codes
│   └── format.ts     number formatting (risk is a probability, never a percentage)
├── hooks/          ApiProvider (injectable client), useSystemStatus, useRecommendation
├── components/
│   ├── layout/       Header, Nav, routes (hash routing), ModelNotice, ErrorBoundary
│   └── ui/           primitives (Panel, Badge, Stat, Callout…), badges, IntervalStrip, ApiErrorView
├── features/       one folder per screen
│   ├── overview/     OverviewPage, ProcessDiagram
│   ├── decision/     DecisionConfigPanel (known / robust / weighted)
│   ├── results/      DecisionConsole, DecisionSummary, RiskComparisonChart, AlternativesTable,
│   │                 WarningsPanel, ReasoningTrace
│   ├── sensitivity/  SensitivityPage (policy sandbox)
│   ├── telemetry/    TelemetryPage (synthetic episode charts)
│   └── methodology/  MethodologyPage (static, works offline)
├── e2e/            contract.e2e.ts: smoke test against a running backend
└── test/           setup, helpers, fixtures captured from the live API
```

The layers depend in one direction only: `features → components → hooks → domain/api`. The
domain layer has no React imports, so request construction, validation, trace grouping and
sensitivity comparison are tested as plain functions.

**Stack:** Vite 8, React 19, TypeScript 7 (`strict`, `noUncheckedIndexedAccess`), Tailwind CSS 4,
Recharts 3, Vitest 5 + Testing Library, oxlint.

**State.** The application keeps no global store. `App` holds:
* the decision configuration, which is shared by the console and the sandbox;
* the last recommendation (`useRecommendation`);
* the API status (`useSystemStatus`).

Nothing is persisted, and a reload starts clean.

**Routing.** `#/overview`, `#/console`, `#/sensitivity`, `#/telemetry` and `#/methodology`. Hash
routing keeps the build a static bundle that can be served from any file server.

## 2. API integration

| Endpoint | Used by | Fields read |
|---|---|---|
| `GET /health` | header status | `status`, `version` |
| `GET /api/v1/simulator/scenarios` | overview, config descriptions, telemetry units | `scenarios[].name/description`, `variables[].name/unit`, `timestep_minutes` |
| `GET /api/v1/optimizer/actions` | header package status, overview catalogue | `actions[]`, `note`, `evidence_package_available`, `evidence_scenarios` |
| `POST /api/v1/optimizer/recommend` | console, overview, sandbox | the whole `RecommendResponse` (see `domain/types.ts`) |
| `POST /api/v1/simulator/generate` | telemetry | `columns`, `telemetry[]`, `scenario_summary[]`, `n_rows`, `view` |

**Base URL.** It comes from `VITE_API_BASE_URL`, which defaults to `http://localhost:8000` (see
`frontend/.env.example`). The backend's CORS policy already allows `http://localhost:5173`.

**Error states.** Each one is rendered explicitly, and the previous result is cleared, so stale
output is never shown as current:

| Condition | Rendering |
|---|---|
| HTTP 422 | "Request rejected (HTTP 422)", followed by each backend reason. Both FastAPI shapes are handled: a `detail` string, and a pydantic `detail[]` with `loc`/`msg`. |
| HTTP 503 `optimizer_unavailable` | "Evidence package unavailable", with the backend's message and how to regenerate the package. |
| Network failure | "API unreachable" in the header and in the panel, with the command that starts the backend. |
| Loading | A spinner while the request is in flight. A new request aborts the previous one. |

### Additive backend change

Two fields were added to `RecommendResponse`; nothing was removed or renamed:

* **`action_cells`**: the per-scenario evidence cells behind every ranked action. Before this, only
  the *selected* action's cells were exposed. Without them the alternatives table could not show
  reliability, decision bounds or per-scenario status for the other actions, and the frontend would
  have had to guess.
* **`all_model_warnings`**: the model-reference warnings for every action in the scenarios
  considered. Previously only the selected action's warnings were returned.

Both fields are read straight from the existing engine output: `recommendation_engine.recommend`
already computed the cells and the warnings table. No decision rule, threshold, equation, action or
committed result changed. `backend/tests/test_optimization.py::test_api_exposes_per_action_cells_and_all_warnings`
covers the new fields.

## 3. Screens

**Overview** ([screenshot](screenshots/06_overview_decision.jpg))
* Process diagram of the cooling loop. Its arrows are the *designed mechanisms of the synthetic SCM*
  (Phase 1 specification), and the caption says so: they are not discovered edges and are not
  presented as proven.
* The component affected by the selected scenario is outlined amber, and the target of the selected
  action is outlined cyan.
* The current decision, the scenario selection, the four-step method, the five scenarios and the
  tested action catalogue, all from the API.

**Decision console** ([known](screenshots/02_console_known_blockage.jpg),
[robust](screenshots/07_console_robust.jpg), [weighted](screenshots/08_console_weighted.jpg))
* Configuration:
  * **Known:** exactly one scenario (radio buttons).
  * **Robust:** two or more scenarios, with the maximin explanation.
  * **Weighted:** operator-supplied percentages with a live total.
    * Submission stays disabled until the total is exactly 100.00% (checked in integer hundredths)
      and a probability source is given.
    * Empty or unselected scenarios are never filled in, normalised or given equal weights.
* **Decision summary:**
  * Shows the status, action, ARR, decision lower bound, conservative envelope, worst-case
    scenario, n, evidence stage and seed, reliability, hard-constraint state and cost-optimisation
    availability.
  * Labels follow the mode: *Estimated / Worst-case / Expected ARR* and the matching objective.
  * The `IntervalStrip` keeps the point estimate (circle), the conservative envelope (thick bar)
    and the decision bounds (dashed, with a tick at the lower bound) visually distinct.
* **Risk chart.** Baseline vs intervened window-mean `failure_risk` per scenario, for any tested
  action. It is labelled "synthetic-model failure-risk estimate", has a data table underneath, and
  states that ARR is a probability difference, not a percentage.
* **Ranked alternatives** ([screenshot](screenshots/03_alternatives.jpg))
  * Lists every tested action plus a **NO_INTERVENTION** row built from the response's
    `no_intervention` field.
  * Columns:
    * rank, action and status;
    * ARR and the decision lower bound;
    * the weakest reliability class among the cells in play;
    * the harmful and possibly-harmful scenarios;
    * the backend's rule text as the reason.
  * Sortable by rank, action, ARR and LB. Rows expand to the per-scenario cells on a shared axis.
  * Confidently harmful actions get a red rule and red text. Low-benefit statuses are neutral grey,
    so they never look like harm.
* **Warnings & limits** ([screenshot](screenshots/04_warnings.jpg)). Three separate columns:
  1. *Statistical uncertainty*: reliability flags, each explained in plain language.
  2. *Model-reference warnings*: the variable, baseline and intervened mean, change interval, model
     reference and parameter name. Each one ends with "This is a model reference, not a certified
     safety limit."
  3. *Operator hard constraints*: "none supplied, none invented" unless limits were configured.
* **Reasoning trace** ([screenshot](screenshots/05_reasoning_trace.jpg))
  * The backend's `reasoning_trace` lines, verbatim, grouped into stages by their fixed prefixes.
  * Each stage can be expanded to show the structured fields behind it:
    * sample sizes, seeds, stages, flags and envelopes;
    * the Phase 3 exploratory estimate;
    * the supplementary pulse and discovery context;
    * the no-intervention baseline risk;
    * the causal-claim scope and the validity statement.
  * No language model is involved.

**Policy sandbox** ([screenshot](screenshots/09_policy_sandbox.jpg))
* Two controls, each a slider plus a number field:
  * `materiality_risk_reduction`, default 0.01, sandbox range 0–0.5;
  * `reduced_reliability_inflation`, default 2.0, sandbox range 1–10.
* The API itself only requires ≥ 0 and ≥ 1; the upper ends are interface choices.
* One click sends **two** requests for the same configuration: one without overrides (the backend
  defaults) and one with them. The request bodies are shown.
* The page then compares the decision category, the selected action, each action's rank and status,
  and the change in its decision lower bound, and gives a stability verdict.
* It is labelled "Policy experiment — not evidence". Reset restores the defaults and nothing
  persists.
* Example: in pump degradation, raising materiality to 0.05 turns REPLACE_PUMP (ARR 0.031) from
  CONDITIONAL_RECOMMENDATION into ABSTAIN.

**Telemetry** ([screenshot](screenshots/10_telemetry.jpg))
* Choose a scenario, seed, number of steps and observed or latent view, and the page calls
  `/simulator/generate` for one episode.
* Seven small-multiple line charts: outlet temperature, coolant pressure, coolant flow, coolant
  command, bearing temperature, vibration and failure risk. Units come from the variable catalogue,
  and each chart has axes and tooltips.
* The episode risk summary is the one the API returns. The page is labelled synthetic.

**Evidence & methodology** ([screenshot](screenshots/12_not_claimed.jpg))
* Static, so it works with the backend down.
* Each of the four phases gets its objective, method, key output and limitation, with figures copied
  from the committed reports.
* Also lists the Phase 4 status rules and the five-point **What CausalTwin Does Not Claim** section.

**Mobile.** At 375–390 px the layout stacks into a single column with no page-level horizontal
overflow. Wide tables scroll inside their own panel. The header is sticky only from the tablet
breakpoint up ([screenshot](screenshots/13_mobile_console.jpg)).

## 4. Visual language

* Graphite background (`ink-*`) with a faint 32 px grid; Inter for text and JetBrains Mono for
  numbers.
* Colour carries meaning, and is always paired with a text label:
  * **cyan**: the selected action and interface accent;
  * **amber**: uncertainty and conditional status;
  * **red**: confidently harmful;
  * **orange**: model-reference warnings;
  * **green**: only "higher reliability", "API online" and a valid weight total;
  * **grey**: negligible, possible or no benefit.
* Motion is limited to short fade/rise transitions and the slow coolant-loop dash. All of it is
  turned off under `prefers-reduced-motion`.

## 5. Tests

```bash
cd frontend && npm test            # 53 unit/component/integration tests (jsdom, fake fetch)
cd frontend && npm run test:e2e    # 5 contract tests against a running backend on :8000
```

The fixtures in `src/test/fixtures/` are real responses captured from the running backend. The one
exception is `error_503.json`, which reproduces the backend's 503 handler body for a missing
package.

| Requirement | Tests |
|---|---|
| Scenario configuration | `request.test.ts`, `DecisionConfigPanel.test.tsx` (known needs exactly one; robust needs ≥ 2 and shows the maximin sentence) |
| Weighted validation | live total, exactly 100.00% (33.33/33.33/33.34 accepted), malformed input, required source, no equal-weight defaults |
| Request construction | known/robust/weighted bodies, canonical ordering, percent → probability without drift, overrides only when given |
| Response rendering | `results.test.tsx`, `App.test.tsx` (known run end-to-end through the UI with the exact POST body) |
| Conditional / no-action / abstain | DecisionSummary on CONDITIONAL, NO_ACTION_SUPPORTED and ABSTAIN fixtures |
| Harmful rendering | REJECTED_HARMFUL rows marked and listing the harmful scenario; negligible rows not marked |
| Model-warning rendering | the four real warnings, units, reference value and the "not a certified safety limit" sentence |
| Policy sensitivity | `SensitivityPage.test.tsx` (two requests, overrides only on the second, stable vs changed verdicts, range check, reset), `sensitivity.test.ts` |
| 422 / 503 / network | `client.test.ts`, `App.test.tsx` (422 reasons shown; 503 clears the previous result; unreachable API) |
| Offline methodology | `App.test.tsx` (five "does not claim" bullets with no API) |
| Telemetry | exact `/generate` body, seven series, units |

## 6. Running

```bash
scripts/run_demo.sh          # API on :8000 and console on :5173 (Ctrl-C stops both)
```

Or run them separately:

```bash
cd backend && uvicorn app.main:app --port 8000
```

```bash
cd frontend && npm ci && npm run dev
```

Production build: `cd frontend && npm run build`. This writes `frontend/dist/`, a static bundle that
is git-ignored.

## 7. Public deployment

The console is publicly deployed on Render's free tier:

* **Live console:** <https://causal-twin.onrender.com>
* **Backend API:** <https://causaltwin-api-tpmw.onrender.com>
* **Health:** <https://causaltwin-api-tpmw.onrender.com/health>
* **Optimizer evidence:** <https://causaltwin-api-tpmw.onrender.com/api/v1/optimizer/actions>

The console is a Render Static Site (the `npm run build` bundle, served from Render's CDN). It was
built with `VITE_API_BASE_URL=https://causaltwin-api-tpmw.onrender.com`, so it talks directly to the deployed FastAPI backend, a Render
Free web service. The backend allows the console's origin through CORS. The header shows
**API online** and **Evidence package loaded** when the connection works. After inactivity the free
backend sleeps, and the first request can take about a minute; until then the header shows
**Checking API…** or **API unreachable**.

* **Recommendations come from the committed synthetic evidence package** (`docs/optimization_artifacts/`).
  The deployment runs no new experiments.
* **Telemetry is generated on request by the synthetic simulator.** It is not sensor data.
* **This is a demonstration.** It is not a real industrial control or safety system.

Setup, configuration and troubleshooting: [`deployment_render.md`](deployment_render.md). Local
development is unchanged: the console still defaults to `http://localhost:8000` (section 6).

## 8. Limitations

* **No scenario diagnosis.** The operator chooses the scenario or the probabilities; the console
  never infers them.
* **Seven discrete actions only.** There is no continuous optimisation, and the cost, Pareto and
  hard-limit inputs that the API accepts are not exposed in the interface yet.
* **The process diagram is explanatory.** It shows the designed mechanisms, not the Phase 2
  discovered graph.
* **Telemetry is generated, not live.** One episode per request, with no streaming.
* **The sandbox does not create evidence.** Changing the policy can change the recommendation, but
  the evidence package stays the same.
* **On narrow screens, wide tables scroll horizontally** inside their panels.
