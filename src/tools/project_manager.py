"""
Project Manager — Multi-Project Directory Manager & Intent Router

Manages individual project subdirectories within `generated_projects/`.
Evaluates incoming requirements using LLM intent classification (with fallback)
to decide whether to update an existing project or create a new dedicated project directory.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

# pyrefly: ignore [missing-import]
from langchain_core.messages import HumanMessage, SystemMessage

from src.agent.config import llm
from src.tools.file_manager import get_active_workspace, set_active_workspace
from src.utils.json_parser import extract_json_object

logger = logging.getLogger(__name__)

PROJECTS_BASE_DIR = Path("generated_projects")


def get_all_projects() -> List[Dict]:
    """
    List all project directories in `generated_projects/`.
    Returns a list of dicts containing metadata for each project.
    """
    PROJECTS_BASE_DIR.mkdir(parents=True, exist_ok=True)
    projects = []
    for item in sorted(PROJECTS_BASE_DIR.iterdir()):
        if item.is_dir() and item.name != "current_project":
            meta_file = item / "project_info.json"
            if meta_file.exists():
                try:
                    meta = json.loads(meta_file.read_text(encoding="utf-8"))
                    meta["path"] = str(item.resolve())
                    projects.append(meta)
                    continue
                except Exception:
                    pass
            # Fallback if project_info.json missing or corrupted
            files = [f.name for f in item.iterdir() if f.is_file() and not f.name.startswith(".")]
            projects.append({
                "id": item.name,
                "folder_name": item.name,
                "path": str(item.resolve()),
                "title": item.name.replace("_", " ").title(),
                "initial_requirement": f"Project {item.name}",
                "history": [],
                "files": files,
            })
    return projects


def slugify(text: str, max_words: int = 4) -> str:
    """Convert text to a clean folder-friendly slug."""
    text = re.sub(r"[^\w\s-]", "", text.lower())
    words = text.split()[:max_words]
    slug = "_".join(words)
    return slug if slug else "project"


def resolve_project_workspace(requirement: str, force_project_id: Optional[str] = None) -> Path:
    """
    Determines whether `requirement` modifies an existing project or requires a new project.
    Sets the active workspace to that project folder and updates/creates `project_info.json`.
    Returns the resolved project Path.
    """
    existing_projects = get_all_projects()

    if force_project_id:
        for proj in existing_projects:
            if proj.get("id") == force_project_id or proj.get("folder_name") == force_project_id:
                proj_path = PROJECTS_BASE_DIR / proj["folder_name"]
                _update_project_metadata(proj_path, requirement)
                set_active_workspace(proj_path)
                logger.info("Forced workspace target: %s", proj["folder_name"])
                return proj_path.resolve()

    if not existing_projects:
        # First project ever created
        return _create_new_project("proj_1", requirement)

    # Classify intent using LLM
    match_id = _classify_project_intent(requirement, existing_projects)

    if match_id:
        # User prompt refers to an existing project
        for proj in existing_projects:
            if proj.get("id") == match_id or proj.get("folder_name") == match_id:
                proj_path = PROJECTS_BASE_DIR / proj["folder_name"]
                _update_project_metadata(proj_path, requirement)
                set_active_workspace(proj_path)
                logger.info("Targeting existing project: %s", proj["folder_name"])
                return proj_path.resolve()

    # Create new project
    next_idx = len(existing_projects) + 1
    proj_id = f"proj_{next_idx}"
    return _create_new_project(proj_id, requirement)


def sync_project_files_metadata(proj_dir: Optional[Path] = None) -> None:
    """Update file list in project_info.json for active workspace."""
    if proj_dir is None:
        proj_dir = get_active_workspace()

    meta_file = proj_dir / "project_info.json"
    if meta_file.exists():
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            files = [
                f.name for f in proj_dir.rglob("*")
                if f.is_file() and not f.name.startswith(".") and f.name != "project_info.json"
                and not any(part in (".git", "__pycache__", "node_modules", ".venv") for part in f.parts)
            ]
            meta["files"] = sorted(files)
            meta["updated_at"] = datetime.now().isoformat()
            meta_file.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        except Exception as exc:
            logger.warning("Failed to sync project metadata: %s", exc)


def _create_new_project(proj_id: str, requirement: str) -> Path:
    """Create a new project folder with metadata."""
    slug = slugify(requirement)
    folder_name = f"{proj_id}_{slug}"
    proj_dir = PROJECTS_BASE_DIR / folder_name
    proj_dir.mkdir(parents=True, exist_ok=True)

    meta = {
        "id": proj_id,
        "folder_name": folder_name,
        "path": str(proj_dir.resolve()),
        "title": slug.replace("_", " ").title(),
        "initial_requirement": requirement,
        "history": [{
            "prompt": requirement,
            "timestamp": datetime.now().isoformat(),
        }],
        "files": [],
        "created_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
    }

    meta_file = proj_dir / "project_info.json"
    meta_file.write_text(json.dumps(meta, indent=2), encoding="utf-8")

    set_active_workspace(proj_dir)
    logger.info("Created new project directory: %s", folder_name)
    return proj_dir.resolve()


def _update_project_metadata(proj_dir: Path, requirement: str) -> None:
    """Append prompt to history in project_info.json."""
    meta_file = proj_dir / "project_info.json"
    if meta_file.exists():
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            meta.setdefault("history", []).append({
                "prompt": requirement,
                "timestamp": datetime.now().isoformat(),
            })
            meta["updated_at"] = datetime.now().isoformat()
            meta_file.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        except Exception as exc:
            logger.warning("Failed to update metadata for %s: %s", proj_dir, exc)


def _classify_project_intent(requirement: str, existing_projects: List[Dict]) -> Optional[str]:
    """
    Asks LLM to match the requirement to an existing project ID or declare it new.
    Returns matched project_id or None.
    """
    proj_summaries = []
    for p in existing_projects:
        files_str = ", ".join(p.get("files", [])) or "no files yet"
        proj_summaries.append(
            f"- Project ID: {p['id']} (folder: '{p['folder_name']}')\n"
            f"  Initial requirement: \"{p.get('initial_requirement', '')}\"\n"
            f"  Existing files: [{files_str}]"
        )
    projects_text = "\n".join(proj_summaries)

    system_prompt = (
        "You are an intelligent Project Router. Your job is to decide whether a user's prompt "
        "is a MODIFICATION/UPDATE to an existing project OR a BRAND NEW project.\n\n"
        "Rules:\n"
        "1. If the user prompt explicitly refers to modifying, adding to, or continuing existing files/programs "
        "(e.g., 'modify this program...', 'add input handling to prime.py', 'change it to print fibonacci'), "
        "or is clearly an iteration on the topic of an existing project, return its Project ID.\n"
        "2. If the user prompt is about a completely different task (e.g. creating a FastAPI server when existing project is prime numbers), "
        "declare it as a NEW project (return null for matched_project_id).\n\n"
        "Respond ONLY with a JSON object:\n"
        "{\n"
        '  "is_continuation": true or false,\n'
        '  "matched_project_id": "proj_1" (or null if new)\n'
        "}"
    )

    user_text = (
        f"EXISTING PROJECTS:\n{projects_text}\n\n"
        f"NEW USER PROMPT:\n\"{requirement}\""
    )

    try:
        response = llm.invoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_text),
        ])
        raw = getattr(response, "content", "")
        parsed = extract_json_object(raw)
        if parsed.get("is_continuation") and parsed.get("matched_project_id"):
            return str(parsed["matched_project_id"])
    except Exception as exc:
        logger.warning("LLM project classification failed: %s, using fallback heuristics", exc)

    # Heuristic fallback if LLM call fails
    req_lower = requirement.lower()
    continuation_keywords = (
        "modify", "update", "change", "add", "fix", "improve",
        "this program", "this file", "the code", "instead",
    )
    if any(k in req_lower for k in continuation_keywords) and existing_projects:
        # Return the most recently updated project
        return existing_projects[-1]["id"]

    return None
