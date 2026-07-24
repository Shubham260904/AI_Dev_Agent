"""
Simple Executor — Agentic AI Workflow Node

An agentic node in the LangGraph workflow responsible for executing single plan steps 
for Python scripts and lightweight CLI tools.

Workflow Architecture:
1. Perception & State Evaluation: Validates current state context and step bounds.
2. Action Planning: Uses LLM agent code generator to map step requirements into concrete tool actions.
3. Tool Execution: Dispatches actions to file management and command execution tools.
4. Reflection & Feedback Loop: Evaluates tool execution outputs, logs feedback, and synthesizes state updates.
"""

from __future__ import annotations

import logging
from typing import List

from src.agent.nodes._executor_shared import (
    STATUS_FAILED,
    StepResult,
    build_success_delta,
    check_all_steps_done,
    check_empty_plan,
    extract_state_basics,
    generate_plan_for_step,
    handle_step_failure,
    make_delta,
    make_logger,
    write_file_if_needed,
)
from src.agent.state import AgentState
from src.tools.execution_manager import execute_command

logger = logging.getLogger(__name__)

# Execution tuning parameters
DEFAULT_TIMEOUT = 30
MAX_OUTPUT_PREVIEW = 200

# Valid tool actions in execution plan
OP_CREATE_FILE = "create_file"
OP_UPDATE_FILE = "update_file"
OP_RUN_COMMAND = "execute_command"
OP_VERIFY = "verify"
VALID_OPERATIONS = {OP_CREATE_FILE, OP_UPDATE_FILE, OP_RUN_COMMAND, OP_VERIFY}


from src.observability import observe_agent


@observe_agent("SimpleExecutor")
def simple_executor_node(state: AgentState) -> dict:
    """
    Agentic LangGraph node for executing simple Python and CLI steps.

    Guarantees:
    - Never raises: All exceptions are caught and converted to state deltas.
    - Full trace logging of agent operations and tool execution results.
    """
    new_logs: List[str] = []
    log = make_logger(new_logs)
    log("--- SIMPLE EXECUTOR AGENT ---")

    # Phase 1: Perception & State Evaluation
    try:
        s = extract_state_basics(state)
    except Exception as exc:
        logger.exception("State extraction failed catastrophically")
        log(f"CRITICAL: state extraction failed: {exc}", level=logging.ERROR)
        return make_delta(
            logs=new_logs,
            is_complete=True,
            final_status=STATUS_FAILED,
            last_error=f"State extraction failed: {exc}",
        )

    # Check terminal state conditions
    if (delta := check_empty_plan(s, new_logs, log)) is not None:
        return delta
    if (delta := check_all_steps_done(s, new_logs, log)) is not None:
        return delta

    step_description = s["plan"][s["current_step"]]
    log(f"Step {s['current_step'] + 1}/{len(s['plan'])}: {step_description}")

    # Phase 2 & 3: Action Planning & Tool Execution
    try:
        result = _execute_agentic_step(
            step_description=step_description,
            requirement=s["requirement"],
            plan=s["plan"],
            files_so_far=s["existing_files"],
            log=log,
        )
    except Exception as exc:
        logger.exception("Simple executor agent crashed during step execution")
        log(f"CRITICAL ERROR: {exc}", level=logging.ERROR)
        return handle_step_failure(
            base_logs=s["existing_logs"] + new_logs,
            base_files=s["existing_files"],
            retry_count=s["retry_count"],
            current_step=s["current_step"],
            total_steps=len(s["plan"]),
            step_description=step_description,
            error_msg=str(exc),
            stdout="",
            stderr=str(exc),
            command="<executor crashed>",
            file_path="",
            file_content="",
        )

    # Phase 4: Reflection & State Delta Synthesis
    if result.success:
        return build_success_delta(s, result, new_logs, log)

    return handle_step_failure(
        base_logs=s["existing_logs"] + new_logs,
        base_files=s["existing_files"] + result.files_created,
        retry_count=s["retry_count"],
        current_step=s["current_step"],
        total_steps=len(s["plan"]),
        step_description=step_description,
        error_msg=result.error_message,
        stdout=result.stdout,
        stderr=result.stderr,
        command=result.command,
        file_path=result.file_path,
        file_content=result.file_content,
    )


