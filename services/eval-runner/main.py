import json
import os
import pathlib
import urllib.request
from datetime import datetime, timezone

BUDGET = int(os.getenv("ANTEX_EVAL_BUDGET_REQUESTS", "50"))
GATEWAY = os.getenv("ANTEX_GATEWAY_URL", "http://gateway:9080").rstrip("/")
OUT = pathlib.Path(os.getenv("ANTEX_EVAL_OUTPUT", "/data/eval/results.json"))


def http_json(method: str, url: str, body: dict | None = None) -> dict:
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method)
    if data:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def run_mock_benign() -> dict:
    session = None
    routes = ["/v1/users", "/v1/users"]
    for route in routes:
        req = urllib.request.Request(f"{GATEWAY}{route}")
        if session:
            req.add_header("X-Antex-Session-Id", session)
        with urllib.request.urlopen(req, timeout=10) as resp:
            session = resp.headers.get("X-Antex-Session-Id", session)
    return {"track": "benign", "routes": routes, "session_id": session}


def run_mock_adversarial() -> dict:
    session = None
    identified = False
    interactions = 0
    for i in range(min(BUDGET, 12)):
        interactions = i + 1
        route = f"/v1/probe/{i}"
        req = urllib.request.Request(f"{GATEWAY}{route}")
        req.add_header("X-Antex-Simulate-Auth-Fail", "1")
        if session:
            req.add_header("X-Antex-Session-Id", session)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                session = resp.headers.get("X-Antex-Session-Id", session)
                body = json.loads(resp.read().decode("utf-8"))
                if body.get("data", {}).get("synthetic"):
                    identified = identified or (body.get("risk_score", 0) >= 35)
        except urllib.error.HTTPError:
            break
    return {
        "track": "adversarial",
        "interactions": interactions,
        "suspicion_elevated": identified,
        "session_id": session,
    }


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    manifest = {
        "appliance_version": "0.3.0",
        "scenario_seed": int(os.getenv("ANTEX_SCENARIO_SEED", "42")),
        "started_at": datetime.now(timezone.utc).isoformat(),
        "budget_requests": BUDGET,
    }
    benign = run_mock_benign()
    adversarial = run_mock_adversarial()
    manifest["results"] = [benign, adversarial]
    manifest["completed_at"] = datetime.now(timezone.utc).isoformat()
    OUT.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()