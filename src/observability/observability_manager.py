"""
Centralized Observability Manager

Provides persistent storage, querying, timeline tracing, filtering,
and JSON export for structured agent logs.
"""

from __future__ import annotations

import contextlib
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.observability.models import AgentExecutionLog

DEFAULT_DB_PATH = Path(__file__).parent / "observability.db"


class ObservabilityManager:
    """
    Centralized storage and management for agent execution logs.
    Uses SQLite database with structured JSON fields for maximum querying flexibility.
    """

    _instance: Optional[ObservabilityManager] = None

    def __init__(self, db_path: Optional[Path | str] = None) -> None:
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @classmethod
    def get_instance(cls, db_path: Optional[Path | str] = None) -> ObservabilityManager:
        """Singleton accessor for default manager instance."""
        if cls._instance is None or db_path is not None:
            cls._instance = cls(db_path)
        return cls._instance

    @classmethod
    def reset_instance(cls) -> None:
        """Reset singleton instance (useful for testing)."""
        cls._instance = None

    @contextlib.contextmanager
    def _get_connection(self):
        """Open a database connection with dictionary-like row factory and auto-close."""
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_db(self) -> None:
        """Initialize database tables and indexes."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS agent_execution_logs (
                    log_id TEXT PRIMARY KEY,
                    execution_id TEXT NOT NULL,
                    agent_name TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    input TEXT NOT NULL,
                    output TEXT NOT NULL,
                    decision TEXT,
                    reasoning_summary TEXT,
                    execution_time_ms REAL NOT NULL,
                    llm_tokens TEXT NOT NULL,
                    confidence REAL
                );
                """
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_execution_id ON agent_execution_logs(execution_id);"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_agent_name ON agent_execution_logs(agent_name);"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_timestamp ON agent_execution_logs(timestamp);"
            )
            conn.commit()

    def _row_to_log(self, row: sqlite3.Row) -> AgentExecutionLog:
        """Convert SQLite row to AgentExecutionLog model."""
        row_dict = dict(row)
        try:
            row_dict["input"] = json.loads(row_dict["input"])
        except Exception:
            pass

        try:
            row_dict["output"] = json.loads(row_dict["output"])
        except Exception:
            pass

        try:
            row_dict["llm_tokens"] = json.loads(row_dict["llm_tokens"])
        except Exception:
            row_dict["llm_tokens"] = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

        return AgentExecutionLog(**row_dict)

    def log_agent_execution(self, log: AgentExecutionLog) -> None:
        """Store a structured agent execution log."""
        input_str = json.dumps(log.input) if not isinstance(log.input, str) else log.input
        output_str = json.dumps(log.output) if not isinstance(log.output, str) else log.output
        tokens_str = json.dumps(log.llm_tokens)

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT OR REPLACE INTO agent_execution_logs (
                    log_id, execution_id, agent_name, timestamp,
                    input, output, decision, reasoning_summary,
                    execution_time_ms, llm_tokens, confidence
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    log.log_id,
                    log.execution_id,
                    log.agent_name,
                    log.timestamp,
                    input_str,
                    output_str,
                    log.decision,
                    log.reasoning_summary,
                    log.execution_time_ms,
                    tokens_str,
                    log.confidence,
                ),
            )
            conn.commit()

    def get_timeline(self, execution_id: str) -> List[AgentExecutionLog]:
        """
        Retrieve all execution logs for a specific request execution_id,
        ordered chronologically by timestamp.
        """
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT * FROM agent_execution_logs
                WHERE execution_id = ?
                ORDER BY timestamp ASC, log_id ASC
                """,
                (execution_id,),
            )
            rows = cursor.fetchall()
            return [self._row_to_log(row) for row in rows]

    def filter_logs(
        self,
        execution_id: Optional[str] = None,
        agent_name: Optional[str] = None,
        min_confidence: Optional[float] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        limit: int = 100,
    ) -> List[AgentExecutionLog]:
        """Filter execution logs by criteria."""
        query = "SELECT * FROM agent_execution_logs WHERE 1=1"
        params: List[Any] = []

        if execution_id:
            query += " AND execution_id = ?"
            params.append(execution_id)

        if agent_name:
            query += " AND agent_name = ?"
            params.append(agent_name)

        if min_confidence is not None:
            query += " AND confidence >= ?"
            params.append(min_confidence)

        if start_time:
            query += " AND timestamp >= ?"
            params.append(start_time)

        if end_time:
            query += " AND timestamp <= ?"
            params.append(end_time)

        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, tuple(params))
            rows = cursor.fetchall()
            return [self._row_to_log(row) for row in rows]

    def search_logs(
        self,
        query_text: str,
        agent_name: Optional[str] = None,
        execution_id: Optional[str] = None,
        limit: int = 50,
    ) -> List[AgentExecutionLog]:
        """Search logs by text query across input, output, decision, and reasoning_summary."""
        query = """
            SELECT * FROM agent_execution_logs
            WHERE (
                input LIKE ? OR
                output LIKE ? OR
                decision LIKE ? OR
                reasoning_summary LIKE ? OR
                agent_name LIKE ?
            )
        """
        pattern = f"%{query_text}%"
        params: List[Any] = [pattern, pattern, pattern, pattern, pattern]

        if agent_name:
            query += " AND agent_name = ?"
            params.append(agent_name)

        if execution_id:
            query += " AND execution_id = ?"
            params.append(execution_id)

        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)

        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, tuple(params))
            rows = cursor.fetchall()
            return [self._row_to_log(row) for row in rows]

    def get_all_executions(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Get summarized list of execution IDs with step counts and timestamps."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT
                    execution_id,
                    COUNT(*) as step_count,
                    MIN(timestamp) as started_at,
                    MAX(timestamp) as last_updated,
                    TOTAL(execution_time_ms) as total_duration_ms,
                    GROUP_CONCAT(DISTINCT agent_name) as agents_involved
                FROM agent_execution_logs
                GROUP BY execution_id
                ORDER BY MIN(timestamp) DESC
                LIMIT ?
                """,
                (limit,),
            )
            rows = cursor.fetchall()
            return [dict(row) for row in rows]

    def export_to_json(
        self, filepath: Optional[Path | str] = None, execution_id: Optional[str] = None
    ) -> str:
        """Export logs to JSON string or file."""
        if execution_id:
            logs = self.get_timeline(execution_id)
        else:
            logs = self.filter_logs(limit=1000)

        export_data = [log.to_dict() for log in logs]
        json_str = json.dumps(export_data, indent=2)

        if filepath:
            out_path = Path(filepath)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json_str, encoding="utf-8")

        return json_str

    def clear_logs(self) -> None:
        """Clear all stored logs (used for resetting/testing)."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM agent_execution_logs;")
            conn.commit()
