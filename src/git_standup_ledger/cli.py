"""Command-line interface for git-standup-ledger."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from git_standup_ledger import __version__
from git_standup_ledger.analyzer import compile_ledger
from git_standup_ledger.formatter import render_hotspots, render_report, render_scan
from git_standup_ledger.git_client import GitClientError, discover_repos, get_repo_metadata

_SUBCOMMANDS = frozenset({"report", "standup", "hotspots", "scan"})
_TOP_LEVEL_FLAGS = frozenset({"-h", "--help", "-V", "--version"})


def _add_discovery_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "paths",
        nargs="*",
        default=["."],
        help="One or more git repository paths or parent directories (default: current directory).",
    )
    parser.add_argument(
        "-r",
        "--recursive",
        action="store_true",
        help="Recursively discover git repositories under each provided directory.",
    )
    parser.add_argument(
        "--max-depth",
        type=int,
        default=3,
        help="Maximum directory traversal depth when --recursive is set (default: 3).",
    )


def _add_query_args(parser: argparse.ArgumentParser, *, default_since: str) -> None:
    parser.add_argument(
        "--since",
        default=default_since,
        help=(
            f"Start of time window: relative ('7d', '24h', '2w', '1m'), keyword "
            f"('today', 'yesterday', 'this-week', 'last-week'), or ISO date "
            f"(default: {default_since})."
        ),
    )
    parser.add_argument(
        "--until",
        default=None,
        help="End of time window (relative, keyword, or ISO date/timestamp; default: now).",
    )
    parser.add_argument(
        "--author",
        action="append",
        default=[],
        help="Filter commits by git author name/email pattern (repeatable).",
    )
    parser.add_argument(
        "--no-merges",
        action="store_true",
        help="Exclude merge commits from the log query.",
    )
    parser.add_argument(
        "--all-branches",
        action="store_true",
        help="Scan all branches/refs (--all) instead of only HEAD.",
    )
    parser.add_argument(
        "--branch",
        default=None,
        help="Specific branch or revision range to inspect (ignored if --all-branches is set).",
    )
    parser.add_argument(
        "--area-depth",
        type=int,
        default=2,
        help="Directory depth used to derive module areas (default: 2).",
    )
    parser.add_argument(
        "--top-hotspots",
        type=int,
        default=10,
        help="Maximum number of hotspot files to include (default: 10).",
    )


def _add_output_args(parser: argparse.ArgumentParser, *, include_empty_flag: bool = True) -> None:
    parser.add_argument(
        "-f",
        "--format",
        choices=("markdown", "slack", "json"),
        default="markdown",
        help="Output format (default: markdown).",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Write rendered output to this file path instead of stdout.",
    )
    if include_empty_flag:
        parser.add_argument(
            "--include-empty-repos",
            action="store_true",
            help="Include scanned repositories with zero matching commits in output.",
        )


def build_parser() -> argparse.ArgumentParser:
    """Construct the top-level CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="git-standup-ledger",
        description=(
            "Multi-repo git commit, merge, and churn compiler for crisp daily standups "
            "and weekly engineering changelogs."
        ),
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )

    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")

    report_parser = subparsers.add_parser(
        "report",
        help="Compile a weekly/windowed engineering changelog grouped by repo, type, and area.",
    )
    _add_discovery_args(report_parser)
    _add_query_args(report_parser, default_since="7d")
    _add_output_args(report_parser, include_empty_flag=True)

    standup_parser = subparsers.add_parser(
        "standup",
        help="Compile a crisp day-by-day standup ledger across one or more repositories.",
    )
    _add_discovery_args(standup_parser)
    _add_query_args(standup_parser, default_since="2d")
    _add_output_args(standup_parser, include_empty_flag=False)

    hotspots_parser = subparsers.add_parser(
        "hotspots",
        help="Rank the most frequently modified and highest-churn files across repositories.",
    )
    _add_discovery_args(hotspots_parser)
    _add_query_args(hotspots_parser, default_since="14d")
    _add_output_args(hotspots_parser, include_empty_flag=False)

    scan_parser = subparsers.add_parser(
        "scan",
        help="Discover local git repositories and inspect their current branch and HEAD.",
    )
    _add_discovery_args(scan_parser)
    _add_output_args(scan_parser, include_empty_flag=False)

    return parser


def _normalize_argv(argv: Sequence[str]) -> list[str]:
    args = list(argv)
    if not args:
        return ["report"]
    first = args[0]
    if first in _SUBCOMMANDS or first in _TOP_LEVEL_FLAGS:
        return args
    if first.startswith("-"):
        return ["report", *args]
    return args


def _write_output(rendered: str, output_path: str | None) -> None:
    if output_path is None:
        sys.stdout.write(rendered)
        return
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(rendered, encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for ``git-standup-ledger`` CLI."""
    parser = build_parser()
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    normalized = _normalize_argv(raw_argv)

    try:
        ns = parser.parse_args(normalized)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2

    if ns.command is None:
        parser.print_help()
        return 0

    try:
        if ns.command == "scan":
            repo_paths = discover_repos(
                ns.paths,
                recursive=ns.recursive,
                max_depth=ns.max_depth,
            )
            metadata = [get_repo_metadata(path) for path in repo_paths]
            rendered = render_scan(metadata, fmt=ns.format)
            _write_output(rendered, ns.output)
            return 0

        if ns.area_depth < 1:
            raise ValueError("--area-depth must be >= 1.")
        if ns.top_hotspots < 0:
            raise ValueError("--top-hotspots must be >= 0.")

        ledger = compile_ledger(
            ns.paths,
            since=ns.since,
            until=ns.until,
            authors=ns.author,
            recursive=ns.recursive,
            max_depth=ns.max_depth,
            include_merges=not ns.no_merges,
            all_branches=ns.all_branches,
            branch=ns.branch,
            area_depth=ns.area_depth,
            top_hotspots=ns.top_hotspots,
        )

        if ns.command == "hotspots":
            rendered = render_hotspots(ledger, fmt=ns.format)
        elif ns.command == "standup":
            rendered = render_report(ledger, fmt=ns.format, mode="standup")
        else:
            rendered = render_report(
                ledger,
                fmt=ns.format,
                mode="weekly",
                include_empty_repos=ns.include_empty_repos,
            )

        _write_output(rendered, ns.output)
        return 0
    except ValueError as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 2
    except (GitClientError, OSError) as exc:
        sys.stderr.write(f"error: {exc}\n")
        return 1
