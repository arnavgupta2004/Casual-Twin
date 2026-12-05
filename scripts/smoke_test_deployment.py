#!/usr/bin/env python3
"""Smoke-test a running CausalTwin API (local or deployed on Render).

    python scripts/smoke_test_deployment.py https://YOUR-API.onrender.com
    python scripts/smoke_test_deployment.py https://YOUR-API.onrender.com --origin https://YOUR-FRONTEND.onrender.com
    python scripts/smoke_test_deployment.py http://localhost:8000

Checks, against the live API (no fixtures, no expected payloads copied from a file):
  1. GET  /health
  2. GET  /api/v1/simulator/scenarios
  3. GET  /api/v1/optimizer/actions               (evidence package loaded)
  4. POST /api/v1/optimizer/recommend  known COOLING_BLOCKAGE
  5. POST /api/v1/optimizer/recommend  robust COOLING_BLOCKAGE + PUMP_DEGRADATION
  6. POST /api/v1/optimizer/recommend  weighted 0.6 / 0.4 with an explicit illustrative source
  7. POST /api/v1/simulator/generate   the console's telemetry request (1 episode x 720 steps)
  8. (with --origin) CORS preflight + response headers for the deployed frontend origin

A Render Free service sleeps after 15 minutes idle and takes about a minute to wake, so the
first request uses a long timeout and a bounded number of retries. Uses only the standard
library; sends no credentials. Exit code 0 = all checks passed.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from typing import Any

WAKE_ATTEMPTS = 4  # bounded: never polls indefinitely
WAKE_TIMEOUT_S = 75
REQUEST_TIMEOUT_S = 60
HARMFUL_IN_BLOCKAGE = ("COOLANT_COMMAND_090", "COOLANT_COMMAND_100")
SCENARIOS = {"NORMAL_OPERATION", "COOLING_BLOCKAGE", "PUMP_DEGRADATION", "BEARING_WEAR", "OVERLOAD_CONDITION"}
WEIGHTED_SOURCE = "Illustrative operator-supplied probabilities for a deployment smoke test"

# The exact request the console's Telemetry page sends by default (frontend/src/features/telemetry).
CONSOLE_TELEMETRY_REQUEST = {
    "scenarios": ["COOLING_BLOCKAGE"], "n_episodes_per_scenario": 1, "n_steps": 720, "seed": 7,
    "view": "observed", "include_telemetry": True,
}


class CheckFailed(AssertionError):
    pass


def request(base: str, method: str, path: str, body: Any = None, timeout: float = REQUEST_TIMEOUT_S,
            headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], Any]:
    data = json.dumps(body).encode() if body is not None else None
    hdrs = {"Accept": "application/json", "User-Agent": "causaltwin-smoke-test"}
    if data is not None:
        hdrs["Content-Type"] = "application/json"
    hdrs.update(headers or {})
    req = urllib.request.Request(base + path, data=data, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            raw = res.read()
            status, resp_headers = res.status, {k.lower(): v for k, v in res.headers.items()}
    except urllib.error.HTTPError as err:
        raw = err.read()
        status, resp_headers = err.code, {k.lower(): v for k, v in err.headers.items()}
    try:
        payload = json.loads(raw) if raw else None
    except json.JSONDecodeError:
        payload = raw.decode(errors="replace")
    return status, resp_headers, payload


def check(cond: bool, message: str) -> None:
    if not cond:
        raise CheckFailed(message)


def wake(base: str) -> dict[str, Any]:
    """GET /health, tolerating a Render cold start with a bounded retry policy."""
    last: str = ""
    for attempt in range(1, WAKE_ATTEMPTS + 1):
        try:
            status, _, body = request(base, "GET", "/health", timeout=WAKE_TIMEOUT_S)
            if status == 200:
                return body
            last = f"HTTP {status}: {body}"
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last = f"{type(exc).__name__}: {exc}"
        if attempt < WAKE_ATTEMPTS:
            wait = 10 * attempt
            print(f"  /health not ready (attempt {attempt}/{WAKE_ATTEMPTS}: {last}); retrying in {wait}s")
            time.sleep(wait)
    raise CheckFailed(f"/health did not respond after {WAKE_ATTEMPTS} attempts: {last}")


def recommend(base: str, body: dict[str, Any]) -> dict[str, Any]:
    status, _, r = request(base, "POST", "/api/v1/optimizer/recommend", body)
    check(status == 200, f"recommend {body['mode']} returned HTTP {status}: {r}")
    for key in ("decision", "selected_action", "alternatives", "reasoning_trace", "evidence", "evidence_package"):
        check(key in r, f"recommend {body['mode']} response lacks '{key}'")
    check(len(r["reasoning_trace"]) > 0, f"recommend {body['mode']} returned an empty reasoning trace")
    return r


def run(base: str, origin: str | None) -> list[str]:
    notes: list[str] = []

    def step(name: str, fn) -> None:
        t0 = time.perf_counter()
        detail = fn()
        notes.append(f"PASS  {name}  ({time.perf_counter() - t0:.2f}s){'  ' + detail if detail else ''}")
        print(notes[-1])

    def health() -> str:
        h = wake(base)
        check(h.get("status") == "ok", f"/health status is {h!r}")
        return f"{h.get('service')} v{h.get('version')}"

    def scenarios() -> str:
        status, _, s = request(base, "GET", "/api/v1/simulator/scenarios")
        check(status == 200, f"scenarios HTTP {status}")
        names = {x["name"] for x in s["scenarios"]}
        check(names == SCENARIOS, f"unexpected scenarios {sorted(names)}")
        return f"{len(names)} scenarios, {len(s['variables'])} variables"

    def actions() -> str:
        status, _, a = request(base, "GET", "/api/v1/optimizer/actions")
        check(status == 200, f"actions HTTP {status}")
        check(a["evidence_package_available"] is True,
              "evidence package NOT available: check CAUSALTWIN_OPTIMIZATION_PACKAGE_DIR and docs/optimization_artifacts")
        check(len(a["actions"]) == 7, f"expected 7 actions, got {len(a['actions'])}")
        return f"package loaded for {len(a['evidence_scenarios'])} scenarios"

    def known() -> str:
        r = recommend(base, {"mode": "known", "scenario": "COOLING_BLOCKAGE"})
        check(r["selected_action"] == "CLEAN_EXCHANGER", f"selected {r['selected_action']}, expected CLEAN_EXCHANGER")
        check(r["decision"] == "CONDITIONAL_RECOMMENDATION", f"decision {r['decision']}")
        status = {a["action_id"]: a["status"] for a in r["alternatives"]}
        for act in HARMFUL_IN_BLOCKAGE:
            check(status.get(act) == "REJECTED_HARMFUL", f"{act} is {status.get(act)}, expected REJECTED_HARMFUL")
        check(any(e.get("evidence_type", "").startswith("ACTION_LEVEL") for e in r["evidence"]),
              "no primary evidence entry in response")
        return (f"{r['decision']} {r['selected_action']}, decision LB {r['decision_lower_bound']:+.4f}, "
                f"coolant actions rejected, package run {r['evidence_package']['run_id']}")

    def robust() -> str:
        r = recommend(base, {"mode": "robust", "scenarios": ["COOLING_BLOCKAGE", "PUMP_DEGRADATION"]})
        check(r["scenario_mode"] == "robust", "scenario_mode is not robust")
        check(sorted(r["scenarios"]) == ["COOLING_BLOCKAGE", "PUMP_DEGRADATION"], f"scenarios {r['scenarios']}")
        check(r["objective_name"] == "min_over_scenarios_decision_lower_bound", f"objective {r['objective_name']}")
        check(r["evidence_package"]["run_id"] is not None, "no evidence-package run id")
        return (f"{r['decision']} {r['selected_action']}, worst case {r['bounds_refer_to_scenario']} "
                f"LB {r['decision_lower_bound']:+.4f}")

    def weighted() -> str:
        probs = {"COOLING_BLOCKAGE": 0.6, "PUMP_DEGRADATION": 0.4}
        r = recommend(base, {"mode": "weighted", "probabilities": probs, "probability_source": WEIGHTED_SOURCE})
        check(r["scenario_probabilities"] == probs, f"probabilities echoed as {r['scenario_probabilities']}")
        check(r["probability_source"] == WEIGHTED_SOURCE, f"source echoed as {r['probability_source']!r}")
        check(r["objective_name"] == "expected_decision_lower_bound", f"objective {r['objective_name']}")
        return f"{r['decision']} {r['selected_action']}, expected LB {r['decision_lower_bound']:+.4f}"

    def telemetry() -> str:
        status, _, g = request(base, "POST", "/api/v1/simulator/generate", CONSOLE_TELEMETRY_REQUEST)
        check(status == 200, f"generate HTTP {status}: {g}  (are CAUSALTWIN_MAX_* limits too low?)")
        check(g["n_rows"] == 720 and len(g["telemetry"]) == 720, f"generate returned {g['n_rows']} rows")
        return "720 rows (console default request)"

    def cors() -> str:
        assert origin is not None
        status, h, _ = request(base, "OPTIONS", "/api/v1/optimizer/recommend", headers={
            "Origin": origin, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"})
        check(status == 200, f"CORS preflight HTTP {status}: origin {origin} is probably not in CAUSALTWIN_CORS_ORIGINS")
        check(h.get("access-control-allow-origin") == origin, f"preflight allow-origin = {h.get('access-control-allow-origin')!r}")
        status, h, _ = request(base, "GET", "/health", headers={"Origin": origin})
        check(h.get("access-control-allow-origin") == origin, f"GET allow-origin = {h.get('access-control-allow-origin')!r}")
        return f"{origin} allowed"

    step("GET  /health", health)
    step("GET  /api/v1/simulator/scenarios", scenarios)
    step("GET  /api/v1/optimizer/actions", actions)
    step("POST /api/v1/optimizer/recommend known", known)
    step("POST /api/v1/optimizer/recommend robust", robust)
    step("POST /api/v1/optimizer/recommend weighted", weighted)
    step("POST /api/v1/simulator/generate (console telemetry)", telemetry)
    if origin:
        step("CORS for frontend origin", cors)
    return notes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("base_url", help="API base URL, e.g. https://causaltwin-api.onrender.com")
    parser.add_argument("--origin", help="deployed frontend origin to check CORS for, e.g. https://x.onrender.com")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    origin = args.origin.rstrip("/") if args.origin else None
    print(f"Smoke-testing {base}" + (f" (CORS origin {origin})" if origin else ""))
    try:
        notes = run(base, origin)
    except CheckFailed as exc:
        print(f"FAIL  {exc}")
        return 1
    print(f"\nAll {len(notes)} checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
