"""CLI end-to-end tests for subcommands, formats, output files, and exit codes."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from git_standup_ledger.cli import main


def _make_quick_repo(repo_dir: Path) -> None:
    repo_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.update(
        {
            "GIT_AUTHOR_NAME": "Ada Lovelace",
            "GIT_AUTHOR_EMAIL": "ada@example.com",
            "GIT_COMMITTER_NAME": "Ada Lovelace",
            "GIT_COMMITTER_EMAIL": "ada@example.com",
        }
    )
    subprocess.run(
        ["git", "-C", str(repo_dir), "init", "-b", "main"], check=True, capture_output=True
    )
    (repo_dir / "src").mkdir()
    (repo_dir / "src" / "engine.py").write_text("x = 1\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo_dir), "add", "."], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(repo_dir), "commit", "-m", "feat(core): initialize engine (#7)"],
        check=True,
        capture_output=True,
        env=env,
    )


def test_cli_help_and_version_exit_zero(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--help"]) == 0
    help_out = capsys.readouterr().out
    assert "git-standup-ledger" in help_out
    assert "standup" in help_out

    assert main(["--version"]) == 0
    ver_out = capsys.readouterr().out
    assert "0.1.0" in ver_out


def test_cli_report_json_and_output_file(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = tmp_path / "demo"
    _make_quick_repo(repo)
    out_file = tmp_path / "out" / "weekly.json"

    code = main(
        [
            "report",
            str(repo),
            "--since",
            "7d",
            "--format",
            "json",
            "--output",
            str(out_file),
        ]
    )
    assert code == 0
    assert capsys.readouterr().out == ""
    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert data["summary"]["total_commits"] == 1
    assert data["summary"]["total_prs"] == 1
    assert data["repositories"][0]["name"] == "demo"


def test_cli_standup_slack_and_hotspots(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = tmp_path / "demo"
    _make_quick_repo(repo)

    assert main(["standup", str(repo), "--since", "2d", "--format", "slack"]) == 0
    slack_out = capsys.readouterr().out
    assert "*Daily Standup*" in slack_out
    assert "initialize engine" in slack_out

    assert main(["hotspots", str(repo), "--since", "7d", "--format", "markdown"]) == 0
    hotspots_out = capsys.readouterr().out
    assert "# File Hotspots" in hotspots_out
    assert "`src/engine.py`" in hotspots_out

    assert main(["scan", str(repo), "--format", "markdown"]) == 0
    scan_out = capsys.readouterr().out
    assert "| demo | `main` |" in scan_out


def test_cli_default_report_shorthand(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = tmp_path / "demo"
    _make_quick_repo(repo)
    monkeypatch.chdir(repo)

    assert main(["--since", "7d", "--format", "markdown"]) == 0
    out = capsys.readouterr().out
    assert "# Engineering Changelog" in out
    assert "initialize engine" in out


def test_cli_error_exit_codes(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Prevent git from walking upward past tmp_path if the host home dir has a .git folder.
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))

    non_repo = tmp_path / "plain_dir"
    non_repo.mkdir()

    # Exit 1 for non-git directory
    assert main(["report", str(non_repo)]) == 1
    assert "Not a git repository" in capsys.readouterr().err

    # Recursive scan on an empty directory reports zero repos without escaping upward
    assert main(["scan", str(non_repo), "--recursive"]) == 0
    assert "No git repositories discovered." in capsys.readouterr().out

    # Exit 1 for nonexistent path
    assert main(["report", str(tmp_path / "missing")]) == 1
    assert "Path does not exist" in capsys.readouterr().err

    # Exit 2 for bad time window
    repo = tmp_path / "demo"
    _make_quick_repo(repo)
    assert main(["report", str(repo), "--since", "not-a-window"]) == 2
    assert "Unsupported time specification" in capsys.readouterr().err

    # Exit 2 for invalid area depth
    assert main(["report", str(repo), "--area-depth", "0"]) == 2
    assert "--area-depth must be >= 1" in capsys.readouterr().err
