# Deploying CausalTwin on Render ($0/month)

CausalTwin is live at **<https://causal-twin.onrender.com>** (see [Current live deployment](#current-live-deployment)).
This guide documents how it is deployed on Render's free tier, and how to reproduce it:

- the FastAPI backend runs as a **Free web service**, defined in [`render.yaml`](../render.yaml);
- the React console runs as a **Static Site**, which Render offers free.

Nothing here creates a database, a persistent disk, a background worker or a paid instance, and
none of them are needed. The setup is for a public **demo**. It is not a production control system
(see [E](#e-cold-starts-and-limitations)).

Contents: [Current live deployment](#current-live-deployment) · [A. Architecture](#a-architecture) · [B. Backend](#b-backend-blueprint) ·
[C. Frontend](#c-frontend-static-site) · [D. CORS](#d-cors) ·
[E. Cold starts and limitations](#e-cold-starts-and-limitations) ·
[F. Troubleshooting](#f-troubleshooting) · [Smoke test](#smoke-test)

---

## Current live deployment

CausalTwin is deployed and publicly reachable:

| Component | Public URL |
|---|---|
| Frontend (Render Static Site) | <https://causal-twin.onrender.com> |
| Backend (Render Free web service `causaltwin-api`) | <https://causaltwin-api-tpmw.onrender.com> |
| Health | <https://causaltwin-api-tpmw.onrender.com/health> |
| Optimizer actions (evidence package) | <https://causaltwin-api-tpmw.onrender.com/api/v1/optimizer/actions> |

Production configuration actually in use:

| Service | Setting |
|---|---|
| Frontend | `VITE_API_BASE_URL=https://causaltwin-api-tpmw.onrender.com` |
| Backend | `CAUSALTWIN_CORS_ORIGINS=["https://causal-twin.onrender.com"]` |
| Backend | everything else exactly as in [`render.yaml`](../render.yaml) |

The deployment smoke test passed **8/8 checks** against these URLs: health, five scenarios and 16
variables, evidence package availability, the known, robust and weighted recommendations, synthetic
telemetry generation, and the CORS preflight for the live frontend origin. The live console's header
reports **API online**. Reproduce the check (read-only, no credentials):

```bash
python scripts/smoke_test_deployment.py \
  https://causaltwin-api-tpmw.onrender.com \
  --origin https://causal-twin.onrender.com
```

If the backend has been idle it may take about a minute to wake; the script waits for that.

**The rest of this guide is reusable setup instructions.** In it, `YOUR-API`, `YOUR-FRONTEND` and
`…-xxxx.onrender.com` are placeholders for the URLs Render assigns to *your* services. For the live
deployment those are `https://causaltwin-api-tpmw.onrender.com` and `https://causal-twin.onrender.com`.

---

## A. Architecture

```
 browser ──HTTPS──▶ causaltwin-console  (Render Static Site, free, CDN, never sleeps)
    │                 frontend/dist built with VITE_API_BASE_URL baked in
    │
    └──HTTPS (CORS)──▶ causaltwin-api   (Render Free web service, 512 MB, sleeps when idle)
                        uvicorn app.main:app, 1 worker
                        serves the committed Phase 4 evidence package
                        docs/optimization_artifacts/  (read-only, loaded once, cached)
```

- **No runtime science runs at deploy time.** The optimizer endpoints read the committed Phase 4
  package. `scripts/run_optimizer.py` is never executed on Render.
- **The simulator still runs live**, so the Telemetry page generates episodes on request. These
  requests are bounded by the API limits below.
- **The API resolves `docs/optimization_artifacts`** against the repository root. That works
  because the build installs the backend in editable mode (`pip install -e backend`), so the
  package runs from the checked-out source tree.
- **Python is pinned** to 3.12.11 by the repository-root [`.python-version`](../.python-version).
  Render's default for new services is a newer Python that the pinned scientific wheels were not
  tested against.
- **Node is pinned** to major 24 by [`frontend/.node-version`](../frontend/.node-version). Vite 8
  needs Node ≥ 20.19.

### Memory budget (measured)

The service was measured with the exact Render build command, in a clean Python 3.12.11 virtual
environment, started from the repository root with the Render start command and the production
limits. The run called, in order: `/health`, actions, known COOLING_BLOCKAGE, robust
BLOCKAGE + PUMP, weighted 0.6/0.4, scenarios, and the console's telemetry request
(1 episode × 720 steps).

| | RSS |
|---|---|
| Startup and first `/health` | 151 MB |
| Peak over the whole sequence (sampled every 50 ms, incl. child processes) | **157 MB** |
| Warning threshold / Free plan limit | 430 MB / 512 MB |

That leaves about 355 MB of headroom. The largest request the limits allow (10 episodes, or
10,000 telemetry rows) stays well inside it. Measured on macOS arm64; Linux RSS can differ by a few
tens of MB.

### Request limits for the public demo

`render.yaml` lowers the API's request limits from the local defaults (200 / 2880 / 20000):

| Variable | Render value | Why |
|---|---|---|
| `CAUSALTWIN_MAX_EPISODES` | `10` | caps simulator work per request |
| `CAUSALTWIN_MAX_STEPS` | `840` | the console's default telemetry request is 720 steps |
| `CAUSALTWIN_MAX_TELEMETRY_ROWS` | `10000` | caps response size |

All four console pages work under these limits. The checks below were run against the local
Render-like process:

- **Telemetry, 720 steps** (the default): HTTP 200.
- **Telemetry, 840 steps**: HTTP 200.
- **Telemetry, more than 840 steps**: the console's step field allows up to 2880, but the API
  returns HTTP 413 and the console shows *"The request is too large for the API limits."*
- **Endpoints the console does not call:** `/api/v1/evidence/action-study` (default 30 episodes)
  and `/api/v1/simulator/compare` (default 20 × (candidates + 1) episodes). These also return
  413 at their default sizes. Call them with smaller `n_episodes`, or run the API locally.

These limits bound cost per request. **They are not authentication, rate limiting or abuse
protection,** and neither is CORS (see [D](#d-cors)). Anyone with the API URL can call it. The API
holds no secrets or user data, and a Free service cannot run up charges.

---

## B. Backend (Blueprint)

The Blueprint ([spec](https://render.com/docs/blueprint-spec)) defines a single service:

```yaml
services:
  - type: web
    name: causaltwin-api
    runtime: python
    plan: free
    branch: main
    buildCommand: pip install -r backend/requirements.txt && pip install -e backend --no-deps
    startCommand: cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1
    healthCheckPath: /health
    envVars: # CAUSALTWIN_ENVIRONMENT=production, LOG_LEVEL=INFO, LOG_JSON=true,
             # OPTIMIZATION_PACKAGE_DIR=docs/optimization_artifacts, MAX_EPISODES=10,
             # MAX_STEPS=840, MAX_TELEMETRY_ROWS=10000
```

**About the commands**

- The build installs pinned runtime dependencies from `backend/requirements.txt`. It then installs
  the backend itself as editable with `--no-deps`, so nothing unpinned is pulled in. The optional
  `discovery` extra (Phase 2 PC/PCMCI) is not installed, and the API does not need it.
- The start command binds `0.0.0.0` on the `$PORT` Render provides (default 10000). It runs one
  worker so the 512 MB budget holds a single copy of the process.
- `/health` is the health check: a zero-downtime deploy only switches traffic once it returns 200.

**Dashboard steps**

1. Push this repository (with `render.yaml`) to GitHub. It already is: `arnavgupta2004/Casual-Twin`.
2. In the Render Dashboard, open **New → Blueprint**.
3. Connect your GitHub account if asked, and select the `Casual-Twin` repository.
4. Give the Blueprint a name (e.g. `causaltwin`) and choose branch **`main`**. Leave the Blueprint
   path as `render.yaml`.
5. Review the resources Render lists. There must be exactly one: web service `causaltwin-api`,
   plan **Free**. If anything else appears, or any paid plan is shown, stop.
6. Apply / deploy the Blueprint. Render clones the repo, runs the build command with Python
   3.12.11, then runs the start command.
7. Open the `causaltwin-api` service and watch **Logs**. A good start ends with
   `Uvicorn running on http://0.0.0.0:10000` and `GET /health ... 200`.
8. Copy the service URL from the top of the service page, e.g. `https://causaltwin-api-xxxx.onrender.com`.
   Render may add a suffix if the name is taken.
9. Open `<API URL>/health` in a browser: expect `{"status":"ok",...}`. Then open
   `<API URL>/api/v1/optimizer/actions` and check `"evidence_package_available": true`.
10. From your machine, run the smoke test (no credentials needed):
    `python scripts/smoke_test_deployment.py https://YOUR-API.onrender.com`

Do not add a `PYTHON_VERSION` environment variable unless you mean to override `.python-version`,
because the variable takes precedence. CORS is configured after the frontend exists
([D](#d-cors)).

---

## C. Frontend (Static Site)

Static sites are free on Render and do not sleep. They are served from Render's CDN over HTTPS.
The console uses hash routing (`/#/console`), so no rewrite rules are needed.

| Setting | Value |
|---|---|
| Type | **Static Site** (New → Static Site) |
| Repository / branch | `Casual-Twin` / `main` |
| Name | e.g. `causaltwin-console` |
| Root Directory | `frontend` |
| Build Command | `npm ci && npm run build` |
| Publish Directory | `dist` (relative to the root directory, i.e. `frontend/dist`) |
| Environment variable | `VITE_API_BASE_URL` = the backend URL, **HTTPS, no trailing slash**, e.g. `https://causaltwin-api-xxxx.onrender.com` |

`VITE_API_BASE_URL` is read at **build time** and baked into the JavaScript bundle. Changing it
does nothing until the site is rebuilt. If it is unset, the bundle points at
`http://localhost:8000`, and the deployed console cannot reach the API.

### Exact order of operations

The two services each need the other's URL, so the order matters:

1. Deploy the backend (Blueprint, section B).
2. Get the backend URL (`https://causaltwin-api-xxxx.onrender.com`).
3. Create the Static Site with the settings above.
4. Set `VITE_API_BASE_URL` to the backend URL on the Static Site (Environment tab, or while
   creating it).
5. Redeploy the Static Site (**Manual Deploy → Deploy latest commit**, or **Clear build cache &
   deploy**) so the bundle is rebuilt with that URL.
6. Get the frontend URL (`https://causaltwin-console-xxxx.onrender.com`).
7. Set `CAUSALTWIN_CORS_ORIGINS` on the backend to include the frontend URL (section D).
8. Redeploy the backend (saving the variable with **Save, rebuild, and deploy** does this).

Then run the smoke test with the CORS check:

```bash
python scripts/smoke_test_deployment.py https://YOUR-API.onrender.com --origin https://YOUR-FRONTEND.onrender.com
```

Finally, open the frontend URL and confirm that the header shows **API online** and **Evidence
package loaded**, and that the Decision Console returns a recommendation.

---

## D. CORS

The backend only lets browsers on the listed origins call it. The value is a **JSON array of
exact origins**: scheme + host (+ port), with no path and no trailing slash.

On the `causaltwin-api` service, go to **Environment → Add Environment Variable**:

```
Key:   CAUSALTWIN_CORS_ORIGINS
Value: ["https://causaltwin-console-xxxx.onrender.com","http://localhost:5173"]
```

- Use your real frontend URL. Keep `http://localhost:5173` only if you want a local console to talk
  to the deployed API.
- It is deliberately **not** in `render.yaml`. The frontend URL is not known until the Static Site
  exists, and hard-coding a guessed URL would break silently.
- If unset, the backend allows only `http://localhost:5173` and `http://localhost:3000`, so the
  deployed console is blocked. That is the intended safe default.
- Do not use `["*"]`. Credentials are not enabled (`allow_credentials` is off), and the console
  does not send cookies or auth headers.
- If you add a custom domain to the Static Site, add that origin too.

**CORS is a browser policy, not security for the API.** It stops other websites' JavaScript from
reading API responses in a visitor's browser. It does not stop `curl`, scripts, or any non-browser
client.

---

## E. Cold starts and limitations

- **Spin-down.** A Free web service spins down after **15 minutes** without inbound traffic.
- **Wake-up.** The next request wakes it, which takes **about a minute**. During that time the
  console shows the API as unreachable or loading, and the first request may time out. Reload
  after a minute. The smoke test waits through this automatically, with bounded retries.
- **The static site never sleeps.** The console's page loads instantly; only API calls wait.
- **Ephemeral filesystem.** Anything the service writes at runtime is lost on restart or redeploy.
  CausalTwin only reads the committed evidence package and writes nothing that needs to persist.
- **Restarts.** Free instances can be restarted by Render at any time. Each restart costs a cold
  start, and the package is reloaded on the first optimizer request.
- **Quota.** Free instance hours are shared across a workspace (750 hours per month). One
  always-sleeping demo service stays well inside that. Static-site bandwidth and build minutes also
  count against the workspace's free allowances.
- **One instance, 0.1 CPU.** Free services do not scale, and simulator requests are slower than on
  a laptop. The request limits keep them short.
- **Demo only.** The recommendations come from a simulated cooling loop and its committed evidence
  package. Nothing here should drive a real plant.

---

## F. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Build fails at `pip install -r backend/requirements.txt` with no matching wheel or a compile error | Python version not pinned, so a newer Python was used | Check the build log's first lines say Python 3.12.11. `.python-version` must be at the **repository root** and the service's Root Directory must be empty. Remove any `PYTHON_VERSION` env var that overrides it. |
| `ModuleNotFoundError: No module named 'app'` or `'causaltwin'` | Start command not run from `backend/`, or the editable install step missing | The start command must begin with `cd backend &&`. The build command must include `pip install -e backend --no-deps`. |
| `ModuleNotFoundError` for a third-party package | A dependency is missing from `backend/requirements.txt` | Add the pinned package to `requirements.txt` and redeploy. Don't drop `--no-deps`. |
| `/api/v1/optimizer/*` returns **503** `optimizer_unavailable`; `actions` shows `evidence_package_available: false` | Evidence package not found | `CAUSALTWIN_OPTIMIZATION_PACKAGE_DIR` must be `docs/optimization_artifacts` (relative to the repo root). The files must be committed. The backend must be installed editable (not as a wheel). |
| Console header shows the API unreachable; the browser console says *blocked by CORS policy* | Frontend origin not in `CAUSALTWIN_CORS_ORIGINS` | Set the JSON array ([D](#d-cors)) to the exact frontend URL (https, no trailing slash) and redeploy the backend. `smoke_test_deployment.py --origin ...` reports this. |
| Browser requests go to `http://localhost:8000` | `VITE_API_BASE_URL` not set at build time | Set it on the Static Site and **rebuild** (Manual Deploy). A runtime change has no effect. |
| Mixed-content errors | `VITE_API_BASE_URL` uses `http://` | Use the backend's `https://` URL. |
| First request after a while hangs or times out | Cold start (service slept) | Wait about a minute and retry. This is expected on the Free plan ([E](#e-cold-starts-and-limitations)). |
| Telemetry shows *"The request is too large for the API limits"* | More than 840 steps requested | Use ≤ 840 steps (the default is 720), or raise `CAUSALTWIN_MAX_STEPS` with the memory budget in mind. |
| Service restarts with *Out of memory* / exit 137 | Limits raised too far, or more workers | Keep `--workers 1` and the limits in `render.yaml`. Measured peak is about 157 MB. |
| Deploy fails with *No open ports detected* / health check timeout | App not bound to `0.0.0.0:$PORT` | Use the exact start command (`--host 0.0.0.0 --port $PORT`). Don't hard-code a port. Render's default `PORT` is 10000. |
| Static site build fails on `npm ci` | Lockfile out of sync, or Node too old | Commit `frontend/package-lock.json` after `npm install`. `frontend/.node-version` pins Node 24 (Vite 8 needs ≥ 20.19). |

---

## Smoke test

[`scripts/smoke_test_deployment.py`](../scripts/smoke_test_deployment.py) uses only the Python
standard library and sends no credentials. It checks:

- `/health`, scenarios, and actions (evidence package loaded);
- the **known** COOLING_BLOCKAGE decision: CONDITIONAL_RECOMMENDATION of CLEAN_EXCHANGER, a
  non-empty reasoning trace, and both coolant commands REJECTED_HARMFUL;
- the **robust** BLOCKAGE + PUMP decision from the committed package;
- the **weighted** 0.6 / 0.4 decision, with the probabilities and source echoed back;
- the console's 720-step telemetry request;
- with `--origin`, a CORS preflight and response headers for the frontend.

The first call allows for a cold start: four attempts with a 75 s timeout each, with 10 / 20 / 30 s
pauses between them. The script exits non-zero on the first failure.

```bash
python scripts/smoke_test_deployment.py http://localhost:8000            # local API
python scripts/smoke_test_deployment.py https://YOUR-API.onrender.com \
    --origin https://YOUR-FRONTEND.onrender.com                         # your own deployment
python scripts/smoke_test_deployment.py https://causaltwin-api-tpmw.onrender.com \
    --origin https://causal-twin.onrender.com                            # the live deployment
```

Result against the API started locally exactly as Render would (clean venv, repository root,
production limits), before deployment:

```
PASS  GET  /health  CausalTwin API v0.1.0
PASS  GET  /api/v1/simulator/scenarios  5 scenarios, 16 variables
PASS  GET  /api/v1/optimizer/actions  package loaded for 5 scenarios
PASS  POST /api/v1/optimizer/recommend known  CONDITIONAL_RECOMMENDATION CLEAN_EXCHANGER, decision LB +0.3851, coolant actions rejected, package run 20261205T072859Z
PASS  POST /api/v1/optimizer/recommend robust  CONDITIONAL_RECOMMENDATION CLEAN_EXCHANGER, worst case PUMP_DEGRADATION LB +0.0025
PASS  POST /api/v1/optimizer/recommend weighted  CONDITIONAL_RECOMMENDATION CLEAN_EXCHANGER, expected LB +0.2321
PASS  POST /api/v1/simulator/generate (console telemetry)  720 rows (console default request)
PASS  CORS for frontend origin  https://causaltwin-console.example.test allowed
All 8 checks passed.
```

Against the live deployment (`https://causaltwin-api-tpmw.onrender.com`, origin `https://causal-twin.onrender.com`) the same 8 checks pass, with the
same decisions, bounds and evidence-package run id (`20261205T072859Z`).
