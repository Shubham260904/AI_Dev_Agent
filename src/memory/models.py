"""
Memory Data Models

Structured dataclasses / Pydantic models for memory management.
Never stores raw chat history; only structured metadata and lifecycle traces.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
# pyrefly: ignore [missing-import]
from pydantic import BaseModel, Field


def generate_id() -> str:
    """Generate a unique ID for tasks and repair records."""
    return str(uuid.uuid4())


def current_timestamp() -> str:
    """Get current UTC timestamp string in ISO 8601 format."""
    return datetime.now(timezone.utc).isoformat()


class RepairAttemptRecord(BaseModel):
    """
    Structured record of a single code repair attempt.
    """

    repair_id: str = Field(default_factory=generate_id)
    task_id: str
    error_message: str
    error_type: Optional[str] = None
    fix_details: Dict[str, Any] = Field(default_factory=dict)
    is_success: bool = False
    timestamp: str = Field(default_factory=current_timestamp)

    def to_dict(self) -> Dict[str, Any]:
        """Export model as dictionary."""
        return self.model_dump()


class TaskMemoryRecord(BaseModel):
    """
    Structured record of a complete autonomous engineering task lifecycle.
    """

    task_id: str = Field(default_factory=generate_id)
    task_description: str
    language: Optional[str] = None
    framework: Optional[str] = None
    generated_files: List[str] = Field(default_factory=list)
    dependencies: List[str] = Field(default_factory=list)
    execution_logs: List[str] = Field(default_factory=list)
    repair_attempts: List[Dict[str, Any]] = Field(default_factory=list)
    successful_fixes: List[Dict[str, Any]] = Field(default_factory=list)
    failed_fixes: List[Dict[str, Any]] = Field(default_factory=list)
    completion_status: str = "IN_PROGRESS"  # SUCCESS, FAILED, IN_PROGRESS
    timestamps: Dict[str, str] = Field(
        default_factory=lambda: {
            "created_at": current_timestamp(),
            "updated_at": current_timestamp(),
        }
    )

    def touch(self) -> None:
        """Update updated_at timestamp."""
        self.timestamps["updated_at"] = current_timestamp()

    def to_dict(self) -> Dict[str, Any]:
        """Export model as dictionary."""
        return self.model_dump()


class SimilarTaskResult(BaseModel):
    """Result wrapper for task similarity queries."""

    task: TaskMemoryRecord
    score: float


class SimilarRepairResult(BaseModel):
    """Result wrapper for repair attempt similarity queries."""

    repair: RepairAttemptRecord
    score: float
