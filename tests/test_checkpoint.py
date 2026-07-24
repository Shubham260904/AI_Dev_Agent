"""
Unit and Integration Tests for Checkpoint & Recovery System

Verifies:
1. CheckpointRecord model serialization & metadata capture
2. FileCheckpointStorage engine (saving, loading latest, stage filtering, clearing)
3. CheckpointManager facade (save, restore, rollback, workspace file snapshotting)
4. SOLID Dependency Inversion backend swappability
"""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from src.checkpoint.checkpoint_manager import CheckpointManager
from src.checkpoint.file_checkpoint_storage import FileCheckpointStorage
from src.checkpoint.models import CheckpointRecord, CheckpointStage
from src.checkpoint.storage_interface import BaseCheckpointStorage


class TestCheckpointSystem(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.checkpoint_dir = Path(self.temp_dir) / ".checkpoints"
        self.storage = FileCheckpointStorage(base_dir=self.checkpoint_dir)
        self.manager = CheckpointManager(storage=self.storage)

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_checkpoint_record_model(self):
        """Verify model validation and data export."""
        rec = CheckpointRecord(
            task_id="task-1",
            stage=CheckpointStage.PLANNING_COMPLETE.value,
            state={"plan": ["Step 1", "Step 2"], "current_step": 0},
            generated_files={"main.py": "print('hello')"},
            executor_selection="simple",
            logs=["Planner complete"],
        )
        self.assertIsNotNone(rec.checkpoint_id)
        self.assertEqual(rec.task_id, "task-1")
        self.assertEqual(rec.stage, "PLANNING_COMPLETE")
        self.assertEqual(rec.generated_files["main.py"], "print('hello')")
        
        d = rec.to_dict()
        self.assertEqual(d["executor_selection"], "simple")

    def test_file_storage_lifecycle(self):
        """Verify saving, stage query, latest retrieval, and clearing in storage backend."""
        cp1 = CheckpointRecord(
            task_id="task-test",
            stage=CheckpointStage.PLANNING_COMPLETE.value,
            state={"plan": ["step 1"]},
        )
        cp2 = CheckpointRecord(
            task_id="task-test",
            stage=CheckpointStage.ROUTING_COMPLETE.value,
            executor_selection="compiled",
        )
        self.storage.save_checkpoint(cp1)
        self.storage.save_checkpoint(cp2)

        checkpoints = self.storage.list_checkpoints("task-test")
        self.assertEqual(len(checkpoints), 2)

        latest = self.storage.get_latest_checkpoint("task-test")
        self.assertIsNotNone(latest)
        self.assertEqual(latest.stage, "ROUTING_COMPLETE")

        planning_cp = self.storage.get_checkpoint_by_stage("task-test", "PLANNING_COMPLETE")
        self.assertIsNotNone(planning_cp)
        self.assertEqual(planning_cp.stage, "PLANNING_COMPLETE")

        self.storage.clear_checkpoints("task-test")
        self.assertEqual(len(self.storage.list_checkpoints("task-test")), 0)

    def test_manager_save_and_restore(self):
        """Verify CheckpointManager facade save and restore."""
        state = {
            "requirement": "Build a Flask REST app",
            "plan": ["Create main.py"],
            "current_step": 0,
            "route": "web",
            "logs": ["Planning complete"],
        }
        cp = self.manager.save_checkpoint(
            task_id="task-flask",
            stage=CheckpointStage.PLANNING_COMPLETE.value,
            state=state,
            metadata={"source": "test"},
        )
        self.assertIsNotNone(cp)

        restored = self.manager.restore_checkpoint("task-flask")
        self.assertIsNotNone(restored)
        self.assertEqual(restored.stage, "PLANNING_COMPLETE")
        self.assertEqual(restored.planner_output["plan"], ["Create main.py"])
        self.assertEqual(restored.executor_selection, "web")

    def test_manager_rollback(self):
        """Verify step rollback functionality in CheckpointManager."""
        self.manager.save_checkpoint(
            task_id="task-roll",
            stage=CheckpointStage.PLANNING_COMPLETE.value,
            state={"step": 1},
        )
        self.manager.save_checkpoint(
            task_id="task-roll",
            stage=CheckpointStage.ROUTING_COMPLETE.value,
            state={"step": 2},
        )
        self.manager.save_checkpoint(
            task_id="task-roll",
            stage=CheckpointStage.CODE_GENERATED.value,
            state={"step": 3},
        )

        # Rollback 1 step -> should return ROUTING_COMPLETE
        rolled_back = self.manager.rollback("task-roll", steps_back=1)
        self.assertIsNotNone(rolled_back)
        self.assertEqual(rolled_back.stage, "ROUTING_COMPLETE")

        # Verify latest is now ROUTING_COMPLETE
        latest = self.manager.get_latest_checkpoint("task-roll")
        self.assertEqual(latest.stage, "ROUTING_COMPLETE")

    def test_swappable_storage_backend(self):
        """Verify SOLID Dependency Inversion by supplying a custom storage backend."""
        class CustomInMemoryCheckpointStorage(BaseCheckpointStorage):
            def __init__(self):
                self.records = []

            def save_checkpoint(self, checkpoint: CheckpointRecord) -> None:
                self.records.append(checkpoint)

            def get_latest_checkpoint(self, task_id: str):
                for r in reversed(self.records):
                    if r.task_id == task_id:
                        return r
                return None

            def get_checkpoint_by_stage(self, task_id: str, stage: str):
                for r in reversed(self.records):
                    if r.task_id == task_id and r.stage == stage:
                        return r
                return None

            def list_checkpoints(self, task_id: str):
                return [r for r in self.records if r.task_id == task_id]

            def delete_checkpoint(self, checkpoint_id: str) -> None:
                self.records = [r for r in self.records if r.checkpoint_id != checkpoint_id]

            def clear_checkpoints(self, task_id: str) -> None:
                self.records = [r for r in self.records if r.task_id != task_id]

        custom_storage = CustomInMemoryCheckpointStorage()
        manager = CheckpointManager(storage=custom_storage)

        manager.save_checkpoint(task_id="mock-task", stage="PLANNING_COMPLETE", state={"a": 1})
        latest = manager.get_latest_checkpoint("mock-task")
        self.assertIsNotNone(latest)
        self.assertEqual(latest.stage, "PLANNING_COMPLETE")

    def test_capture_and_restore_workspace_files(self):
        """Verify capture_workspace_files and restore_workspace_files tuple unpacking."""
        from src.tools.file_manager import set_active_workspace, create_or_update_file
        ws = Path(self.temp_dir) / "ws"
        ws.mkdir()
        set_active_workspace(ws)

        ok, msg, created = create_or_update_file("sample.txt", "hello world")
        self.assertTrue(ok)

        snapshot = self.manager.capture_workspace_files()
        self.assertIn("sample.txt", snapshot)
        self.assertEqual(snapshot["sample.txt"], "hello world")

        cp = CheckpointRecord(
            task_id="ws-task",
            stage="TEST",
            generated_files={"restored.txt": "restored content"},
        )
        restored = self.manager.restore_workspace_files(cp)
        self.assertIn("restored.txt", restored)

    def test_get_checkpoint_history(self):
        """Verify CheckpointManager.get_checkpoint_history retrieves chronologically sorted records."""
        self.manager.save_checkpoint(task_id="hist-task", stage="STAGE_1", state={"current_step": 1})
        self.manager.save_checkpoint(task_id="hist-task", stage="STAGE_2", state={"current_step": 2})

        history = self.manager.get_checkpoint_history("hist-task")
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0].stage, "STAGE_1")
        self.assertEqual(history[1].stage, "STAGE_2")


if __name__ == "__main__":
    unittest.main()
