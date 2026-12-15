"""Subprocess wrapper for discovering local git repositories and querying commit logs."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from git_standup_ledger.models import RepoMetadata

GIT_LOG_FORMAT = "%x1e%H%x1f%h%x1f%an%x1f%ae%x1f%aI%x1f%P%x1f%s%x1f%b%x1f"

_SKIP_DIRS = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".tox",
        "dist",
        "build",
    }
)


class GitClientError(RuntimeError):
    """Raised when git is missing or a git repository command fails unexpectedly."""


def _run_git(repo_path: Path, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    cmd = ["git", "-C", str(repo_path), *args]
    try:
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except FileNotFoundError as exc:
        raise GitClientError("git executable was not found on PATH.") from exc


def is_git_repo(path: Path) -> bool:
    """Return True if ``path`` is the root of a git repository or worktree."""
    if not path.is_dir():
        return False
    git_marker = path / ".git"
    return git_marker.is_dir() or git_marker.is_file()


def resolve_repo_root(path: Path) -> Path | None:
    """Resolve the enclosing git repository root for ``path``, if any."""
    target = path if path.is_dir() else path.parent
    if not target.exists():
        return None
    proc = _run_git(target, ["rev-parse", "--show-toplevel"])
    if proc.returncode != 0:
        return None
    root_text = proc.stdout.strip()
    if not root_text:
        return None
    return Path(root_text).resolve()


def discover_repos(
    paths: Sequence[str | Path],
    *,
    recursive: bool = False,
    max_depth: int = 3,
) -> list[Path]:
    """Resolve one or more input paths into a deduplicated, sorted list of repo roots.

    When ``recursive=True``, directories are walked up to ``max_depth`` levels to locate
    nested git repositories. Otherwise, each path must be a git repository (or inside one).
    """
    if max_depth < 0:
        raise ValueError("max_depth must be >= 0.")

    discovered: dict[Path, None] = {}
    for raw in paths:
        candidate = Path(raw).expanduser().resolve()
        if not candidate.exists():
            raise GitClientError(f"Path does not exist: {raw}")

        if recursive and candidate.is_dir():
            if is_git_repo(candidate):
                discovered[candidate] = None
                continue

            base_depth = len(candidate.parts)
            for root, dirs, _files in os.walk(candidate):
                root_path = Path(root)
                depth = len(root_path.parts) - base_depth
                if is_git_repo(root_path):
                    discovered[root_path.resolve()] = None
                    dirs[:] = []
                    continue
                if depth >= max_depth:
                    dirs[:] = []
                    continue
                dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS)
            continue

        enclosing = resolve_repo_root(candidate)
        if enclosing is None:
            raise GitClientError(f"Not a git repository: {candidate}")
        discovered[enclosing] = None

    return sorted(discovered.keys(), key=lambda p: (p.name.lower(), str(p).lower()))


def get_repo_metadata(repo_path: Path) -> RepoMetadata:
    """Inspect repository name, current branch (or detached HEAD), and HEAD SHA."""
    resolved = repo_path.resolve()
    branch_proc = _run_git(resolved, ["rev-parse", "--abbrev-ref", "HEAD"])
    sha_proc = _run_git(resolved, ["rev-parse", "--short", "HEAD"])

    if branch_proc.returncode == 0:
        branch = branch_proc.stdout.strip() or "HEAD"
    else:
        sym_proc = _run_git(resolved, ["symbolic-ref", "--short", "HEAD"])
        branch = sym_proc.stdout.strip() if sym_proc.returncode == 0 else "(unborn)"

    head_sha = sha_proc.stdout.strip() if sha_proc.returncode == 0 else None
    if branch == "HEAD" and head_sha:
        branch = f"detached@{head_sha}"

    return RepoMetadata(
        name=resolved.name,
        path=str(resolved),
        branch=branch,
        head_sha=head_sha,
    )


def fetch_repo_log(
    repo_path: Path,
    *,
    since: datetime,
    until: datetime,
    authors: Sequence[str] = (),
    include_merges: bool = True,
    all_branches: bool = False,
    branch: str | None = None,
) -> tuple[str, str | None]:
    """Fetch formatted ``git log --numstat`` text for a single repository.

    Returns ``(stdout_text, warning_message)``. Unborn/empty repositories return an empty
    log and a human-readable warning rather than raising.
    """
    args: list[str] = [
        "log",
        "--numstat",
        "--date=iso-strict",
        "--no-color",
        f"--since={since.isoformat()}",
        f"--until={until.isoformat()}",
        f"--format={GIT_LOG_FORMAT}",
    ]

    if not include_merges:
        args.append("--no-merges")

    for author in authors:
        cleaned = author.strip()
        if cleaned:
            args.append(f"--author={cleaned}")

    if all_branches:
        args.append("--all")
    elif branch:
        args.append(branch)

    proc = _run_git(repo_path, args)
    if proc.returncode != 0:
        stderr = proc.stderr.strip()
        lowered = stderr.lower()
        if "does not have any commits yet" in lowered or "bad default revision 'head'" in lowered:
            return "", f"{repo_path.name}: repository has no commits yet."
        raise GitClientError(f"git log failed for {repo_path}: {stderr or 'unknown error'}")

    return proc.stdout, None
