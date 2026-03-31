#!/usr/bin/env python3
"""
query-router-integration.py — operational control-plane prototype

Chains:
  query -> domain route -> skill retrieval -> execute/delegate recommendation

Usage:
  python3 tools/query-router-integration.py "monitor router latency and stats"
  python3 tools/query-router-integration.py --json "verify skill index freshness and sync it"
  python3 tools/query-router-integration.py --benchmark
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

from message_router_v3_base import DomainAugmentedRouter

BASE_DIR = Path(__file__).resolve().parent
SKILL_INDEX_PATH = BASE_DIR / "skill-index.py"

ROUTE_AGENT_MAP = {
    "dev_request": "tachikoma",
    "ops_request": "orion",
    "infrastructure_health": "orion",
    "security_alert": "aegis",
    "experiment_request": "proto",
    "research_query": "specter",
    "monitoring": "orion",
    "agent_communication": "tachikoma",
    "unknown": "tachikoma",
}

ROUTE_HINTS = {
    "monitoring": ["monitor", "monitoring", "metrics", "latency", "health", "stats", "dashboard", "alert"],
    "security_alert": ["security", "firewall", "vulnerability", "tls", "ssl", "auth", "harden"],
    "dev_request": ["code", "script", "api", "test", "debug", "feature", "implementation", "sync"],
    "ops_request": ["deploy", "restart", "install", "configure", "backup", "restore", "runbook", "service"],
    "research_query": ["research", "compare", "explain", "how", "architecture", "tradeoff", "guide", "documentation"],
    "experiment_request": ["experiment", "benchmark", "prototype", "poc", "evaluate", "validation", "sandbox", "context"],
    "infrastructure_health": ["cpu", "memory", "disk", "temperature", "network", "latency", "status", "capacity"],
    "agent_communication": ["route", "router", "message", "bus", "dispatch", "mesh", "agent"],
}

TOOL_HINTS = {
    "message-router-v3-api.py": "router api http starlette uvicorn service endpoint json route",
    "message_router_v3_base.py": "router routing classifier embeddings scoring route logic architecture explain how works design tradeoffs domain augmented",
    "test-router-v3.sh": "router test suite health curl benchmark validation",
    "router-monitor.sh": "monitor router latency stats health alert spot check",
    "skill-index.py": "skill index stale freshness sync rebuild embeddings tool lookup semantic",
    "skill-index-light.py": "skill index tf-idf fallback local search tool lookup",
    "skill-index-builder.py": "skill index builder embeddings generation catalog index",
    "session-guard.sh": "context window saturation heavy task delegate threshold context guard",
    "router-v3-benchmark.py": "benchmark router accuracy evaluation latency scoring",
    "conversation-router-benchmark.py": "benchmark conversation router evaluation accuracy",
    "message-router-v3-RUNBOOK.md": "runbook start stop restart test service operations",
}

TOOL_ROUTE_OVERRIDES = {
    "message-router-v3-api.py": "dev_request",
    "message_router_v3_base.py": "dev_request",
    "test-router-v3.sh": "dev_request",
    "router-monitor.sh": "monitoring",
    "skill-index.py": "dev_request",
    "skill-index-light.py": "dev_request",
    "skill-index-builder.py": "dev_request",
    "session-guard.sh": "experiment_request",
    "router-v3-benchmark.py": "experiment_request",
    "conversation-router-benchmark.py": "experiment_request",
}

TOOLISH_TOKENS = {
    "script", "tool", "api", "run", "test", "suite", "sync", "freshness", "benchmark", "monitor",
    "router", "index", "guard", "service", "latency", "stats", "check", "verify",
}

RESEARCH_TOKENS = {
    "research", "compare", "explain", "architecture", "tradeoff", "study", "documentation", "guide",
    "why", "how", "analyse", "analyze",
}

HEAVY_TOKENS = {
    "research", "compare", "explain", "tradeoff", "study", "synthese", "synthesis", "analyse", "analyze",
}

BENCHMARK_CASES = [
    {
        "query": "router v3 api",
        "expected_route": "dev_request",
        "expected_tool": "message-router-v3-api.py",
        "expected_action": "execute_local",
    },
    {
        "query": "run router v3 test suite",
        "expected_route": "dev_request",
        "expected_tool": "test-router-v3.sh",
        "expected_action": "execute_local",
    },
    {
        "query": "monitor router latency and stats",
        "expected_route": "monitoring",
        "expected_tool": "router-monitor.sh",
        "expected_action": "execute_local",
    },
    {
        "query": "verify skill index freshness and sync it",
        "expected_route": "dev_request",
        "expected_tool": "skill-index.py",
        "expected_action": "execute_local",
    },
    {
        "query": "check context saturation before heavy task",
        "expected_route": "experiment_request",
        "expected_tool": "session-guard.sh",
        "expected_action": "execute_local",
    },
    {
        "query": "research how the router works",
        "expected_route": "research_query",
        "expected_tool": "message_router_v3_base.py",
        "expected_action": "delegate_hermes",
    },
    {
        "query": "benchmark the router accuracy",
        "expected_route": "experiment_request",
        "expected_tool": ["router-v3-benchmark.py", "conversation-router-benchmark.py"],
        "expected_action": "execute_local",
    },
    {
        "query": "compare router approaches and explain tradeoffs",
        "expected_route": "research_query",
        "expected_tool": ["message_router_v3_base.py", "router-v3-benchmark.py", "conversation-router-benchmark.py"],
        "expected_action": "delegate_hermes",
    },
]


def tokenize(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-zA-Z0-9_-]+", text.lower())
        if len(token) > 1
    }


def clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def load_skill_index_module():
    spec = importlib.util.spec_from_file_location("skill_index_mod", SKILL_INDEX_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load {SKILL_INDEX_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class IntegratedQueryRouter:
    def __init__(self) -> None:
        self.skill_index = load_skill_index_module()
        self.router = DomainAugmentedRouter()
        self.route_fallback_router = DomainAugmentedRouter()
        self._index: dict[str, Any] | None = None

    def load_index(self) -> dict[str, Any]:
        if self._index is None:
            self._index = self.skill_index.load_index(auto_update=True)
        return self._index

    def route_query(self, query: str) -> dict[str, Any]:
        started = time.time()
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                result = self.router.route(query)
            return {
                "route": result.route,
                "confidence": round(float(result.confidence), 4),
                "method": result.method,
                "latency_ms": round((time.time() - started) * 1000, 2),
                "fallback_used": False,
            }
        except Exception as exc:
            normalized = self.route_fallback_router.normalize_french(query)
            action_route = self.route_fallback_router.detect_action_verb(query)
            keyword_route = self.route_fallback_router.keyword_check(normalized)

            if action_route:
                route = action_route
                confidence = 0.62
                method = "action_fallback"
            elif keyword_route:
                route = keyword_route[0]
                confidence = round(float(keyword_route[1]), 4)
                method = "keyword_fallback"
            else:
                q_tokens = tokenize(query)
                scored = []
                for route_name, hints in ROUTE_HINTS.items():
                    overlap = len(q_tokens & set(hints))
                    scored.append((overlap, route_name))
                scored.sort(reverse=True)
                overlap, route = scored[0] if scored else (0, "unknown")
                confidence = round(min(0.45 + overlap * 0.08, 0.6), 4)
                method = "lexical_fallback"

            return {
                "route": route,
                "confidence": confidence,
                "method": method,
                "latency_ms": round((time.time() - started) * 1000, 2),
                "fallback_used": True,
                "error": str(exc),
            }

    def skill_text(self, skill: dict[str, Any]) -> str:
        name = skill.get("name", "")
        description = skill.get("description", "")
        hints = TOOL_HINTS.get(name, "")
        return clean_text(f"{name} {name.replace('-', ' ').replace('_', ' ')} {description} {hints}")

    def lexical_score(self, query: str, skill: dict[str, Any]) -> float:
        q_tokens = tokenize(query)
        if not q_tokens:
            return 0.0
        skill_text = self.skill_text(skill)
        c_tokens = tokenize(skill_text)
        if not c_tokens:
            return 0.0

        overlap = len(q_tokens & c_tokens) / len(q_tokens)
        phrase_bonus = 0.0
        query_clean = clean_text(query)
        for token in sorted(q_tokens, key=len, reverse=True):
            if len(token) >= 4 and token in skill_text:
                phrase_bonus += 0.03
        if query_clean in skill_text:
            phrase_bonus += 0.1
        return min(overlap + phrase_bonus, 1.0)

    def infer_tool_route(self, skill: dict[str, Any]) -> tuple[str, dict[str, float]]:
        name = skill.get("name", "")
        if name in TOOL_ROUTE_OVERRIDES:
            override = TOOL_ROUTE_OVERRIDES[name]
            return override, {override: 1.0}

        text_tokens = tokenize(self.skill_text(skill))
        scores: dict[str, float] = {}
        for route, hints in ROUTE_HINTS.items():
            hint_set = set(hints)
            overlap = len(text_tokens & hint_set)
            score = overlap / max(len(hint_set), 1)
            if name.endswith(".sh") and route in {"ops_request", "monitoring", "experiment_request"}:
                score += 0.03
            if name.endswith(".py") and route in {"dev_request", "research_query", "experiment_request"}:
                score += 0.02
            scores[route] = round(min(score, 1.0), 4)

        best_route = max(scores, key=scores.get) if scores else "unknown"
        return best_route, scores

    def extension_bonus(self, name: str, route: str) -> float:
        if name.endswith(".sh") and route in {"ops_request", "monitoring", "experiment_request"}:
            return 0.1
        if name.endswith(".py") and route in {"dev_request", "research_query", "experiment_request"}:
            return 0.08
        return 0.0

    def build_retrieval_query(self, query: str, route: str) -> str:
        return query.strip()

    def retrieve_tools(self, query: str, route: str, top_k: int = 5) -> list[dict[str, Any]]:
        index = self.load_index()
        retrieval_query = self.build_retrieval_query(query, route)
        query_embedding = self.skill_index.get_embedding(retrieval_query)

        candidates = []
        for skill in index.get("skills", []):
            name = skill.get("name", "")
            inferred_route, route_scores = self.infer_tool_route(skill)
            route_fit = route_scores.get(route, 0.0)
            lexical = self.lexical_score(query, skill)
            ext_bonus = self.extension_bonus(name, route)
            semantic = 0.0

            emb = skill.get("embedding")
            if query_embedding is not None and emb:
                semantic = max(0.0, float(self.skill_index.cosine_similarity(query_embedding, emb)))

            if query_embedding is not None:
                final = semantic * 0.50 + lexical * 0.30 + route_fit * 0.15 + ext_bonus * 0.05
            else:
                final = lexical * 0.62 + route_fit * 0.28 + ext_bonus * 0.10

            candidates.append({
                "name": name,
                "description": skill.get("description", ""),
                "score": round(final, 4),
                "semantic": round(semantic, 4),
                "lexical": round(lexical, 4),
                "route_fit": round(route_fit, 4),
                "inferred_route": inferred_route,
                "path": skill.get("path", ""),
            })

        candidates.sort(key=lambda x: x["score"], reverse=True)
        return candidates[:top_k]

    def is_toolish_query(self, query: str) -> bool:
        q_tokens = tokenize(query)
        return bool(q_tokens & TOOLISH_TOKENS)

    def resolve_route(self, query: str, route_info: dict[str, Any], tools: list[dict[str, Any]]) -> tuple[str, list[str]]:
        base_route = route_info["route"]
        notes: list[str] = []
        q_tokens = tokenize(query)

        if {"skill", "index"}.issubset(q_tokens):
            notes.append("route adjusted to dev_request from explicit skill-index intent")
            return "dev_request", notes

        if "context" in q_tokens and ({"saturation", "heavy"} & q_tokens):
            notes.append("route adjusted to experiment_request from context-window guard intent")
            return "experiment_request", notes

        if q_tokens & RESEARCH_TOKENS and route_info.get("confidence", 0.0) < 0.7 and base_route != "research_query":
            notes.append("route adjusted to research_query from research/explanation phrasing")
            return "research_query", notes

        if not tools:
            return base_route, notes

        top = tools[0]
        top_route = top.get("inferred_route", base_route)
        top_score = top.get("score", 0.0)
        base_conf = route_info.get("confidence", 0.0)

        if top_route != base_route and self.is_toolish_query(query):
            if top_score >= 0.52 and (base_conf < 0.62 or top.get("route_fit", 0.0) >= 0.2 or top.get("lexical", 0.0) >= 0.55):
                notes.append(f"route adjusted from {base_route} to {top_route} using top tool candidate {top['name']}")
                return top_route, notes

        return base_route, notes

    def decide_action(self, query: str, route: str, tools: list[dict[str, Any]]) -> tuple[str, str]:
        q_tokens = tokenize(query)
        top = tools[0] if tools else None
        top_score = top.get("score", 0.0) if top else 0.0

        if route == "research_query" or q_tokens & RESEARCH_TOKENS:
            return "delegate_hermes", "research-style request or explanation task"

        if route == "experiment_request" and q_tokens & HEAVY_TOKENS and top_score < 0.68:
            return "delegate_hermes", "heavy experiment/research phrasing without a strong exact tool match"

        if top and top_score >= 0.52:
            return "execute_local", f"strong local tool candidate: {top['name']}"

        if top and top_score >= 0.44:
            return "clarify", f"tool candidates are plausible but ambiguous; top is {top['name']}"

        return "clarify", "no confident local tool candidate"

    def plan(self, query: str, top_k: int = 5) -> dict[str, Any]:
        started = time.time()
        route_info = self.route_query(query)
        tools = self.retrieve_tools(query, route_info["route"], top_k=top_k)
        resolved_route, notes = self.resolve_route(query, route_info, tools)

        if resolved_route != route_info["route"]:
            tools = self.retrieve_tools(query, resolved_route, top_k=top_k)

        action, reason = self.decide_action(query, resolved_route, tools)

        return {
            "query": query,
            "route": {
                "base": route_info["route"],
                "resolved": resolved_route,
                "confidence": route_info.get("confidence"),
                "method": route_info.get("method"),
                "fallback_used": route_info.get("fallback_used", False),
                "notes": notes,
            },
            "agent": ROUTE_AGENT_MAP.get(resolved_route, "tachikoma"),
            "action": {
                "type": action,
                "reason": reason,
            },
            "tool_candidates": tools,
            "latency_ms": round((time.time() - started) * 1000, 2),
        }


def run_benchmark(router: IntegratedQueryRouter) -> dict[str, Any]:
    results = []
    route_ok = 0
    tool_ok = 0
    action_ok = 0
    full_ok = 0

    for case in BENCHMARK_CASES:
        plan = router.plan(case["query"], top_k=5)
        top_tool = plan["tool_candidates"][0]["name"] if plan["tool_candidates"] else None
        top3_tools = [candidate["name"] for candidate in plan["tool_candidates"][:3]]
        resolved_route = plan["route"]["resolved"]
        action = plan["action"]["type"]

        route_match = resolved_route == case["expected_route"]
        expected_tool = case["expected_tool"]
        if isinstance(expected_tool, list):
            tool_match = any(tool in top3_tools for tool in expected_tool)
        else:
            tool_match = top_tool == expected_tool or expected_tool in top3_tools
        action_match = action == case["expected_action"]
        full_match = route_match and tool_match and action_match

        route_ok += int(route_match)
        tool_ok += int(tool_match)
        action_ok += int(action_match)
        full_ok += int(full_match)

        results.append({
            "query": case["query"],
            "expected_route": case["expected_route"],
            "got_route": resolved_route,
            "expected_tool": case["expected_tool"],
            "got_tool": top_tool,
            "top3_tools": top3_tools,
            "expected_action": case["expected_action"],
            "got_action": action,
            "route_ok": route_match,
            "tool_ok": tool_match,
            "action_ok": action_match,
            "full_ok": full_match,
            "latency_ms": plan["latency_ms"],
        })

    total = len(BENCHMARK_CASES)
    summary = {
        "total": total,
        "route_accuracy": round(route_ok / total * 100, 1),
        "tool_accuracy": round(tool_ok / total * 100, 1),
        "action_accuracy": round(action_ok / total * 100, 1),
        "full_match_accuracy": round(full_ok / total * 100, 1),
        "results": results,
    }
    return summary


def print_human(plan: dict[str, Any]) -> None:
    print(f"Query: {plan['query']}")
    print(f"Route: {plan['route']['resolved']} (base={plan['route']['base']}, conf={plan['route']['confidence']}, method={plan['route']['method']})")
    print(f"Agent: {plan['agent']}")
    print(f"Action: {plan['action']['type']} — {plan['action']['reason']}")
    if plan["route"]["notes"]:
        for note in plan["route"]["notes"]:
            print(f"Note: {note}")
    print("Top tools:")
    for candidate in plan["tool_candidates"]:
        print(
            f"- {candidate['name']} | score={candidate['score']:.4f} | "
            f"sem={candidate['semantic']:.4f} lex={candidate['lexical']:.4f} "
            f"route_fit={candidate['route_fit']:.4f} | inferred_route={candidate['inferred_route']}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Query Router Integration prototype")
    parser.add_argument("query", nargs="*", help="query to route")
    parser.add_argument("--json", action="store_true", dest="as_json", help="print JSON output")
    parser.add_argument("--benchmark", action="store_true", help="run built-in benchmark")
    parser.add_argument("--top-k", type=int, default=5, help="number of tool candidates to return")
    args = parser.parse_args()

    router = IntegratedQueryRouter()

    if args.benchmark:
        summary = run_benchmark(router)
        if args.as_json:
            print(json.dumps(summary, indent=2, ensure_ascii=False))
        else:
            print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 0 if summary["full_match_accuracy"] >= 75.0 else 1

    if not args.query:
        parser.error("query required unless --benchmark is used")

    query = " ".join(args.query)
    plan = router.plan(query, top_k=args.top_k)
    if args.as_json:
        print(json.dumps(plan, indent=2, ensure_ascii=False))
    else:
        print_human(plan)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
