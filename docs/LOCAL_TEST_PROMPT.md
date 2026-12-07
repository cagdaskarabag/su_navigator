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
