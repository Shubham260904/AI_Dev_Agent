"""
Root Cause Analyzer

Performs root cause classification and analysis on execution failures.
Translates raw error logs / ErrorAnalyzer output into a standardized,
structured JSON payload consumed by Fix Generator and executor nodes.

Supported standard error categories:
- Syntax Error
- Compilation Error
- Runtime Error
- Dependency Error
- Import Error
- Configuration Error
- Environment Error
- Logic Bug
- Permission Error
- API Failure

Never raises — returns a safe structured fall-back result if parsing or LLM fails.
"""

from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from langchain_core.messages import HumanMessage, SystemMessage

from src.agent.config import llm
from src.utils.json_parser import extract_json_object

logger = logging.getLogger(__name__)

# Standard classification categories required by contract
SYNTAX_ERROR = "Syntax Error"
COMPILATION_ERROR = "Compilation Error"
RUNTIME_ERROR = "Runtime Error"
DEPENDENCY_ERROR = "Dependency Error"
IMPORT_ERROR = "Import Error"
CONFIGURATION_ERROR = "Configuration Error"
ENVIRONMENT_ERROR = "Environment Error"
LOGIC_BUG = "Logic Bug"
PERMISSION_ERROR = "Permission Error"
API_FAILURE = "API Failure"

VALID_ERROR_TYPES = [
    SYNTAX_ERROR,
    COMPILATION_ERROR,
    RUNTIME_ERROR,
    DEPENDENCY_ERROR,
    IMPORT_ERROR,
    CONFIGURATION_ERROR,
    ENVIRONMENT_ERROR,
    LOGIC_BUG,
    PERMISSION_ERROR,
    API_FAILURE,
]


@dataclass
class RootCauseAnalysis:
    """
    Structured root cause payload for downstream consumption.
    """

    error_type: str
    root_cause: str
    confidence: float
    affected_files: List[str] = field(default_factory=list)
    recommended_fix_strategy: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "error_type": self.error_type,
            "root_cause": self.root_cause,
            "confidence": round(self.confidence, 2),
            "affected_files": self.affected_files,
            "recommended_fix_strategy": self.recommended_fix_strategy,
        }


# ---------------------------------------------------------------------------
# Deterministic Fallback Classification Patterns
# ---------------------------------------------------------------------------

_COMPILATION_COMMANDS = {"gcc", "g++", "clang", "clang++", "rustc", "javac", "go", "make", "cmake"}


def classify_error_type_deterministic(
    error_analysis: Optional[Dict[str, Any]] = None,
    stdout: str = "",
    stderr: str = "",
    command: str = "",
) -> str:
    """
    Classify an execution failure into one of the 10 standard categories
    using deterministic rules.
    """
    combined_log = f"{stdout}\n{stderr}".strip()
    raw_error_type = (error_analysis.get("error_type") if error_analysis else "") or ""
    cmd_base = command.strip().split()[0].lower() if command and command.strip() else ""

    # 1. Import Error
    if raw_error_type in ("ModuleNotFoundError", "ImportError") or re.search(
        r"ModuleNotFoundError|No module named|cannot import name", combined_log
    ):
        return IMPORT_ERROR

    # 2. Dependency Error
    if raw_error_type == "DependencyError" or re.search(
        r"Could not find a version|No matching distribution|Package .* not found|pip install",
        combined_log,
        re.IGNORECASE,
    ):
        return DEPENDENCY_ERROR

    # 3. Syntax Error
    if raw_error_type in ("SyntaxError", "IndentationError") or re.search(
        r"SyntaxError|IndentationError|invalid syntax|unexpected token", combined_log, re.IGNORECASE
    ):
        return SYNTAX_ERROR

    # 4. Logic Bug
    if raw_error_type in ("AssertionError",) or re.search(
        r"AssertionError|FAILED \(failures=|Test failed|expected .* got .*",
        combined_log,
        re.IGNORECASE,
    ):
        return LOGIC_BUG

    # 5. Compilation Error
    if cmd_base in _COMPILATION_COMMANDS or re.search(
        r"\bcompilation error\b|\bfatal error:|\bundefined reference to\b|\berror:\s*expected\b",
        combined_log,
        re.IGNORECASE,
    ):
        return COMPILATION_ERROR

    # 6. Permission Error
    if raw_error_type == "PermissionError" or re.search(
        r"Permission denied|Access is denied|EACCES", combined_log, re.IGNORECASE
    ):
        return PERMISSION_ERROR

    # 7. Environment Error
    if re.search(
        r"command not found|is not recognized as an internal or external command|executable file not found|PATH|No such file or directory",
        combined_log,
        re.IGNORECASE,
    ) and not raw_error_type.startswith("File"):
        return ENVIRONMENT_ERROR

    # 8. Configuration Error
    if re.search(
        r"ConfigError|yaml\.YAMLError|json\.decoder\.JSONDecodeError|invalid configuration|missing environment variable",
        combined_log,
        re.IGNORECASE,
    ):
        return CONFIGURATION_ERROR

    # 9. API Failure
    if raw_error_type in ("ConnectionError", "TimeoutError", "PortInUseError") or re.search(
        r"Connection refused|timed out|EADDRINUSE|HTTP 5\d\d|401 Unauthorized|403 Forbidden|RateLimitError",
        combined_log,
        re.IGNORECASE,
    ):
        return API_FAILURE

    # 10. Runtime Error (default for Python runtime exceptions)
    return RUNTIME_ERROR


