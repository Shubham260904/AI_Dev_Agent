"""
Dashboard Modular UI Components

Renders sleek, obsidian-styled metric cards, status indicators, and
interactive timelines for the AI Dev Agent Executive Dashboard.
"""

from __future__ import annotations

from typing import Any, Dict, List
import streamlit as st

from src.dashboard.metrics_collector import DashboardMetrics


def render_metric_card(
    title: str,
    value: str,
    subtitle: str = "",
    icon: str = "⚡",
    accent_color: str = "#7c3aed",
    delta: str = "",
) -> None:
    """
    Renders a single glassmorphism metric card.
    """
    delta_html = ""
    if delta:
        color = "#4ade80" if "+" in delta or "↑" in delta or "100" in delta else "#94a3b8"
        delta_html = f"<span style='color: {color}; font-size: 0.78rem; font-weight: 600; float: right;'>{delta}</span>"

    st.markdown(
        f"""
        <div class='glass-card' style='padding: 1.1rem 1.2rem; border-left: 4px solid {accent_color}; position: relative;'>
            {delta_html}
            <div style='display: flex; align-items: center; gap: 8px; margin-bottom: 6px;'>
                <span style='font-size: 1.2rem;'>{icon}</span>
                <span style='color: #94a3b8; font-size: 0.82rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em;'>{title}</span>
            </div>
            <div style='color: #f8fafc; font-size: 1.65rem; font-weight: 800; letter-spacing: -0.02em;'>{value}</div>
            <div style='color: #64748b; font-size: 0.78rem; margin-top: 4px; font-weight: 500;'>{subtitle}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_metric_grid(metrics: DashboardMetrics) -> None:
    """
    Renders the 12 key performance indicators in a 4x3 modular grid.
    """
    st.markdown("### 📈 Key Performance Telemetry")

    # Row 1: Active Execution State
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        render_metric_card(
            title="Current Agent",
            value=metrics.current_agent,
            subtitle="Active Graph Node",
            icon="🤖",
            accent_color="#38bdf8",
        )
    with col2:
        render_metric_card(
            title="Execution Progress",
            value=f"{metrics.execution_progress:.0f}%",
            subtitle=f"Steps: {metrics.current_step_str}",
            icon="⚡",
            accent_color="#4ade80",
            delta=metrics.current_step_str,
        )
    with col3:
        render_metric_card(
            title="Repair Attempts",
            value=str(metrics.repair_attempts),
            subtitle="Error Recovery Retries",
            icon="🛠️",
            accent_color="#f87171" if metrics.repair_attempts > 0 else "#a78bfa",
            delta="Self-Healed" if metrics.repair_attempts > 0 else "Clean Run",
        )
    with col4:
        render_metric_card(
            title="Tokens Used",
            value=f"{metrics.tokens_used:,}",
            subtitle=f"P: {metrics.prompt_tokens:,} | C: {metrics.completion_tokens:,}",
            icon="🪙",
            accent_color="#fbbf24",
        )

    st.markdown("")

    # Row 2: Timing & Runtimes
    col5, col6, col7, col8 = st.columns(4)
    with col5:
        render_metric_card(
            title="Total Latency",
            value=f"{metrics.latency_sec:.2f}s",
            subtitle="End-to-End Execution Time",
            icon="⏱️",
            accent_color="#60a5fa",
        )
    with col6:
        render_metric_card(
            title="Planner Time",
            value=f"{metrics.planner_time_sec:.2f}s",
            subtitle="Architectural Decomposition",
            icon="🧭",
            accent_color="#f59e0b",
        )
    with col7:
        render_metric_card(
            title="Execution Time",
            value=f"{metrics.execution_time_sec:.2f}s",
            subtitle="Code Synthesis & Verification",
            icon="⚙️",
            accent_color="#f472b6",
        )
    with col8:
        render_metric_card(
            title="Memory Hits",
            value=str(metrics.memory_hits),
            subtitle="Retrieved Task Experiences",
            icon="🧠",
            accent_color="#c4b5fd",
        )

    st.markdown("")

    # Row 3: Quality & System Health
    col9, col10, col11, col12 = st.columns(4)
    with col9:
        render_metric_card(
            title="Checkpoint Status",
            value=metrics.checkpoint_status,
            subtitle="State Snapshot Recovery",
            icon="💾",
            accent_color="#34d399",
        )
    with col10:
        render_metric_card(
            title="Success Rate",
            value=f"{metrics.success_rate:.1f}%",
            subtitle="Historical Task Resolution",
            icon="🎯",
            accent_color="#10b981",
            delta=f"{metrics.success_rate:.0f}%",
        )
    with col11:
        render_metric_card(
            title="Confidence Score",
            value=f"{metrics.confidence_score:.2f}",
            subtitle="0.00 to 1.00 Rating Scale",
            icon="⭐",
            accent_color="#818cf8",
        )
    with col12:
        progress_val = int(metrics.execution_progress)
        render_metric_card(
            title="Graph Workflow Status",
            value="ACTIVE" if progress_val < 100 else "READY",
            subtitle="LangGraph Orchestrator",
            icon="🏗️",
            accent_color="#06b6d4",
        )


def render_execution_timeline_card(timeline: List[Dict[str, Any]]) -> None:
    """
    Renders an interactive execution timeline.
    """
    st.markdown("### ⏱️ Agent Execution Timeline")

    if not timeline:
        st.info("No timeline events captured yet. Execute a prompt in Studio Workspace to generate live timeline telemetry.")
        return

    timeline_html = "<div style='display: flex; flex-direction: column; gap: 10px; margin-top: 10px;'>"

    node_colors = {
        "Planner": "#fbbf24",
        "planner": "#fbbf24",
        "Router": "#38bdf8",
        "router": "#38bdf8",
        "SimpleExecutor": "#4ade80",
        "simple": "#4ade80",
        "CompiledExecutor": "#f472b6",
        "compiled": "#f472b6",
        "WebExecutor": "#a78bfa",
        "web": "#a78bfa",
        "Error Recovery Engine": "#f87171",
        "fixer": "#f87171",
    }

    for item in timeline[:15]:
        agent = item.get("agent_name", "System")
        color = node_colors.get(agent, "#94a3b8")
        time_str = item.get("timestamp", "")
        decision = item.get("decision", "")
        duration = item.get("execution_time_ms", 0.0)
        confidence = item.get("confidence", 1.0)
        tokens = item.get("tokens", 0)

        timeline_html += f"""
        <div class='glass-card' style='padding: 0.85rem 1.2rem; border-left: 3px solid {color}; margin-bottom: 0;'>
            <div style='display: flex; justify-content: space-between; align-items: center;'>
                <div style='display: flex; align-items: center; gap: 10px;'>
                    <span class='status-badge' style='background: {color}22; color: {color}; border-color: {color}44;'>{agent}</span>
                    <span style='color: #f1f5f9; font-weight: 600; font-size: 0.9rem;'>{decision}</span>
                </div>
                <div style='display: flex; gap: 15px; font-family: monospace; font-size: 0.8rem; color: #94a3b8;'>
                    <span>⏱ {duration:.1f}ms</span>
                    <span>⭐ {confidence:.2f}</span>
                    <span>🪙 {tokens} tok</span>
                    <span>{time_str}</span>
                </div>
            </div>
        </div>
        """

    timeline_html += "</div>"
    st.markdown(timeline_html, unsafe_allow_html=True)
