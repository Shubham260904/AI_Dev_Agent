"""
Decoupled Agent Observation Decorator

Wraps agent node functions to measure execution metrics, log inputs/outputs,
decisions, reasoning, and tokens, while remaining 100% separate from node business logic.
"""

from __future__ import annotations

import functools
import sys
import time
from typing import Any, Callable, Dict, Optional

from src.observability.models import AgentExecutionLog, generate_execution_id
from src.observability.observability_manager import ObservabilityManager


def extract_decision_from_node_output(agent_name: str, delta: Dict[str, Any]) -> str:
    """Helper to extract human-readable decision string from node delta."""
    if "route" in delta and delta["route"]:
        return f"Selected route: '{delta['route']}'"
    if "plan" in delta and delta["plan"]:
        return f"Generated plan with {len(delta['plan'])} step(s) (type={delta.get('project_type')}, lang={delta.get('language')})"
    if "is_complete" in delta and delta["is_complete"]:
        return f"Execution completed (status={delta.get('final_status', 'complete')})"
    if "last_error" in delta and delta["last_error"]:
        return f"Step execution failed: {str(delta['last_error'])[:120]}"
    if "current_step" in delta:
        return f"Processed step {delta['current_step']}"
    return f"{agent_name} node execution finished"


def extract_reasoning_summary(delta: Dict[str, Any], state: Dict[str, Any]) -> str:
    """Helper to extract reasoning summary from logs or root cause analysis."""
    if "root_cause_analysis" in delta and delta["root_cause_analysis"]:
        rca = delta["root_cause_analysis"]
        return f"Root Cause: {rca.get('root_cause')} (type={rca.get('error_type')})"
    if "plan_feedback" in delta and delta["plan_feedback"]:
        return f"Replanning requested: {delta['plan_feedback']}"
    logs = delta.get("logs") or state.get("logs") or []
    if logs and isinstance(logs, list):
        return " | ".join(str(l) for l in logs[-3:])
    return "Node completed standard step execution"


def extract_confidence(delta: Dict[str, Any]) -> float:
    """Helper to extract confidence metric if present."""
    if "root_cause_analysis" in delta and isinstance(delta["root_cause_analysis"], dict):
        conf = delta["root_cause_analysis"].get("confidence")
        if isinstance(conf, (int, float)):
            return float(conf)
    return 1.0


def extract_llm_tokens(delta: Dict[str, Any], state: Dict[str, Any]) -> Dict[str, int]:
    """Helper to extract token metrics if provided in state or node delta."""
    tokens = delta.get("llm_tokens") or state.get("llm_tokens")
    if isinstance(tokens, dict):
        return {
            "prompt_tokens": int(tokens.get("prompt_tokens", 0)),
            "completion_tokens": int(tokens.get("completion_tokens", 0)),
            "total_tokens": int(tokens.get("total_tokens", 0)),
        }
    return {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}


def observe_agent(agent_name: str, manager: Optional[ObservabilityManager] = None) -> Callable:
    """
    Decorator for LangGraph agent node functions.

    Usage:
        @observe_agent("Planner")
        def planner_node(state: AgentState) -> Dict[str, Any]:
            ...
    """

    def decorator(func: Callable[[Dict[str, Any]], Dict[str, Any]]) -> Callable[[Dict[str, Any]], Dict[str, Any]]:
        @functools.wraps(func)
        def wrapper(state: Dict[str, Any]) -> Dict[str, Any]:
            obs_mgr = manager or ObservabilityManager.get_instance()

            # Ensure execution_id exists in trace
            execution_id = state.get("execution_id") or generate_execution_id()
            state_with_exec = dict(state)
            state_with_exec["execution_id"] = execution_id

            start_time = time.perf_counter()
            delta: Dict[str, Any] = {}
            error_occurred = None

            try:
                delta = func(state_with_exec)
                if isinstance(delta, dict) and "execution_id" not in delta:
                    delta["execution_id"] = execution_id
                return delta
            except Exception as exc:
                error_occurred = exc
                raise
            finally:
                elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
                try:
                    decision = (
                        f"Error: {str(error_occurred)[:100]}"
                        if error_occurred
                        else extract_decision_from_node_output(agent_name, delta)
                    )
                    reasoning = (
                        f"Exception raised: {error_occurred}"
                        if error_occurred
                        else extract_reasoning_summary(delta, state)
                    )

                    # Create input snapshot (prune heavy binary data if any)
                    input_snapshot = {
                        "requirement": state.get("requirement"),
                        "current_step": state.get("current_step"),
                        "route": state.get("route"),
                        "project_type": state.get("project_type"),
                        "retry_count": state.get("retry_count"),
                        "execution_id": execution_id,
                    }

                    log_record = AgentExecutionLog(
                        execution_id=execution_id,
                        agent_name=agent_name,
                        input=input_snapshot,
                        output=delta if isinstance(delta, dict) else str(delta),
                        decision=decision,
                        reasoning_summary=reasoning,
                        execution_time_ms=elapsed_ms,
                        llm_tokens=extract_llm_tokens(delta, state),
                        confidence=extract_confidence(delta),
                    )
                    obs_mgr.log_agent_execution(log_record)
                except Exception as log_err:
                    # Observability errors must never interrupt node execution
                    print(
                        f"[Observability Warning] Failed to log {agent_name} execution: {log_err}",
                        file=sys.stderr,
                    )

        return wrapper

    return decorator
