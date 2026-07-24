"""
Checkpoint Storage Interface - Abstraction Layer

Enforces SOLID principles (Single Responsibility, Open/Closed, Dependency Inversion).
Any checkpoint storage engine (File, SQLite, Cloud S3/GCS) must implement this interface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Optional

from src.checkpoint.models import CheckpointRecord


class BaseCheckpointStorage(ABC):
    """
    Abstract Base Class for checkpoint storage backends.
    """

    @abstractmethod
    def save_checkpoint(self, checkpoint: CheckpointRecord) -> None:
        """
        Persist a checkpoint snapshot.
        """
        pass

    @abstractmethod
    def get_latest_checkpoint(self, task_id: str) -> Optional[CheckpointRecord]:
        """
        Retrieve the latest checkpoint record for a given task ID.
        """
        pass

    @abstractmethod
    def get_checkpoint_by_stage(self, task_id: str, stage: str) -> Optional[CheckpointRecord]:
        """
        Retrieve the latest checkpoint matching a specific lifecycle stage.
        """
        pass

    @abstractmethod
    def list_checkpoints(self, task_id: str) -> List[CheckpointRecord]:
        """
        List all saved checkpoints for a task ordered chronologically.
        """
        pass

    @abstractmethod
    def delete_checkpoint(self, checkpoint_id: str) -> None:
        """
        Delete a specific checkpoint record.
        """
        pass

    @abstractmethod
    def clear_checkpoints(self, task_id: str) -> None:
        """
        Remove all checkpoints for a task.
        """
        pass
