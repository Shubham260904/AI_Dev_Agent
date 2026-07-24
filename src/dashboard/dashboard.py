"""
Main Executive Live Dashboard Module

Assembles modular metrics cards, execution timeline, and analytical charts into a unified
professional dashboard interface.
"""

from __future__ import annotations

from typing import Any, Dict, Optional
import streamlit as st

from src.dashboard.charts import render_all_dashboard_charts
from src.dashboard.components import render_execution_timeline_card, render_metric_grid
from src.dashboard.metrics_collector import MetricsCollector


def render_professional_dashboard(current_state: Optional[Dict[str, Any]] = None) -> None:
    """
    Main entry point to render the Executive Analytics & Live Dashboard.
    """
    st.markdown("## 📊 Executive Analytics & Live Dashboard")
    st.caption("Real-time agent telemetry, state metrics, execution timelines, and historical analytical graphs.")

    # ─── Live Refresh & Controls ──────────────────────────────────────────
    col_c1, col_c2, col_c3 = st.columns([3, 2, 2], vertical_alignment="center")

    with col_c1:
        st.markdown(
            """
            <div style='display: flex; align-items: center; gap: 10px;'>
                <span class='status-pill status-success'>● Telemetry Stream Active</span>
                <span style='color: #94a3b8; font-size: 0.82rem;'>Observability Engine: SQLite Storage</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col_c2:
        auto_refresh = st.checkbox("⚡ Live Telemetry Auto-Refresh", value=False, key="dash_auto_refresh")

    with col_c3:
        if st.button("🔄 Refresh Telemetry", use_container_width=True, key="dash_refresh_btn"):
            st.rerun()

    st.markdown("---")

    # Retrieve state from parameter or session state
    state = current_state or {}
    if not state and "last_result" in st.session_state:
        res_tuple = st.session_state.get("last_result")
        if res_tuple and isinstance(res_tuple, tuple) and len(res_tuple) > 0:
            res_dict = res_tuple[0]
            if isinstance(res_dict, dict):
                state = res_dict
                if len(res_tuple) > 1:
                    state["elapsed_time"] = res_tuple[1]

    # Collect telemetry metrics
    collector = MetricsCollector()
    metrics = collector.collect_metrics(state)

    # 1. Metric Cards (12 KPIs)
    render_metric_grid(metrics)

    st.markdown("---")

    # 2. Timeline
    render_execution_timeline_card(metrics.timeline_events)

    st.markdown("---")

    # 3. Graphs (5 Charts)
    render_all_dashboard_charts(metrics)

    if auto_refresh:
        import time
        time.sleep(3.0)
        st.rerun()
