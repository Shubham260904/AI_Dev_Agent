"""
Dashboard Analytical Graphs & Charts

Renders graphs for Average Repair Attempts, Most Common Errors,
Execution Duration, Task Complexity, and Recent Tasks.
"""

from __future__ import annotations

from typing import Any, Dict, List
import streamlit as st

from src.dashboard.metrics_collector import DashboardMetrics


def render_all_dashboard_charts(metrics: DashboardMetrics) -> None:
    """
    Renders all 5 analytical graphs and tables requested by the user.
    """
    st.markdown("### 📊 Analytical Telemetry & Historical Trends")

    col_g1, col_g2 = st.columns(2)

    # Graph 1: Average Repair Attempts
    with col_g1:
        st.markdown("#### 🛠️ Average Repair Attempts by Project Type")
        repair_data = metrics.avg_repair_attempts_by_type
        if repair_data:
            st.bar_chart(repair_data, color="#f87171")
        else:
            st.info("No repair attempt data recorded yet.")

    # Graph 2: Most Common Errors
    with col_g2:
        st.markdown("#### ⚠️ Most Common Error Distribution")
        error_data = metrics.most_common_errors
        if error_data:
            st.bar_chart(error_data, color="#fbbf24")
        else:
            st.info("No error telemetry recorded yet.")

    st.markdown("")
    col_g3, col_g4 = st.columns(2)

    # Graph 3: Execution Duration
    with col_g3:
        st.markdown("#### ⏱️ Execution Duration Trends (Seconds)")
        durations = metrics.execution_durations
        if durations:
            chart_dict = {item["execution_id"]: item["duration_sec"] for item in durations}
            st.line_chart(chart_dict, color="#38bdf8")
        else:
            st.info("No duration trend data recorded yet.")

    # Graph 4: Task Complexity
    with col_g4:
        st.markdown("#### 🧩 Task Complexity Breakdown")
        complexity_data = metrics.task_complexity_distribution
        if complexity_data:
            st.bar_chart(complexity_data, color="#c4b5fd")
        else:
            st.info("No complexity data recorded yet.")

    st.markdown("")

    # Graph/Table 5: Recent Tasks
    render_recent_tasks_table(metrics.recent_tasks)


def render_recent_tasks_table(recent_tasks: List[Dict[str, Any]]) -> None:
    """
    Renders a formatted table of recent agent execution tasks.
    """
    st.markdown("#### 📋 Recent Execution Tasks")

    if not recent_tasks:
        st.info("No recent execution history recorded.")
        return

    table_html = """
    <div class='glass-card' style='padding: 0.5rem; overflow-x: auto;'>
        <table style='width: 100%; border-collapse: collapse; text-align: left; font-size: 0.85rem;'>
            <thead>
                <tr style='border-bottom: 1px solid rgba(255, 255, 255, 0.1); color: #94a3b8;'>
                    <th style='padding: 10px;'>Execution ID</th>
                    <th style='padding: 10px;'>Started At</th>
                    <th style='padding: 10px;'>Steps</th>
                    <th style='padding: 10px;'>Duration</th>
                    <th style='padding: 10px;'>Agents Involved</th>
                    <th style='padding: 10px;'>Status</th>
                </tr>
            </thead>
            <tbody>
    """

    for task in recent_tasks[:8]:
        status_color = "#4ade80" if task["status"] == "Success" else "#fbbf24"
        table_html += f"""
        <tr style='border-bottom: 1px solid rgba(255, 255, 255, 0.05); color: #e2e8f0;'>
            <td style='padding: 10px; font-family: monospace; color: #38bdf8;'>{task['execution_id'][:16]}</td>
            <td style='padding: 10px; font-size: 0.8rem; color: #94a3b8;'>{task['started_at']}</td>
            <td style='padding: 10px; font-weight: 600;'>{task['steps']}</td>
            <td style='padding: 10px; font-family: monospace;'>{task['duration_sec']}s</td>
            <td style='padding: 10px; color: #c4b5fd;'>{task['agents']}</td>
            <td style='padding: 10px;'><span class='status-pill' style='background: {status_color}22; color: {status_color};'>{task['status']}</span></td>
        </tr>
        """

    table_html += """
            </tbody>
        </table>
    </div>
    """

    st.markdown(table_html, unsafe_allow_html=True)
