"""
Storage Interface - Abstraction Layer for Persistent Memory

Enforces SOLID principles (Single Responsibility, Open/Closed, Dependency Inversion).
Any storage backend (SQLite, PostgreSQL, Redis, Vector DB) must implement this interface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from src.memory.models import RepairAttemptRecord, TaskMemoryRecord


class BaseMemoryStorage(ABC):
    """
    Abstract Base Class for persistent agent memory storage.
    """

    @abstractmethod
    def save_task(self, task: TaskMemoryRecord) -> None:
        """
        Persist or update a task memory record.
        """
        pass

    @abstractmethod
    def load_task(self, task_id: str) -> Optional[TaskMemoryRecord]:
        """
        Retrieve a specific task memory record by ID.
        """
        pass

    @abstractmethod
    def search_previous_tasks(
        self,
        query: str,
        limit: int = 3,
        language: Optional[str] = None,
    ) -> List[TaskMemoryRecord]:
        """
        Search for past task memory records matching query or language context.
        """
        pass

    @abstractmethod
    def get_similar_repairs(
        self,
        error_message: str,
        error_type: Optional[str] = None,
        limit: int = 3,
    ) -> List[RepairAttemptRecord]:
        """
        Search for past repair attempts matching an error message or error type.
        """
        pass

    @abstractmethod
    def save_successful_fix(
        self,
        task_id: str,
        error_message: str,
        fix_details: Dict[str, Any] | str,
    ) -> None:
        """
        Save a successful repair fix associated with a task.
        """
        pass

    @abstractmethod
    def record_repair_attempt(self, repair: RepairAttemptRecord) -> None:
        """
        Record a repair attempt (whether successful or failed).
        """
        pass
