"""
Checkpoint Data Models

Structured dataclasses / Pydantic models for checkpoint records.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
# pyrefly: ignore [missing-import]
from pydantic import BaseModel, Field


class CheckpointStage(str, Enum):
    """Supported checkpoint lifecycle stages."""

    PLANNING_COMPLETE = "PLANNING_COMPLETE"
    ROUTING_COMPLETE = "ROUTING_COMPLETE"
    CODE_GENERATED = "CODE_GENERATED"
    EXECUTION_COMPLETE = "EXECUTION_COMPLETE"
    FIX_SUCCESSFUL = "FIX_SUCCESSFUL"
    FINAL_COMPLETION = "FINAL_COMPLETION"


def generate_id() -> str:
    """Generate a unique ID for checkpoint records."""
    return str(uuid.uuid4())


def current_timestamp() -> str:
    """Get current UTC timestamp string in ISO 8601 format."""
    return datetime.now(timezone.utc).isoformat()


class CheckpointRecord(BaseModel):
    """
    Structured snapshot record of agent state and workspace files at a checkpoint stage.
    """

    checkpoint_id: str = Field(default_factory=generate_id)
    task_id: str
    stage: str  # CheckpointStage value
    state: Dict[str, Any] = Field(default_factory=dict)
    generated_files: Dict[str, str] = Field(default_factory=dict)  # path -> content
    planner_output: Dict[str, Any] = Field(default_factory=dict)
    executor_selection: Optional[str] = None  # route ("simple", "compiled", "web")
    logs: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=current_timestamp)

    def to_dict(self) -> Dict[str, Any]:
        """Export model as dictionary."""
        return self.model_dump()
