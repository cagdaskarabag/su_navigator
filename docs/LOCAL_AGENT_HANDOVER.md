# Local agent handover

Written 7 Dec 2026, 14:30 (Europe/Prague), by the cloud agent that did the work up to this point, for the agent that
continues it on the maintainer's Mac. The maintainer will run one agent from now on: you. This file is a snapshot. Before you
rely on any line of it, check it against `git log`, GitHub Actions and the files it names. Rules for every session are in
[AGENTS.md](../AGENTS.md); read that first.

## 1. State of the repository (7 Dec 2026)

| Item | State |
|---|---|
| Repository | https://github.com/cagdaskarabag/su_navigator, default branch `main` |
| Release | 0.22.3 (build 43). `main` was at `cb7744f` when this was written; GitHub Actions on it is green (unit on Python 3.9 and 3.13, package, AppInspect with the cloud tags). Tags exist for 0.7.0 to 0.7.3, 0.10.0 and 0.11.0 only; the maintainer tags |
| Tests | 1372 unit tests (also OK with `UCM_TEST_KV=element_match`, 4 skipped); 22 Node test files |
| Open branch, not merged | `cursor/adoption-design-doc-8cce`: `docs/ENVIRONMENT_AWARE_ADOPTION.md`, a draft design that is **not agreed**. Do not merge it or build from it until the maintainer decides |
| Merged branches | `cursor/live-lab-findings-8cce` and `cursor/ci-stabilise-0-22-3-8cce` are in `main` and can be deleted |
| Last releases, in short | 0.22.1: withdrawing a use case now deletes its readiness row, migration `0008_readiness_orphans`, two named KV Store array behaviours (D-107). 0.22.2: two live-test defects, document versions (D-108). 0.22.3: CI installs PyYAML, `fail-fast` off, an unreadable release package is downloaded once per run (D-109) |

## 2. The lab

Splunk Enterprise 10.6.2.5, standalone, macOS arm64, `/Applications/Splunk`, KV Store on the PostgreSQL backend.

- Management port `https://127.0.0.1:8089` (self-signed, `UCM_SPLUNK_VERIFY_TLS=0`). Splunk Web is plain HTTP on `http://127.0.0.1:8000`;
  HTTPS on 8000 is not offered.
- `[deployment] scheduled_owner = ucm_scheduler` is set in `$SPLUNK_HOME/etc/apps/sunavigator/local/ucm.conf`; the user
  `ucm_scheduler` (role `ucm_scheduler` only) exists and is kept. Without it every deploy test fails with HTTP 400, which is
  correct behaviour.
- Credentials come from the shell environment (`UCM_SPLUNK_USER`, `UCM_SPLUNK_PASSWORD`). Suggested: a file
  `~/.config/sunavigator/lab.env` with mode 600, **outside the repository and outside OneDrive**, sourced into the shell.
- Left on the lab on purpose: the withdrawn custom use case `custom:UC-live-lab-custom-error-counts-802156`, the deployment
  record `dep_fenre_UC-9.1.2` (state `deployed`, its saved search removed), the Fenre and ESCU catalogue (about 20k active
  rows), the discovery result of job `04a700a94b1244269d8171185c1dd927`.
- Host tools installed during the first runs: Node (Homebrew), libmagic, `splunk-appinspect` (user site), a Playwright venv
  that lived in `/tmp` and may be gone (recreate it: venv, `pip install playwright`, `playwright install chromium`).
- Unit tests need PyYAML. The system Python 3.9 has none; Splunk's Python has 6.0.2 (`$SPLUNK_HOME/bin/splunk cmd python3`).

## 3. Phase 0 (stabilisation): what is done and what is not

| Check | State |
|---|---|
| CI green on Python 3.9 and 3.13, packaging and AppInspect | Done on `main` (0.22.3) |
| 0.22.1 live run: install, 84 live tests, discovery, ESCU sync twice, custom use case and retire, two-person deploy, restart persistence, AppInspect | Done 7 Dec. Two live tests failed; both were test defects, fixed in 0.22.2. Migration 0008 removed 0 rows, so the 27-row readiness gap seen on 0.22.0 is **not** confirmed as the orphan-row bug |
| Rerun of `LiveApiTest`, `LiveProviderNavigationTest`, `LiveKVStoreParityTest` on 0.22.3 | **Open.** The prompt in `docs/LOCAL_TEST_PROMPT.md` (Prompt 2) was started on the Mac on 7 Dec; its report is expected as `SUNavigator-0.22.3-live-recheck.md`. Look for it before starting anything. If it is still running, let it finish and do not start a second run |
| Catalogue page in a browser, waiting for the table (about 20k rows) | **Open**, part of Prompt 2 |
| App Administration write path on a live `splunkd` (N-18) | **Open**, part of Prompt 2. Four questions to answer: may a `ucm_admin` user without the `admin` role write the file, does the stanza-creating POST accept a colon name such as `provider:fenre`, is a written value visible to the next read without a reload, does the worker pick it up |
| Agree `docs/ENVIRONMENT_AWARE_ADOPTION.md` | **Open**, waits for the maintainer; see section 4 |

When Prompt 2 is done and its failures are fixed (with tests, on a branch, with a green CI run), update the validation matrix in
`docs/FEATURE_STATUS.md`, the roadmap status line and `docs/HANDOVER.md` item 3 of section 18, and tell the maintainer
Phase 0 can be closed.

