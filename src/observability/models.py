"""
Observability Data Models

Structured dataclasses / Pydantic models for agent execution logs.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Union
# pyrefly: ignore [missing-import]
from pydantic import BaseModel, Field


def generate_log_id() -> str:
    """Generate a unique ID for a log entry."""
    return str(uuid.uuid4())


def generate_execution_id() -> str:
    """Generate a unique trace execution ID for an end-to-end request."""
    return f"exec_{uuid.uuid4().hex[:12]}"


def current_timestamp() -> str:
    """Get current UTC timestamp string in ISO 8601 format."""
    return datetime.now(timezone.utc).isoformat()


class AgentExecutionLog(BaseModel):
    """
    Structured log record for a single agent node execution.
    """

    log_id: str = Field(default_factory=generate_log_id)
    execution_id: str = Field(default_factory=generate_execution_id)
    agent_name: str
    timestamp: str = Field(default_factory=current_timestamp)
    input: Union[Dict[str, Any], str] = Field(default_factory=dict)
    output: Union[Dict[str, Any], str] = Field(default_factory=dict)
    decision: Optional[str] = None
    reasoning_summary: Optional[str] = None
    execution_time_ms: float = 0.0
    llm_tokens: Dict[str, int] = Field(
        default_factory=lambda: {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        }
    )
    confidence: Optional[float] = 1.0

    def to_dict(self) -> Dict[str, Any]:
        """Export model as dictionary."""
        return self.model_dump()
