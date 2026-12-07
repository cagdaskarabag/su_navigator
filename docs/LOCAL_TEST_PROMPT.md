# Local full-test prompt

Paste the block below to the coding agent when you want it to test the current
checkout against your own Splunk (a sample lab with data; no privacy concerns).
It is self-contained: it says what to run, in which order, what counts as
evidence, and what it must never do.

Before you paste it, make sure these are set in the agent's environment (never
in a file in the repository):

| Variable | Meaning |
| --- | --- |
| `UCM_LIVE_SPLUNK=1` | enables the live suite |
| `UCM_SPLUNK_URL` | management URL, for example `https://localhost:8089` |
| `UCM_SPLUNK_USER`, `UCM_SPLUNK_PASSWORD` | an admin account on the lab |
| `UCM_SPLUNK_VERIFY_TLS=0` | for the self-signed lab certificate |

The URL is the management port (8089), not Splunk Web (8000). The deploy tests need `[deployment] scheduled_owner` in `local/ucm.conf` to name a user with the `ucm_scheduler` role; without it they fail with HTTP 400, which is the app refusing correctly. Run the unit tests with Splunk's Python (`$SPLUNK_HOME/bin/splunk cmd python3 -m unittest discover -s unit -t .` from `tests/`) if the system Python has no PyYAML, and install Node for the JS tests.

---

## Prompt

You are testing SUNavigator on my local lab Splunk. The lab holds sample data
and I accept running anything against it. Work in the repository checkout.

Rules you must keep:

1. Never commit or print credentials. Read them only from the environment.
2. Never tag a release. Never touch Splunk Security Essentials (SSE) content,
   saved searches or configuration.
3. Do not push unless the unit tests print `OK`.
4. Report evidence (command, counts, the failing assertion text), not
   impressions. If something fails, find the cause in the code, fix it, add a
   test that would have caught it, and rerun from step 1.

Steps:

1. Unit tests: `cd tests && python3 -m unittest discover -s unit -t .`
   Expect the last line `OK`.
2. JavaScript suites: run every file `tests/js/test_*.js` with `node`. Expect
   no `FAIL` line.
3. Deploy to the lab: `tools/dev_deploy.sh --restart`. Confirm the web
   interface answers.
4. Live suite without GitHub:
   `cd tests && PYTHONPATH=.:live:../tools python3 -m unittest live.test_live_splunk`
   Five tests in the KV Store element-match group (N-15, fixed in 0.17.1, D-095) failed on the standalone 10.6.2.5 lab before
   0.17.1 and pass on it now. Since 0.22.1 (recorded keys since 0.22.2) `LiveKVStoreParityTest` prints which of two measured KV array behaviours the instance
   shows (D-107). A failure there is new: report it with the assertion text; do not weaken the test.
5. Live suite with GitHub (remote manifest and a real ESCU import of one
   category, then the repeat that must report unchanged with no new download):
   `UCM_LIVE_REMOTE=1 UCM_LIVE_REMOTE_SYNC=1 PYTHONPATH=.:live:../tools python3 -m unittest live.test_live_splunk.LiveRemoteEscuTest`
   If GitHub rate-limits the machine, say so and rerun later; do not mark it as
   passed.
6. Real ESCU sync of all categories through the app (not only category 2):
   use the REST route `POST /services/ucm/sync` with
   `{"provider":"escu","categories":["1","2","3","4","5","6","7"]}` as admin,
   poll `GET /services/ucm/sync?provider=escu` until the job finishes, and
   report added, updated, unchanged and invalid counts. Then repeat and report
   that the second run changes nothing.
7. Content source drop-down: open Content administration in the browser, switch
   between Fenre and ESCU, and confirm the category list, the licence line and
   the reference label change with the source (a release tag for ESCU, a
   branch or tag for Fenre). Report what you saw.
8. Package and inspect: `tools/package.sh`, then
   `splunk-appinspect inspect dist/sunavigator-<version>.tar.gz --mode precert`,
   and the same with `--included-tags cloud`. Expect zero errors and zero failures in both.
9. Sigma regression check (once the Sigma release exists): translate the rules
   that have regression data, index the regression events into a throwaway
   index on the lab, run each translated search, and compare the match counts
   with the expected ones. Report every mismatch by rule id. Delete the
   throwaway index afterwards.
10. Final report: for each step the command, pass or fail, and the numbers.
    List anything skipped and why. Do not summarise failures as flakiness
    without a reproduction.

---

## Prompt 2: recheck of 0.22.3 (corrected live tests, catalogue in a browser, App Administration writes)

For the agent on the maintainer's Mac. The rules in `AGENTS.md` apply. Report as `SUNavigator-0.22.3-live-recheck.md`.

