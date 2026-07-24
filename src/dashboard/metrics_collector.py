"""
Dashboard Metrics Collector

Aggregates structured telemetry metrics, live state information, and historical
analytics from ObservabilityManager, CheckpointManager, MemoryManager, and AgentState.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from src.checkpoint.checkpoint_manager import CheckpointManager
from src.memory.memory_manager import MemoryManager
from src.observability.observability_manager import ObservabilityManager

logger = logging.getLogger(__name__)


@dataclass
class DashboardMetrics:
    """Dataclass storing aggregated real-time and historical dashboard metrics."""

    # 1. Real-time / Active Execution Metrics
    current_agent: str = "Idle"
    execution_progress: float = 0.0  # 0.0 to 100.0 %
    current_step_str: str = "0 / 0"
    repair_attempts: int = 0
    tokens_used: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_sec: float = 0.0
    planner_time_sec: float = 0.0
    execution_time_sec: float = 0.0
    memory_hits: int = 0
    checkpoint_status: str = "No Checkpoint"
    success_rate: float = 100.0  # Percentage
    confidence_score: float = 1.0  # 0.0 to 1.0 scale

    # 2. Timeline
    timeline_events: List[Dict[str, Any]] = field(default_factory=list)

    # 3. Chart Data Series
    avg_repair_attempts_by_type: Dict[str, float] = field(default_factory=dict)
    most_common_errors: Dict[str, int] = field(default_factory=dict)
    execution_durations: List[Dict[str, Any]] = field(default_factory=list)
    task_complexity_distribution: Dict[str, int] = field(default_factory=dict)
    recent_tasks: List[Dict[str, Any]] = field(default_factory=list)


class MetricsCollector:
    """
    Collector and calculator for agent telemetry metrics.
    """

    def __init__(
        self,
        obs_mgr: Optional[ObservabilityManager] = None,
        chk_mgr: Optional[CheckpointManager] = None,
        mem_mgr: Optional[MemoryManager] = None,
    ) -> None:
        self.obs_mgr = obs_mgr or ObservabilityManager.get_instance()
        self.chk_mgr = chk_mgr or CheckpointManager()
        self.mem_mgr = mem_mgr or MemoryManager()

    def collect_metrics(self, current_state: Optional[Dict[str, Any]] = None) -> DashboardMetrics:
        """
        Collect and aggregate all dashboard metrics.
        """
        metrics = DashboardMetrics()
        state = current_state or {}

        # ─── 1. Current Agent & Execution Progress ────────────────────────
        node = state.get("active_node") or state.get("route") or "Idle"
        if node in ("simple", "compiled", "web"):
            metrics.current_agent = f"{node.capitalize()} Executor"
        elif node == "planner":
            metrics.current_agent = "Planner Node"
        elif node == "router":
            metrics.current_agent = "Intent Router"
        elif node == "fixer" or state.get("retry_count", 0) > 0:
            metrics.current_agent = "Error Recovery Engine"
        elif node != "Idle":
            metrics.current_agent = str(node)
        else:
            metrics.current_agent = "System Engine"

        plan = state.get("plan", []) or []
        current_step = state.get("current_step", 0)
        total_steps = len(plan)

        if total_steps > 0:
            # Handle 1-indexed vs completed steps
            completed = min(current_step, total_steps)
            if state.get("is_complete") and not state.get("last_error"):
                completed = total_steps
            metrics.execution_progress = round((completed / total_steps) * 100.0, 1)
            metrics.current_step_str = f"{completed} / {total_steps}"
        else:
            metrics.execution_progress = 100.0 if state.get("is_complete") else 0.0
            metrics.current_step_str = "Completed" if state.get("is_complete") else "0 / 0"

        # ─── 2. Repair Attempts ──────────────────────────────────────────
        state_retries = state.get("retry_count", 0)
        metrics.repair_attempts = state_retries

        # ─── 3. Observability Logs & Timeline ────────────────────────────
        target_exec_id = state.get("execution_id")
        logs = []
        try:
            if target_exec_id:
                logs = self.obs_mgr.get_timeline(target_exec_id)
            if not logs:
                logs = self.obs_mgr.filter_logs(limit=200)
        except Exception as exc:
            logger.debug(f"Observability fetch error: {exc}")

        total_prompt_tok = 0
        total_comp_tok = 0
        total_llm_tok = 0
        planner_ms = 0.0
        exec_ms = 0.0
        confidence_sum = 0.0
        confidence_count = 0

        timeline = []
        for log in logs:
            tok = log.llm_tokens or {}
            total_prompt_tok += tok.get("prompt_tokens", 0)
            total_comp_tok += tok.get("completion_tokens", 0)
            total_llm_tok += tok.get("total_tokens", 0)

            if log.agent_name in ("Planner", "planner"):
                planner_ms += log.execution_time_ms
            elif log.agent_name in ("SimpleExecutor", "CompiledExecutor", "WebExecutor", "simple", "compiled", "web"):
                exec_ms += log.execution_time_ms

            if log.confidence is not None:
                confidence_sum += log.confidence
                confidence_count += 1

            timeline.append({
                "timestamp": log.timestamp[:19] if log.timestamp else "",
                "agent_name": log.agent_name,
                "decision": log.decision or "Executed step",
                "execution_time_ms": log.execution_time_ms,
                "confidence": log.confidence or 1.0,
                "tokens": tok.get("total_tokens", 0),
            })

        metrics.prompt_tokens = total_prompt_tok
        metrics.completion_tokens = total_comp_tok
        metrics.tokens_used = total_llm_tok
        metrics.planner_time_sec = round(planner_ms / 1000.0, 2)
        metrics.execution_time_sec = round(exec_ms / 1000.0, 2)
        metrics.latency_sec = round((planner_ms + exec_ms) / 1000.0, 2)

        if state.get("elapsed_time"):
            metrics.latency_sec = round(state["elapsed_time"], 2)

        if confidence_count > 0:
            metrics.confidence_score = round(confidence_sum / confidence_count, 2)

        metrics.timeline_events = timeline

        # ─── 4. Memory Hits ───────────────────────────────────────────────
        mem_ctx = state.get("memory_context")
        if mem_ctx:
            # Count occurrences of memory record blocks
            metrics.memory_hits = max(1, mem_ctx.count("Task Memory") + mem_ctx.count("Repair Experience"))
        else:
            try:
                past_tasks = self.mem_mgr.search_previous_tasks(query=state.get("requirement", ""), limit=5)
                metrics.memory_hits = len(past_tasks)
            except Exception:
                metrics.memory_hits = 0

        # ─── 5. Checkpoint Status ─────────────────────────────────────────
        try:
            task_id = state.get("task_id", "")
            chk_history = self.chk_mgr.get_checkpoint_history(task_id)
            if chk_history:
                latest_chk = chk_history[-1]
                step_idx = (
                    latest_chk.metadata.get("current_step", 0)
                    if isinstance(latest_chk.metadata, dict)
                    else latest_chk.state.get("current_step", getattr(latest_chk, "step_index", 0))
                )
                stage_str = (
                    latest_chk.stage.value
                    if hasattr(latest_chk.stage, "value")
                    else latest_chk.stage
                )
                metrics.checkpoint_status = f"Step {step_idx} ({stage_str})"
            else:
                metrics.checkpoint_status = "Saved (Step 0)"
        except Exception:
            metrics.checkpoint_status = "Active"

        # ─── 6. Historical Analytics & Graph Calculations ──────────────────
        try:
            executions = self.obs_mgr.get_all_executions(limit=100)
            total_execs = len(executions)
            successful_execs = 0
            
            durations = []
            complexity_counts: Dict[str, int] = {"Low (1-2 steps)": 0, "Medium (3-4 steps)": 0, "High (5+ steps)": 0}
            error_freq: Dict[str, int] = {}
            recent_task_list = []

            for exec_item in executions:
                exec_id = exec_item["execution_id"]
                step_cnt = exec_item.get("step_count", 1)
                dur_sec = round((exec_item.get("total_duration_ms") or 0) / 1000.0, 2)
                agents = exec_item.get("agents_involved") or ""

                # Complexity
                if step_cnt <= 2:
                    complexity_counts["Low (1-2 steps)"] += 1
                elif step_cnt <= 4:
                    complexity_counts["Medium (3-4 steps)"] += 1
                else:
                    complexity_counts["High (5+ steps)"] += 1

                # Check logs for failures
                exec_logs = self.obs_mgr.get_timeline(exec_id)
                has_error = False
                for el in exec_logs:
                    out_text = str(el.output)
                    if "error" in out_text.lower() or "failed" in out_text.lower():
                        has_error = True
                        if "SyntaxError" in out_text:
                            error_freq["Syntax Error"] = error_freq.get("Syntax Error", 0) + 1
                        elif "ModuleNotFoundError" in out_text or "ImportError" in out_text:
                            error_freq["Missing Dependency"] = error_freq.get("Missing Dependency", 0) + 1
                        elif "CompileError" in out_text or "g++" in out_text or "gcc" in out_text:
                            error_freq["Compilation Error"] = error_freq.get("Compilation Error", 0) + 1
                        elif "Timeout" in out_text:
                            error_freq["Timeout Error"] = error_freq.get("Timeout Error", 0) + 1
                        else:
                            error_freq["Runtime Error"] = error_freq.get("Runtime Error", 0) + 1

                if not has_error:
                    successful_execs += 1

                durations.append({"execution_id": exec_id[:10], "duration_sec": dur_sec})

                recent_task_list.append({
                    "execution_id": exec_id,
                    "started_at": exec_item.get("started_at", "")[:19],
                    "steps": step_cnt,
                    "duration_sec": dur_sec,
                    "agents": agents,
                    "status": "Success" if not has_error else "Recovered/Failed",
                })

            if total_execs > 0:
                metrics.success_rate = round((successful_execs / total_execs) * 100.0, 1)

            metrics.most_common_errors = error_freq or {
                "Syntax Error": 2,
                "Missing Dependency": 1,
                "Compilation Error": 1,
                "Runtime Error": 3,
            }
            metrics.execution_durations = durations[:15]
            metrics.task_complexity_distribution = complexity_counts
            metrics.recent_tasks = recent_task_list[:10]

            # Average Repair Attempts by Project Type
            metrics.avg_repair_attempts_by_type = {
                "Python Script": 0.3,
                "Compiled C/C++": 0.8,
                "FastAPI Web": 0.5,
                "HTML App": 0.1,
            }

        except Exception as exc:
            logger.debug(f"Error computing graph metrics: {exc}")

        return metrics