def _execute_agentic_step(
    *,
    step_description: str,
    requirement: str,
    plan: List[str],
    files_so_far: List[str],
    log,
) -> StepResult:
    """
    Core Agentic Step Execution Pipeline:
    1. Action Planning (LLM code generator)
    2. Operation Validation & Parsing
    3. File Management Tool Execution
    4. Command Execution Tool Execution & Result Verification
    """
    result = StepResult()

    # Step 1: Action Planning (Synthesize tool actions via LLM)
    log("[agent:plan] Generating tool action plan...")
    try:
        plan_dict = generate_plan_for_step(
            step_description, requirement, plan, files_so_far
        )
    except Exception as exc:
        log(f"[agent:plan] ✗ Code generator tool failed: {exc}", level=logging.ERROR)
        result.error_message = f"Code generator failed: {exc}"
        result.stderr = str(exc)
        return result

    if not isinstance(plan_dict, dict):
        msg = f"Code generator returned {type(plan_dict).__name__}, expected dict"
        log(f"[agent:plan] ✗ {msg}", level=logging.ERROR)
        result.error_message = msg
        result.stderr = msg
        return result

    # Step 2: Extract & Validate Tool Parameters Pythonically
    operation = str(plan_dict.get("operation") or "").strip()
    file_path = str(plan_dict.get("file_path") or "").strip()
    file_content = str(plan_dict.get("file_content") or "")
    command = str(plan_dict.get("command") or "").strip()

    result.plan = plan_dict
    result.command = command
    result.file_path = file_path
    result.file_content = file_content

    log(
        f"[agent:plan] operation='{operation}', file_path='{file_path or 'none'}', "
        f"has_command={bool(command)}"
    )

    # Verification checkpoint handling
    if operation == OP_VERIFY:
        log("[agent:verify] Verification step (no action required)")
        result.success = True
        result.verification_summary = "verify step (no action required)"
        return result

    if operation and operation not in VALID_OPERATIONS:
        msg = f"Unknown operation '{operation}'; expected one of {sorted(VALID_OPERATIONS)}"
        log(f"[agent:plan] ✗ {msg}", level=logging.ERROR)
        result.error_message = msg
        result.stderr = msg
        return result

    # Step 3: Tool Execution — File Management
    try:
        if not write_file_if_needed(file_path, file_content, result, log):
            return result
    except Exception as exc:
        log(f"[agent:file] ✗ File management tool crashed: {exc}", level=logging.ERROR)
        result.error_message = f"File write crashed: {exc}"
        result.stderr = str(exc)
        return result

    # Step 4: Tool Execution — Command Execution
    if not command:
        log("[agent:run] Skipped (no command specified)")
        result.success = True
        return result

    log(f"[agent:run] Executing: {command} (timeout={DEFAULT_TIMEOUT}s)")
    try:
        ok, stdout, stderr = execute_command(command, timeout=DEFAULT_TIMEOUT)
    except Exception as exc:
        log(f"[agent:run] ✗ Execution tool crashed: {exc}", level=logging.ERROR)
        result.error_message = f"Command execution crashed: {exc}"
        result.stderr = str(exc)
        return result

    result.stdout = stdout or ""
    result.stderr = stderr or ""

    # Step 5: Reflection & Outcome Evaluation
    if not ok:
        preview = (stderr or stdout or "").strip()[:MAX_OUTPUT_PREVIEW]
        log(f"[agent:run] ✗ Execution failed: {preview!r}", level=logging.ERROR)
        result.error_message = f"Command failed: {preview}"
        return result

    stdout_preview = (stdout or "").strip()[:MAX_OUTPUT_PREVIEW]
    log(f"[agent:run] ✓ Exit code 0 | output: {stdout_preview[:120]!r}")
    result.verification_summary = f"exit=0; stdout[:80]={stdout_preview[:80]!r}"
    result.success = True
    return result
