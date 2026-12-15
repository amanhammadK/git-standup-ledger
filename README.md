# git-standup-ledger

Multi-repo git commit, merge, and churn compiler that generates crisp daily standups and weekly engineering changelogs directly from local git history.

`git-standup-ledger` runs on Python 3.10+ using only the Python standard library and the local `git` binary. Every count, commit hash, pull request reference, module area, and file hotspot is derived strictly from `git log --numstat` output with zero LLM summarization or external network calls.

## Architecture

```text
+----------------------+      +-----------------------+      +-------------------------+
| Local Git Repos      | ---> | git_client.py         | ---> | parser.py               |
| (explicit or -r scan)|      | git log --numstat     |      | RS/US record stream,    |
+----------------------+      | iso-strict + window   |      | Conventional Commits,   |
                              +-----------------------+      | PR IDs, rename paths    |
                                                             +------------+------------+
                                                                          |
                                                                          v
+----------------------+      +-----------------------+      +-------------------------+
| Markdown / Slack /   | <--- | formatter.py          | <--- | analyzer.py             |
| JSON Report Output   |      | weekly, standup,      |      | active days, merges/PRs,|
+----------------------+      | hotspots, scan views  |      | area rollups, hotspots  |
                              +-----------------------+      +-------------------------+
```

## Installation

Install directly from GitHub:

```bash
pip install git+https://github.com/amanhammadK/git-standup-ledger.git
```

Or install in editable mode for local development:

```bash
git clone https://github.com/amanhammadK/git-standup-ledger.git
cd git-standup-ledger
pip install -e ".[dev]"
```

## Usage

### Weekly changelog across multiple repositories

Scan all repositories under `~/work` for the past 7 days filtered to one author:

```bash
git-standup-ledger report ~/work --recursive --since 7d --author "Aman Hammad"
```

Sample Markdown output:

```markdown
# Engineering Changelog (2026-12-08 to 2026-12-15)

Window: `2026-12-08T12:00:00+00:00` to `2026-12-15T12:00:00+00:00` | Repositories scanned: 2 (2 active) | Author filter: `Aman Hammad`

## Summary

| Metric | Value |
| --- | --- |
| Commits | 5 |
| Active days | 3 |
| Merges / PRs | 1 merges / 2 PRs |
| Line churn | +214 / -48 |

**Commit types:** `feat`: 2, `fix`: 1, `refactor`: 1, `merge`: 1

## Changes by Repository

### billing-api (`main`)

3 commits, 2 active days, 1 merges, 2 PRs, +148 / -31

#### Features (1)
- **webhooks**: verify stripe signature header before queue dispatch (`8a1c3f0`, PR #142, +96/-12)

#### Fixes (1)
- **retries**: cap exponential backoff jitter at 30 seconds (`4d90b21`, PR #145, +52/-19)

#### Merges (1)
- Merge pull request #142 from team/webhook-verify (`e10b7c4`, PR #142)

## Module Area Breakdown

| Area | Commits | Files | Churn |
| --- | ---: | ---: | ---: |
| `src/billing/webhooks` | 1 | 2 | +96 / -12 |
| `src/billing/retries` | 1 | 2 | +52 / -19 |
| `src/worker/jobs` | 2 | 3 | +66 / -17 |

## File Hotspots

| Repository | File | Touches | Churn |
| --- | --- | ---: | ---: |
| worker-service | `src/worker/jobs/scheduler.py` | 2 | +66 / -17 |
| billing-api | `src/billing/webhooks/verify.py` | 1 | +84 / -10 |
```

### Daily standup formatted for Slack

```bash
git-standup-ledger standup ~/work/billing-api ~/work/worker-service --since 2d --format slack
```

Sample Slack `mrkdwn` output:

```text
*Daily Standup* (2026-12-13 to 2026-12-15)
_3 commits | 2 active days | 0 merges / 1 PRs | +118 / -36_

*2026-12-15* (2 commits)
- *billing-api*: `[fix(retries)]` cap exponential backoff jitter at 30 seconds (`4d90b21`, PR #145, +52/-19)
- *worker-service*: `[refactor(jobs)]` isolate lease renewal timer (`91fa0c2`, +40/-11)

*2026-12-14* (1 commits)
- *worker-service*: `[feat(jobs)]` expose dead-letter count in health check (`2c7e8a1`, +26/-6)
```

### JSON export and file hotspot audit

```bash
# Machine-readable weekly ledger written to disk
git-standup-ledger report ~/work -r --since this-week --format json -o weekly-ledger.json

# Inspect top 15 most-churned files over the last two weeks
git-standup-ledger hotspots ~/work -r --since 2w --top-hotspots 15

# Verify which repositories will be scanned before running a report
git-standup-ledger scan ~/work --recursive
```

## Subcommands and Options

### Subcommands

| Subcommand | Default `--since` | Purpose |
| --- | --- | --- |
| `report` | `7d` | Weekly/windowed changelog grouped by repository, Conventional Commit type, module area, and file hotspots |
| `standup` | `2d` | Day-by-day standup view sorted newest day first across all scanned repositories |
| `hotspots` | `14d` | Ranked table (or JSON) of highest-touch and highest-churn files across repositories |
| `scan` | n/a | Lists discovered local git repositories with branch and short HEAD SHA |

Running `git-standup-ledger` with flags and no subcommand (for example `git-standup-ledger --since 7d --author "Ada"`) defaults to `report`.

### Flags

| Flag | Applies To | Description |
| --- | --- | --- |
| `paths` | all | One or more repository paths or parent directories (defaults to `.`) |
| `-r`, `--recursive` | all | Recursively locate git repositories under each directory |
| `--max-depth N` | all | Maximum directory traversal depth for `--recursive` (default: `3`) |
| `--since SPEC` | `report`, `standup`, `hotspots` | Start of window: `24h`, `7d`, `2w`, `1m`, `today`, `yesterday`, `this-week`, `last-week`, or ISO date/timestamp |
| `--until SPEC` | `report`, `standup`, `hotspots` | End of window (defaults to current time, or Sunday 23:59:59 when `--since last-week`) |
| `--author PATTERN` | `report`, `standup`, `hotspots` | Filter commits by git author name/email pattern (repeatable) |
| `--no-merges` | `report`, `standup`, `hotspots` | Exclude merge commits from log collection |
| `--all-branches` | `report`, `standup`, `hotspots` | Inspect all local refs (`--all`) instead of only current `HEAD` |
| `--branch REF` | `report`, `standup`, `hotspots` | Inspect a specific branch or revision |
| `--area-depth N` | `report`, `standup`, `hotspots` | Directory depth used for module area grouping (default: `2`) |
| `--top-hotspots N` | `report`, `standup`, `hotspots` | Maximum number of hotspot entries to include (default: `10`) |
| `-f`, `--format FMT` | all | Output format: `markdown` (default), `slack`, or `json` |
| `-o`, `--output PATH` | all | Write output to a UTF-8 file instead of stdout |
| `--include-empty-repos` | `report` | Retain scanned repositories with zero matching commits in the output |

### Exit Codes

- `0`: Completed successfully.
- `1`: Git execution error, missing path, or non-repository target.
- `2`: Invalid CLI arguments or malformed date/time window specification.

## Python API

```python
from git_standup_ledger import compile_ledger, render_report

ledger = compile_ledger(
    ["./service-a", "./service-b"],
    since="7d",
    authors=["Aman Hammad"],
)
print(render_report(ledger, fmt="markdown", mode="weekly"))
```

## Development

Run formatting, linting, and the test suite locally:

```bash
ruff format --check src tests
ruff check src tests
pytest -q
```

## License

MIT License. See [LICENSE](LICENSE).