```text
Final Phase 0 live check of SUNavigator 0.22.3 on my local lab Splunk (sample data, I accept running anything).
Browser over HTTP: http://127.0.0.1:8000. Keep it short; do not rebuild the lab.

1. Update and deploy
   `git fetch origin main && git checkout -B main FETCH_HEAD`; confirm `sunavigator/default/app.conf` says version 0.22.3 or
   later, with its build. `SPLUNK_HOME=/Applications/Splunk bash tools/dev_deploy.sh --restart`; keep
   `scheduled_owner = ucm_scheduler` in local/ucm.conf; wait 60 s for the worker.
   Unit tests with Splunk's Python: expect OK. Node tests: no FAIL.

2. The corrected live tests (UCM_LIVE_REMOTE unset)
   `cd tests && PYTHONPATH=.:live:../tools python3 -m unittest -v \
     live.test_live_splunk.LiveApiTest live.test_live_splunk.LiveProviderNavigationTest \
     live.test_live_splunk.LiveKVStoreParityTest`
   Report ok/FAIL/skip per test. For a failure copy the message verbatim. The availability test says
   "(stable across the reads)" for a real difference and "no stable snapshot" if the worker never went quiet.
   Copy the stderr lines "KV Store array behaviour on this instance: ...".

3. Catalogue in the browser (Playwright headless, log in as admin; screenshots to a folder outside the repository).
   URL http://127.0.0.1:8000/en-US/app/sunavigator/ucm_catalogue. No fixed sleeps; wait up to 120 s per condition.
   a. Wait until "Loading..." is gone from `.ucm-results` and `.ucm-results table.ucm-table tbody tr` has a row.
      Record the seconds it took. Read the total from `.ucm-results .ucm-summary-line` and compare it with
      `GET /services/ucm/catalog?count=1` total (admin).
   b. The Availability facet is a collapsed `<details class="ucm-facet">`: click its `<summary>` first. Tick "ready"
      (`label.ucm-check` containing "ready"), wait for the table again. Report four numbers: the count next to the
      checkbox, the summary-line total, `GET /services/ucm/catalog?availability=ready&count=1` total, and
      `GET /services/ucm/readiness/summary` by_state.ready. If they differ, read them again 60 s later and say
      whether they moved. Repeat for "not assessed" (expect total = catalogue total minus sum of by_state).
   c. Search `lockout`: report the row count and the first three titles.
   d. Report console errors other than the known Splunk 404s for static resources, and any "undefined" text.

4. App Administration write path (N-18). Page: Administration > App Administration (`ucm_app_admin`); REST:
   `GET /services/ucm/settings`, `POST /services/ucm/settings/set` {id, value, expected, reason, confirm},
   `POST /services/ucm/settings/reset`. Setting ids look like `deployment.allow_self_approval`.
   Create two throwaway users: `ucm_live_cfgadmin` with ONLY the role `ucm_admin` (not admin), and `ucm_live_viewer` with the
   lowest role the app ships. Delete both at the end. Before starting, copy
   `$SPLUNK_HOME/etc/apps/sunavigator/local/ucm.conf` to a temporary place outside the repository to compare later.
   For each of `admin` and `ucm_live_cfgadmin`:
   a. `GET settings`: HTTP status, number of settings (expect 86).
   b. Operational change: pick a harmless operational setting from the GET result (not a threshold that changes
      readiness, not a governance one), change it with `expected` set to the current value. Report HTTP status,
      the response, the new line in local/ucm.conf, and the read-back (`GET settings` shows the new value
      immediately, without a reload). Then `settings/reset` it.
   c. Governance change: `deployment.allow_self_approval` to true with a reason of 10+ characters and `confirm` =
      "deployment.allow_self_approval". Check the refusals first (no reason, wrong confirm: both must be refused; say with
      which status and message), then the accepted change. Report the stanza written to local/ucm.conf. A stanza name with
      a colon (`provider:fenre`) is part of N-18 question 2: change one setting under a provider stanza if the page offers
      one, otherwise say none is on the page. While it is on, check that the "Self-approval is on" banner shows on
      Deployments, then reset it.
   d. Stale write: read a setting's value, change it as the other user, then write with the old `expected`: expect
      `settings_changed`.
   e. As `ucm_live_viewer`: `GET settings` and `settings/set` must be 403.
   f. Audit: list the rows `settings.change_requested`, `settings.changed` and `refused.settings.*` written during this
      step (KV `uc_audit` or the audit page): who, setting id, old and new value, outcome, reason.
   g. The worker picks up a change on its next run (about 60 s): change an interval-type setting if one exists, wait
      90 s and say what the worker log shows. If none can be observed, say so.
   h. Diff `local/ucm.conf` against the copy from before: it must be equal (every change reset). Report the diff.

5. Clean up (users, any stanza left), and leave Splunk running.

6. Report: a table of steps 1 to 4 (command or action, pass/fail, the numbers, verbatim failures); for N-18 answer its four
   questions explicitly: (1) may a ucm_admin user without the admin role write the file, (2) does the stanza-creating POST
   accept a colon stanza name, (3) is a written value visible to the next read without a reload, (4) does the worker pick
   it up. Say plainly what you could not check. No repository changes unless a test fails for a reason in the code; then
   fix it on a new branch with a test.
```

