import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

from app.config import get_settings


def detect_test_command(repo_root: Path) -> Optional[list[str]]:
    if (repo_root / "package.json").is_file():
        try:
            import json
            package = json.loads((repo_root / "package.json").read_text(encoding="utf-8"))
            scripts = package.get("scripts", {})
            if "test" in scripts:
                return ["npm", "test"]
        except Exception:
            pass
    if (repo_root / "pytest.ini").is_file() or (repo_root / "pyproject.toml").is_file():
        return ["python", "-m", "pytest", "-q"]
    if any(repo_root.glob("test_*.py")) or any(repo_root.glob("**/test_*.py")):
        return ["python", "-m", "pytest", "-q"]
    if (repo_root / "pom.xml").is_file():
        return ["mvn", "-q", "test"]
    if (repo_root / "build.gradle").is_file() or (repo_root / "build.gradle.kts").is_file():
        return ["gradle", "test"]
    return None


def copy_repo(repo_root: Path) -> Path:
    target = Path(tempfile.mkdtemp(prefix="patchpilot-sandbox-"))
    shutil.copytree(repo_root, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns(
        ".git", "node_modules", "dist", "__pycache__", ".venv", "venv"
    ))
    subprocess.run(["git", "init", "--quiet"], cwd=target, check=True, capture_output=True)
    subprocess.run(["git", "add", "-A"], cwd=target, check=True, capture_output=True)
    return target


def docker_available() -> bool:
    if shutil.which("docker") is None:
        return False
    try:
        result = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return result.returncode == 0
    except Exception:
        return False


def run_subprocess(command: list[str], cwd: Path, timeout: int) -> tuple[int, str]:
    try:
        result = subprocess.run(
            command,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
            env={**os.environ, "CI": "true", "NO_COLOR": "1"},
        )
        output = result.stdout + ("\n" + result.stderr if result.stderr else "")
        return result.returncode, output[-3000:]
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout.decode(errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = exc.stderr.decode(errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return 124, ((stdout + "\n" + stderr)[-3000:] or "Test run timed out")


def run_in_docker(command: list[str], repo_root: Path, timeout: int) -> tuple[int, str]:
    image = "node:20-bookworm-slim" if command[0] in {"npm", "npx"} else "python:3.11-slim"
    if command[0] in {"mvn", "gradle"}:
        image = "eclipse-temurin:21-jdk"
    docker_command = [
        "docker", "run", "--rm",
        "--network", "none",
        "--cpus", "1",
        "--memory", "1g",
        "--read-only",
        "-v", f"{repo_root.resolve()}:/workspace:ro",
        "-w", "/workspace",
        image,
    ] + command
    try:
        result = subprocess.run(
            docker_command,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        output = result.stdout + ("\n" + result.stderr if result.stderr else "")
        return result.returncode, output[-3000:]
    except subprocess.TimeoutExpired:
        return 124, "Test run timed out"
    except Exception as exc:
        return 127, str(exc)


def run_tests(repo_root: Path, command: list[str]) -> tuple[int, str]:
    settings = get_settings()
    if settings.sandbox_mode == "docker" and docker_available():
        return run_in_docker(command, repo_root, settings.test_timeout)
    return run_subprocess(command, repo_root, settings.test_timeout)
