"""Parsers for git log streams, numstat rows, Conventional Commits, and module areas."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from git_standup_ledger.models import CommitRecord, FileStat

RECORD_SEP = "\x1e"
FIELD_SEP = "\x1f"

_CONVENTIONAL_RE = re.compile(
    r"^(?P<type>[a-zA-Z][a-zA-Z0-9_-]*)"
    r"(?:\((?P<scope>[^()\r\n]+)\))?"
    r"(?P<bang>!)?"
    r":\s*(?P<desc>.+?)\s*$"
)

_TYPE_ALIASES: dict[str, str] = {
    "feat": "feat",
    "feature": "feat",
    "fix": "fix",
    "bugfix": "fix",
    "hotfix": "fix",
    "perf": "perf",
    "refactor": "refactor",
    "docs": "docs",
    "doc": "docs",
    "test": "test",
    "tests": "test",
    "build": "build",
    "ci": "ci",
    "style": "style",
    "chore": "chore",
    "deps": "build",
    "revert": "revert",
}

_PR_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\(#(\d+)\)\s*$"),
    re.compile(r"\bMerge pull request #(\d+)\b", re.IGNORECASE),
    re.compile(r"\(pull request #(\d+)\)", re.IGNORECASE),
    re.compile(r"\bSee merge request [^\s!]+!(\d+)\b", re.IGNORECASE),
    re.compile(r"\bPR\s*#(\d+)\b", re.IGNORECASE),
)

_RENAME_BRACES_RE = re.compile(
    r"(?P<prefix>.*)\{(?P<old>[^{}]*?)\s*=>\s*(?P<new>[^{}]*?)\}(?P<suffix>.*)"
)

_CONTAINER_DIRS = frozenset({"src", "lib", "pkg", "packages", "apps", "services", "modules"})


def normalize_rename_path(raw_path: str) -> str:
    """Resolve git ``--numstat`` rename notation to the destination file path.

    Examples:
    - ``src/{old => new}/app.py`` -> ``src/new/app.py``
    - ``old/a.py => new/b.py`` -> ``new/b.py``
    - ``{ => sub}/file.py`` -> ``sub/file.py``
    """
    path = raw_path.strip()
    match = _RENAME_BRACES_RE.match(path)
    if match:
        combined = f"{match.group('prefix')}{match.group('new')}{match.group('suffix')}"
        return re.sub(r"/+", "/", combined).lstrip("/")

    if " => " in path:
        _, dest = path.split(" => ", 1)
        return re.sub(r"/+", "/", dest.strip()).lstrip("/")

    return path.replace("\\", "/")


def derive_module_area(path: str, depth: int = 2) -> str:
    """Map a repository-relative file path to a concise module area label."""
    normalized = normalize_rename_path(path).strip("/")
    if not normalized:
        return "(root)"

    parts = [segment for segment in normalized.split("/") if segment]
    if len(parts) <= 1:
        return "(root)"

    dir_parts = parts[:-1]
    effective_depth = max(1, depth)

    # Preserve one extra segment when the top directory is a generic container like "src".
    if dir_parts[0] in _CONTAINER_DIRS and len(dir_parts) > effective_depth:
        return "/".join(dir_parts[: effective_depth + 1])

    return "/".join(dir_parts[:effective_depth])


def extract_pr_number(subject: str, body: str = "") -> int | None:
    """Extract a pull/merge request number from commit subject or body."""
    for text in (subject, body):
        if not text:
            continue
        for pattern in _PR_PATTERNS:
            match = pattern.search(text)
            if match:
                return int(match.group(1))
    return None


def parse_conventional_subject(
    subject: str,
    body: str = "",
    *,
    is_merge: bool = False,
) -> tuple[str, str | None, bool, str]:
    """Parse Conventional Commit metadata from a commit subject and body.

    Returns ``(commit_type, scope, breaking, clean_subject)``.
    """
    trimmed = subject.strip()
    breaking_footer = (
        bool(re.search(r"^\s*BREAKING[ -]CHANGE\s*:", body, re.MULTILINE)) if body else False
    )

    match = _CONVENTIONAL_RE.match(trimmed)
    if match:
        raw_type = match.group("type").lower()
        canonical_type = _TYPE_ALIASES.get(raw_type)
        if canonical_type is not None:
            scope_raw = match.group("scope")
            scope = scope_raw.strip() if scope_raw and scope_raw.strip() else None
            breaking = bool(match.group("bang")) or breaking_footer
            clean_subject = match.group("desc").strip()
            return canonical_type, scope, breaking, clean_subject

    if trimmed.lower().startswith("revert "):
        return "revert", None, breaking_footer, trimmed

    if is_merge or trimmed.startswith("Merge "):
        return "merge", None, breaking_footer, trimmed

    return "other", None, breaking_footer, trimmed


def parse_numstat_line(line: str, *, area_depth: int = 2) -> FileStat | None:
    """Parse a single ``git log --numstat`` line."""
    if not line or "\t" not in line:
        return None
    parts = line.split("\t", 2)
    if len(parts) != 3:
        return None

    add_raw, del_raw, path_raw = parts
    path = normalize_rename_path(path_raw)
    if not path:
        return None

    if add_raw == "-" or del_raw == "-":
        return FileStat(
            path=path,
            additions=0,
            deletions=0,
            is_binary=True,
            area=derive_module_area(path, depth=area_depth),
        )

    try:
        additions = int(add_raw)
        deletions = int(del_raw)
    except ValueError:
        return None

    if additions < 0 or deletions < 0:
        return None

    return FileStat(
        path=path,
        additions=additions,
        deletions=deletions,
        is_binary=False,
        area=derive_module_area(path, depth=area_depth),
    )


def _parse_iso_datetime(value: str) -> datetime:
    cleaned = value.strip()
    if cleaned.endswith(("Z", "z")):
        cleaned = cleaned[:-1] + "+00:00"
    parsed = datetime.fromisoformat(cleaned)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


def parse_git_log(
    raw_output: str,
    repo_name: str,
    *,
    area_depth: int = 2,
) -> list[CommitRecord]:
    """Parse a ``git log --numstat`` output stream delimited by ASCII RS/US markers.

    Expected git format string:
    ``%x1e%H%x1f%h%x1f%an%x1f%ae%x1f%aI%x1f%P%x1f%s%x1f%b%x1f``
    """
    if not raw_output or RECORD_SEP not in raw_output:
        return []

    records: list[CommitRecord] = []
    chunks = raw_output.split(RECORD_SEP)

    for chunk in chunks:
        if not chunk.strip():
            continue
        fields = chunk.split(FIELD_SEP)
        if len(fields) < 9:
            continue

        sha = fields[0].strip()
        short_sha = fields[1].strip() or sha[:7]
        author_name = fields[2].strip()
        author_email = fields[3].strip()
        date_raw = fields[4].strip()
        parents_raw = fields[5].strip()
        subject = fields[6].strip()
        body = fields[7].strip()
        numstat_block = FIELD_SEP.join(fields[8:])

        if not sha or not date_raw:
            continue

        try:
            committed_at = _parse_iso_datetime(date_raw)
        except ValueError:
            continue

        parents = tuple(p for p in parents_raw.split() if p)
        is_merge = len(parents) > 1
        commit_type, scope, breaking, clean_subject = parse_conventional_subject(
            subject,
            body,
            is_merge=is_merge,
        )
        pr_number = extract_pr_number(subject, body)

        files: list[FileStat] = []
        for line in numstat_block.splitlines():
            stat = parse_numstat_line(line, area_depth=area_depth)
            if stat is not None:
                files.append(stat)

        areas = tuple(sorted({f.area for f in files}))
        records.append(
            CommitRecord(
                repo=repo_name,
                sha=sha,
                short_sha=short_sha,
                author_name=author_name,
                author_email=author_email,
                committed_at=committed_at,
                subject=subject,
                body=body,
                parents=parents,
                is_merge=is_merge,
                pr_number=pr_number,
                commit_type=commit_type,
                scope=scope,
                breaking=breaking,
                clean_subject=clean_subject,
                files=tuple(files),
                areas=areas,
            )
        )

    return records
