"""Markdown, Slack mrkdwn, and JSON renderers for compiled git ledgers."""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Sequence

from git_standup_ledger.analyzer import group_commits_by_day
from git_standup_ledger.models import (
    COMMIT_TYPE_LABELS,
    COMMIT_TYPE_ORDER,
    CommitRecord,
    LedgerReport,
    RepoMetadata,
    RepoSummary,
)


def _format_window_label(report: LedgerReport) -> str:
    return f"{report.since.strftime('%Y-%m-%d')} to {report.until.strftime('%Y-%m-%d')}"


def _format_churn(additions: int, deletions: int) -> str:
    return f"+{additions} / -{deletions}"


def _format_commit_meta(commit: CommitRecord) -> str:
    parts = [f"`{commit.short_sha}`"]
    if commit.pr_number is not None:
        parts.append(f"PR #{commit.pr_number}")
    if commit.additions or commit.deletions:
        parts.append(f"+{commit.additions}/-{commit.deletions}")
    elif any(f.is_binary for f in commit.files):
        parts.append("binary")
    return ", ".join(parts)


def _format_commit_headline(commit: CommitRecord) -> str:
    prefix_bits: list[str] = []
    if commit.scope:
        prefix_bits.append(f"**{commit.scope}**:")
    if commit.breaking:
        prefix_bits.append("[BREAKING]")
    prefix = f"{' '.join(prefix_bits)} " if prefix_bits else ""
    return f"{prefix}{commit.clean_subject} ({_format_commit_meta(commit)})"


def _format_slack_commit_headline(commit: CommitRecord) -> str:
    tag = f"{commit.commit_type}({commit.scope})" if commit.scope else commit.commit_type
    breaking = " [BREAKING]" if commit.breaking else ""
    pr_part = f", PR #{commit.pr_number}" if commit.pr_number is not None else ""
    churn_part = (
        f", +{commit.additions}/-{commit.deletions}"
        if (commit.additions or commit.deletions)
        else ""
    )
    return f"`[{tag}]`{breaking} {commit.clean_subject} (`{commit.short_sha}`{pr_part}{churn_part})"


def _group_repo_commits_by_type(repo: RepoSummary) -> list[tuple[str, list[CommitRecord]]]:
    buckets: dict[str, list[CommitRecord]] = defaultdict(list)
    for commit in repo.commits:
        buckets[commit.commit_type].append(commit)

    order_index = {name: idx for idx, name in enumerate(COMMIT_TYPE_ORDER)}
    ordered_types = sorted(
        buckets.keys(),
        key=lambda t: (order_index.get(t, len(COMMIT_TYPE_ORDER)), t),
    )
    return [(t, buckets[t]) for t in ordered_types]


def _visible_repos(report: LedgerReport, *, include_empty_repos: bool) -> list[RepoSummary]:
    if include_empty_repos:
        return list(report.repos)
    return [r for r in report.repos if r.commit_count > 0]


def render_markdown(
    report: LedgerReport,
    *,
    mode: str = "weekly",
    include_empty_repos: bool = False,
) -> str:
    """Render a compiled ledger as clean GitHub-flavored Markdown."""
    if mode == "standup":
        return _render_standup_markdown(report)
    return _render_weekly_markdown(report, include_empty_repos=include_empty_repos)


