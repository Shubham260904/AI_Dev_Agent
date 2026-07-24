"""
Unit and Integration Tests for Persistent Memory System

Verifies:
1. Structured memory record models (no raw chat history)
2. SQLite storage persistence across sessions
3. Task similarity search and ranking
4. Repair attempt matching and successful fix recording
5. SOLID compliance & backend swappability (BaseMemoryStorage ABC)
6. Integration prompt formatting
"""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from src.memory.models import RepairAttemptRecord, TaskMemoryRecord
from src.memory.storage_interface import BaseMemoryStorage
from src.memory.sqlite_storage import SQLiteMemoryStorage
from src.memory.memory_manager import MemoryManager


class TestPersistentMemory(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = Path(self.temp_dir) / "test_memory.db"

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_structured_models(self):
        """Verify structured data model constraints (no raw chat history)."""
        task = TaskMemoryRecord(
            task_description="Create a FastAPI REST endpoint",
            language="python",
            framework="fastapi",
            generated_files=["main.py", "requirements.txt"],
            dependencies=["fastapi", "uvicorn"],
        )
        self.assertIsNotNone(task.task_id)
        self.assertEqual(task.completion_status, "IN_PROGRESS")
        d = task.to_dict()
        self.assertIn("task_description", d)
        self.assertIn("generated_files", d)
        # Verify no raw chat history field is present
        self.assertNotIn("chat_history", d)
        self.assertNotIn("raw_messages", d)

    def test_sqlite_persistence(self):
        """Verify cross-session persistence in SQLite database."""
        storage1 = SQLiteMemoryStorage(db_path=self.db_path)
        manager1 = MemoryManager(storage=storage1)

        task = TaskMemoryRecord(
            task_id="task-123",
            task_description="Build a C++ binary search tree demo",
            language="cpp",
            generated_files=["main.cpp"],
            completion_status="SUCCESS",
        )
        manager1.save_task(task)

        # Re-open storage engine from same DB file (simulating new session)
        storage2 = SQLiteMemoryStorage(db_path=self.db_path)
        manager2 = MemoryManager(storage=storage2)

        loaded = manager2.load_task("task-123")
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.task_id, "task-123")
        self.assertEqual(loaded.task_description, "Build a C++ binary search tree demo")
        self.assertEqual(loaded.language, "cpp")
        self.assertEqual(loaded.completion_status, "SUCCESS")

    def test_search_previous_tasks(self):
        """Verify natural language similarity search over past tasks."""
        storage = SQLiteMemoryStorage(db_path=self.db_path)
        manager = MemoryManager(storage=storage)

        t1 = TaskMemoryRecord(
            task_description="Create a FastAPI weather endpoint service",
            language="python",
            framework="fastapi",
            generated_files=["main.py"],
            completion_status="SUCCESS",
        )
        t2 = TaskMemoryRecord(
            task_description="Write a Rust command line tool to count lines",
            language="rust",
            completion_status="SUCCESS",
        )
        t3 = TaskMemoryRecord(
            task_description="Create a Flask user authentication API",
            language="python",
            framework="flask",
            completion_status="SUCCESS",
        )
        manager.save_task(t1)
        manager.save_task(t2)
        manager.save_task(t3)

        # Query for FastAPI weather
        results = manager.search_previous_tasks("FastAPI weather service", limit=2)
        self.assertGreaterEqual(len(results), 1)
        self.assertEqual(results[0].framework, "fastapi")
        self.assertIn("weather", results[0].task_description.lower())

    def test_get_similar_repairs_and_save_successful_fix(self):
        """Verify saving successful repair fixes and retrieving similar repair recipes."""
        storage = SQLiteMemoryStorage(db_path=self.db_path)
        manager = MemoryManager(storage=storage)

        # Save a successful fix for missing uvicorn module
        manager.save_successful_fix(
            task_id="task-456",
            error_message="ModuleNotFoundError: No module named 'uvicorn'",
            fix_details={"type": "install_dependency", "target": "uvicorn"},
        )

        # Query for similar error
        similar_repairs = manager.get_similar_repairs("ModuleNotFoundError: No module named 'uvicorn'")
        self.assertGreaterEqual(len(similar_repairs), 1)
        repair = similar_repairs[0]
        self.assertTrue(repair.is_success)
        self.assertIn("uvicorn", repair.error_message)
        self.assertEqual(repair.fix_details.get("target"), "uvicorn")

    def test_swappable_storage_backend(self):
        """Verify SOLID Dependency Inversion by swapping in a custom in-memory backend."""
        class CustomInMemoryStorage(BaseMemoryStorage):
            def __init__(self):
                self.tasks = {}
                self.repairs = []

            def save_task(self, task: TaskMemoryRecord) -> None:
                self.tasks[task.task_id] = task

            def load_task(self, task_id: str):
                return self.tasks.get(task_id)

            def search_previous_tasks(self, query: str, limit: int = 3, language=None):
                return list(self.tasks.values())[:limit]

            def get_similar_repairs(self, error_message: str, error_type=None, limit: int = 3):
                return self.repairs[:limit]

            def save_successful_fix(self, task_id: str, error_message: str, fix_details):
                rec = RepairAttemptRecord(
                    task_id=task_id, error_message=error_message, fix_details=fix_details, is_success=True
                )
                self.repairs.append(rec)

            def record_repair_attempt(self, repair: RepairAttemptRecord) -> None:
                self.repairs.append(repair)

        custom_storage = CustomInMemoryStorage()
        manager = MemoryManager(storage=custom_storage)

        task = TaskMemoryRecord(task_id="custom-1", task_description="Custom storage test")
        manager.save_task(task)

        self.assertIsNotNone(manager.load_task("custom-1"))
        self.assertEqual(manager.load_task("custom-1").task_description, "Custom storage test")

    def test_format_prompts(self):
        """Verify prompt formatting helpers."""
        manager = MemoryManager(storage=SQLiteMemoryStorage(db_path=self.db_path))

        task = TaskMemoryRecord(
            task_description="Build a CLI tool",
            language="python",
            generated_files=["cli.py"],
            completion_status="SUCCESS",
        )
        prompt_str = manager.format_tasks_for_prompt([task])
        self.assertIn("PAST SIMILAR TASKS", prompt_str)
        self.assertIn("Build a CLI tool", prompt_str)

        repair = RepairAttemptRecord(
            task_id="t1",
            error_message="ImportError: missing package",
            fix_details={"type": "install_dependency", "target": "package"},
            is_success=True,
        )
        repair_str = manager.format_repairs_for_prompt([repair])
        self.assertIn("PAST REPAIR EXPERIENCES", repair_str)
        self.assertIn("ImportError", repair_str)


if __name__ == "__main__":
    unittest.main()
