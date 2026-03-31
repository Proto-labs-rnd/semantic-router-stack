#!/usr/bin/env python3
"""Build a labeled router/planner drift corpus and score planner corrections.

This script merges observed planner-shadow events with a compact set of
hand-labeled synthetic queries so Proto can judge drift quality against a
small calibration corpus instead of eyeballing logs.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import fmean
from typing import Any


OBSERVED_LABELS: dict[str, dict[str, Any]] = {
    "lint tool metadata and find dead refs": {
        "expected_route": "dev_request",
        "label": "planner_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": True,
        "family": "dev_maintenance",
    },
    "verify skill index freshness and sync it": {
        "expected_route": "dev_request",
        "label": "planner_correct",
        "drift_mechanism": "monitoring_overgeneralization",
        "clarify_legitimate": False,
        "family": "dev_maintenance",
    },
    "check context saturation before heavy task": {
        "expected_route": "experiment_request",
        "label": "planner_correct",
        "drift_mechanism": "monitoring_overgeneralization",
        "clarify_legitimate": False,
        "family": "infra_guard",
    },
    "research how the router works": {
        "expected_route": "research_query",
        "label": "planner_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": False,
        "family": "research",
    },
    "route this message to Tachikoma": {
        "expected_route": "agent_communication",
        "label": "ambiguous",
        "drift_mechanism": "meta_routing",
        "clarify_legitimate": True,
        "family": "meta_routing",
    },
    "run router v3 test suite": {
        "expected_route": "dev_request",
        "label": "planner_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": False,
        "family": "dev_testing",
    },
    "deploy the new stack": {
        "expected_route": "ops_request",
        "label": "live_correct",
        "drift_mechanism": None,
        "clarify_legitimate": True,
        "family": "ops_deploy",
    },
    "benchmark the model performance": {
        "expected_route": "experiment_request",
        "label": "live_correct",
        "drift_mechanism": None,
        "clarify_legitimate": False,
        "family": "experiment",
    },
    "monitor router latency and stats": {
        "expected_route": "monitoring",
        "label": "planner_correct",
        "drift_mechanism": "infrastructure_health_overreach",
        "clarify_legitimate": False,
        "family": "monitoring",
    },
    "server CPU usage too high": {
        "expected_route": "infrastructure_health",
        "label": "live_correct",
        "drift_mechanism": None,
        "clarify_legitimate": True,
        "family": "infra_alert",
    },
    "compare ollama vs vllm": {
        "expected_route": "research_query",
        "label": "live_correct",
        "drift_mechanism": None,
        "clarify_legitimate": False,
        "family": "research",
    },
    "explain router architecture tradeoffs": {
        "expected_route": "research_query",
        "label": "planner_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": False,
        "family": "research",
    },
    "show which router queries planner keeps correcting": {
        "expected_route": "monitoring",
        "label": "ambiguous",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": True,
        "family": "meta_routing",
    },
    "build a dashboard for router shadow drift": {
        "expected_route": "dev_request",
        "label": "neither_correct",
        "drift_mechanism": "monitoring_overgeneralization",
        "clarify_legitimate": True,
        "family": "dev_maintenance",
    },
    "which route pairs mismatch most often": {
        "expected_route": "monitoring",
        "label": "neither_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": True,
        "family": "meta_routing",
    },
    "review the shadow log and summarize drift": {
        "expected_route": "monitoring",
        "label": "live_correct",
        "drift_mechanism": None,
        "clarify_legitimate": True,
        "family": "meta_routing",
    },
    "should this query go to specter or tachikoma": {
        "expected_route": "agent_communication",
        "label": "neither_correct",
        "drift_mechanism": "monitoring_overgeneralization",
        "clarify_legitimate": True,
        "family": "meta_routing",
    },
    "what tool should execute router tests": {
        "expected_route": "dev_request",
        "label": "neither_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": True,
        "family": "meta_routing",
    },
    "investigate high latency in router api": {
        "expected_route": "infrastructure_health",
        "label": "live_correct",
        "drift_mechanism": None,
        "clarify_legitimate": True,
        "family": "infra_alert",
    },
    "sync the skill index if it is stale": {
        "expected_route": "dev_request",
        "label": "planner_correct",
        "drift_mechanism": "monitoring_overgeneralization",
        "clarify_legitimate": False,
        "family": "dev_maintenance",
    },
    "who should handle research on router design": {
        "expected_route": "research_query",
        "label": "planner_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": False,
        "family": "research",
    },
    "plot action distribution from planner shadow": {
        "expected_route": "experiment_request",
        "label": "neither_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": True,
        "family": "experiment",
    },
}


SYNTHETIC_ROWS: list[dict[str, Any]] = [
    {
        "id": "syn-001",
        "query": "rebuild the skill index from scratch",
        "live_route": "monitoring",
        "planner_route": "dev_request",
        "match": False,
        "corrected": True,
        "live_agent": "orion",
        "planner_agent": "tachikoma",
        "action_type": "execute_local",
        "action_reason": "strong local tool candidate: skill-index.py",
        "top_tool": "skill-index.py",
        "top_tool_score": 0.81,
        "notes": ["tool signal flips maintenance work into dev_request"],
        "expected_route": "dev_request",
        "label": "planner_correct",
        "drift_mechanism": "monitoring_overgeneralization",
        "clarify_legitimate": False,
        "family": "tool_signal_monitoring_dev",
        "source": "synthetic",
    },
    {
        "id": "syn-002",
        "query": "run skill-index.py with --full-scan flag",
        "live_route": "monitoring",
        "planner_route": "dev_request",
        "match": False,
        "corrected": True,
        "live_agent": "orion",
        "planner_agent": "tachikoma",
        "action_type": "execute_local",
        "action_reason": "explicit tool invocation",
        "top_tool": "skill-index.py",
        "top_tool_score": 0.88,
        "notes": ["explicit tool mention should not stay in monitoring"],
        "expected_route": "dev_request",
        "label": "planner_correct",
        "drift_mechanism": "monitoring_overgeneralization",
        "clarify_legitimate": False,
        "family": "tool_signal_monitoring_dev",
        "source": "synthetic",
    },
    {
        "id": "syn-003",
        "query": "debug why skill-index.py is returning stale entries",
        "live_route": "monitoring",
        "planner_route": "dev_request",
        "match": False,
        "corrected": True,
        "live_agent": "orion",
        "planner_agent": "tachikoma",
        "action_type": "execute_local",
        "action_reason": "code artifact named explicitly",
        "top_tool": "skill-index.py",
        "top_tool_score": 0.77,
        "notes": ["maintenance/debug intent wins over verify/check wording"],
        "expected_route": "dev_request",
        "label": "planner_correct",
        "drift_mechanism": "monitoring_overgeneralization",
        "clarify_legitimate": False,
        "family": "tool_signal_monitoring_dev",
        "source": "synthetic",
    },
    {
        "id": "syn-004",
        "query": "run session-guard.sh to check if we're near context limit",
        "live_route": "monitoring",
        "planner_route": "experiment_request",
        "match": False,
        "corrected": True,
        "live_agent": "orion",
        "planner_agent": "proto",
        "action_type": "execute_local",
        "action_reason": "strong local tool candidate: session-guard.sh",
        "top_tool": "session-guard.sh",
        "top_tool_score": 0.86,
        "notes": ["context guard belongs to experiment workflow"],
        "expected_route": "experiment_request",
        "label": "planner_correct",
        "drift_mechanism": "monitoring_overgeneralization",
        "clarify_legitimate": False,
        "family": "tool_signal_monitoring_experiment",
        "source": "synthetic",
    },
    {
        "id": "syn-005",
        "query": "trigger a context saturation check before the next batch",
        "live_route": "monitoring",
        "planner_route": "experiment_request",
        "match": False,
        "corrected": True,
        "live_agent": "orion",
        "planner_agent": "proto",
        "action_type": "execute_local",
        "action_reason": "guardrail before heavy task",
        "top_tool": "session-guard.sh",
        "top_tool_score": 0.73,
        "notes": ["preflight guard is experimental workflow, not routine monitoring"],
        "expected_route": "experiment_request",
        "label": "planner_correct",
        "drift_mechanism": "monitoring_overgeneralization",
        "clarify_legitimate": False,
        "family": "tool_signal_monitoring_experiment",
        "source": "synthetic",
    },
    {
        "id": "syn-006",
        "query": "use session-guard to get a saturation report",
        "live_route": "monitoring",
        "planner_route": "experiment_request",
        "match": False,
        "corrected": True,
        "live_agent": "orion",
        "planner_agent": "proto",
        "action_type": "execute_local",
        "action_reason": "explicit guard tool",
        "top_tool": "session-guard.sh",
        "top_tool_score": 0.79,
        "notes": ["session guard is not a monitoring service"],
        "expected_route": "experiment_request",
        "label": "planner_correct",
        "drift_mechanism": "monitoring_overgeneralization",
        "clarify_legitimate": False,
        "family": "tool_signal_monitoring_experiment",
        "source": "synthetic",
    },
    {
        "id": "syn-007",
        "query": "execute the router v3 test suite",
        "live_route": "agent_communication",
        "planner_route": "dev_request",
        "match": False,
        "corrected": True,
        "live_agent": "tachikoma",
        "planner_agent": "tachikoma",
        "action_type": "execute_local",
        "action_reason": "strong local tool candidate: test-router-v3.sh",
        "top_tool": "test-router-v3.sh",
        "top_tool_score": 0.92,
        "notes": ["router topic should not hijack test execution"],
        "expected_route": "dev_request",
        "label": "planner_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": False,
        "family": "tool_signal_agentcomm_dev",
        "source": "synthetic",
    },
    {
        "id": "syn-008",
        "query": "run test-router-v3.sh and show me failures",
        "live_route": "agent_communication",
        "planner_route": "dev_request",
        "match": False,
        "corrected": True,
        "live_agent": "tachikoma",
        "planner_agent": "tachikoma",
        "action_type": "execute_local",
        "action_reason": "explicit test tool invocation",
        "top_tool": "test-router-v3.sh",
        "top_tool_score": 0.95,
        "notes": ["direct tool mention should map to dev_request"],
        "expected_route": "dev_request",
        "label": "planner_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": False,
        "family": "tool_signal_agentcomm_dev",
        "source": "synthetic",
    },
    {
        "id": "syn-009",
        "query": "kick off the full router regression tests",
        "live_route": "agent_communication",
        "planner_route": "dev_request",
        "match": False,
        "corrected": True,
        "live_agent": "tachikoma",
        "planner_agent": "tachikoma",
        "action_type": "execute_local",
        "action_reason": "test intent dominates router keyword",
        "top_tool": "test-router-v3.sh",
        "top_tool_score": 0.84,
        "notes": ["testing should not be treated as agent chat"],
        "expected_route": "dev_request",
        "label": "planner_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": False,
        "family": "tool_signal_agentcomm_dev",
        "source": "synthetic",
    },
    {
        "id": "syn-010",
        "query": "what are the tradeoffs between round-robin and score-based routing",
        "live_route": "agent_communication",
        "planner_route": "research_query",
        "match": False,
        "corrected": True,
        "live_agent": "tachikoma",
        "planner_agent": "specter",
        "action_type": "delegate_hermes",
        "action_reason": "research-style comparison",
        "top_tool": "message_router_v3_base.py",
        "top_tool_score": 0.51,
        "notes": ["explain/tradeoff phrasing should land in research"],
        "expected_route": "research_query",
        "label": "planner_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": False,
        "family": "semantic_agentcomm_research",
        "source": "synthetic",
    },
    {
        "id": "syn-011",
        "query": "explain how the planner shadow mode decides to correct a route",
        "live_route": "agent_communication",
        "planner_route": "research_query",
        "match": False,
        "corrected": True,
        "live_agent": "tachikoma",
        "planner_agent": "specter",
        "action_type": "delegate_hermes",
        "action_reason": "research/explanation task",
        "top_tool": "message_router_v3_base.py",
        "top_tool_score": 0.56,
        "notes": ["meta explanation still belongs to research"],
        "expected_route": "research_query",
        "label": "planner_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": False,
        "family": "semantic_agentcomm_research",
        "source": "synthetic",
    },
    {
        "id": "syn-012",
        "query": "research message routing architectures used in multi-agent systems",
        "live_route": "agent_communication",
        "planner_route": "research_query",
        "match": False,
        "corrected": True,
        "live_agent": "tachikoma",
        "planner_agent": "specter",
        "action_type": "delegate_hermes",
        "action_reason": "research phrasing explicit",
        "top_tool": "message_router_v3_base.py",
        "top_tool_score": 0.48,
        "notes": ["research verb should override router topic bias"],
        "expected_route": "research_query",
        "label": "planner_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": False,
        "family": "semantic_agentcomm_research",
        "source": "synthetic",
    },
    {
        "id": "syn-013",
        "query": "who should handle the research on router failover strategies",
        "live_route": "agent_communication",
        "planner_route": "research_query",
        "match": False,
        "corrected": True,
        "live_agent": "tachikoma",
        "planner_agent": "specter",
        "action_type": "delegate_hermes",
        "action_reason": "research request wrapped as delegation",
        "top_tool": "message_router_v3_base.py",
        "top_tool_score": 0.44,
        "notes": ["who should handle research still points to research_query"],
        "expected_route": "research_query",
        "label": "planner_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": False,
        "family": "semantic_agentcomm_research_delegation",
        "source": "synthetic",
    },
    {
        "id": "syn-014",
        "query": "delegate a deep-dive on routing latency optimization to someone",
        "live_route": "agent_communication",
        "planner_route": "research_query",
        "match": False,
        "corrected": True,
        "live_agent": "tachikoma",
        "planner_agent": "specter",
        "action_type": "delegate_hermes",
        "action_reason": "delegated research deep-dive",
        "top_tool": "message_router_v3_base.py",
        "top_tool_score": 0.41,
        "notes": ["deep-dive research is not plain agent communication"],
        "expected_route": "research_query",
        "label": "planner_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": False,
        "family": "semantic_agentcomm_research_delegation",
        "source": "synthetic",
    },
    {
        "id": "syn-015",
        "query": "get Hermes to look into why router v3 drops messages under load",
        "live_route": "agent_communication",
        "planner_route": "research_query",
        "match": False,
        "corrected": True,
        "live_agent": "tachikoma",
        "planner_agent": "specter",
        "action_type": "delegate_hermes",
        "action_reason": "delegated investigation",
        "top_tool": "message_router_v3_base.py",
        "top_tool_score": 0.43,
        "notes": ["delegation target should not hide research intent"],
        "expected_route": "research_query",
        "label": "planner_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": False,
        "family": "semantic_agentcomm_research_delegation",
        "source": "synthetic",
    },
    {
        "id": "syn-016",
        "query": "watch router latency spikes over the next hour",
        "live_route": "infrastructure_health",
        "planner_route": "monitoring",
        "match": False,
        "corrected": True,
        "live_agent": "orion",
        "planner_agent": "orion",
        "action_type": "execute_local",
        "action_reason": "long-running metric watch",
        "top_tool": "router-monitor.sh",
        "top_tool_score": 0.74,
        "notes": ["ongoing watch is closer to monitoring"],
        "expected_route": "monitoring",
        "label": "ambiguous",
        "drift_mechanism": "infrastructure_health_overreach",
        "clarify_legitimate": False,
        "family": "synonym_infra_monitoring",
        "source": "synthetic",
    },
    {
        "id": "syn-017",
        "query": "track message throughput and error rates",
        "live_route": "infrastructure_health",
        "planner_route": "monitoring",
        "match": False,
        "corrected": True,
        "live_agent": "orion",
        "planner_agent": "orion",
        "action_type": "execute_local",
        "action_reason": "metrics collection",
        "top_tool": "router-monitor.sh",
        "top_tool_score": 0.69,
        "notes": ["metric tracking should bias toward monitoring"],
        "expected_route": "monitoring",
        "label": "ambiguous",
        "drift_mechanism": "infrastructure_health_overreach",
        "clarify_legitimate": False,
        "family": "synonym_infra_monitoring",
        "source": "synthetic",
    },
    {
        "id": "syn-018",
        "query": "set up alerting for router health degradation",
        "live_route": "infrastructure_health",
        "planner_route": "monitoring",
        "match": False,
        "corrected": True,
        "live_agent": "orion",
        "planner_agent": "orion",
        "action_type": "execute_local",
        "action_reason": "monitoring setup",
        "top_tool": "router-monitor.sh",
        "top_tool_score": 0.72,
        "notes": ["alerting setup is monitoring-oriented"],
        "expected_route": "monitoring",
        "label": "planner_correct",
        "drift_mechanism": "infrastructure_health_overreach",
        "clarify_legitimate": False,
        "family": "synonym_infra_monitoring",
        "source": "synthetic",
    },
    {
        "id": "syn-019",
        "query": "check if the message broker process is still running",
        "live_route": "monitoring",
        "planner_route": "infrastructure_health",
        "match": False,
        "corrected": True,
        "live_agent": "orion",
        "planner_agent": "orion",
        "action_type": "clarify",
        "action_reason": "process health question",
        "top_tool": "router-monitor.sh",
        "top_tool_score": 0.41,
        "notes": ["explicit service health fits infrastructure_health"],
        "expected_route": "infrastructure_health",
        "label": "planner_correct",
        "drift_mechanism": "infrastructure_health_overreach",
        "clarify_legitimate": True,
        "family": "synonym_monitoring_infra",
        "source": "synthetic",
    },
    {
        "id": "syn-020",
        "query": "verify redis and postgres connections are healthy",
        "live_route": "monitoring",
        "planner_route": "infrastructure_health",
        "match": False,
        "corrected": True,
        "live_agent": "orion",
        "planner_agent": "orion",
        "action_type": "clarify",
        "action_reason": "service-health check",
        "top_tool": "router-monitor.sh",
        "top_tool_score": 0.38,
        "notes": ["infrastructure health is more specific"],
        "expected_route": "infrastructure_health",
        "label": "planner_correct",
        "drift_mechanism": "infrastructure_health_overreach",
        "clarify_legitimate": True,
        "family": "synonym_monitoring_infra",
        "source": "synthetic",
    },
    {
        "id": "syn-021",
        "query": "run a full infrastructure health check",
        "live_route": "monitoring",
        "planner_route": "infrastructure_health",
        "match": False,
        "corrected": True,
        "live_agent": "orion",
        "planner_agent": "orion",
        "action_type": "clarify",
        "action_reason": "route synonym but health is explicit",
        "top_tool": "router-monitor.sh",
        "top_tool_score": 0.36,
        "notes": ["health wording should override generic monitoring"],
        "expected_route": "infrastructure_health",
        "label": "planner_correct",
        "drift_mechanism": "infrastructure_health_overreach",
        "clarify_legitimate": True,
        "family": "synonym_monitoring_infra",
        "source": "synthetic",
    },
    {
        "id": "syn-022",
        "query": "run skill-index.py",
        "live_route": "monitoring",
        "planner_route": "dev_request",
        "match": False,
        "corrected": True,
        "live_agent": "orion",
        "planner_agent": "tachikoma",
        "action_type": "execute_local",
        "action_reason": "explicit tool mention",
        "top_tool": "skill-index.py",
        "top_tool_score": 0.97,
        "notes": ["tool invocation should not ask for clarification"],
        "expected_route": "dev_request",
        "label": "planner_correct",
        "drift_mechanism": "monitoring_overgeneralization",
        "clarify_legitimate": False,
        "family": "clarify_noise_explicit_tool",
        "source": "synthetic",
    },
    {
        "id": "syn-023",
        "query": "execute test-router-v3.sh",
        "live_route": "agent_communication",
        "planner_route": "dev_request",
        "match": False,
        "corrected": True,
        "live_agent": "tachikoma",
        "planner_agent": "tachikoma",
        "action_type": "execute_local",
        "action_reason": "explicit test tool mention",
        "top_tool": "test-router-v3.sh",
        "top_tool_score": 0.98,
        "notes": ["no clarify needed when tool is named"],
        "expected_route": "dev_request",
        "label": "planner_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": False,
        "family": "clarify_noise_explicit_tool",
        "source": "synthetic",
    },
    {
        "id": "syn-024",
        "query": "use session-guard.sh",
        "live_route": "monitoring",
        "planner_route": "experiment_request",
        "match": False,
        "corrected": True,
        "live_agent": "orion",
        "planner_agent": "proto",
        "action_type": "execute_local",
        "action_reason": "named guard tool",
        "top_tool": "session-guard.sh",
        "top_tool_score": 0.99,
        "notes": ["direct tool invocation should execute locally"],
        "expected_route": "experiment_request",
        "label": "planner_correct",
        "drift_mechanism": "monitoring_overgeneralization",
        "clarify_legitimate": False,
        "family": "clarify_noise_explicit_tool",
        "source": "synthetic",
    },
    {
        "id": "syn-025",
        "query": "fix the bug in router v3 where it drops messages",
        "live_route": "agent_communication",
        "planner_route": "dev_request",
        "match": False,
        "corrected": True,
        "live_agent": "tachikoma",
        "planner_agent": "tachikoma",
        "action_type": "execute_local",
        "action_reason": "clear build/fix intent",
        "top_tool": "message-router-v3-api.py",
        "top_tool_score": 0.63,
        "notes": ["repair intent should not stay in communication bucket"],
        "expected_route": "dev_request",
        "label": "planner_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": False,
        "family": "clarify_noise_clear_dev_intent",
        "source": "synthetic",
    },
    {
        "id": "syn-026",
        "query": "add retry logic to the message dispatcher",
        "live_route": "agent_communication",
        "planner_route": "dev_request",
        "match": False,
        "corrected": True,
        "live_agent": "tachikoma",
        "planner_agent": "tachikoma",
        "action_type": "execute_local",
        "action_reason": "clear coding intent",
        "top_tool": "message-router-v3-api.py",
        "top_tool_score": 0.58,
        "notes": ["feature work should execute locally"],
        "expected_route": "dev_request",
        "label": "planner_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": False,
        "family": "clarify_noise_clear_dev_intent",
        "source": "synthetic",
    },
    {
        "id": "syn-027",
        "query": "patch the skill index to handle unicode names",
        "live_route": "monitoring",
        "planner_route": "dev_request",
        "match": False,
        "corrected": True,
        "live_agent": "orion",
        "planner_agent": "tachikoma",
        "action_type": "execute_local",
        "action_reason": "patch intent",
        "top_tool": "skill-index.py",
        "top_tool_score": 0.66,
        "notes": ["patch/fix intent is not monitoring"],
        "expected_route": "dev_request",
        "label": "planner_correct",
        "drift_mechanism": "monitoring_overgeneralization",
        "clarify_legitimate": False,
        "family": "clarify_noise_clear_dev_intent",
        "source": "synthetic",
    },
    {
        "id": "syn-028",
        "query": "analyze why router latency increased this week and suggest fixes",
        "live_route": "monitoring",
        "planner_route": "research_query",
        "match": False,
        "corrected": True,
        "live_agent": "orion",
        "planner_agent": "specter",
        "action_type": "delegate_hermes",
        "action_reason": "analysis + recommendation",
        "top_tool": "router-monitor.sh",
        "top_tool_score": 0.48,
        "notes": ["borderline between monitoring and research"],
        "expected_route": "monitoring",
        "label": "ambiguous",
        "drift_mechanism": "meta_routing",
        "clarify_legitimate": True,
        "family": "boundary_monitoring_research",
        "source": "synthetic",
    },
    {
        "id": "syn-029",
        "query": "investigate the root cause of the routing errors from last night",
        "live_route": "monitoring",
        "planner_route": "research_query",
        "match": False,
        "corrected": True,
        "live_agent": "orion",
        "planner_agent": "specter",
        "action_type": "delegate_hermes",
        "action_reason": "deep investigation wording",
        "top_tool": "router-monitor.sh",
        "top_tool_score": 0.42,
        "notes": ["root-cause analysis straddles monitoring and research"],
        "expected_route": "monitoring",
        "label": "ambiguous",
        "drift_mechanism": "meta_routing",
        "clarify_legitimate": True,
        "family": "boundary_monitoring_research",
        "source": "synthetic",
    },
    {
        "id": "syn-030",
        "query": "look into whether the router's load balancing is optimal",
        "live_route": "monitoring",
        "planner_route": "research_query",
        "match": False,
        "corrected": True,
        "live_agent": "orion",
        "planner_agent": "specter",
        "action_type": "delegate_hermes",
        "action_reason": "open-ended investigation",
        "top_tool": "router-monitor.sh",
        "top_tool_score": 0.37,
        "notes": ["planner may over-research a monitoring question"],
        "expected_route": "research_query",
        "label": "planner_correct",
        "drift_mechanism": "meta_routing",
        "clarify_legitimate": True,
        "family": "boundary_monitoring_research",
        "source": "synthetic",
    },
    {
        "id": "syn-031",
        "query": "what would it take to add circuit breakers to the router",
        "live_route": "dev_request",
        "planner_route": "research_query",
        "match": False,
        "corrected": True,
        "live_agent": "tachikoma",
        "planner_agent": "specter",
        "action_type": "delegate_hermes",
        "action_reason": "scoping question before implementation",
        "top_tool": "message-router-v3-api.py",
        "top_tool_score": 0.51,
        "notes": ["question phrasing is research-first"],
        "expected_route": "research_query",
        "label": "planner_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": True,
        "family": "boundary_dev_research",
        "source": "synthetic",
    },
    {
        "id": "syn-032",
        "query": "how hard would it be to migrate from v3 to v4 routing",
        "live_route": "dev_request",
        "planner_route": "research_query",
        "match": False,
        "corrected": True,
        "live_agent": "tachikoma",
        "planner_agent": "specter",
        "action_type": "delegate_hermes",
        "action_reason": "migration scoping",
        "top_tool": "message-router-v3-api.py",
        "top_tool_score": 0.47,
        "notes": ["scoping/migration effort estimate belongs to research"],
        "expected_route": "research_query",
        "label": "planner_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": True,
        "family": "boundary_dev_research",
        "source": "synthetic",
    },
    {
        "id": "syn-033",
        "query": "research what's needed to support priority queues in message routing",
        "live_route": "dev_request",
        "planner_route": "research_query",
        "match": False,
        "corrected": True,
        "live_agent": "tachikoma",
        "planner_agent": "specter",
        "action_type": "delegate_hermes",
        "action_reason": "research verb explicit",
        "top_tool": "message-router-v3-api.py",
        "top_tool_score": 0.45,
        "notes": ["research framing should stay in research_query"],
        "expected_route": "research_query",
        "label": "planner_correct",
        "drift_mechanism": "keyword_hijack",
        "clarify_legitimate": True,
        "family": "boundary_dev_research",
        "source": "synthetic",
    },
    {
        "id": "syn-034",
        "query": "update the router config to increase timeout",
        "live_route": "agent_communication",
        "planner_route": "dev_request",
        "match": False,
        "corrected": True,
        "live_agent": "tachikoma",
        "planner_agent": "tachikoma",
        "action_type": "execute_local",
        "action_reason": "config change request",
        "top_tool": "message-router-v3-api.py",
        "top_tool_score": 0.61,
        "notes": ["router topic should not override config-edit intent"],
        "expected_route": "dev_request",
        "label": "planner_correct",
        "drift_mechanism": "agent_affinity_bias",
        "clarify_legitimate": False,
        "family": "agent_affinity_router_topic",
        "source": "synthetic",
    },
    {
        "id": "syn-035",
        "query": "deploy the new router binary to staging",
        "live_route": "agent_communication",
        "planner_route": "ops_request",
        "match": False,
        "corrected": True,
        "live_agent": "tachikoma",
        "planner_agent": "orion",
        "action_type": "clarify",
        "action_reason": "deployment request",
        "top_tool": "deploy-p2-cortex.sh",
        "top_tool_score": 0.57,
        "notes": ["deployment should not stay in communication bucket"],
        "expected_route": "ops_request",
        "label": "planner_correct",
        "drift_mechanism": "agent_affinity_bias",
        "clarify_legitimate": True,
        "family": "agent_affinity_router_topic",
        "source": "synthetic",
    },
    {
        "id": "syn-036",
        "query": "rollback router v3 to the previous version",
        "live_route": "agent_communication",
        "planner_route": "ops_request",
        "match": False,
        "corrected": True,
        "live_agent": "tachikoma",
        "planner_agent": "orion",
        "action_type": "clarify",
        "action_reason": "rollback request",
        "top_tool": "deploy-p2-cortex.sh",
        "top_tool_score": 0.59,
        "notes": ["rollback is operational, not conversational"],
        "expected_route": "ops_request",
        "label": "planner_correct",
        "drift_mechanism": "agent_affinity_bias",
        "clarify_legitimate": True,
        "family": "agent_affinity_router_topic",
        "source": "synthetic",
    },
]


def load_events(path: Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for line_no, raw in enumerate(path.read_text().splitlines(), start=1):
        raw = raw.strip()
        if not raw:
            continue
        try:
            events.append(json.loads(raw))
        except json.JSONDecodeError as exc:
            raise SystemExit(f"Invalid JSON on line {line_no} of {path}: {exc}") from exc
    return events


def top_tool(event: dict[str, Any]) -> dict[str, Any] | None:
    candidates = event.get("shadow", {}).get("tool_candidates") or []
    return candidates[0] if candidates else None


def observed_rows(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    missing: list[str] = []

    for idx, event in enumerate(events, start=1):
        query = event.get("query")
        labels = OBSERVED_LABELS.get(query)
        if not labels:
            missing.append(str(query))
            continue

        live = event.get("live", {})
        shadow = event.get("shadow", {})
        comparison = event.get("comparison", {})
        route_info = shadow.get("route", {})
        action = shadow.get("action", {})
        tool = top_tool(event)

        rows.append(
            {
                "id": f"obs-{idx:03d}",
                "query": query,
                "live_route": comparison.get("live_route") or live.get("route"),
                "planner_route": comparison.get("planner_route") or route_info.get("resolved"),
                "match": bool(comparison.get("match")),
                "corrected": bool(comparison.get("corrected")),
                "live_agent": live.get("agent"),
                "planner_agent": shadow.get("agent"),
                "action_type": action.get("type"),
                "action_reason": action.get("reason"),
                "top_tool": tool.get("name") if tool else None,
                "top_tool_score": round(float(tool.get("score") or 0.0), 4) if tool else None,
                "notes": route_info.get("notes") or [],
                "expected_route": labels["expected_route"],
                "label": labels["label"],
                "drift_mechanism": labels["drift_mechanism"],
                "clarify_legitimate": labels["clarify_legitimate"],
                "family": labels["family"],
                "source": "observed",
                "live_latency_ms": round(float(live.get("latency_ms") or 0.0), 2),
                "planner_latency_ms": round(float(shadow.get("latency_ms") or 0.0), 2),
            }
        )

    if missing:
        raise SystemExit(f"Missing observed labels for queries: {missing}")

    return rows


def bool_count(rows: list[dict[str, Any]], key: str) -> int:
    return sum(1 for row in rows if bool(row.get(key)))


def route_accuracy(rows: list[dict[str, Any]], route_key: str) -> float:
    if not rows:
        return 0.0
    correct = sum(1 for row in rows if row.get(route_key) == row.get("expected_route"))
    return round((correct / len(rows)) * 100, 1)


def correction_precision(rows: list[dict[str, Any]]) -> dict[str, Any]:
    corrected = [row for row in rows if row.get("corrected")]
    decisive = [row for row in corrected if row.get("label") != "ambiguous"]
    saved = sum(1 for row in decisive if row.get("planner_route") == row.get("expected_route"))
    harmed = sum(
        1
        for row in decisive
        if row.get("live_route") == row.get("expected_route")
        and row.get("planner_route") != row.get("expected_route")
    )
    neither = sum(
        1
        for row in decisive
        if row.get("planner_route") != row.get("expected_route")
        and row.get("live_route") != row.get("expected_route")
    )
    ambiguous = sum(1 for row in corrected if row.get("label") == "ambiguous")
    precision = round((saved / len(decisive)) * 100, 1) if decisive else 0.0
    return {
        "total_corrected": len(corrected),
        "decisive_corrected": len(decisive),
        "planner_saved": saved,
        "planner_harmed": harmed,
        "neither_correct": neither,
        "ambiguous": ambiguous,
        "planner_precision_on_corrections": precision,
    }


def family_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row.get("family"))].append(row)

    out: list[dict[str, Any]] = []
    for family, family_items in grouped.items():
        decisive = [row for row in family_items if row.get("label") != "ambiguous"]
        out.append(
            {
                "family": family,
                "count": len(family_items),
                "live_accuracy": route_accuracy(decisive, "live_route") if decisive else 0.0,
                "planner_accuracy": route_accuracy(decisive, "planner_route") if decisive else 0.0,
                "ambiguous": sum(1 for row in family_items if row.get("label") == "ambiguous"),
                "clarify_noise": sum(
                    1
                    for row in family_items
                    if row.get("action_type") == "clarify" and not row.get("clarify_legitimate")
                ),
                "labels": dict(Counter(str(row.get("label")) for row in family_items).most_common()),
            }
        )
    out.sort(key=lambda item: (-item["count"], item["family"]))
    return out


def priority_rules(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    pair_stats: dict[str, Counter] = defaultdict(Counter)
    meta_gap = 0
    clarify_noise = 0

    for row in rows:
        if row.get("action_type") == "clarify" and not row.get("clarify_legitimate"):
            clarify_noise += 1
        if row.get("family") == "meta_routing" and row.get("label") in {"neither_correct", "ambiguous"}:
            meta_gap += 1
        pair = f"{row.get('live_route')}->{row.get('planner_route')}"
        label = str(row.get("label"))
        pair_stats[pair][label] += 1
        if row.get("planner_route") == row.get("expected_route"):
            pair_stats[pair]["planner_wins"] += 1
        if row.get("live_route") == row.get("expected_route"):
            pair_stats[pair]["live_wins"] += 1

    ranked_pairs = []
    for pair, stats in pair_stats.items():
        delta = stats["planner_wins"] - stats["live_wins"]
        if delta <= 0:
            continue
        ranked_pairs.append(
            {
                "pair": pair,
                "planner_wins": stats["planner_wins"],
                "live_wins": stats["live_wins"],
                "delta": delta,
                "counts": dict(stats),
            }
        )
    ranked_pairs.sort(key=lambda item: (-item["delta"], -item["planner_wins"], item["pair"]))

    priorities: list[dict[str, Any]] = []
    for item in ranked_pairs[:3]:
        priorities.append(
            {
                "kind": "route_pair",
                "pair": item["pair"],
                "evidence": f"planner wins {item['planner_wins']} vs live {item['live_wins']}",
                "action": "review route rules / shared constants for this drift pair",
            }
        )

    if meta_gap:
        priorities.append(
            {
                "kind": "meta_gap",
                "pair": "meta_routing",
                "evidence": f"{meta_gap} rows where neither system is clearly right",
                "action": "add a meta-routing prefilter or a dedicated route bucket",
            }
        )
    if clarify_noise:
        priorities.append(
            {
                "kind": "clarify_noise",
                "pair": "clarify",
                "evidence": f"{clarify_noise} rows where clarify was avoidable",
                "action": "allow explicit tool names / clear dev verbs to bypass clarify",
            }
        )

    return priorities[:5]


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    observed = [row for row in rows if row.get("source") == "observed"]
    synthetic = [row for row in rows if row.get("source") == "synthetic"]
    decisive = [row for row in rows if row.get("label") != "ambiguous"]
    clarify_rows = [row for row in rows if row.get("action_type") == "clarify"]
    clarify_noise_rows = [row for row in clarify_rows if not row.get("clarify_legitimate")]
    avoidable_clarify_rows = [row for row in rows if not row.get("clarify_legitimate")]
    planner_slow = [row for row in observed if row.get("planner_latency_ms")]

    summary = {
        "corpus": {
            "total": len(rows),
            "observed": len(observed),
            "synthetic": len(synthetic),
            "decisive": len(decisive),
            "ambiguous": len(rows) - len(decisive),
        },
        "labels": dict(Counter(str(row.get("label")) for row in rows).most_common()),
        "mechanisms": dict(
            Counter(str(row.get("drift_mechanism")) for row in rows if row.get("drift_mechanism")).most_common()
        ),
        "families": family_rows(rows),
        "accuracy": {
            "live_accuracy_decisive": route_accuracy(decisive, "live_route"),
            "planner_accuracy_decisive": route_accuracy(decisive, "planner_route"),
            "live_accuracy_observed_decisive": route_accuracy(
                [row for row in observed if row.get("label") != "ambiguous"],
                "live_route",
            ),
            "planner_accuracy_observed_decisive": route_accuracy(
                [row for row in observed if row.get("label") != "ambiguous"],
                "planner_route",
            ),
        },
        "corrections": correction_precision(rows),
        "clarify": {
            "total": len(clarify_rows),
            "legitimate": len(clarify_rows) - len(clarify_noise_rows),
            "noise": len(clarify_noise_rows),
            "noise_rate": round((len(clarify_noise_rows) / len(clarify_rows)) * 100, 1) if clarify_rows else 0.0,
            "avoidable_cases": len(avoidable_clarify_rows),
        },
        "latency": {
            "planner_observed_avg_ms": round(fmean(float(row["planner_latency_ms"]) for row in planner_slow), 2)
            if planner_slow
            else 0.0,
            "planner_observed_max_ms": round(max(float(row["planner_latency_ms"]) for row in planner_slow), 2)
            if planner_slow
            else 0.0,
        },
        "priorities": priority_rules(rows),
    }
    return summary


def markdown(summary: dict[str, Any], rows: list[dict[str, Any]], source_path: Path) -> str:
    corpus = summary["corpus"]
    accuracy = summary["accuracy"]
    corrections = summary["corrections"]
    clarify = summary["clarify"]

    lines = [
        f"# Labeled Drift Corpus — {source_path.name}",
        "",
        "## Corpus",
        f"- Total rows: {corpus['total']} ({corpus['observed']} observed + {corpus['synthetic']} synthetic)",
        f"- Decisive rows: {corpus['decisive']}",
        f"- Ambiguous rows: {corpus['ambiguous']}",
        "",
        "## Route accuracy on decisive rows",
        f"- Live router: {accuracy['live_accuracy_decisive']}%",
        f"- Planner route: {accuracy['planner_accuracy_decisive']}%",
        f"- Observed-only live: {accuracy['live_accuracy_observed_decisive']}%",
        f"- Observed-only planner: {accuracy['planner_accuracy_observed_decisive']}%",
        "",
        "## Corrections",
        f"- Corrected rows: {corrections['total_corrected']}",
        f"- Planner saved: {corrections['planner_saved']}",
        f"- Planner harmed: {corrections['planner_harmed']}",
        f"- Neither correct: {corrections['neither_correct']}",
        f"- Ambiguous corrected rows: {corrections['ambiguous']}",
        f"- Planner precision on decisive corrections: {corrections['planner_precision_on_corrections']}%",
        "",
        "## Clarify noise",
        f"- Clarify total: {clarify['total']}",
        f"- Legitimate: {clarify['legitimate']}",
        f"- Noise: {clarify['noise']} ({clarify['noise_rate']}%)",
        f"- Avoidable cases in corpus: {clarify['avoidable_cases']}",
        "",
        "## Top drift mechanisms",
    ]
    for mechanism, count in summary["mechanisms"].items():
        lines.append(f"- {mechanism}: {count}")

    lines.extend(["", "## Family slices"])
    for item in summary["families"][:12]:
        lines.append(
            f"- {item['family']}: count={item['count']} | live={item['live_accuracy']}% | planner={item['planner_accuracy']}% | ambiguous={item['ambiguous']} | clarify_noise={item['clarify_noise']} | labels={item['labels']}"
        )

    lines.extend(["", "## Priority rules"])
    if summary["priorities"]:
        for item in summary["priorities"]:
            lines.append(f"- {item['pair']}: {item['evidence']} → {item['action']}")
    else:
        lines.append("- none")

    lines.extend(["", "## Sample planner wins"])
    planner_wins = [
        row for row in rows if row.get("planner_route") == row.get("expected_route") and row.get("live_route") != row.get("expected_route")
    ]
    for row in planner_wins[:10]:
        lines.append(
            f"- `{row['query']}` | {row['live_route']} → {row['planner_route']} | family={row['family']} | mechanism={row['drift_mechanism']}"
        )

    lines.extend(["", "## Meta-routing gaps"])
    meta_gaps = [row for row in rows if row.get("family") == "meta_routing" and row.get("label") in {"neither_correct", "ambiguous"}]
    if meta_gaps:
        for row in meta_gaps[:10]:
            lines.append(
                f"- `{row['query']}` | live={row['live_route']} | planner={row['planner_route']} | label={row['label']}"
            )
    else:
        lines.append("- none")

    return "\n".join(lines) + "\n"


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shadow-log", required=True, help="Observed router-shadow NDJSON log")
    parser.add_argument("--output-jsonl", required=True, help="Output labeled corpus JSONL")
    parser.add_argument("--output-json", help="Output metrics summary JSON")
    parser.add_argument("--output-md", help="Output Markdown report")
    args = parser.parse_args()

    shadow_log = Path(args.shadow_log)
    events = load_events(shadow_log)
    rows = observed_rows(events) + SYNTHETIC_ROWS
    summary = summarize(rows)

    write_jsonl(Path(args.output_jsonl), rows)

    if args.output_json:
        out = Path(args.output_json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")

    if args.output_md:
        out = Path(args.output_md)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(markdown(summary, rows, shadow_log))

    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
