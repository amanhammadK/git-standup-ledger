"""Unit tests for Conventional Commits, PR detection, renames, and git log parsing."""

from __future__ import annotations

import pytest

from git_standup_ledger.parser import (
    FIELD_SEP,
    RECORD_SEP,
    derive_module_area,
    extract_pr_number,
    normalize_rename_path,
    parse_conventional_subject,
    parse_git_log,
    parse_numstat_line,
)


@pytest.mark.parametrize(
    ("subject", "body", "is_merge", "expected"),
    [
        (
            "feat(auth): add token rotation",
            "",
            False,
            ("feat", "auth", False, "add token rotation"),
        ),
        ("fix!: drop legacy v1 header", "", False, ("fix", None, True, "drop legacy v1 header")),
        (
            "refactor(api): split router",
            "BREAKING CHANGE: removed /v0 endpoint",
            False,
            ("refactor", "api", True, "split router"),
        ),
        ("bugfix(db): handle nil cursor", "", False, ("fix", "db", False, "handle nil cursor")),
        (
            "Merge pull request #41 from dev/caching",
            "",
            True,
            ("merge", None, False, "Merge pull request #41 from dev/caching"),
        ),
        (
            'Revert "feat: experimental flag"',
            "",
            False,
            ("revert", None, False, 'Revert "feat: experimental flag"'),
        ),
        ("WIP cleanup", "", False, ("other", None, False, "WIP cleanup")),
    ],
)
def test_parse_conventional_subject(
    subject: str,
    body: str,
    is_merge: bool,
    expected: tuple[str, str | None, bool, str],
) -> None:
    assert parse_conventional_subject(subject, body, is_merge=is_merge) == expected


@pytest.mark.parametrize(
    ("subject", "body", "expected"),
    [
        ("feat(cli): add json output (#88)", "", 88),
        ("Merge pull request #109 from team/fix-race", "", 109),
        ("Merged in fix-retries (pull request #14)", "", 14),
        ("Merge branch 'feature'", "See merge request org/repo!212", 212),
        ("chore: bump lockfile", "", None),
    ],
)
def test_extract_pr_number(subject: str, body: str, expected: int | None) -> None:
    assert extract_pr_number(subject, body) == expected


@pytest.mark.parametrize(
    ("raw_path", "expected"),
    [
        ("src/{old => new}/engine.py", "src/new/engine.py"),
        ("legacy/a.py => modern/b.py", "modern/b.py"),
        ("{ => docs}/guide.md", "docs/guide.md"),
        ("README.md", "README.md"),
    ],
)
def test_normalize_rename_path(raw_path: str, expected: str) -> None:
    assert normalize_rename_path(raw_path) == expected


@pytest.mark.parametrize(
    ("path", "depth", "expected"),
    [
        ("README.md", 2, "(root)"),
        ("src/auth/tokens/jwt.py", 2, "src/auth/tokens"),
        ("src/auth/jwt.py", 2, "src/auth"),
        ("tests/unit/test_parser.py", 1, "tests"),
        ("docs/architecture/diagram.txt", 2, "docs/architecture"),
    ],
)
def test_derive_module_area(path: str, depth: int, expected: str) -> None:
    assert derive_module_area(path, depth=depth) == expected


def test_parse_numstat_line_handles_text_binary_and_malformed() -> None:
    text_stat = parse_numstat_line("14\t3\tsrc/core/engine.py")
    assert text_stat is not None
    assert text_stat.additions == 14
    assert text_stat.deletions == 3
    assert text_stat.churn == 17
    assert text_stat.is_binary is False
    assert text_stat.area == "src/core"

    bin_stat = parse_numstat_line("-\t-\tassets/logo.png")
    assert bin_stat is not None
    assert bin_stat.is_binary is True
    assert bin_stat.additions == 0
    assert bin_stat.deletions == 0

    assert parse_numstat_line("") is None
    assert parse_numstat_line("not-a-numstat-line") is None
    assert parse_numstat_line("abc\t5\tfoo.py") is None
    assert parse_numstat_line("-2\t1\tfoo.py") is None


def test_parse_git_log_stream_and_malformed_records() -> None:
    valid_record = (
        f"{RECORD_SEP}"
        f"1111111222222233333334444444555555566666{FIELD_SEP}"
        f"1111111{FIELD_SEP}"
        f"Aman Hammad{FIELD_SEP}"
        f"aman@example.com{FIELD_SEP}"
        f"2026-12-14T10:15:00+00:00{FIELD_SEP}"
        f"0000000{FIELD_SEP}"
        f"feat(parser): support renames (#51){FIELD_SEP}"
        f"Includes edge cases for nested braces.{FIELD_SEP}\n"
        f"25\t4\tsrc/ledger/{{old => new}}/parser.py\n"
        f"-\t-\tassets/icon.png\n"
    )
    malformed_record = f"{RECORD_SEP}bad_sha{FIELD_SEP}short{FIELD_SEP}incomplete"
    bad_date_record = (
        f"{RECORD_SEP}"
        f"aaaaaaa{FIELD_SEP}aaaaaaa{FIELD_SEP}Dev{FIELD_SEP}dev@x.com{FIELD_SEP}"
        f"not-a-date{FIELD_SEP}{FIELD_SEP}chore: skip{FIELD_SEP}{FIELD_SEP}\n"
    )

    records = parse_git_log(valid_record + malformed_record + bad_date_record, "demo-repo")
    assert len(records) == 1
    commit = records[0]
    assert commit.repo == "demo-repo"
    assert commit.commit_type == "feat"
    assert commit.scope == "parser"
    assert commit.pr_number == 51
    assert commit.additions == 25
    assert commit.deletions == 4
    assert len(commit.files) == 2
    assert commit.files[0].path == "src/ledger/new/parser.py"
    assert commit.files[1].is_binary is True
    assert "src/ledger/new" in commit.areas
