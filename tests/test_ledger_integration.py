"""Integration tests against real temporary git repositories."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from git_standup_ledger.analyzer import compile_ledger, group_commits_by_day
from git_standup_ledger.formatter import render_hotspots, render_report, render_scan
from git_standup_ledger.git_client import discover_repos, get_repo_metadata

FIXED_NOW = datetime(2026, 12, 16, 12, 0, 0, tzinfo=timezone.utc)


def _git(repo: Path, *args: str, env_extra: dict[str, str] | None = None) -> str:
    env = os.environ.copy()
    env.setdefault("GIT_AUTHOR_NAME", "Aman Hammad")
    env.setdefault("GIT_AUTHOR_EMAIL", "amanhammadk@gmail.com")
    env.setdefault("GIT_COMMITTER_NAME", "Aman Hammad")
    env.setdefault("GIT_COMMITTER_EMAIL", "amanhammadk@gmail.com")
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=True,
    )
    return proc.stdout.strip()


def _init_repo(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Aman Hammad")
    _git(repo, "config", "user.email", "amanhammadk@gmail.com")


def _commit_file(
    repo: Path,
    rel_path: str,
    content: str | bytes,
    message: str,
    date_iso: str,
    *,
    author_name: str = "Aman Hammad",
    author_email: str = "amanhammadk@gmail.com",
) -> None:
    target = repo / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        target.write_bytes(content)
    else:
        target.write_text(content, encoding="utf-8")
    _git(repo, "add", rel_path)
    _git(
        repo,
        "commit",
        "-m",
        message,
        env_extra={
            "GIT_AUTHOR_NAME": author_name,
            "GIT_AUTHOR_EMAIL": author_email,
            "GIT_COMMITTER_NAME": author_name,
            "GIT_COMMITTER_EMAIL": author_email,
            "GIT_AUTHOR_DATE": date_iso,
            "GIT_COMMITTER_DATE": date_iso,
        },
    )


def _build_sample_workspace(tmp_path: Path) -> tuple[Path, Path, Path]:
    workspace = tmp_path / "workspace"
    api_repo = workspace / "api-service"
    cli_repo = workspace / "cli-tool"
    empty_repo = workspace / "empty-repo"

    _init_repo(api_repo)
    _init_repo(cli_repo)
    _init_repo(empty_repo)  # unborn repo with zero commits

    # Old commit outside 7d window
    _commit_file(
        api_repo,
        "src/api/server.py",
        "def start():\n    return 'v0'\n",
        "chore: initial scaffold",
        "2026-11-20T09:00:00+00:00",
    )

    # Commits inside 7d window
    _commit_file(
        api_repo,
        "src/api/server.py",
        "def start():\n    return 'v1'\n\ndef health():\n    return True\n",
        "feat(api): add health endpoint (#12)",
        "2026-12-12T10:00:00+00:00",
    )

    # Feature branch + explicit merge commit
    _git(api_repo, "checkout", "-b", "feat/rate-limit")
    _commit_file(
        api_repo,
        "src/api/ratelimit.py",
        "LIMIT = 100\n",
        "feat(api): enforce per-key rate limit",
        "2026-12-14T11:00:00+00:00",
    )
    _git(api_repo, "checkout", "main")
    _git(
        api_repo,
        "merge",
        "--no-ff",
        "feat/rate-limit",
        "-m",
        "Merge pull request #15 from team/rate-limit",
        env_extra={
            "GIT_AUTHOR_DATE": "2026-12-14T14:00:00+00:00",
            "GIT_COMMITTER_DATE": "2026-12-14T14:00:00+00:00",
        },
    )

    # Second touch to hotspot file + another author
    _commit_file(
        api_repo,
        "src/api/server.py",
        "def start():\n    return 'v2'\n\ndef health():\n    return True\n",
        "fix(api): return v2 status on startup (#19)",
        "2026-12-15T16:30:00+00:00",
        author_name="Grace Hopper",
        author_email="grace@example.com",
    )

    # Second repository commits including a binary asset
    _commit_file(
        cli_repo,
        "src/cli/main.py",
        "print('hello')\nprint('world')\n",
        "feat(cli): print summary table (#4)",
        "2026-12-15T09:15:00+00:00",
    )
    _commit_file(
        cli_repo,
        "assets/banner.bin",
        b"\x00\x01\x02\x03\xff",
        "docs: add binary diagram fixture",
        "2026-12-15T10:00:00+00:00",
    )

    return workspace, api_repo, cli_repo


def test_recursive_discovery_and_multi_repo_compilation(tmp_path: Path) -> None:
    workspace, _api_repo, _cli_repo = _build_sample_workspace(tmp_path)

    discovered = discover_repos([workspace], recursive=True)
    assert [p.name for p in discovered] == ["api-service", "cli-tool", "empty-repo"]

    ledger = compile_ledger([workspace], recursive=True, since="7d", now=FIXED_NOW)

    assert len(ledger.repos) == 3
    assert ledger.active_repo_count == 2
    assert ledger.total_commits == 6
    assert ledger.total_merges == 1
    assert ledger.total_prs == 4  # #12, #15, #19 in api-service + #4 in cli-tool
    assert ledger.active_days == ("2026-12-12", "2026-12-14", "2026-12-15")
    assert ledger.by_type["feat"] == 3
    assert ledger.by_type["fix"] == 1
    assert ledger.by_type["merge"] == 1
    assert ledger.by_type["docs"] == 1
    assert any("empty-repo" in w for w in ledger.warnings)

    # Hotspot verification: src/api/server.py was touched twice in window
    assert ledger.hotspots[0].repo == "api-service"
    assert ledger.hotspots[0].path == "src/api/server.py"
    assert ledger.hotspots[0].touches == 2


def test_author_and_no_merges_filters(tmp_path: Path) -> None:
    workspace, _api_repo, _cli_repo = _build_sample_workspace(tmp_path)

    ledger = compile_ledger(
        [workspace],
        recursive=True,
        since="7d",
        authors=["Aman Hammad"],
        include_merges=False,
        now=FIXED_NOW,
    )

    assert ledger.total_commits == 4
    assert ledger.total_merges == 0
    for repo in ledger.repos:
        for commit in repo.commits:
            assert commit.author_name == "Aman Hammad"
            assert commit.is_merge is False


def test_renderers_produce_consistent_markdown_slack_and_json(tmp_path: Path) -> None:
    workspace, _api_repo, _cli_repo = _build_sample_workspace(tmp_path)
    ledger = compile_ledger([workspace], recursive=True, since="7d", now=FIXED_NOW)

    md_weekly = render_report(ledger, fmt="markdown", mode="weekly")
    assert "# Engineering Changelog (2026-12-09 to 2026-12-16)" in md_weekly
    assert "### api-service (`main`)" in md_weekly
    assert "PR #12" in md_weekly
    assert "src/api/server.py" in md_weekly
    assert "## Warnings" in md_weekly

    md_standup = render_report(ledger, fmt="markdown", mode="standup")
    assert "# Daily Standup Ledger" in md_standup
    assert "## 2026-12-15" in md_standup
    assert "## 2026-12-14" in md_standup
    assert md_standup.index("## 2026-12-15") < md_standup.index("## 2026-12-14")

    slack_standup = render_report(ledger, fmt="slack", mode="standup")
    assert "*Daily Standup*" in slack_standup
    assert "`[feat(api)]`" in slack_standup

    json_standup = json.loads(render_report(ledger, fmt="json", mode="standup"))
    assert json_standup["schema_version"] == "1.0"
    assert json_standup["mode"] == "standup"
    assert json_standup["summary"]["total_commits"] == 6
    assert len(json_standup["repositories"]) == 2  # empty-repo omitted by default
    assert [day["date"] for day in json_standup["daily"]] == [
        "2026-12-15",
        "2026-12-14",
        "2026-12-12",
    ]

    daily_groups = group_commits_by_day(ledger)
    assert [d for d, _ in daily_groups] == ["2026-12-15", "2026-12-14", "2026-12-12"]

    hotspots_json = json.loads(render_hotspots(ledger, fmt="json"))
    assert hotspots_json["hotspots"][0]["path"] == "src/api/server.py"

    metas = [get_repo_metadata(p) for p in discover_repos([workspace], recursive=True)]
    scan_json = json.loads(render_scan(metas, fmt="json"))
    assert len(scan_json) == 3
    assert scan_json[2]["head_sha"] is None