def _extract_affected_files(
    stdout: str,
    stderr: str,
    file_path: str = "",
) -> List[str]:
    """Extract affected file paths from logs or single file context."""
    files: List[str] = []
    if file_path:
        files.append(file_path)

    combined = f"{stdout}\n{stderr}"
    # Match patterns like File "path/to/file.py", line 12
    matches = re.findall(r'File ["\']([^"\']+\.py)["\']', combined)
    for m in matches:
        if m not in files and not m.startswith("<"):
            files.append(m)

    return files


def build_fallback_root_cause(
    error_analysis: Optional[Dict[str, Any]] = None,
    stdout: str = "",
    stderr: str = "",
    command: str = "",
    file_path: str = "",
) -> RootCauseAnalysis:
    """Build a deterministic fallback RootCauseAnalysis object."""
    error_type = classify_error_type_deterministic(error_analysis, stdout, stderr, command)
    affected_files = _extract_affected_files(stdout, stderr, file_path)

    root_cause = (
        (error_analysis.get("root_cause") if error_analysis else "")
        or (error_analysis.get("error_message") if error_analysis else "")
        or (stderr.strip() or stdout.strip() or f"Failure running command '{command}'")
    )
    if len(root_cause) > 500:
        root_cause = root_cause[:497] + "..."

    recommended_fix_strategy = (
        (error_analysis.get("suggested_fix") if error_analysis else "")
        or f"Investigate and resolve {error_type} in {affected_files or ['project files']}."
    )

    return RootCauseAnalysis(
        error_type=error_type,
        root_cause=root_cause,
        confidence=0.85,
        affected_files=affected_files,
        recommended_fix_strategy=recommended_fix_strategy,
    )


# ---------------------------------------------------------------------------
# LLM Integration
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """You are a senior software debugging agent specializing in Root Cause Analysis.
Your job is to analyze execution logs, error output, and optional code context to determine the precise root cause of a failure.

Classify the error into EXACTLY ONE of the following error_type categories:
- "Syntax Error"
- "Compilation Error"
- "Runtime Error"
- "Dependency Error"
- "Import Error"
- "Configuration Error"
- "Environment Error"
- "Logic Bug"
- "Permission Error"
- "API Failure"

Respond with ONLY a valid JSON object with the following fields:
{
  "error_type": "<one of the 10 exact categories above>",
  "root_cause": "<detailed explanation of the fundamental root cause>",
  "confidence": <float between 0.0 and 1.0>,
  "affected_files": ["<file1>", "<file2>"],
  "recommended_fix_strategy": "<actionable high-level recommendation to fix>"
}
"""


def analyze_root_cause(
    error_analysis: Optional[Dict[str, Any]] = None,
    stdout: str = "",
    stderr: str = "",
    command: str = "",
    file_path: str = "",
    code_context: str = "",
) -> Dict[str, Any]:
    """
    Perform root cause classification and analysis on an execution failure.

    Combines deterministic rules + LLM analysis to produce a standardized JSON dict:
    {
      "error_type": "...",
      "root_cause": "...",
      "confidence": 0.93,
      "affected_files": [...],
      "recommended_fix_strategy": "..."
    }

    Guaranteed never to raise an unhandled exception.
    """
    fallback = build_fallback_root_cause(error_analysis, stdout, stderr, command, file_path)

    # If no LLM configured or logs empty, return fallback immediately
    combined_logs = f"Command: {command}\nSTDOUT:\n{stdout[:2000]}\nSTDERR:\n{stderr[:2000]}"
    if not stdout and not stderr and not error_analysis:
        return fallback.to_dict()

    try:
        user_prompt_parts = [
            f"Command executed: {command}",
            f"Execution Logs:\n{combined_logs}",
        ]
        if error_analysis:
            user_prompt_parts.append(
                f"Prior Error Analysis: type={error_analysis.get('error_type')}, "
                f"cause={error_analysis.get('root_cause')}"
            )
        if file_path:
            user_prompt_parts.append(f"Primary File Path: {file_path}")
        if code_context:
            user_prompt_parts.append(f"Code Context:\n{code_context[:2000]}")

        messages = [
            SystemMessage(content=_SYSTEM_PROMPT),
            HumanMessage(content="\n\n".join(user_prompt_parts)),
        ]

        response = llm.invoke(messages)
        raw_content = response.content if hasattr(response, "content") else str(response)
        content = raw_content if isinstance(raw_content, str) else str(raw_content)

        data = extract_json_object(content)
        if isinstance(data, dict) and "error_type" in data and "root_cause" in data:
            error_type = str(data.get("error_type", "")).strip()
            if error_type not in VALID_ERROR_TYPES:
                # Map or fallback error_type if LLM used a close variant
                error_type = fallback.error_type

            confidence = data.get("confidence", 0.90)
            try:
                confidence = max(0.0, min(1.0, float(confidence)))
            except (TypeError, ValueError):
                confidence = 0.90

            affected_files = data.get("affected_files", fallback.affected_files)
            if not isinstance(affected_files, list):
                affected_files = fallback.affected_files

            recommended_fix = str(
                data.get("recommended_fix_strategy", fallback.recommended_fix_strategy)
            ).strip()

            rca = RootCauseAnalysis(
                error_type=error_type,
                root_cause=str(data.get("root_cause", fallback.root_cause)).strip(),
                confidence=confidence,
                affected_files=affected_files,
                recommended_fix_strategy=recommended_fix,
            )
            logger.info(
                "Root Cause Analyzer: type=%r, confidence=%.2f", rca.error_type, rca.confidence
            )
            return rca.to_dict()

    except Exception as exc:
        logger.warning("Root Cause Analyzer LLM call failed: %s; using fallback", exc)

    return fallback.to_dict()
