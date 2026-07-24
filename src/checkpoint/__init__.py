"""
Checkpoint & Recovery System Package

Provides automatic state persistence, workspace snapshotting, crash recovery,
and rollback capabilities for AI Dev Agent.
"""

from src.checkpoint.checkpoint_manager import CheckpointManager
from src.checkpoint.file_checkpoint_storage import FileCheckpointStorage
from src.checkpoint.models import CheckpointRecord, CheckpointStage
from src.checkpoint.storage_interface import BaseCheckpointStorage

__all__ = [
    "BaseCheckpointStorage",
    "FileCheckpointStorage",
    "CheckpointManager",
    "CheckpointRecord",
    "CheckpointStage",
]
