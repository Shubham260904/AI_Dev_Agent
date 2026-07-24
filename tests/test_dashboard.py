"""
Unit Tests for Dashboard Metrics Collector
"""

import unittest
from unittest.mock import MagicMock

from src.dashboard.metrics_collector import DashboardMetrics, MetricsCollector
from src.observability.models import AgentExecutionLog


class TestDashboardMetricsCollector(unittest.TestCase):
    """Test suite for MetricsCollector."""

    def test_collect_metrics_defaults(self):
        """Test metrics collection with default/empty state."""
        collector = MetricsCollector()
        metrics = collector.collect_metrics({})
        self.assertIsInstance(metrics, DashboardMetrics)
        self.assertEqual(metrics.current_agent, "System Engine")
        self.assertGreaterEqual(metrics.success_rate, 0.0)

    def test_collect_metrics_active_state(self):
        """Test metrics collection with active execution state."""
        state = {
            "active_node": "compiled",
            "plan": ["Step 1: Write C++ code", "Step 2: Compile binary"],
            "current_step": 1,
            "retry_count": 2,
            "execution_id": "exec_test_123",
            "memory_context": "Task Memory: Previous C++ compile",
        }

        mock_obs = MagicMock()
        mock_log = AgentExecutionLog(
            execution_id="exec_test_123",
            agent_name="CompiledExecutor",
            decision="Compiled main.cpp",
            execution_time_ms=450.0,
            llm_tokens={"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            confidence=0.95,
        )
        mock_obs.get_timeline.return_value = [mock_log]
        mock_obs.get_all_executions.return_value = []

        collector = MetricsCollector(obs_mgr=mock_obs)
        metrics = collector.collect_metrics(state)

        self.assertEqual(metrics.current_agent, "Compiled Executor")
        self.assertEqual(metrics.execution_progress, 50.0)
        self.assertEqual(metrics.repair_attempts, 2)
        self.assertEqual(metrics.tokens_used, 150)
        self.assertEqual(metrics.execution_time_sec, 0.45)
        self.assertEqual(metrics.memory_hits, 1)
        self.assertEqual(metrics.confidence_score, 0.95)
        self.assertEqual(len(metrics.timeline_events), 1)

    def test_collect_metrics_checkpoint_status(self):
        """Test checkpoint status calculation with mock CheckpointManager."""
        mock_chk = MagicMock()
        mock_record = MagicMock()
        mock_record.metadata = {"current_step": 3}
        mock_record.stage = "CODE_GENERATED"
        mock_chk.get_checkpoint_history.return_value = [mock_record]

        collector = MetricsCollector(chk_mgr=mock_chk)
        metrics = collector.collect_metrics({"task_id": "t-1"})
        self.assertEqual(metrics.checkpoint_status, "Step 3 (CODE_GENERATED)")


if __name__ == "__main__":
    unittest.main()