def _render_weekly_markdown(report: LedgerReport, *, include_empty_repos: bool) -> str:
    lines: list[str] = [
        f"# Engineering Changelog ({_format_window_label(report)})",
        "",
    ]

    meta_parts = [
        f"Window: `{report.since.isoformat()}` to `{report.until.isoformat()}`",
        f"Repositories scanned: {len(report.repos)} ({report.active_repo_count} active)",
    ]
    if report.author_filters:
        meta_parts.append(f"Author filter: `{', '.join(report.author_filters)}`")
    lines.append(" | ".join(meta_parts))
    lines.append("")

    # Summary metrics table
    lines.extend(
        [
            "## Summary",
            "",
            "| Metric | Value |",
            "| --- | --- |",
            f"| Commits | {report.total_commits} |",
            f"| Active days | {len(report.active_days)} |",
            f"| Merges / PRs | {report.total_merges} merges / {report.total_prs} PRs |",
            f"| Line churn | {_format_churn(report.total_additions, report.total_deletions)} |",
            "",
        ]
    )

    if report.by_type:
        type_summary = ", ".join(
            f"`{commit_type}`: {count}" for commit_type, count in report.by_type.items()
        )
        lines.append(f"**Commit types:** {type_summary}")
        lines.append("")

    visible = _visible_repos(report, include_empty_repos=include_empty_repos)
    if not visible:
        lines.append("No matching commits found in the selected time window.")
        lines.append("")
    else:
        lines.append("## Changes by Repository")
        lines.append("")
        for repo in visible:
            pr_suffix = f", {len(repo.pr_numbers)} PRs" if repo.pr_numbers else ""
            lines.append(f"### {repo.name} (`{repo.branch}`)")
            lines.append("")
            lines.append(
                f"{repo.commit_count} commits, {len(repo.active_days)} active days, "
                f"{repo.merge_count} merges{pr_suffix}, "
                f"{_format_churn(repo.additions, repo.deletions)}"
            )
            lines.append("")
            if not repo.commits:
                lines.append("- No commits in window.")
                lines.append("")
                continue

            for commit_type, commits in _group_repo_commits_by_type(repo):
                label = COMMIT_TYPE_LABELS.get(commit_type, commit_type.title())
                lines.append(f"#### {label} ({len(commits)})")
                for commit in commits:
                    lines.append(f"- {_format_commit_headline(commit)}")
                lines.append("")

    if report.by_area:
        lines.extend(
            [
                "## Module Area Breakdown",
                "",
                "| Area | Commits | Files | Churn |",
                "| --- | ---: | ---: | ---: |",
            ]
        )
        for area in report.by_area:
            lines.append(
                f"| `{area.area}` | {area.commits} | {area.files_touched} | "
                f"{_format_churn(area.additions, area.deletions)} |"
            )
        lines.append("")

    if report.hotspots:
        lines.extend(
            [
                "## File Hotspots",
                "",
                "| Repository | File | Touches | Churn |",
                "| --- | --- | ---: | ---: |",
            ]
        )
        for spot in report.hotspots:
            lines.append(
                f"| {spot.repo} | `{spot.path}` | {spot.touches} | "
                f"{_format_churn(spot.additions, spot.deletions)} |"
            )
        lines.append("")

    if report.warnings:
        lines.append("## Warnings")
        lines.append("")
        for warning in report.warnings:
            lines.append(f"- {warning}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _render_standup_markdown(report: LedgerReport) -> str:
    lines: list[str] = [
        f"# Daily Standup Ledger ({_format_window_label(report)})",
        "",
        (
            f"{report.total_commits} commits across {report.active_repo_count} repo(s), "
            f"{len(report.active_days)} active day(s), "
            f"{report.total_merges} merges / {report.total_prs} PRs, "
            f"{_format_churn(report.total_additions, report.total_deletions)}"
        ),
        "",
    ]

    if report.author_filters:
        lines.append(f"Author filter: `{', '.join(report.author_filters)}`")
        lines.append("")

    daily = group_commits_by_day(report)
    if not daily:
        lines.append("No commits recorded in the selected time window.")
        lines.append("")
    else:
        for day, commits in daily:
            day_add = sum(c.additions for c in commits)
            day_del = sum(c.deletions for c in commits)
            lines.append(f"## {day} ({len(commits)} commits, {_format_churn(day_add, day_del)})")
            lines.append("")

            by_repo: dict[str, list[CommitRecord]] = defaultdict(list)
            for commit in commits:
                by_repo[commit.repo].append(commit)

            for repo_name in sorted(by_repo.keys(), key=str.lower):
                lines.append(f"### {repo_name}")
                for commit in by_repo[repo_name]:
                    tag = (
                        f"{commit.commit_type}({commit.scope})"
                        if commit.scope
                        else commit.commit_type
                    )
                    breaking = " [BREAKING]" if commit.breaking else ""
                    lines.append(
                        f"- `[{tag}]`{breaking} {commit.clean_subject} "
                        f"({_format_commit_meta(commit)})"
                    )
                lines.append("")

    if report.hotspots:
        top_spots = report.hotspots[:5]
        lines.append("## Most Active Files")
        lines.append("")
        for spot in top_spots:
            lines.append(
                f"- `{spot.repo}/{spot.path}` ({spot.touches} touches, "
                f"{_format_churn(spot.additions, spot.deletions)})"
            )
        lines.append("")

    if report.warnings:
        lines.append("## Warnings")
        lines.append("")
        for warning in report.warnings:
            lines.append(f"- {warning}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def render_slack(
    report: LedgerReport,
    *,
    mode: str = "weekly",
    include_empty_repos: bool = False,
) -> str:
    """Render a compiled ledger using Slack mrkdwn formatting."""
    title = "Daily Standup" if mode == "standup" else "Weekly Engineering Ledger"
    lines: list[str] = [
        f"*{title}* ({_format_window_label(report)})",
        (
            f"_{report.total_commits} commits | {len(report.active_days)} active days | "
            f"{report.total_merges} merges / {report.total_prs} PRs | "
            f"{_format_churn(report.total_additions, report.total_deletions)}_"
        ),
        "",
    ]

    if mode == "standup":
        daily = group_commits_by_day(report)
        if not daily:
            lines.append("No commits recorded in the selected time window.")
        else:
            for day, commits in daily:
                lines.append(f"*{day}* ({len(commits)} commits)")
                for commit in commits:
                    lines.append(f"- *{commit.repo}*: {_format_slack_commit_headline(commit)}")
                lines.append("")
    else:
        visible = _visible_repos(report, include_empty_repos=include_empty_repos)
        if not visible:
            lines.append("No matching commits found in the selected time window.")
        else:
            for repo in visible:
                lines.append(
                    f"*{repo.name}* (`{repo.branch}`) - {repo.commit_count} commits, "
                    f"{_format_churn(repo.additions, repo.deletions)}"
                )
                for commit in repo.commits:
                    lines.append(f"- {_format_slack_commit_headline(commit)}")
                lines.append("")

        if report.hotspots:
            lines.append("*Top Hotspots*")
            for spot in report.hotspots[:5]:
                lines.append(
                    f"- `{spot.repo}/{spot.path}` ({spot.touches} touches, "
                    f"{_format_churn(spot.additions, spot.deletions)})"
                )
            lines.append("")

    if report.warnings:
        lines.append("*Warnings*")
        for warning in report.warnings:
            lines.append(f"- {warning}")

    return "\n".join(lines).rstrip() + "\n"


def render_json(
    report: LedgerReport,
    *,
    mode: str = "weekly",
    include_empty_repos: bool = False,
) -> str:
    """Render a compiled ledger as canonical indented JSON."""
    payload = report.to_dict()
    payload["mode"] = mode
    if not include_empty_repos:
        payload["repositories"] = [
            repo for repo in payload["repositories"] if repo["commit_count"] > 0
        ]
    if mode == "standup":
        payload["daily"] = [
            {
                "date": day,
                "commit_count": len(commits),
                "additions": sum(c.additions for c in commits),
                "deletions": sum(c.deletions for c in commits),
                "commits": [c.to_dict() for c in commits],
            }
            for day, commits in group_commits_by_day(report)
        ]
    return json.dumps(payload, indent=2) + "\n"


def render_report(
    report: LedgerReport,
    *,
    fmt: str = "markdown",
    mode: str = "weekly",
    include_empty_repos: bool = False,
) -> str:
    """Dispatch report rendering to ``markdown``, ``slack``, or ``json``."""
    normalized = fmt.strip().lower()
    if normalized == "markdown":
        return render_markdown(report, mode=mode, include_empty_repos=include_empty_repos)
    if normalized == "slack":
        return render_slack(report, mode=mode, include_empty_repos=include_empty_repos)
    if normalized == "json":
        return render_json(report, mode=mode, include_empty_repos=include_empty_repos)
    raise ValueError(f"Unsupported output format: {fmt!r}")


def render_hotspots(report: LedgerReport, *, fmt: str = "markdown") -> str:
    """Render a focused file hotspots and module area report."""
    normalized = fmt.strip().lower()
    if normalized == "json":
        payload = {
            "window": {
                "since": report.since.isoformat(),
                "until": report.until.isoformat(),
            },
            "total_commits": report.total_commits,
            "total_additions": report.total_additions,
            "total_deletions": report.total_deletions,
            "by_area": [a.to_dict() for a in report.by_area],
            "hotspots": [h.to_dict() for h in report.hotspots],
            "warnings": list(report.warnings),
        }
        return json.dumps(payload, indent=2) + "\n"

    if normalized == "slack":
        churn_text = _format_churn(report.total_additions, report.total_deletions)
        lines = [
            f"*File Hotspots* ({_format_window_label(report)})",
            f"_{report.total_commits} commits | {churn_text}_",
            "",
        ]
        if not report.hotspots:
            lines.append("No file churn recorded in the selected time window.")
        else:
            for spot in report.hotspots:
                lines.append(
                    f"- `{spot.repo}/{spot.path}` [{spot.area}] - {spot.touches} touches, "
                    f"{_format_churn(spot.additions, spot.deletions)}"
                )
        return "\n".join(lines).rstrip() + "\n"

    if normalized != "markdown":
        raise ValueError(f"Unsupported output format: {fmt!r}")

    lines = [
        f"# File Hotspots ({_format_window_label(report)})",
        "",
        (
            f"Scanned {len(report.repos)} repo(s), {report.total_commits} commits, "
            f"{_format_churn(report.total_additions, report.total_deletions)}"
        ),
        "",
    ]
    if not report.hotspots:
        lines.append("No file churn recorded in the selected time window.")
        return "\n".join(lines).rstrip() + "\n"

    lines.extend(
        [
            "| Rank | Repository | File | Area | Touches | Churn |",
            "| ---: | --- | --- | --- | ---: | ---: |",
        ]
    )
    for idx, spot in enumerate(report.hotspots, start=1):
        lines.append(
            f"| {idx} | {spot.repo} | `{spot.path}` | `{spot.area}` | "
            f"{spot.touches} | {_format_churn(spot.additions, spot.deletions)} |"
        )
    lines.append("")
    return "\n".join(lines)


def render_scan(repos: Sequence[RepoMetadata], *, fmt: str = "markdown") -> str:
    """Render discovered repository metadata for the ``scan`` subcommand."""
    normalized = fmt.strip().lower()
    if normalized == "json":
        payload = [
            {
                "name": repo.name,
                "path": repo.path,
                "branch": repo.branch,
                "head_sha": repo.head_sha,
            }
            for repo in repos
        ]
        return json.dumps(payload, indent=2) + "\n"

    if normalized == "slack":
        if not repos:
            return "No git repositories discovered.\n"
        lines = [f"*Discovered Repositories* ({len(repos)})"]
        for repo in repos:
            sha_label = repo.head_sha or "unborn"
            lines.append(f"- *{repo.name}* (`{repo.branch}`, `{sha_label}`) - `{repo.path}`")
        return "\n".join(lines) + "\n"

    if normalized != "markdown":
        raise ValueError(f"Unsupported output format: {fmt!r}")

    if not repos:
        return "No git repositories discovered.\n"

    lines = [
        "| Repository | Branch | HEAD | Path |",
        "| --- | --- | --- | --- |",
    ]
    for repo in repos:
        sha_label = f"`{repo.head_sha}`" if repo.head_sha else "(unborn)"
        lines.append(f"| {repo.name} | `{repo.branch}` | {sha_label} | `{repo.path}` |")
    return "\n".join(lines) + "\n"
