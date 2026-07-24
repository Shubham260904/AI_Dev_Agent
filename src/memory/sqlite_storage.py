"""
SQLite Memory Storage - Concrete SQLite Implementation of BaseMemoryStorage

Provides cross-session persistence, indexed database tables, JSON column serialization,
and text token similarity ranking for past tasks and error repair matching.
"""

from __future__ import annotations

import json
import os
import sqlite3
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from src.memory.models import RepairAttemptRecord, TaskMemoryRecord
from src.memory.storage_interface import BaseMemoryStorage

DEFAULT_DB_PATH = Path("src/memory/memory.db")


def _tokenize_text(text: str) -> Set[str]:
    """Extract lowercased alphanumeric tokens from text for keyword matching."""
    if not text:
        return set()
    tokens = re.findall(r"\w+", text.lower())
    return {t for t in tokens if len(t) > 1}


def _calculate_jaccard_similarity(tokens_a: Set[str], tokens_b: Set[str]) -> float:
    """Compute Jaccard similarity score between two token sets."""
    if not tokens_a or not tokens_b:
        return 0.0
    intersection = len(tokens_a.intersection(tokens_b))
    union = len(tokens_a.union(tokens_b))
    return intersection / union if union > 0 else 0.0


class SQLiteMemoryStorage(BaseMemoryStorage):
    """
    SQLite-backed persistent storage for task memory and repair attempts.
    """

    def __init__(self, db_path: Optional[str | Path] = None) -> None:
        if db_path is None:
            db_path = os.getenv("MEMORY_DB_PATH", str(DEFAULT_DB_PATH))
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        """Create and return a new SQLite database connection."""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        """Create tables and indexes if they do not exist."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY,
                    task_description TEXT NOT NULL,
                    language TEXT,
                    framework TEXT,
                    generated_files TEXT,
                    dependencies TEXT,
                    execution_logs TEXT,
                    repair_attempts TEXT,
                    successful_fixes TEXT,
                    failed_fixes TEXT,
                    completion_status TEXT,
                    timestamps TEXT,
                    created_at TEXT
                );
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS repair_attempts (
                    repair_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    error_message TEXT NOT NULL,
                    error_type TEXT,
                    fix_details TEXT,
                    is_success INTEGER NOT NULL,
                    timestamp TEXT NOT NULL
                );
                """
            )
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(completion_status);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_tasks_language ON tasks(language);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_repairs_task_id ON repair_attempts(task_id);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_repairs_success ON repair_attempts(is_success);")
            conn.commit()

    def save_task(self, task: TaskMemoryRecord) -> None:
        """Persist or update a task memory record."""
        data = task.to_dict()
        created_at = task.timestamps.get("created_at", "")
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO tasks (
                    task_id, task_description, language, framework,
                    generated_files, dependencies, execution_logs,
                    repair_attempts, successful_fixes, failed_fixes,
                    completion_status, timestamps, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    task_description=excluded.task_description,
                    language=excluded.language,
                    framework=excluded.framework,
                    generated_files=excluded.generated_files,
                    dependencies=excluded.dependencies,
                    execution_logs=excluded.execution_logs,
                    repair_attempts=excluded.repair_attempts,
                    successful_fixes=excluded.successful_fixes,
                    failed_fixes=excluded.failed_fixes,
                    completion_status=excluded.completion_status,
                    timestamps=excluded.timestamps;
                """,
                (
                    data["task_id"],
                    data["task_description"],
                    data.get("language"),
                    data.get("framework"),
                    json.dumps(data.get("generated_files", [])),
                    json.dumps(data.get("dependencies", [])),
                    json.dumps(data.get("execution_logs", [])),
                    json.dumps(data.get("repair_attempts", [])),
                    json.dumps(data.get("successful_fixes", [])),
                    json.dumps(data.get("failed_fixes", [])),
                    data.get("completion_status", "IN_PROGRESS"),
                    json.dumps(data.get("timestamps", {})),
                    created_at,
                ),
            )
            conn.commit()

    def load_task(self, task_id: str) -> Optional[TaskMemoryRecord]:
        """Retrieve a specific task memory record by ID."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM tasks WHERE task_id = ?", (task_id,))
            row = cursor.fetchone()
            if not row:
                return None
            return self._row_to_task(row)

    def _row_to_task(self, row: sqlite3.Row) -> TaskMemoryRecord:
        """Convert SQLite database row into TaskMemoryRecord instance."""
        return TaskMemoryRecord(
            task_id=row["task_id"],
            task_description=row["task_description"],
            language=row["language"],
            framework=row["framework"],
            generated_files=json.loads(row["generated_files"] or "[]"),
            dependencies=json.loads(row["dependencies"] or "[]"),
            execution_logs=json.loads(row["execution_logs"] or "[]"),
            repair_attempts=json.loads(row["repair_attempts"] or "[]"),
            successful_fixes=json.loads(row["successful_fixes"] or "[]"),
            failed_fixes=json.loads(row["failed_fixes"] or "[]"),
            completion_status=row["completion_status"],
            timestamps=json.loads(row["timestamps"] or "{}"),
        )

    def search_previous_tasks(
        self,
        query: str,
        limit: int = 3,
        language: Optional[str] = None,
    ) -> List[TaskMemoryRecord]:
        """Search for past task memory records matching query or language context."""
        query_tokens = _tokenize_text(query)
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if language:
                cursor.execute(
                    "SELECT * FROM tasks WHERE lower(language) = lower(?)", (language,)
                )
            else:
                cursor.execute("SELECT * FROM tasks")
            rows = cursor.fetchall()

        scored_tasks: List[tuple[float, TaskMemoryRecord]] = []
        for row in rows:
            task = self._row_to_task(row)
            text_corpus = f"{task.task_description} {task.language or ''} {task.framework or ''} {' '.join(task.dependencies)}"
            corpus_tokens = _tokenize_text(text_corpus)

            score = _calculate_jaccard_similarity(query_tokens, corpus_tokens)
            # Extra boost for matching completion_status SUCCESS
            if task.completion_status.upper() == "SUCCESS":
                score += 0.1
            if score > 0.0:
                scored_tasks.append((score, task))

        # Sort by score descending
        scored_tasks.sort(key=lambda item: item[0], reverse=True)
        return [task for _, task in scored_tasks[:limit]]

    def record_repair_attempt(self, repair: RepairAttemptRecord) -> None:
        """Record a repair attempt in repair_attempts table."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO repair_attempts (
                    repair_id, task_id, error_message, error_type,
                    fix_details, is_success, timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(repair_id) DO UPDATE SET
                    error_message=excluded.error_message,
                    error_type=excluded.error_type,
                    fix_details=excluded.fix_details,
                    is_success=excluded.is_success,
                    timestamp=excluded.timestamp;
                """,
                (
                    repair.repair_id,
                    repair.task_id,
                    repair.error_message,
                    repair.error_type,
                    json.dumps(repair.fix_details),
                    1 if repair.is_success else 0,
                    repair.timestamp,
                ),
            )
            conn.commit()

        # Update parent task if it exists
        task = self.load_task(repair.task_id)
        if task:
            repair_dict = repair.to_dict()
            task.repair_attempts.append(repair_dict)
            if repair.is_success:
                task.successful_fixes.append(repair_dict)
            else:
                task.failed_fixes.append(repair_dict)
            task.touch()
            self.save_task(task)

    def save_successful_fix(
        self,
        task_id: str,
        error_message: str,
        fix_details: Dict[str, Any] | str,
    ) -> None:
        """Save a successful repair fix associated with a task."""
        if isinstance(fix_details, str):
            fix_details = {"details": fix_details}
        repair = RepairAttemptRecord(
            task_id=task_id,
            error_message=error_message,
            fix_details=fix_details,
            is_success=True,
        )
        self.record_repair_attempt(repair)

    def get_similar_repairs(
        self,
        error_message: str,
        error_type: Optional[str] = None,
        limit: int = 3,
    ) -> List[RepairAttemptRecord]:
        """Search for past repair attempts matching error_message or error_type."""
        query_tokens = _tokenize_text(error_message)
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if error_type:
                cursor.execute(
                    "SELECT * FROM repair_attempts WHERE lower(error_type) = lower(?)",
                    (error_type,),
                )
            else:
                cursor.execute("SELECT * FROM repair_attempts")
            rows = cursor.fetchall()

        scored_repairs: List[tuple[float, RepairAttemptRecord]] = []
        for row in rows:
            repair = RepairAttemptRecord(
                repair_id=row["repair_id"],
                task_id=row["task_id"],
                error_message=row["error_message"],
                error_type=row["error_type"],
                fix_details=json.loads(row["fix_details"] or "{}"),
                is_success=bool(row["is_success"]),
                timestamp=row["timestamp"],
            )

            error_tokens = _tokenize_text(repair.error_message)
            score = _calculate_jaccard_similarity(query_tokens, error_tokens)

            # Prioritize successful fixes heavily
            if repair.is_success:
                score += 0.2

            if score > 0.0:
                scored_repairs.append((score, repair))

        scored_repairs.sort(key=lambda item: item[0], reverse=True)
        return [repair for _, repair in scored_repairs[:limit]]
