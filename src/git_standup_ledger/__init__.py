"""git-standup-ledger: multi-repo git commit, merge, and churn compiler."""

from __future__ import annotations

__version__ = "0.1.0"

from git_standup_ledger.analyzer import (
    aggregate_ledger,
    build_repo_summary,
    compile_ledger,
    group_commits_by_day,
)
from git_standup_ledger.formatter import (
    render_hotspots,
    render_json,
    render_markdown,
    render_report,
    render_scan,
    render_slack,
)
from git_standup_ledger.models import (
    AreaSummary,
    CommitRecord,
    FileStat,
    HotspotEntry,
    LedgerReport,
    RepoMetadata,
    RepoSummary,
)
from git_standup_ledger.parser import (
    derive_module_area,
    extract_pr_number,
    parse_conventional_subject,
    parse_git_log,
)
from git_standup_ledger.timewindow import TimeWindow, parse_timestamp_spec, resolve_time_window

__all__ = [
    "__version__",
    "AreaSummary",
    "CommitRecord",
    "FileStat",
    "HotspotEntry",
    "LedgerReport",
    "RepoMetadata",
    "RepoSummary",
    "TimeWindow",
    "aggregate_ledger",
    "build_repo_summary",
    "compile_ledger",
    "derive_module_area",
    "extract_pr_number",
    "group_commits_by_day",
    "parse_conventional_subject",
    "parse_git_log",
    "parse_timestamp_spec",
    "render_hotspots",
    "render_json",
    "render_markdown",
    "render_report",
    "render_scan",
    "render_slack",
    "resolve_time_window",
]
