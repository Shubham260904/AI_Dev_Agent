"""
File Checkpoint Storage - Disk-based JSON implementation of BaseCheckpointStorage

Persists checkpoint snapshots as JSON files under .checkpoints/ directory.
Supports cloud and SQLite extensions via BaseCheckpointStorage abstraction.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
from pathlib import Path
from typing import List, Optional

from src.checkpoint.models import CheckpointRecord
from src.checkpoint.storage_interface import BaseCheckpointStorage

logger = logging.getLogger(__name__)
DEFAULT_CHECKPOINT_DIR = Path(".checkpoints")


class FileCheckpointStorage(BaseCheckpointStorage):
    """
    Disk-based file storage engine for agent checkpoints.
    """

    def __init__(self, base_dir: Optional[str | Path] = None) -> None:
        if base_dir is None:
            base_dir = os.getenv("CHECKPOINT_DIR", str(DEFAULT_CHECKPOINT_DIR))
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _task_dir(self, task_id: str) -> Path:
        """Get or create directory path for a task's checkpoints."""
        task_dir = self.base_dir / task_id
        task_dir.mkdir(parents=True, exist_ok=True)
        return task_dir

    def save_checkpoint(self, checkpoint: CheckpointRecord) -> None:
        """Persist a checkpoint record as a JSON file."""
        task_dir = self._task_dir(checkpoint.task_id)
        filepath = task_dir / f"{checkpoint.created_at.replace(':', '-')}_{checkpoint.stage}_{checkpoint.checkpoint_id}.json"
        
        data = checkpoint.to_dict()
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        logger.info(f"Checkpoint saved: task={checkpoint.task_id} stage={checkpoint.stage} path={filepath.name}")

    def list_checkpoints(self, task_id: str) -> List[CheckpointRecord]:
        """List all saved checkpoints for a task ordered chronologically by created_at."""
        task_dir = self.base_dir / task_id
        if not task_dir.exists():
            return []

        checkpoints: List[CheckpointRecord] = []
        for file in task_dir.glob("*.json"):
            try:
                with open(file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    checkpoints.append(CheckpointRecord(**data))
            except Exception as exc:
                logger.warning(f"Error loading checkpoint file {file}: {exc}")

        # Sort by creation timestamp ascending
        checkpoints.sort(key=lambda cp: cp.created_at)
        return checkpoints

    def get_latest_checkpoint(self, task_id: str) -> Optional[CheckpointRecord]:
        """Retrieve the latest checkpoint record for a task."""
        checkpoints = self.list_checkpoints(task_id)
        return checkpoints[-1] if checkpoints else None

    def get_checkpoint_by_stage(self, task_id: str, stage: str) -> Optional[CheckpointRecord]:
        """Retrieve the latest checkpoint matching a specific stage."""
        checkpoints = [cp for cp in self.list_checkpoints(task_id) if cp.stage.upper() == stage.upper()]
        return checkpoints[-1] if checkpoints else None

    def delete_checkpoint(self, checkpoint_id: str) -> None:
        """Find and delete a specific checkpoint JSON file by ID."""
        for file in self.base_dir.rglob("*.json"):
            if checkpoint_id in file.name:
                try:
                    file.unlink()
                    logger.info(f"Deleted checkpoint {checkpoint_id}")
                except Exception as exc:
                    logger.warning(f"Failed deleting checkpoint file {file}: {exc}")

    def clear_checkpoints(self, task_id: str) -> None:
        """Remove all checkpoints for a task."""
        task_dir = self.base_dir / task_id
        if task_dir.exists():
            shutil.rmtree(task_dir, ignore_errors=True)
            logger.info(f"Cleared all checkpoints for task_id={task_id}")
