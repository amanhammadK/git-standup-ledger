"""Aggregation and metrics engine for multi-repository git ledgers."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from git_standup_ledger.git_client import discover_repos, fetch_repo_log, get_repo_metadata
from git_standup_ledger.models import (
    COMMIT_TYPE_ORDER,
    AreaSummary,
    CommitRecord,
    HotspotEntry,
    LedgerReport,
    RepoSummary,
)
from git_standup_ledger.parser import parse_git_log
from git_standup_ledger.timewindow import resolve_time_window


def _sort_type_counts(counts: dict[str, int]) -> dict[str, int]:
    order_index = {name: idx for idx, name in enumerate(COMMIT_TYPE_ORDER)}
    return dict(
        sorted(
            counts.items(),
            key=lambda item: (order_index.get(item[0], len(COMMIT_TYPE_ORDER)), item[0]),
        )
    )


def _aggregate_areas(commits: Sequence[CommitRecord]) -> tuple[AreaSummary, ...]:
    area_commits: dict[str, int] = defaultdict(int)
    area_additions: dict[str, int] = defaultdict(int)
    area_deletions: dict[str, int] = defaultdict(int)
    area_files: dict[str, set[tuple[str, str]]] = defaultdict(set)

    for commit in commits:
        for area in commit.areas:
            area_commits[area] += 1
        for file_stat in commit.files:
            area_additions[file_stat.area] += file_stat.additions
            area_deletions[file_stat.area] += file_stat.deletions
            area_files[file_stat.area].add((commit.repo, file_stat.path))

    summaries = [
        AreaSummary(
            area=area,
            commits=area_commits[area],
            additions=area_additions[area],
            deletions=area_deletions[area],
            files_touched=len(area_files[area]),
        )
        for area in area_commits
    ]
    summaries.sort(key=lambda item: (-item.commits, -item.churn, item.area))
    return tuple(summaries)


def _aggregate_hotspots(
    commits: Sequence[CommitRecord],
    *,
    top_n: int,
) -> tuple[HotspotEntry, ...]:
    if top_n <= 0:
        return ()

    touches: dict[tuple[str, str], int] = defaultdict(int)
    additions: dict[tuple[str, str], int] = defaultdict(int)
    deletions: dict[tuple[str, str], int] = defaultdict(int)
    areas: dict[tuple[str, str], str] = {}

    for commit in commits:
        seen_in_commit: set[tuple[str, str]] = set()
        for file_stat in commit.files:
            key = (commit.repo, file_stat.path)
            if key not in seen_in_commit:
                touches[key] += 1
                seen_in_commit.add(key)
            additions[key] += file_stat.additions
            deletions[key] += file_stat.deletions
            areas[key] = file_stat.area

    entries = [
        HotspotEntry(
            repo=repo,
            path=path,
            area=areas[(repo, path)],
            touches=touches[(repo, path)],
            additions=additions[(repo, path)],
            deletions=deletions[(repo, path)],
        )
        for (repo, path) in touches
    ]
    entries.sort(key=lambda item: (-item.touches, -item.churn, item.repo.lower(), item.path))
    return tuple(entries[:top_n])


def build_repo_summary(
    *,
    name: str,
    path: str,
    branch: str,
    commits: Sequence[CommitRecord],
    top_hotspots: int = 10,
) -> RepoSummary:
    """Compile metrics and groupings for a single repository's parsed commits."""
    sorted_commits = tuple(sorted(commits, key=lambda c: (c.committed_at, c.sha), reverse=True))
    merge_count = sum(1 for c in sorted_commits if c.is_merge)
    pr_numbers = tuple(sorted({c.pr_number for c in sorted_commits if c.pr_number is not None}))
    additions = sum(c.additions for c in sorted_commits)
    deletions = sum(c.deletions for c in sorted_commits)
    active_days = tuple(sorted({c.commit_date for c in sorted_commits}))

    type_counts: dict[str, int] = defaultdict(int)
    for commit in sorted_commits:
        type_counts[commit.commit_type] += 1

    return RepoSummary(
        name=name,
        path=path,
        branch=branch,
        commits=sorted_commits,
        merge_count=merge_count,
        pr_numbers=pr_numbers,
        additions=additions,
        deletions=deletions,
        active_days=active_days,
        by_type=_sort_type_counts(type_counts),
        by_area=_aggregate_areas(sorted_commits),
        hotspots=_aggregate_hotspots(sorted_commits, top_n=top_hotspots),
    )


