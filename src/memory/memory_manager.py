"""
Memory Manager - Primary Facade & Orchestrator for Persistent Memory

Exposes public memory APIs, integrates storage engine abstractions, and formats
stored experiences for downstream agent nodes (Planner, Fix Generator).
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from src.memory.models import RepairAttemptRecord, TaskMemoryRecord
from src.memory.sqlite_storage import SQLiteMemoryStorage
from src.memory.storage_interface import BaseMemoryStorage

logger = logging.getLogger(__name__)


class MemoryManager:
    """
    Facade class managing persistent storage of task records and code repair experiences.
    Follows Dependency Inversion Principle by depending on BaseMemoryStorage.
    """

    def __init__(self, storage: Optional[BaseMemoryStorage] = None) -> None:
        """
        Initialize MemoryManager with an optional custom storage engine.
        Defaults to SQLiteMemoryStorage if no engine is provided.
        """
        self.storage: BaseMemoryStorage = storage or SQLiteMemoryStorage()

    def save_task(self, task: TaskMemoryRecord | Dict[str, Any]) -> TaskMemoryRecord:
        """
        Save or update a task memory record. Accepts a TaskMemoryRecord instance or dict.
        """
        if isinstance(task, dict):
            task_record = TaskMemoryRecord(**task)
        else:
            task_record = task

        self.storage.save_task(task_record)
        logger.info(f"Task memory saved successfully: task_id={task_record.task_id}")
        return task_record

    def load_task(self, task_id: str) -> Optional[TaskMemoryRecord]:
        """
        Load a specific task record by its task ID.
        """
        return self.storage.load_task(task_id)

    def search_previous_tasks(
        self,
        query: str,
        limit: int = 3,
        language: Optional[str] = None,
    ) -> List[TaskMemoryRecord]:
        """
        Retrieve relevant past tasks matching natural language query or language.
        """
        if not query or not query.strip():
            return []
        return self.storage.search_previous_tasks(query=query, limit=limit, language=language)

    def get_similar_repairs(
        self,
        error_message: str,
        error_type: Optional[str] = None,
        limit: int = 3,
    ) -> List[RepairAttemptRecord]:
        """
        Retrieve relevant past code repair experiences matching an error message.
        """
        if not error_message or not error_message.strip():
            return []
        return self.storage.get_similar_repairs(
            error_message=error_message, error_type=error_type, limit=limit
        )

    def save_successful_fix(
        self,
        task_id: str,
        error_message: str,
        fix_details: Dict[str, Any] | str,
    ) -> None:
        """
        Record a verified successful fix for a task.
        """
        self.storage.save_successful_fix(
            task_id=task_id, error_message=error_message, fix_details=fix_details
        )
        logger.info(f"Successful repair fix saved for task_id={task_id}")

    def record_repair_attempt(
        self,
        task_id: str,
        error_message: str,
        fix_details: Dict[str, Any] | str,
        is_success: bool = False,
        error_type: Optional[str] = None,
    ) -> RepairAttemptRecord:
        """
        Record a repair attempt (whether successful or failed).
        """
        if isinstance(fix_details, str):
            fix_details = {"details": fix_details}

        repair = RepairAttemptRecord(
            task_id=task_id,
            error_message=error_message,
            error_type=error_type,
            fix_details=fix_details,
            is_success=is_success,
        )
        self.storage.record_repair_attempt(repair)
        return repair

    def format_tasks_for_prompt(self, tasks: List[TaskMemoryRecord]) -> str:
        """
        Format a list of past tasks into a clean context string for LLM planning prompts.
        """
        if not tasks:
            return ""

        lines = ["--- PAST SIMILAR TASKS & EXPERIENCES ---"]
        for idx, task in enumerate(tasks, start=1):
            lines.append(f"\nExample {idx}:")
            lines.append(f"• Task Description: {task.task_description}")
            if task.language:
                lines.append(f"• Language: {task.language}")
            if task.framework:
                lines.append(f"• Framework: {task.framework}")
            if task.generated_files:
                lines.append(f"• File Structure: {', '.join(task.generated_files)}")
            if task.dependencies:
                lines.append(f"• Dependencies: {', '.join(task.dependencies)}")
            lines.append(f"• Outcome: {task.completion_status}")
        lines.append("---------------------------------------\n")
        return "\n".join(lines)

    def format_repairs_for_prompt(self, repairs: List[RepairAttemptRecord]) -> str:
        """
        Format a list of past repair attempts into a context string for LLM fix generation prompts.
        """
        if not repairs:
            return ""

        lines = ["--- PAST REPAIR EXPERIENCES FOR SIMILAR ERRORS ---"]
        for idx, repair in enumerate(repairs, start=1):
            status = "SUCCESSFUL FIX" if repair.is_success else "FAILED FIX"
            lines.append(f"\nRepair Experience {idx} [{status}]:")
            lines.append(f"• Error Message: {repair.error_message}")
            if repair.error_type:
                lines.append(f"• Error Type: {repair.error_type}")
            lines.append(f"• Proven Solution/Fix Details: {repair.fix_details}")
        lines.append("--------------------------------------------------\n")
        return "\n".join(lines)
