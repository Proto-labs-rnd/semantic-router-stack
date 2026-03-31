#!/usr/bin/env python3
"""
Local Control Plane Pilot

Thin E2E wrapper around the existing local control-plane bricks:
- query-router-integration.py (planner)
- message-router-v3 API (monitorable route service)
- mesh_status_mcp.py (optional observation layer)

Usage:
  python3 tools/local-control-plane-pilot.py --json
  python3 tools/local-control-plane-pilot.py --json --query "verify skill index freshness and sync it"
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from statistics import mean

TOOLS_DIR = Path(__file__).resolve().parent
WORKSPACE_DIR = TOOLS_DIR.parent
ROUTER_URL = "http://127.0.0.1:8905"

DEFAULT_QUERIES = [
    "verify skill index freshness and sync it",
    "check context saturation before heavy task",
    "lint tool metadata and find dead refs",
    "research how the router works",
]

SAFE_EXEC_DISPATCH = {
    "skill-index.py": ["python3", "tools/skill-index.py", "--status"],
    "session-guard.sh": ["bash", "tools/session-guard.sh", "12000", "128000"],
    "tool-metadata-linter.sh": ["bash", "tools/tool-metadata-linter.sh", "--json"],
}


def load_module(path: Path, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load module from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def http_json(method: str, url: str, payload: dict | None = None, timeout: int = 10) -> dict:
    data = None
    headers = {"Content-Type": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode()
        return json.loads(body) if body else {}


def get_router_health() -> dict:
    try:
        return {"ok": True, "data": http_json("GET", f"{ROUTER_URL}/health")}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def get_router_stats() -> dict:
    try:
        return {"ok": True, "data": http_json("GET", f"{ROUTER_URL}/stats")}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def route_via_http(query: str) -> dict:
    try:
        t0 = time.time()
        data = http_json("POST", f"{ROUTER_URL}/route", {"query": query})
        observed_ms = round((time.time() - t0) * 1000, 2)
        return {"ok": True, "data": data, "observed_latency_ms": observed_ms}
    except urllib.error.HTTPError as e:
        return {"ok": False, "error": f"HTTP {e.code}: {e.reason}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def run_safe_local(tool_name: str) -> dict:
    command = SAFE_EXEC_DISPATCH.get(tool_name)
    if not command:
        return {
            "status": "skipped",
            "reason": f"no safe dispatcher for {tool_name}",
        }

    t0 = time.time()
    proc = subprocess.run(
        command,
        cwd=WORKSPACE_DIR,
        capture_output=True,
        text=True,
        timeout=60,
    )
    elapsed_ms = round((time.time() - t0) * 1000, 2)
    combined = "\n".join(part for part in [proc.stdout.strip(), proc.stderr.strip()] if part).strip()
    return {
        "status": "executed" if proc.returncode == 0 else "failed",
        "command": " ".join(command),
        "exit_code": proc.returncode,
        "elapsed_ms": elapsed_ms,
        "output_preview": combined[:800],
    }


def get_mesh_observation(query: str) -> dict:
    try:
        mesh = load_module(TOOLS_DIR / "mesh_status_mcp.py", "mesh_status_mcp")
        routed = mesh.route_message(query)
        stats = mesh.get_router_stats()
        return {
            "ok": True,
            "route_message": routed,
            "router_stats": stats,
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a local control-plane pilot")
    parser.add_argument("query", nargs="?", help="single query to process")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    parser.add_argument("--top-k", type=int, default=5, help="top tool candidates")
    parser.add_argument("--skip-exec", action="store_true", help="do not execute safe local actions")
    args = parser.parse_args()

    planner_mod = load_module(TOOLS_DIR / "query-router-integration.py", "query_router_integration")
    planner = planner_mod.IntegratedQueryRouter()

    queries = [args.query] if args.query else list(DEFAULT_QUERIES)
    health_before = get_router_health()
    stats_before = get_router_stats()

    results = []
    for query in queries:
        plan = planner.plan(query, top_k=args.top_k)
        router_http = route_via_http(query)

        execution = {"status": "skipped", "reason": "non-local action or execution disabled"}
        top_tool = plan.get("tool_candidates", [{}])[0].get("name") if plan.get("tool_candidates") else None
        if not args.skip_exec and plan.get("action", {}).get("type") == "execute_local" and top_tool:
            execution = run_safe_local(top_tool)

        results.append({
            "query": query,
            "plan": plan,
            "router_http": router_http,
            "execution": execution,
        })

    health_after = get_router_health()
    stats_after = get_router_stats()
    mesh_observation = get_mesh_observation(queries[0]) if queries else {"ok": False, "error": "no query"}

    plan_latencies = [item["plan"]["latency_ms"] for item in results]
    router_latencies = [
        item["router_http"]["data"].get("latency_ms")
        for item in results
        if item["router_http"].get("ok") and isinstance(item["router_http"].get("data"), dict)
    ]
    action_counts = {}
    for item in results:
        action = item["plan"]["action"]["type"]
        action_counts[action] = action_counts.get(action, 0) + 1

    summary = {
        "count": len(results),
        "action_counts": action_counts,
        "avg_plan_latency_ms": round(mean(plan_latencies), 2) if plan_latencies else None,
        "avg_router_latency_ms": round(mean(router_latencies), 2) if router_latencies else None,
        "router_queries_before": stats_before.get("data", {}).get("total_queries") if stats_before.get("ok") else None,
        "router_queries_after": stats_after.get("data", {}).get("total_queries") if stats_after.get("ok") else None,
    }

    payload = {
        "pilot": "local-control-plane",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "router_health_before": health_before,
        "router_health_after": health_after,
        "router_stats_before": stats_before,
        "router_stats_after": stats_after,
        "mesh_observation": mesh_observation,
        "summary": summary,
        "results": results,
    }

    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(f"Local Control Plane Pilot — {summary['count']} queries")
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