def aggregate_ledger(
    *,
    repo_summaries: Sequence[RepoSummary],
    since: datetime,
    until: datetime,
    author_filters: Sequence[str] = (),
    top_hotspots: int = 10,
    warnings: Sequence[str] = (),
    generated_at: datetime | None = None,
) -> LedgerReport:
    """Combine repository summaries into a single multi-repo ``LedgerReport``."""
    now = generated_at if generated_at is not None else datetime.now(timezone.utc)
    ordered_repos = tuple(
        sorted(repo_summaries, key=lambda r: (-r.commit_count, r.name.lower(), r.path.lower()))
    )
    all_commits = [commit for repo in ordered_repos for commit in repo.commits]

    total_commits = sum(r.commit_count for r in ordered_repos)
    total_merges = sum(r.merge_count for r in ordered_repos)
    total_prs = sum(len(r.pr_numbers) for r in ordered_repos)
    total_additions = sum(r.additions for r in ordered_repos)
    total_deletions = sum(r.deletions for r in ordered_repos)
    active_days = tuple(sorted({day for r in ordered_repos for day in r.active_days}))

    global_types: dict[str, int] = defaultdict(int)
    for repo in ordered_repos:
        for commit_type, count in repo.by_type.items():
            global_types[commit_type] += count

    return LedgerReport(
        generated_at=now,
        since=since,
        until=until,
        author_filters=tuple(a for a in author_filters if a.strip()),
        repos=ordered_repos,
        total_commits=total_commits,
        total_merges=total_merges,
        total_prs=total_prs,
        total_additions=total_additions,
        total_deletions=total_deletions,
        active_days=active_days,
        by_type=_sort_type_counts(global_types),
        by_area=_aggregate_areas(all_commits),
        hotspots=_aggregate_hotspots(all_commits, top_n=top_hotspots),
        warnings=tuple(warnings),
    )


def compile_ledger(
    paths: Sequence[str | Path],
    *,
    since: str = "7d",
    until: str | None = None,
    authors: Sequence[str] = (),
    recursive: bool = False,
    max_depth: int = 3,
    include_merges: bool = True,
    all_branches: bool = False,
    branch: str | None = None,
    area_depth: int = 2,
    top_hotspots: int = 10,
    now: datetime | None = None,
) -> LedgerReport:
    """Discover local git repositories, parse logs in window, and compile a ``LedgerReport``."""
    ref_now = now if now is not None else datetime.now(timezone.utc)
    window = resolve_time_window(since, until, now=ref_now)
    repo_paths = discover_repos(paths, recursive=recursive, max_depth=max_depth)

    warnings: list[str] = []
    summaries: list[RepoSummary] = []

    for repo_path in repo_paths:
        meta = get_repo_metadata(repo_path)
        raw_log, warning = fetch_repo_log(
            repo_path,
            since=window.since,
            until=window.until,
            authors=authors,
            include_merges=include_merges,
            all_branches=all_branches,
            branch=branch,
        )
        if warning:
            warnings.append(warning)

        commits = parse_git_log(raw_log, meta.name, area_depth=area_depth)
        summaries.append(
            build_repo_summary(
                name=meta.name,
                path=meta.path,
                branch=meta.branch,
                commits=commits,
                top_hotspots=top_hotspots,
            )
        )

    return aggregate_ledger(
        repo_summaries=summaries,
        since=window.since,
        until=window.until,
        author_filters=authors,
        top_hotspots=top_hotspots,
        warnings=warnings,
        generated_at=ref_now,
    )


def group_commits_by_day(report: LedgerReport) -> list[tuple[str, list[CommitRecord]]]:
    """Return commits grouped by ISO date (newest day first)."""
    buckets: dict[str, list[CommitRecord]] = defaultdict(list)
    for repo in report.repos:
        for commit in repo.commits:
            buckets[commit.commit_date].append(commit)

    ordered: list[tuple[str, list[CommitRecord]]] = []
    for day in sorted(buckets.keys(), reverse=True):
        day_commits = sorted(
            buckets[day],
            key=lambda c: (c.repo.lower(), c.committed_at, c.sha),
            reverse=False,
        )
        # Keep newest commits first within each repo, repos sorted alphabetically.
        day_commits.sort(key=lambda c: c.committed_at, reverse=True)
        day_commits.sort(key=lambda c: c.repo.lower())
        ordered.append((day, day_commits))
    return ordered
