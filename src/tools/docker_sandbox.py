"""
Docker Sandbox Manager

Executes agent commands inside an isolated Docker container sandbox.
Protects the local host system from unverified LLM-generated code.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# Default Docker image mappings for different toolchains
IMAGE_MAP: Dict[str, str] = {
    "python": "python:3.11-slim",
    "pip": "python:3.11-slim",
    "pytest": "python:3.11-slim",
    "gcc": "gcc:latest",
    "g++": "gcc:latest",
    "clang": "gcc:latest",
    "node": "node:20-slim",
    "npm": "node:20-slim",
    "npx": "node:20-slim",
    "go": "golang:1.21",
    "rustc": "rust:latest",
    "cargo": "rust:latest",
    "javac": "eclipse-temurin:21",
    "java": "eclipse-temurin:21",
}

DEFAULT_IMAGE: str = "python:3.11-slim"

_DOCKER_BIN_CACHE: Optional[str] = None


def _get_subprocess_flags() -> Dict[str, Any]:
    """Get subprocess flags for silent execution on Windows."""
    kwargs: Dict[str, Any] = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return kwargs


def find_docker_binary() -> Optional[str]:
    """
    Locates the Docker CLI binary on the host system.
    Searches standard system PATH as well as common Windows installation paths.
    Injects the discovered directory into os.environ['PATH'] so helper plugins work.
    """
    global _DOCKER_BIN_CACHE
    if _DOCKER_BIN_CACHE and os.path.exists(_DOCKER_BIN_CACHE):
        return _DOCKER_BIN_CACHE

    # 1. Check standard PATH
    found = shutil.which("docker") or shutil.which("docker.exe")
    if found:
        _DOCKER_BIN_CACHE = found
        return found

    # 2. Check common Windows installation paths
    candidate_paths: List[str] = []
    local_appdata = os.environ.get("LOCALAPPDATA", "")
    program_files = os.environ.get("PROGRAMFILES", r"C:\Program Files")
    program_files_x86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")

    if local_appdata:
        candidate_paths.extend([
            os.path.join(local_appdata, r"Programs\DockerDesktop\resources\bin\docker.exe"),
            os.path.join(local_appdata, r"Docker\resources\bin\docker.exe"),
        ])

    candidate_paths.extend([
        os.path.join(program_files, r"Docker\Docker\resources\bin\docker.exe"),
        os.path.join(program_files, r"Docker\resources\bin\docker.exe"),
        os.path.join(program_files_x86, r"Docker\Docker\resources\bin\docker.exe"),
    ])

    for path in candidate_paths:
        if os.path.isfile(path):
            bin_dir = os.path.dirname(path)
            current_path = os.environ.get("PATH", "")
            if bin_dir.lower() not in current_path.lower().split(os.pathsep):
                os.environ["PATH"] = bin_dir + os.pathsep + current_path
                logger.info("Added Docker bin directory to PATH: %s", bin_dir)

            _DOCKER_BIN_CACHE = path
            return path

    return None


def get_docker_status() -> Dict[str, Any]:
    """
    Returns detailed status of Docker CLI and Daemon.
    """
    docker_bin = find_docker_binary()
    if not docker_bin:
        return {
            "available": False,
            "binary_path": None,
            "error": "Docker CLI binary not found on host system or PATH.",
        }

    try:
        flags = _get_subprocess_flags()
        res = subprocess.run(
            [docker_bin, "info"],
            capture_output=True,
            timeout=5,
            text=True,
            encoding="utf-8",
            errors="replace",
            **flags,
        )
        if res.returncode == 0:
            return {
                "available": True,
                "binary_path": docker_bin,
                "error": None,
            }
        else:
            stderr_snippet = res.stderr.strip() or res.stdout.strip()
            return {
                "available": False,
                "binary_path": docker_bin,
                "error": f"Docker daemon error (exit code {res.returncode}): {stderr_snippet}",
            }
    except Exception as exc:
        return {
            "available": False,
            "binary_path": docker_bin,
            "error": f"Failed to connect to Docker daemon: {exc}",
        }


def is_docker_available() -> bool:
    """Check if Docker CLI is installed and the Docker daemon is responding."""
    status = get_docker_status()
    return status["available"]


def get_image_for_command(command: str) -> str:
    """Select the appropriate Docker image based on command binary."""
    cmd_lower = command.strip().lower()
    for tool, image in IMAGE_MAP.items():
        if cmd_lower.startswith(tool):
            return image
    return DEFAULT_IMAGE


def build_docker_run_args(
    command: str,
    workspace_path: Path,
    image: Optional[str] = None,
    memory_limit: str = "512m",
    cpu_limit: str = "1.0",
) -> List[str]:
    """Build command list for docker run."""
    if not image:
        image = get_image_for_command(command)

    docker_bin = find_docker_binary() or "docker"
    abs_workspace = workspace_path.resolve().as_posix()

    args = [
        docker_bin, "run", "--rm",
        "--memory", memory_limit,
        "--cpus", cpu_limit,
    ]

    if sys.platform != "win32":
        args.extend(["--security-opt", "no-new-privileges"])

    args.extend([
        "-v", f"{abs_workspace}:/workspace",
        "-w", "/workspace",
        image,
        "sh", "-c", command,
    ])

    return args


def run_command_in_docker(
    command: str,
    workspace_path: Path,
    timeout: int = 30,
    image: Optional[str] = None,
) -> Tuple[bool, str, str]:
    """
    Executes command inside a Docker sandbox container.
    Returns (success, stdout, stderr).
    """
    status = get_docker_status()
    if not status["available"]:
        err_msg = status.get("error") or "Docker daemon is not available."
        logger.warning("Docker Sandbox unavailable: %s", err_msg)
        return False, "", f"Docker execution unavailable: {err_msg}"

    docker_args = build_docker_run_args(command, workspace_path, image=image)
    logger.info("Executing in Docker Sandbox: %s", " ".join(docker_args))

    try:
        flags = _get_subprocess_flags()
        result = subprocess.run(
            docker_args,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
            **flags,
        )
        return result.returncode == 0, result.stdout or "", result.stderr or ""
    except subprocess.TimeoutExpired:
        return False, "", f"Docker execution timed out after {timeout} seconds"
    except Exception as exc:
        return False, "", f"Docker sandbox error: {exc}"
