"""
Checkpoint Manager - Facade & Recovery Engine

Provides automatic checkpoint saving, restoration, step rollback,
and workspace file recovery for AI Dev Agent.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.agent.state import AgentState
from src.checkpoint.file_checkpoint_storage import FileCheckpointStorage
from src.checkpoint.models import CheckpointRecord, CheckpointStage
from src.checkpoint.storage_interface import BaseCheckpointStorage
from src.tools.file_manager import create_or_update_file, get_active_workspace, list_created_files, read_file

logger = logging.getLogger(__name__)


class CheckpointManager:
    """
    Facade managing state & file checkpoints, automatic crash recovery, and rollbacks.
    Follows Dependency Inversion Principle by depending on BaseCheckpointStorage.
    """

    def __init__(self, storage: Optional[BaseCheckpointStorage] = None) -> None:
        """
        Initialize CheckpointManager with an optional custom storage engine.
        Defaults to FileCheckpointStorage if no storage engine is provided.
        """
        self.storage: BaseCheckpointStorage = storage or FileCheckpointStorage()

    def capture_workspace_files(self) -> Dict[str, str]:
        """
        Capture current workspace file relative paths and string contents.
        """
        files_snapshot: Dict[str, str] = {}
        workspace_dir = get_active_workspace()
        if not workspace_dir.exists():
            return files_snapshot

        try:
            created_files = list_created_files()
            for rel_path in created_files:
                try:
                    ok, content, _ = read_file(rel_path)
                    if ok and content is not None:
                        files_snapshot[rel_path] = content
                except Exception as exc:
                    logger.debug(f"Could not read file snapshot for {rel_path}: {exc}")
        except Exception as exc:
            logger.warning(f"Error capturing workspace files snapshot: {exc}")

        return files_snapshot

    def save_checkpoint(
        self,
        task_id: str,
        stage: str,
        state: AgentState | Dict[str, Any],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> CheckpointRecord:
        """
        Save an automatic checkpoint for the given task_id and stage.
        Captures state, workspace files snapshot, planner output, router choice, and logs.
        """
        if not task_id:
            task_id = "default_task"

        state_dict: Dict[str, Any] = dict(state) if isinstance(state, dict) else {}
        files_snapshot = self.capture_workspace_files()

        planner_output = {
            "plan": state_dict.get("plan", []),
            "project_type": state_dict.get("project_type"),
            "language": state_dict.get("language"),
            "needs_compilation": state_dict.get("needs_compilation"),
            "needs_server": state_dict.get("needs_server"),
            "needs_dependencies": state_dict.get("needs_dependencies"),
        }

        executor_selection: Optional[str] = state_dict.get("route") if isinstance(state_dict.get("route"), str) else None
        raw_logs = state_dict.get("logs", [])
        logs: List[str] = list(raw_logs) if isinstance(raw_logs, (list, tuple, set)) else []

        meta = {
            "current_step": state_dict.get("current_step", 0),
            "retry_count": state_dict.get("retry_count", 0),
            "is_complete": state_dict.get("is_complete", False),
            "final_status": state_dict.get("final_status"),
        }
        if metadata:
            meta.update(metadata)

        checkpoint = CheckpointRecord(
            task_id=task_id,
            stage=stage,
            state=state_dict,
            generated_files=files_snapshot,
            planner_output=planner_output,
            executor_selection=executor_selection,
            logs=logs,
            metadata=meta,
        )

        self.storage.save_checkpoint(checkpoint)
        logger.info(f"✓ Automatic Checkpoint saved: stage={stage} task_id={task_id}")
        return checkpoint

    def get_latest_checkpoint(self, task_id: str) -> Optional[CheckpointRecord]:
        """
        Get the latest checkpoint record for a task.
        """
        if not task_id:
            return None
        return self.storage.get_latest_checkpoint(task_id)

    def get_checkpoint_history(self, task_id: str = "") -> List[CheckpointRecord]:
        """
        Retrieve list of checkpoints for a given task ID (or across all tasks if task_id is empty).
        Checkpoints are returned in chronological order.
        """
        if task_id:
            return self.storage.list_checkpoints(task_id)

        # Fallback to 'default_task' or list across all task subdirectories
        checkpoints = self.storage.list_checkpoints("default_task")
        if checkpoints:
            return checkpoints

        if hasattr(self.storage, "base_dir") and isinstance(getattr(self.storage, "base_dir"), Path):
            base_dir: Path = getattr(self.storage, "base_dir")
            if base_dir.exists():
                all_cps: List[CheckpointRecord] = []
                for file in base_dir.rglob("*.json"):
                    try:
                        with open(file, "r", encoding="utf-8") as f:
                            data = json.load(f)
                            all_cps.append(CheckpointRecord(**data))
                    except Exception:
                        pass
                all_cps.sort(key=lambda cp: cp.created_at)
                return all_cps
        return []


    def restore_checkpoint(
        self,
        task_id: str,
        stage: Optional[str] = None,
    ) -> Optional[CheckpointRecord]:
        """
        Restore state and workspace files from the specified stage or latest checkpoint.
        """
        if not task_id:
            return None

        if stage:
            checkpoint = self.storage.get_checkpoint_by_stage(task_id, stage)
        else:
            checkpoint = self.storage.get_latest_checkpoint(task_id)

        if not checkpoint:
            logger.warning(f"No checkpoint found to restore for task_id={task_id} stage={stage}")
            return None

        # Restore workspace files onto disk
        self.restore_workspace_files(checkpoint)
        logger.info(f"Restored checkpoint: task_id={task_id} stage={checkpoint.stage}")
        return checkpoint

    def restore_workspace_files(self, checkpoint: CheckpointRecord) -> List[str]:
        """
        Write files snapshot back to active workspace directory.
        """
        restored_paths: List[str] = []
        if not checkpoint.generated_files:
            return restored_paths

        for rel_path, content in checkpoint.generated_files.items():
            try:
                ok, msg, _ = create_or_update_file(rel_path, content)
                if ok:
                    restored_paths.append(rel_path)
            except Exception as exc:
                logger.warning(f"Failed to restore workspace file {rel_path}: {exc}")

        logger.info(f"Restored {len(restored_paths)} workspace file(s) from checkpoint")
        return restored_paths

    def rollback(self, task_id: str, steps_back: int = 1) -> Optional[CheckpointRecord]:
        """
        Roll back to an earlier checkpoint `steps_back` steps prior to the latest.
        """
        checkpoints = self.storage.list_checkpoints(task_id)
        if not checkpoints:
            logger.warning(f"Cannot rollback: No checkpoints exist for task_id={task_id}")
            return None

        target_idx = max(0, len(checkpoints) - 1 - steps_back)
        target_checkpoint = checkpoints[target_idx]

        # Delete newer checkpoints after target
        for cp in checkpoints[target_idx + 1:]:
            self.storage.delete_checkpoint(cp.checkpoint_id)

        # Restore workspace files and return target checkpoint
        self.restore_workspace_files(target_checkpoint)
        logger.info(f"Rolled back {steps_back} step(s) to checkpoint: stage={target_checkpoint.stage}")
        return target_checkpoint

    def clear_checkpoints(self, task_id: str) -> None:
        """
        Clear all checkpoints for a given task ID.
        """
        self.storage.clear_checkpoints(task_id)
        logger.info(f"Cleared checkpoints for task_id={task_id}")
