"""Immutable data models for parsed git history and compiled ledger reports."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

SCHEMA_VERSION = "1.0"

COMMIT_TYPE_ORDER: tuple[str, ...] = (
    "feat",
    "fix",
    "perf",
    "refactor",
    "docs",
    "test",
    "build",
    "ci",
    "style",
    "chore",
    "revert",
    "merge",
    "other",
)

COMMIT_TYPE_LABELS: dict[str, str] = {
    "feat": "Features",
    "fix": "Fixes",
    "perf": "Performance",
    "refactor": "Refactors",
    "docs": "Documentation",
    "test": "Tests",
    "build": "Build",
    "ci": "CI/CD",
    "style": "Style",
    "chore": "Chores",
    "revert": "Reverts",
    "merge": "Merges",
    "other": "Other",
}


@dataclass(frozen=True)
class FileStat:
    """Single file churn record extracted from ``git log --numstat``."""

    path: str
    additions: int
    deletions: int
    is_binary: bool = False
    area: str = "(root)"

    @property
    def churn(self) -> int:
        return self.additions + self.deletions

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "additions": self.additions,
            "deletions": self.deletions,
            "churn": self.churn,
            "is_binary": self.is_binary,
            "area": self.area,
        }


@dataclass(frozen=True)
class CommitRecord:
    """Normalized commit record parsed from git history."""

    repo: str
    sha: str
    short_sha: str
    author_name: str
    author_email: str
    committed_at: datetime
    subject: str
    body: str
    parents: tuple[str, ...]
    is_merge: bool
    pr_number: int | None
    commit_type: str
    scope: str | None
    breaking: bool
    clean_subject: str
    files: tuple[FileStat, ...]
    areas: tuple[str, ...]

    @property
    def additions(self) -> int:
        return sum(f.additions for f in self.files)

    @property
    def deletions(self) -> int:
        return sum(f.deletions for f in self.files)

    @property
    def churn(self) -> int:
        return self.additions + self.deletions

    @property
    def commit_date(self) -> str:
        return self.committed_at.date().isoformat()

    def to_dict(self) -> dict[str, Any]:
        return {
            "repo": self.repo,
            "sha": self.sha,
            "short_sha": self.short_sha,
            "author_name": self.author_name,
            "author_email": self.author_email,
            "committed_at": self.committed_at.isoformat(),
            "date": self.commit_date,
            "subject": self.subject,
            "clean_subject": self.clean_subject,
            "commit_type": self.commit_type,
            "scope": self.scope,
            "breaking": self.breaking,
            "is_merge": self.is_merge,
            "pr_number": self.pr_number,
            "additions": self.additions,
            "deletions": self.deletions,
            "churn": self.churn,
            "areas": list(self.areas),
            "files": [f.to_dict() for f in self.files],
        }


@dataclass(frozen=True)
class HotspotEntry:
    """Aggregated churn and touch frequency for a single file path."""

    repo: str
    path: str
    area: str
    touches: int
    additions: int
    deletions: int

    @property
    def churn(self) -> int:
        return self.additions + self.deletions

    def to_dict(self) -> dict[str, Any]:
        return {
            "repo": self.repo,
            "path": self.path,
            "area": self.area,
            "touches": self.touches,
            "additions": self.additions,
            "deletions": self.deletions,
            "churn": self.churn,
        }


@dataclass(frozen=True)
class AreaSummary:
    """Aggregated work metrics for a module/directory area."""

    area: str
    commits: int
    additions: int
    deletions: int
    files_touched: int

    @property
    def churn(self) -> int:
        return self.additions + self.deletions

    def to_dict(self) -> dict[str, Any]:
        return {
            "area": self.area,
            "commits": self.commits,
            "additions": self.additions,
            "deletions": self.deletions,
            "churn": self.churn,
            "files_touched": self.files_touched,
        }


@dataclass(frozen=True)
class RepoMetadata:
    """Basic metadata for a local git repository."""

    name: str
    path: str
    branch: str
    head_sha: str | None


@dataclass(frozen=True)
class RepoSummary:
    """Compiled metrics and commits for a single git repository."""

    name: str
    path: str
    branch: str
    commits: tuple[CommitRecord, ...]
    merge_count: int
    pr_numbers: tuple[int, ...]
    additions: int
    deletions: int
    active_days: tuple[str, ...]
    by_type: dict[str, int]
    by_area: tuple[AreaSummary, ...]
    hotspots: tuple[HotspotEntry, ...]

    @property
    def commit_count(self) -> int:
        return len(self.commits)

    @property
    def churn(self) -> int:
        return self.additions + self.deletions

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "path": self.path,
            "branch": self.branch,
            "commit_count": self.commit_count,
            "merge_count": self.merge_count,
            "pr_count": len(self.pr_numbers),
            "pr_numbers": list(self.pr_numbers),
            "additions": self.additions,
            "deletions": self.deletions,
            "churn": self.churn,
            "active_days": list(self.active_days),
            "active_day_count": len(self.active_days),
            "by_type": dict(self.by_type),
            "by_area": [a.to_dict() for a in self.by_area],
            "hotspots": [h.to_dict() for h in self.hotspots],
            "commits": [c.to_dict() for c in self.commits],
        }


@dataclass(frozen=True)
class LedgerReport:
    """Top-level compiled ledger spanning one or more repositories."""

    generated_at: datetime
    since: datetime
    until: datetime
    author_filters: tuple[str, ...]
    repos: tuple[RepoSummary, ...]
    total_commits: int
    total_merges: int
    total_prs: int
    total_additions: int
    total_deletions: int
    active_days: tuple[str, ...]
    by_type: dict[str, int]
    by_area: tuple[AreaSummary, ...]
    hotspots: tuple[HotspotEntry, ...]
    warnings: tuple[str, ...] = ()

    @property
    def total_churn(self) -> int:
        return self.total_additions + self.total_deletions

    @property
    def active_repo_count(self) -> int:
        return sum(1 for r in self.repos if r.commit_count > 0)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "generated_at": self.generated_at.isoformat(),
            "window": {
                "since": self.since.isoformat(),
                "until": self.until.isoformat(),
            },
            "author_filters": list(self.author_filters),
            "summary": {
                "repositories_scanned": len(self.repos),
                "repositories_active": self.active_repo_count,
                "total_commits": self.total_commits,
                "total_merges": self.total_merges,
                "total_prs": self.total_prs,
                "total_additions": self.total_additions,
                "total_deletions": self.total_deletions,
                "total_churn": self.total_churn,
                "active_days": list(self.active_days),
                "active_day_count": len(self.active_days),
                "by_type": dict(self.by_type),
            },
            "by_area": [a.to_dict() for a in self.by_area],
            "hotspots": [h.to_dict() for h in self.hotspots],
            "repositories": [r.to_dict() for r in self.repos],
            "warnings": list(self.warnings),
        }