## 4. Waiting for the maintainer (do not decide these)

- **N-16** (leader gate fails open on a degraded cluster): accepted limit. If cluster support becomes a goal, the agreed
  direction is: confirmed standalone runs, confirmed captain runs, confirmed non-captain skips, unknown skips and retries; no
  setting. Not before the maintainer asks.
- **N-17** (may a custom use case be deployed): stays assessment-only.
- **The design draft** (`docs/ENVIRONMENT_AWARE_ADOPTION.md`, section 8 has a table of decisions D1 to D8 and the scope
  question). Nothing is built until the maintainer marks it. The first step it proposes is small: an exclusion reason for a
  missing required product and reasons on each Recommended next item.
- **Maintainer checklist #47**: private vulnerability reporting, whether `v0.11.0` stays the latest release, the feedback link in
  the release notes. The repository description and the `feedback` label are set.
- **Issues to close after a check** (the maintainer closes them): #43 to #45, #48 to #51, #25, #36. Still open on purpose: #32,
  #46, #20, #42, #41, #31, #24, #39, #40, #34, #35, #37, #38.
- Deferred, with no evidence of a problem: tidying migration 0008 (it scans twice and deletes row by row).

## 5. What we learned (so you do not repeat it)

- **Check CI after every push.** It was red from 29 Nov to 7 Dec because the runner had no PyYAML and nobody looked. To
  reproduce a CI failure without PyYAML, put a `yaml.py` that raises `ImportError` first on `PYTHONPATH`.
- **KV Store arrays behave in two ways** on Splunk 10.6.2.5 (`whole_value` and `element_match`). The app does not depend on
  it (catalogue filters use the `<field>_m.v` copies); `tests/kv_profiles.py` holds both and the live parity test names
  which one an instance shows.
- **A live test that compares two counts must take a stable snapshot** (the worker writes while the suite runs).
- **The Availability facet on the catalogue page is a collapsed `<details>`**: click its summary before the checkbox.
- **Do not assume an empty lab** in a live test; the lab holds 20k rows and real ESCU twins.
- **macOS packaging:** `tools/package.sh` sets `COPYFILE_DISABLE=1` so the archive has no `._*` files. It also works
  without `rsync`.
- **The first live run of 0.22.0 found real bugs that unit tests could not.** Prefer one honest live run over more mocks.

## 6. How to work with the maintainer

**Folder.** The maintainer asked for a working folder at
`/Users/ckarabag/Library/CloudStorage/OneDrive-Cisco/Work/Circuit-and-Labs/cursor/`. Create `su_navigator-work/` there with
`reports/`, `prompts/`, `downloads/`, `uploads/` and `logs/`; put live-test reports, prompts and files exchanged with the
maintainer there. **Do not put the git clone inside OneDrive without asking first.** OneDrive syncs every small file in `.git`,
`__pycache__` and `dist/`, can lock or duplicate them, and is slow on a repository this size. Offer this default: clone to
`~/work/su_navigator` and keep reports in the OneDrive folder. If the maintainer still wants the clone inside OneDrive, set
the folder to "Always keep on this device", and expect to repair a damaged `.git` once. Never store credentials in OneDrive.

**GitHub setup, with the maintainer, step by step.** Do not ask the maintainer to paste a token into the chat.
1. `git --version`, `gh --version` (`brew install gh` if missing).
2. `gh auth login` (GitHub.com, HTTPS or SSH as the maintainer prefers; the browser step is the maintainer's), then `gh auth status`.
3. `git config --global user.name` and `user.email`: ask which name and email to use for commits; do not invent one. Past commits
   in this repository are by "Cursor Agent".
4. `gh repo clone cagdaskarabag/su_navigator <chosen path>`; check `git log --oneline -3` shows the 0.22.3 commit or later.
5. Prove push access without touching `main`: create `cursor/setup-check`, push it, read its Actions run with
   `gh run list --branch cursor/setup-check` and `gh run view <id>`, then delete the branch locally and on the remote.
6. Read a failing log: `gh run view <id> --log-failed`. You need this after every push.
7. Suggest, and let the maintainer do it in GitHub settings (it needs repository admin): a branch protection rule on `main` that
   requires the checks `unit (3.9)`, `unit (3.13)` and `package`, so a red `main` cannot happen again unnoticed.

**Branches and commits.** Branch `cursor/<short-description>` (no suffix needed). One logical change per commit, message in
the imperative. Push the branch, wait for CI, report, and only then ask whether to fast-forward `main`. Never force-push.

**Reports.** After a live run write one markdown file in `reports/` named `SUNavigator-<version>-<what>.md`: a table of steps
with the command or action, pass or fail, the numbers and the verbatim failures, then what you could not check. Keep the same
form as `SUNavigator-0.22.1-live-test-report.md`.

**Voice.** Plain and short, a joke is fine, no hype. The maintainer wants evidence and a clear next step, not a summary of
effort.

## 7. First session checklist

1. Read `AGENTS.md`, this file and `docs/HANDOVER.md` (sections 1, 2, 12, 13 and 18 first).
2. Set up the folder and GitHub as in section 6. Report what worked and what did not.
3. Verify section 1 against reality (`git log`, `gh run list --branch main`) and say where this file is wrong.
4. Find out whether Prompt 2 is still running, finished (is there a report?) or never started. Ask the maintainer; do not
   guess. Then continue from section 3 of this file.
5. Do nothing from section 4 until the maintainer decides.
