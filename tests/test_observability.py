"""
Unit tests for Enterprise Observability System.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.observability.decorator import observe_agent
from src.observability.models import AgentExecutionLog, generate_execution_id, generate_log_id
from src.observability.observability_manager import ObservabilityManager


class TestObservability(unittest.TestCase):

    def setUp(self):
        """Create a temporary database file for isolated testing."""
        self.temp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db_path = Path(self.temp_dir.name) / "test_observability.db"
        self.obs_mgr = ObservabilityManager(self.db_path)

    def tearDown(self):
        """Clean up temporary resources."""
        ObservabilityManager.reset_instance()
        self.temp_dir.cleanup()

    def test_log_model_defaults(self):
        """Test AgentExecutionLog model creation and default values."""
        log = AgentExecutionLog(
            agent_name="TestAgent",
            input={"req": "Build CLI tool"},
            output={"status": "ok"},
            decision="Selected CLI",
            reasoning_summary="Simple python script required",
            execution_time_ms=12.5,
            confidence=0.95,
        )
        self.assertTrue(log.log_id.startswith("") and len(log.log_id) > 0)
        self.assertTrue(log.execution_id.startswith("exec_"))
        self.assertEqual(log.agent_name, "TestAgent")
        self.assertEqual(log.execution_time_ms, 12.5)
        self.assertEqual(log.confidence, 0.95)

    def test_observability_manager_log_and_timeline(self):
        """Test logging executions and retrieving chronological timeline."""
        exec_id = generate_execution_id()

        log1 = AgentExecutionLog(
            execution_id=exec_id,
            agent_name="Planner",
            input={"requirement": "Create HTTP server"},
            output={"plan": ["Step 1", "Step 2"], "project_type": "application"},
            decision="Generated 2 step plan",
            reasoning_summary="Web application detected",
            execution_time_ms=150.0,
        )
        log2 = AgentExecutionLog(
            execution_id=exec_id,
            agent_name="Router",
            input={"project_type": "application"},
            output={"route": "web"},
            decision="Selected route: web",
            reasoning_summary="needs_server=True",
            execution_time_ms=5.0,
        )

        self.obs_mgr.log_agent_execution(log1)
        self.obs_mgr.log_agent_execution(log2)

        timeline = self.obs_mgr.get_timeline(exec_id)
        self.assertEqual(len(timeline), 2)
        self.assertEqual(timeline[0].agent_name, "Planner")
        self.assertEqual(timeline[1].agent_name, "Router")
        self.assertEqual(timeline[1].decision, "Selected route: web")

    def test_search_and_filter_logs(self):
        """Test search and filtering functionality in ObservabilityManager."""
        exec_id = generate_execution_id()
        log = AgentExecutionLog(
            execution_id=exec_id,
            agent_name="CompiledExecutor",
            input={"command": "gcc main.c"},
            output={"stdout": "Compilation succeeded"},
            decision="Compiled binary main",
            reasoning_summary="GCC compilation phase completed",
            execution_time_ms=320.0,
            confidence=0.99,
        )
        self.obs_mgr.log_agent_execution(log)

        # Search query matching reasoning
        results = self.obs_mgr.search_logs(query_text="GCC compilation")
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].agent_name, "CompiledExecutor")

        # Search query matching agent_name filter
        filtered = self.obs_mgr.filter_logs(agent_name="CompiledExecutor", min_confidence=0.9)
        self.assertEqual(len(filtered), 1)

        # Non-matching filter
        empty = self.obs_mgr.filter_logs(agent_name="NonExistentAgent")
        self.assertEqual(len(empty), 0)

    def test_json_export(self):
        """Test exporting observability logs to JSON string and file."""
        exec_id = generate_execution_id()
        log = AgentExecutionLog(
            execution_id=exec_id,
            agent_name="Planner",
            input={"req": "Hello world"},
            output={"plan": ["Write hello.py"]},
            decision="Plan created",
            execution_time_ms=45.0,
        )
        self.obs_mgr.log_agent_execution(log)

        # String export
        json_str = self.obs_mgr.export_to_json(execution_id=exec_id)
        parsed = json.loads(json_str)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["agent_name"], "Planner")

        # File export
        out_file = Path(self.temp_dir.name) / "exported_logs.json"
        self.obs_mgr.export_to_json(filepath=out_file, execution_id=exec_id)
        self.assertTrue(out_file.exists())
        file_content = json.loads(out_file.read_text(encoding="utf-8"))
        self.assertEqual(len(file_content), 1)

    def test_observe_agent_decorator(self):
        """Test that @observe_agent decorates node, measures timing, and propagates execution_id."""
        exec_id = generate_execution_id()

        @observe_agent("TestNode", manager=self.obs_mgr)
        def sample_node(state: dict) -> dict:
            return {"route": "simple", "current_step": 1}

        initial_state = {"requirement": "Test req", "execution_id": exec_id}
        delta = sample_node(initial_state)

        self.assertEqual(delta.get("route"), "simple")
        self.assertEqual(delta.get("execution_id"), exec_id)

        timeline = self.obs_mgr.get_timeline(exec_id)
        self.assertEqual(len(timeline), 1)
        self.assertEqual(timeline[0].agent_name, "TestNode")
        self.assertEqual(timeline[0].execution_id, exec_id)
        self.assertTrue(timeline[0].execution_time_ms >= 0.0)

    def test_observe_agent_decorator_error_safety(self):
        """Verify that errors inside observation logging never crash node execution."""
        class FaultyManager:
            def log_agent_execution(self, log):
                raise RuntimeError("Simulated Database Error")

        @observe_agent("ResilientNode", manager=FaultyManager())
        def resilient_node(state: dict) -> dict:
            return {"status": "success"}

        # Node execution should complete cleanly despite logger throwing exception
        res = resilient_node({"requirement": "test"})
        self.assertEqual(res.get("status"), "success")


if __name__ == "__main__":
    unittest.main()
