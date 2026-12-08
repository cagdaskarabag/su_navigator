# Issues: what to close, what stays open, what to file

*Update at 0.22.10 (2026-12-08): scheduler reassessment retries after a failed job; `adapted` only for search-clause `source=`; #32 checklist names the current paths (D-118). #32 and #42 stay open. The human review is not done.*
*Update at 0.22.9 (2026-12-08): #21 adapted `source=` control tests; #31 CIM field lists; #29 extra L001 names (D-117). #42 and #32 stay open.*
*Update at 0.22.8 (2026-12-08): Fenre findings in-app (#20); #26 facet commas; #24 KV bound; #19 internal-index presence; #17 scheduler-role hash; #22 weak control-test verdict (D-116).*
*Update at 0.22.7 (2026-12-08): #40 fixture import on Content Administration; #15 Node in CI; #46 refusal-cap accepted; #41 closed as unreproduced; #20 closed as not planned (D-115).*
*Update at 0.22.6 (2026-12-07): wording/layout #34, #35, #37, #38, #39 closed (D-114).*
*Update at 0.22.5 (2026-12-07): N-17 built (D-113); N-18 closed as a known limit (D-110); N-16 kept as accepted.*
*Update at 0.17.2 (2026-11-30): new draft N-16 (the leader gate fails open on a degraded search head cluster; accepted for the beta, not fixed). Documentation sweep: GitHub states are now used for every issue (see the table in section 2).*
*Update at 0.17.1 (2026-11-30, D-095): N-15 is fixed for the standalone 10.6.2.5 instance; its five live tests pass on the
0.17.1 code. The cluster and other Splunk versions are not measured. Nothing was posted to GitHub.*

*Update at 0.17.0 (2026-11-30, D-090 to D-094): #10 is built (D-092) and #13 is done (D-093); close both after review. #3 is not planned (D-078). The D-083 known limit (macros hiding write commands) is closed by D-091. External sign-in is verified on a throwaway instance (D-094, `docs/AUTH_VERIFICATION.md`). New draft N-15 records a KV Store element-matching finding on the standalone lab; five live tests fail there with the 0.16.1 code too.*

*Update at 0.16.1 (2026-11-29, D-089): a lab exists after all (Splunk 10.6.2.5, three-member search head cluster with a deployer, three-peer indexer cluster RF 3 / SF 2, ES 8.8.0, ESCU 6.11.1). #2 is validated (deployer install, captain-only jobs and captain transfer, KV visibility, rolling restarts, peer indexes) and can be closed as completed once the owner has read D-089. N-02 / #18 is answered for the search head cluster (viewer 403 on the user read, system token succeeds); the Splunk Cloud half stays open with #3. N-11 / #27 is validated on ES 8.8.0 except for a detection enabled in ES, which was not enabled because the validation did not change ES configuration. #4 (ES output mode) stays a design question. Five defects were found and fixed in 0.16.1 (D-089). Nothing was posted to GitHub.*

*Update at 0.9.5 (D-072): #10 is decided (macro help, no Add Macro button), #13 is decided (an empty model is partial), #20 stays documented in this repository and is not sent upstream, and #28 is built (email and webhook actions). Close #10, #13 and #28 after review; keep #20 as the record of the findings.*
*Update at 0.9.6 (D-073): the optional security_content enrichment of the ESCU bundle, the event-level data check and the deprecated-upstream flag are built (Sprint 16). Also fixed: the field profile search was refused by the app's own search guard in 0.9.4 and 0.9.5 and never stored rates; run discovery once after upgrading.*
*Update at 0.9.7 (D-074): graded coverage with gap lists, the data maturity facet, catalogue navigation and the matching of detections that already run in other apps (findings F-13 and F-14) are built (Sprint 17). Sprint 18 (0.9.8, D-075) is built: audit hash chain with verification, withdraw approval, optional second-person enable, expiring overrides, outcomes, pipeline counts and revision compare. Sprint 19 (0.9.9, D-076) is built: `ucm.framework/2` control catalogues for NIST 800-53, 800-171 and CSF 2.0 with unmapped controls visible. Sprint 20 (0.10.0, D-077) is built: assessed state with provenance, objective-level results, POA&M, evidence snapshots and the CMMC Level 2 score.*

*Update at 0.11.0 (2026-11-25, D-080): Sprint 21 is built. State on GitHub: closed by the owner are #2, #3, #4, #18, #27 (not planned), #16 (tracking) and #30 (invalid, a stray test issue); #23 is still open and is to be closed as not planned (D-079); #20 stays open until the owner has handed over the Fenre report (`docs/upstream/for-fenre-owner/`; nothing is filed upstream, D-072). New issues: #32 (human review of the security paths before 1.0, the owner's checklist) and #33 (status and roadmap at 0.11.0, replaces #16). Open and unscheduled: #15, #17, #19, #21, #22, #24, #25, #26, #29, #31.*

*Update at 0.10.0 (2026-11-25, D-078): Sprints 13 to 20 are built and merged. Issues #5 to #14 and #28 are closed (completed). Issues #2, #3, #4, #18 and #27 are dropped for lack of a lab and are to be closed as not planned. The CIM field reference and the unbuilt part of #13 are filed as #31 (draft N-14). Issue #23 is skipped and to be closed as not planned (D-079); the four Sprint 20 limits stay as they are. The full account is in `docs/FINAL_REPORT.md`. The automation that wrote the code can read and create issues but cannot comment on, edit, label or close them.*

Original text, status at **0.9.1** (Sprint 12); section 2 gives the state at 0.17.2. This file exists because the automation that wrote the code
can read GitHub issues but cannot comment on, edit, close or create them. Everything below is
text to paste. Each statement was checked against the code and the decision records on the
branch that carries this file; the tests named are in the repository.

Repository: `cagdaskarabag/su_navigator`. Issue numbers are the existing ones (#2 to #16).
New issues are drafts `N-01` to `N-13`; the operator guide (§12) and the architecture notes
refer to them by that number until they are filed, and should then be changed to the real
issue number.

Contents: 1. [Close](#1-issues-the-code-resolves-ready-to-close), 2. [Open issues and their state](#2-open-issues-and-their-state),
3. [New issues](#3-new-issue-drafts-filed).

---

## 1. Issues the code resolves (ready to close)

Each closing comment says what was wrong, what changed, how it was verified and what remains.
"Remains" always points to an open issue or a draft below, or says nothing remains.

### #5 Run control tests for all 94 fixtures, not only 2

*Resolved by 0.8.8 (D-064).*

Closing comment:

> Closing: all 94 fixtures were run, and the result is committed.
>
> **What was wrong.** The control-test feature had evidence from two use cases only, so it was
> unknown how many of the 94 fixtures were runnable and whether the verdict logic held across
> the variety of Fenre SPL.
>
> **What changed.** `tools/controltest_campaign.py` (lab only, not in the package) runs every
> fixture through the same runner the app uses (`splunk_ucm.deployment.controltest`), with
> `--bisect` row counts per pipeline stage. Findings led to fixes in 0.8.8: a new verdict
> `content_error` (Splunk ran the search and reported an error) separate from `inconclusive`,
> a search window derived from the sample's own timestamps, the manifest's `expected.max_count`
> and `expected.fields` now being applied, the index filter rewritten only in search clauses,
> multi-line samples kept as one event, and field sampling that skips fields every event has.
>
> **How verified.** Lab, Splunk Enterprise 10.2.9, no add-ons, Fenre `0e21f019`, 2026-11-24:
> 12 passed, 67 failed, 15 not runnable, 0 inconclusive, 0 SUN defects. The per-fixture table with
> the reason class and the evidence is `docs/upstream/CONTROL_TEST_CAMPAIGN.md`; raw results are
> `control_test_campaign.results.json` and `control_test_campaign.classification.json`. Unit tests:
> `tests/unit/test_controltest_precision.py`. Retention guidance for the test index is in
> operator guide §6.6a ("Retention") and D-064.
>
> **What remains.** Only 2 use cases were deployed and tested through the app (the campaign used
> the runner directly). 8 searches cannot be scoped (draft N-05), some passes are weak (N-06), the
> run was without add-ons (N-07), and the content defects have not been filed upstream (N-04).

### #6 Control test fails for fenre:UC-1.1.1: sample and SPL disagree (upstream content)

*Resolved: root cause established, recorded as finding F-01 (D-064).*

Closing comment:

> Closing: the cause is known and it is not in SUNavigator.
>
> **What was wrong.** The control test for `fenre:UC-1.1.1` failed with 0 rows.
>
> **Root cause.** Each fixture event is one `top`-style CPU table. The SPL filters `cpu=all` and needs
> `cpu_load_percent`, which only `Splunk_TA_nix` derives. With the add-on's field emulated
> (`EVAL-cpu_load_percent = 100 - pctIdle`, key=value events) the search returns **1** aggregated
> row with `observed_host` and `avg_cpu_percent`, while the manifest expects 3 rows with `host` and
> `pctIdle`. The manifest therefore cannot pass even with the add-on. This is F-01 in
> `docs/upstream/FENRE_FINDINGS.md`, with evidence and a suggested fix (`min_count: 1`, assert the
> search's own columns).
>
> **What changed in SUN.** From 0.8.8 the app reports precise verdicts (`content_error`,
> `inconclusive` only for unsearchable data, the window and manifest checks) and the lab campaign
> classifies every fixture (`docs/upstream/CONTROL_TEST_CAMPAIGN.md`).
>
> **What remains.** Filing the finding with the Fenre project (draft N-04).

### #7 Prove scheduled execution as ucm_scheduler end to end (T-20 follow-up)

*Resolved by 0.8.7 (D-063).*

Closing comment:

> Closing: scheduled execution as `ucm_scheduler` is proven on Splunk Enterprise 10.2.9, and the
> under-privileged case is detected.
>
> **What was wrong.** The first scheduled run after enabling had never been observed, a scheduler
> role without index access would run silently and return nothing, and nothing told the operator.
>
> **What changed.** (1) The live test `LiveScheduledRunTest` deploys a custom search as one user,
> approves it as another (the submitter's own approval returns 403), enables it with a one-minute cron,
> waits for a real run and reads `index=_internal sourcetype=scheduler`: `user = ucm_scheduler`,
> `app = sunavigator`, `status = success`, `result_count = 1`; owner and sharing unchanged afterwards;
> it then disables and retires the search and removes the users (D-063). (2) Every use case now has
> a requirement "runs as <account>: index access" that reads the scheduler account's roles with the
> system token (read-only) and says which indexes it cannot search; enabling a search the account cannot
> read is blocked unless an audited override reason is given. (3) "Operational" is now "Ran without error
> (not a statement about data)". (4) The scheduler account lifecycle is in operator guide §4.
>
> **How verified.** `tests/live/test_live_splunk.py::LiveScheduledRunTest` and
> `LiveSchedulerVisibilityTest`; unit tests for the evaluator and the gate.
>
> **What remains.** Role reads on a search head cluster or Splunk Cloud are unvalidated (drafts N-01 and
> N-02, and issues #2 and #3); a role change does not mark stored assessments stale (N-01).

### #8 Operator guide known limitations are outdated or duplicated

*Resolved by 0.8.9 (D-065) and kept current in 0.9.1.*

Closing comment:

> Closing: section 12 was rewritten and is now checked by a test where it can be.
>
> **What was wrong.** Section 12 of the operator guide contradicted the code (for example it said only
> two control-test cases had been run) and repeated items; version strings were edited by hand.
>
> **What changed.** Section 12 was rewritten so each item is current, appears once and ends with its
> issue number, a draft in `docs/ISSUES_PENDING.md`, or "no issue". `tests/unit/test_release_consistency.py`
> fails when `app.conf` (both version lines), `app.manifest`, `__version__`, the README package names,
> the README unit-test count, the operator guide title, intro, package names, section 12 heading and
> first changelog entry, or the newest decision record disagree on the version.
>
> **How verified.** The test runs in the unit suite and in CI. For 0.9.1 the whole document set was
> re-read (README, operator guide, architecture, security, implementation plan, decisions).
>
> **What remains.** Nothing.

### #9 Deployed searches not listed in Settings > Searches (root cause unknown)

*Resolved by 0.8.7 (D-063): not a defect in SUNavigator.*

Closing comment:

> Closing: the root cause is Splunk Web's default filter, and it is documented.
>
> **What was wrong.** A deployed search was returned by REST but did not show in Settings > Searches,
> reports, and alerts.
>
> **Root cause.** The page requests `servicesNS/<you>/<app>/saved/searches` with `search=(eai:acl.owner="<you>")
> AND (eai:acl.app="<app>")`: its default **Owner** filter is the signed-in user (captured from Splunk Web 10.2.9
> with a headless browser). Deployed searches are owned by `ucm_scheduler` (D-051; before that, by the
> approver, which is why the first observation looked the same), so they are hidden until Owner is set to
> **All** or to `ucm_scheduler`.
>
> **What changed.** Nothing in how searches are created. The use-case page says to set Owner to All, and operator
> guide §9.14 documents the cause and the workaround.
>
> **How verified.** The request was captured from Splunk Web on the lab; the listing with Owner All
> (`servicesNS/-/sunavigator/saved/searches`) shows the search. D-063 records the capture.
>
> **What remains.** Nothing.

### #11 Interactive search runs outside server-side guard rails and audit: required mitigations and review

*Resolved by 0.8.2 and 0.8.6 (D-058, D-062); the residual risks were accepted in the issue.*

Closing comment:

> Closing: every required mitigation is implemented, the security text is written, and what is left was
> accepted explicitly in this issue.
>
> **What changed (0.8.2, D-058; 0.8.6, D-062).** Explicit **Run search** button, never automatic; a visible notice
> that it runs as the user; default range 24 hours with a picker, never all time, stopped after 120 seconds,
> on Cancel or when the page is left; a display cap of 100 rows; the button is disabled with a stated reason for
> side-effect commands (also inside `map search="..."`), for hidden SPL (`savedsearch`, `loadjob`, `dbxquery`,
> a `map` that cannot be read, a macro inside a `map` string, nesting beyond three levels) and when the role lacks
> the `search` capability; for macros it waits for the server-side parse that shows what they expand to; the JS
> command list is tested against the Python policy list; results are rendered with `ucm.el` and text nodes only,
> and nothing is stored. `[interactive_search] enabled = false` removes the feature. The security implications are
> in `docs/SECURITY.md` ("Interactive search runs as the user") and D-058 and D-062.
>
> **How verified.** `tests/js/test_usecase.js` and `tests/unit/test_spl_guard_parity.py` (the Python and JS
> lists agree and the guard is run under Node), unit tests for the nested-SPL guard, a static test that no view
> script uses `innerHTML` (`tests/unit/test_js_logic.py::StaticGuardTest`, 0.9.1), and the lab checks in D-058 and D-062 (Chromium on
> Splunk 10.2.9: a result cell with markup shown as text, 150 results shown as 100, Cancel ends the job).
>
> **What remains (accepted in this issue).** SUN has no audit record of interactive runs (Splunk's own `_audit`
> logs the search under the user's name), and the UI command list is advice, not a boundary. The disabled
> button for a user without the `search` capability is covered by unit tests, not by a lab check (it belongs to
> #15). If an audit or a strict guard becomes necessary, Alternative B in this issue is the fallback.

### #12 uc_selections is readable and writable by all viewers at KV level (OD-8)

*Resolved: the write side was closed in 0.8.6 (D-062); the read side was decided as documented risk (D-061).*

Closing comment:

> Closing: the decision is recorded and the access model is documented; the writable half was removed.
>
> **What was wrong.** Any viewer could read and write every user's `uc_selections` rows through the KV Store REST
> API, bypassing the handler's per-user scoping.
>
> **What changed.** 0.8.5 (D-061) recorded the owner's decision (OD-8): selections are app-shared metadata and
> operators are told not to put anything sensitive in notes. 0.8.6 (D-062) went further than the issue's option 1:
> `metadata/default.meta` now gives `uc_selections` `write : [ admin, sc_admin ]`, and the REST handler writes
> the caller's own rows with the system token after taking the user from the session, so a viewer can no longer
> create, change or delete rows directly. Reading stays open (`read : [ * ]`) because the caller-scoped filters
> need it. `docs/SECURITY.md` ("Selections: readable at KV level, written only by the app") and D-061 and D-062
> state the model.
>
> **How verified.** `tests/unit/test_write_paths.py` (the collection is no longer user-writable) and the live
> `LiveWritePathTest.test_direct_kv_writes_are_refused` (a viewer's direct KV write to `uc_selections` is refused)
> while the UI flows still work (`test_analyst_rest_flows_still_work`; `LiveApiTest`).
>
> **What remains.** Reading other users' rows is still possible at KV level, by decision. If you want read
> isolation (option 2: the handler is the only reader), file it as a new issue; it needs a reworked read path for
> the caller-scoped filters.

*Note for the owner.* The operator guide now says the decision is recorded. If you prefer to keep #12 open as a
reminder of the read side, the guide wording still holds.

### #14 Catalogue and scans are silently bounded by KV max_rows_per_query (partly resolved)

*Resolved for the catalogue by 0.8.9 (D-065); the rest is draft N-08.* Recommendation: close and file N-08, or
keep this issue open and use N-08's body as its new text. Either is accurate.

Closing comment (if closing):

> Closing the catalogue part; the remainder moves to a new issue.
>
> **What was wrong.** Totals and scans stopped at `max_rows_per_query` (50,000) without saying so.
>
> **What changed.** `DocumentStore.count` is keys-only, so the catalogue returns `total_capped` and shows
> "50000 or more" with a note; joins that would have to scan beyond the bound refuse ("narrow the other filters
> first") instead of returning a partial set; Administration warns from 90 percent of the bound;
> `[catalog] kv_row_limit` tells the app the platform value. Operator guide §6.2 and §12 say so.
>
> **How verified.** Unit tests with a store that enforces the limit (`tests/unit/test_kv_bound.py` and the
> provider-navigation parity tests).
>
> **What remains.** Readiness, inventory and coverage counts are not marked at the bound, and the join scan is not
> paged: see the new issue (draft N-08).

---

## 2. Open issues and their state

The state column is the GitHub state checked on 30 Nov 2026 (`gh issue list --state all`). The closing comments in section 1 are the text that was posted or prepared on 25 Nov 2026; they are kept as they were written.

| # | Title | Status at 0.17.2 (GitHub state) | Next step |
|---|---|---|---|
| #2 | Validate SHC with a deployer and indexer peers | **Validated in 0.16.1 (D-089)** on Splunk 10.6.2.5: deployer install, captain-only jobs (one run, moved after a captain transfer), KV data the same on every member, rolling restarts recover without action, peer indexes listed by discovery (fixed), scheduler role reads (N-02), live suite on the captain and on another member. The leader gate fails open on a degraded cluster (N-16). **GitHub: closed as not planned on 25 Nov 2026, before the validation.** | The owner decides whether to record the validation on the issue or to reopen it. Not re-run on 0.17.x. The operator guide §3.7 has the install steps. |
| #3 | Validate on Splunk Cloud | **Not planned (D-078, D-090). GitHub: closed as not planned on 25 Nov 2026.** The package passes AppInspect with the cloud tags (a packaging check, not Splunkbase certification); runtime on a Cloud stack is not validated (managed `limits.conf`, no file access, vetting). | The Cloud wording stays "not validated, not planned". N-02 is the remaining platform gap. |
| #4 | ES 8 findings/risk output mode | **Not built. GitHub: closed as not planned on 25 Nov 2026.** The read-only hand-off (D-067) was validated on ES 8.8.0 with ESCU 6.11.1 in 0.16.1 (D-089): detection, stanza state, Content Management link, parallel-copy warning. | The hand-off stays the behaviour. An output mode needs a decision by the owner and an ES 8.8 lab run (N-11). |
| #10 | Decide whether to offer macro assistance (Add Macro) | **Built in 0.17.0 (D-092). GitHub: closed as completed on 25 Nov 2026, before the build.** Preview, reviewed create, conflict check, audit, undo and the `[macros] create_enabled` switch. Live: `LiveMacroTest` ok on a 10.6.2.5 standalone instance (30 Nov 2026). Not run on a search head cluster. Sharing defaults to global (see the operator guide). | The closure predates D-092; the owner decides whether to reopen or to record D-092 on the issue. |
| #13 | Readiness treats an installed CIM data model as met without checking it is populated | **Done in 0.17.0 (D-093). GitHub: closed as completed on 25 Nov 2026, before the build.** The populated check (D-067) stores `yes`, `no` or `unverified` per model. An empty model is partial (D-072); unverified changes nothing; `[discovery] populated_check = false` makes every model unverified. Scores are unchanged in 0.17.0. From 0.17.2 an installed model with no events keeps its use case below ready (D-097, the owner's decision). Live: `LivePopulatedTest` ok on a 10.6.2.5 standalone instance (30 Nov 2026). | The closure predates D-093 and D-097; the owner decides whether to reopen or to record them. Field presence shipped in 0.22.9 (#31 closed). Tagging is not checked. |
| #14 | Catalogue and scans silently bounded (see §1) | Catalogue part done. **GitHub: closed as completed on 25 Nov 2026.** The remaining bound on counts is open as N-08 (#24). | None for #14. Follow N-08 (#24). |
| #15 | Add automated tests for UI JavaScript | **Closed in 0.22.7 (D-115).** `tests/js/` Node suites with a fake DOM that throws on `innerHTML`; static `innerHTML` guard; CI installs Node 20 and runs the suites. Playwright is not built; Splunk Web stays a hand check (known limit). | None. |
| #16 | Tracking: open items after T-01..T-25 | Umbrella. **GitHub: closed as not planned on 25 Nov 2026**; its tracking list moved to #33 (closed 7 Dec 2026). | Later tracking is `docs/ROADMAP.md` and `docs/FEATURE_STATUS.md`. |

Comment to post on **#4** (decision note, D-067):

> Status at 0.9.1. The ES output mode is still not built, because it cannot be built or verified without an ES 8
> lab. 0.9.1 (D-067) adds a read-only hand-off so ES users are not misled: SUN detects Enterprise Security
> (`SplunkEnterpriseSecuritySuite`, checked on the Splunkbase API and the ES 8 documentation) and the ES Content
> Update app (`DA-ESS-ContentUpdate`) with the system token; for an ESCU use case it reads the shipped saved search
> (`ESCU - <name> - Rule`: state, schedule, notable and risk actions) and says "enable it in ES Content Management"
> when ES is installed, or "ESCU is installed without ES; the shipped search is disabled; SUN can deploy an
> independent copy" when it is not; it warns, without blocking, that a SUN deployment is a separate plain
> scheduled search that runs next to an enabled ESCU or ES copy. SUN never creates ES-managed content, never
> writes into another app, and "enabled in ES" never counts as enabled in SUN coverage. Verified on a lab with ESCU
> 6.11.1 and no ES. **All ES-installed behaviour is mocked in tests and unvalidated.** The Content Management link is
> built from the app id and its path is not verified for any ES version. Decision: until an ES lab exists, hand off;
> a future output mode must not weaken the governed deployment (draft, four-eyes, disabled first). Next step: an
> ES 8 lab (draft N-11).

Comment to post on **#13** (status):

> Status at 0.9.1 (D-067). Done: the populated check from the proposed work. The discovery job runs one
> `| tstats count from datamodel=<model> where earliest=-24h` per selected model (models a catalogue requirement
> or a local mapping names, then the CIM add-on's models, up to 30), in the model's own app namespace, with a
> per-search `max_time`, a total budget and a stop after three failures, and stores `populated` (`yes`, `no`,
> `unverified` with a reason code) next to the model. It is shown as a separate chip on the CIM requirement, in the
> readiness explanation and in the recommendation reasons. A model that is installed stays `met`
> (`model_present`); scores, states and the readiness corpus baseline did not change. `[discovery] populated_check
> = false` turns it off. Verified on the lab with temporary models (yes, no, not referenced, off); the lab has no CIM
> add-on. Not done, and why: (1) making installed-only `partial` or `unverified` (the first acceptance criterion)
> changes existing scores and needs your decision; (2) field presence, tagging and acceleration freshness. `yes`
> means events matched the model's constraints in the 24 hours before discovery, nothing more. Please decide
> whether a `no` should lower the score.

---

## 3. New issue drafts (filed)

Drafts N-01 to N-13 were filed on 2026-11-24 (the bodies are the text of the issues). GitHub states at 30 Nov 2026: open are #17 (N-01), #19 (N-03), #20 (N-04), #21 (N-05), #22 (N-06), #24 (N-08), #25 (N-09), #26 (N-10) and #29 (N-13); closed as not planned on 25 Nov 2026 are #18 (N-02) and #27 (N-11); closed as completed are #28 (N-12) on 25 Nov 2026 and #23 (N-07) on 26 Nov 2026. N-15 and N-16 are drafts that are not filed on GitHub.

| Draft | Issue |
|---|---|
| N-01 | [#17](https://github.com/cagdaskarabag/su_navigator/issues/17) |
| N-02 | [#18](https://github.com/cagdaskarabag/su_navigator/issues/18) |
| N-03 | [#19](https://github.com/cagdaskarabag/su_navigator/issues/19) |
| N-04 | [#20](https://github.com/cagdaskarabag/su_navigator/issues/20) |
| N-05 | [#21](https://github.com/cagdaskarabag/su_navigator/issues/21) |
| N-06 | [#22](https://github.com/cagdaskarabag/su_navigator/issues/22) |
| N-07 | [#23](https://github.com/cagdaskarabag/su_navigator/issues/23) |
| N-08 | [#24](https://github.com/cagdaskarabag/su_navigator/issues/24) |
| N-09 | [#25](https://github.com/cagdaskarabag/su_navigator/issues/25) |
| N-10 | [#26](https://github.com/cagdaskarabag/su_navigator/issues/26) |
| N-11 | [#27](https://github.com/cagdaskarabag/su_navigator/issues/27) |
| N-12 | [#28](https://github.com/cagdaskarabag/su_navigator/issues/28) |
| N-13 | [#29](https://github.com/cagdaskarabag/su_navigator/issues/29) |
| N-14 | [#31](https://github.com/cagdaskarabag/su_navigator/issues/31) (filed 2026-11-25; the body is the text of the issue) |
| N-15 | not filed (draft; fixed in 0.17.1, D-095; section below) |
| N-16 | not filed (draft; accepted risk, not fixed; section below) |


Suggested labels use the repository's existing issue style (type and area in the table of each body). The
repository has no labels today; the "Labels" line is a suggestion.

### N-01 Re-assess readiness when the scheduler account's roles change

**Closed in 0.22.8 (D-116, #17); retry fixed in 0.22.10 (D-118).** The worker hashes roles and index grants (not filter text) into `uc_sync_state`. A change queues a readiness job; Overview says "scheduler roles changed, re-assessing". From 0.22.10 `hash` is the last successful assessment, so a failed job retries, and `scheduler_roles` is an allowed job source (0.22.8 queued jobs were rejected as `unknown job source`). The two-interval lab proof is not in this release.

*Labels: enhancement, readiness.*

**Title:** Mark stored readiness assessments stale when the scheduler account's role changes

**Body:**

> ## Context
> Since 0.8.7 (D-063) every use case has a requirement "runs as `<scheduler account>`: index access", evaluated
> from the account's roles at assessment time. The roles are read with the system token and nothing is stored
> about them (only the result).
>
> ## Why this is an issue
> If the role gains or loses index access after an assessment, the stored result keeps saying `met` or `not_met`
> until someone presses **Assess** or discovery runs again. The enable gate always reads live, so enabling is safe,
> but the Readiness page, recommendations and availability filters can be wrong in the meantime.
>
> ## Why it is not resolved
> Detecting a role change means either storing a fingerprint of the account's roles and comparing it on every
> read (an extra system-token read per request) or polling in the worker. Neither was justified in 0.8.7, which
> documented the behaviour instead.
>
> ## Proposed approach
> 1. In the worker's periodic pass (no new read path for users), read the scheduler account's roles and index
>    grants, hash them, and store the hash in `uc_sync_state` (existing collection, new key).
> 2. When the hash changes, queue a full assessment (the existing job type) and write an audit event.
> 3. Show "scheduler roles changed, re-assessing" on the Overview scheduler card.
>
> ## Acceptance criteria
> - [ ] Changing the account's `srchIndexesAllowed` on the lab leads to a new assessment within two worker intervals
>   without a button press.
> - [ ] No role patterns or filter text are stored; only a hash.
> - [ ] A failed read leaves the old fingerprint and reports `unverified`.
> - [ ] Operator guide §12 item updated.

### N-02 Scheduler role reads on search head clusters and Splunk Cloud are unvalidated

*Labels: validation, platform.*

**Title:** Validate the scheduler account role reads (`authentication/users`, `authorization/roles`) on an SHC and on Splunk Cloud

**Body:**

> ## Context
> D-063 reads `authentication/users/<owner>` and `authorization/roles/<role>` with the system token. This was
> measured on a single Splunk Enterprise 10.2.9 instance, where a viewer-class user gets 403 and the system token
> succeeds.
>
> ## Why this is an issue
> On a search head cluster the role definitions may live on the deployer or an LDAP/SAML mapping; on Splunk Cloud
> role reads may be restricted. The app reports `unverified` and does not block, but nobody has checked what is
> returned, so the requirement may be `unverified` everywhere on those platforms and the enable gate never fires.
>
> ## Why it is not resolved
> No SHC with a deployer and no Cloud stack are available (see #2 and #3).
>
> ## Proposed approach
> Once a lab exists: run `LiveSchedulerVisibilityTest` and the assess flow, record what each read returns, and
> adjust the evaluator wording for the case where roles are managed outside the instance.
>
> ## Acceptance criteria
> - [ ] The results on an SHC (with a deployer) and on a Cloud stack are recorded in `docs/DECISIONS.md`.
> - [ ] The requirement text names the real reason when the read is restricted.
> - [ ] Operator guide §12 states what was validated.

**Result on a search head cluster (0.16.1, D-089).** Splunk 10.6.2.5, three members with a deployer, local roles. On
every member a viewer gets 403 on `authentication/users/<owner>` and 200 on `authorization/roles/<role>`; the system
token reads both, so the owner's roles are resolved and the requirement is `met` or `not_met`, not `unverified`.
`LiveSchedulerVisibilityTest` passed on the cluster. Roles mapped from LDAP or SAML and Splunk Cloud were not tested;
the Cloud half stays with #3.

### N-03 Requirements on internal indexes are `unverified` when `include_internal = false`

**Closed in 0.22.8 (D-116, #19).** A listed internal index is `met` (`present_not_scanned`). No new tstats over internals. A missing name stays unverified.

*Labels: enhancement, readiness.*

**Title:** Say whether an internal index exists and has data without scanning it by default

**Body:**

> ## Context
> With the default `[discovery] include_internal = false`, discovery does not list `_internal`, `_audit` and other
> `_` indexes (0.8.7, D-063). A use case that reads one gets "not verified (internal indexes are not scanned)",
> never "index not defined". ESCU and Fenre searches that read `_internal` or `_audit` are common.
>
> ## Why this is an issue
> An operator sees many `unverified` requirements that could be `met` with one setting, and the app gives no
> way to see the effect before turning the scan on. The setting is global.
>
> ## Why it is not resolved
> Scanning internal indexes changes discovery cost and what the shared inventory shows (index names are visible
> to every app user, D-044). A decision was taken to keep the default off.
>
> ## Proposed approach
> Evaluate only presence for internal indexes (an `eventcount` or `/services/data/indexes` read, no `tstats`), flag the
> row `internal`, and keep the event-level scan behind the setting. Show the counts that would change.
>
> ## Acceptance criteria
> - [ ] With the default setting a requirement on `_internal` is `met` on presence, with the note that data was not scanned.
> - [ ] No new search over internal indexes runs by default.
> - [ ] Unit and live tests for both settings; operator guide §6.4 and §12 updated.

### N-04 Report the Fenre content findings F-01 to F-11 upstream

*Labels: upstream, content.*

**Title:** File the Fenre content findings from the control-test campaign (F-01 to F-11)

**Body:**

> ## Context
> The 94-fixture campaign (0.8.8, D-064) and the SPL lint corpus run (0.8.9, D-065) found defects in the Fenre
> content (`0e21f019`). They are written up with evidence and a suggested fix in
> `docs/upstream/FENRE_FINDINGS.md` (F-01 to F-11): manifests that cannot pass (F-01, F-02, F-04, F-11), `match()`
> as a search term that never matches (F-03, 12 use cases), a value AWS does not emit (F-05), invalid regex, time
> modifier and `timechart` forms that Splunk rejects (F-06, F-08, F-09), a three-argument `match()` (F-07, corrected
> in D-065) and one generic fixture reused for 64 unrelated use cases (F-10).
>
> ## Why this is an issue
> The defects make 67 of 94 control tests fail and make some use cases deploy SPL that never fires. SUN's lint
> flags what it can, but the fix belongs upstream.
>
> ## Why it is not resolved
> Nothing has been filed on the Fenre repository; the owner has to decide how (one issue per finding, or one
> report) and under whose name.
>
> ## Proposed approach
> File one issue per finding class with the evidence copied from the report (F-07 and F-06 as corrected in D-065),
> link back to the campaign table, and re-run the campaign after each upstream release.
>
> ## Acceptance criteria
> - [ ] Each of F-01 to F-11 has an upstream issue or a written reason it was not filed.
> - [ ] `docs/upstream/FENRE_FINDINGS.md` links the upstream issues.
> - [ ] The campaign is re-run against the fixed content and the table is updated.

### N-05 Control tests cannot scope searches that filter on `source=`

**Closed in 0.22.9 (D-117, #21) Option B.** `source=` is rewritten to the per-run marker; a successful run is `adapted`. The Search tab and Scope say the original source filter is not proven. `source!=` / `source IN` stay not runnable. From 0.22.10 (D-118) `eval source=` is not labelled `adapted`. Lab: the six Fenre IDs that were not runnable only for `source=` became runnable; UC-1.2.4 and UC-1.2.29 stay not runnable (lookup / regex). Option A is not built.

*Labels: enhancement, control tests.*

**Title:** Control tests: support searches that filter on `source=`

**Body:**

> ## Context
> A control test replays the sample events into a test index with a per-run `source` marker and scopes the SPL to
> that index and marker (D-054, D-064). A search that already filters on `source=` cannot be scoped, so the
> verdict is `not_runnable`. In the campaign 8 of the 94 searches could not be scoped (some for `source=`, some for
> a customer lookup or data the rewrite cannot redirect).
>
> ## Why this is an issue
> Those use cases cannot be tested through the app at all, although the filter is part of what the detection
> should be tested for.
>
> ## Why it is not resolved
> The marker is the only isolation between runs in a shared index; replacing the SPL's own `source` filter would
> test a different search. The replay also cannot set the event `source` through the raw receiver.
>
> ## Proposed approach
> Option A: write the events with the `source` the SPL expects into a per-run index (needs index creation, which the
> app does not do). Option B: a clearly labelled "adapted search" verdict that rewrites the `source` term and says
> so. Evaluate both on the lab and record which searches become runnable.
>
> ## Acceptance criteria
> - [ ] The campaign's `not_runnable` count for `source=` searches drops to 0 or each remaining case has a reason.
> - [ ] The result text says when the search was adapted.
> - [ ] No new capability and no relaxed SPL refusal.

### N-06 Weak passes in control tests on empty buckets and defaulted values

**Closed in 0.22.8 (D-116, #22).** After a pass the runner repeats the search on an empty window; rows there make the verdict `weak`. The six Fenre IDs were not re-run live.

*Labels: bug, control tests.*

**Title:** Control tests: do not report a pass when a `timechart` returns empty buckets or `coalesce` supplies the defaults

**Body:**

> ## Context
> The campaign found passes that prove nothing: `timechart` returns rows for empty time buckets (UC-10.2.1,
> UC-12.1.1) and `coalesce` defaults make a search return rows without selecting data (UC-2.6.48, 2.6.55, 2.6.74,
> 2.6.76). The evidence column of the campaign table flags them; the app's verdict is still `passed`.
>
> ## Why this is an issue
> A green result on a search that cannot fail is false assurance, which the product rules forbid ("no unverified
> success claims").
>
> ## Why it is not resolved
> The runner counts rows. Detecting an empty bucket needs a look at the values or a second run on an empty window.
>
> ## Proposed approach
> Run the same search once on an empty window (the negative phase already exists for some searches) and downgrade a
> pass to "weak: the search also returns rows with no matching events"; show it as a distinct verdict.
>
> ## Acceptance criteria
> - [ ] The six use cases above give the weak verdict on the lab.
> - [ ] Strong passes (for example UC-9.1.2) are unchanged.
> - [ ] Operator guide §6.6a explains the verdict.

### N-07 Re-run the control-test campaign with the add-ons installed

*Labels: validation, control tests.*

**Title:** Re-run the 94-fixture campaign on a lab with the add-ons the use cases need

**Body:**

> ## Context
> The 0.8.8 campaign ran on a lab with no add-ons and no props changes. Most failures are classified as fixture or
> content defects, and one as missing add-on or KV_MODE; others may change when `Splunk_TA_nix`, the Windows add-on and
> the CIM add-on exist.
>
> ## Why this is an issue
> Without add-ons the table cannot separate "needs the add-on" from "wrong content", so the upstream report (N-04)
> could over- or under-state defects.
>
> ## Why it is not resolved
> The lab has only ESCU installed; the add-ons were not available offline.
>
> ## Proposed approach
> Install the add-ons named by the use cases (first those in the 94 fixtures), rerun `tools/controltest_campaign.py
> --bisect`, and diff the classification. This also gives the populated check (#13) a real CIM model to run against.
>
> ## Acceptance criteria
> - [ ] A second table with the same columns and the add-on versions is committed.
> - [ ] The classification file records which results changed and why.
> - [ ] The populated check is run against a real CIM model and the result is recorded in D-067's successor.

### N-08 Mark bounded counts beyond the catalogue and page the join scan

**Closed in 0.22.8 (D-116, #24).** Readiness, inventory and coverage carry `total_capped`. Joins and coverage scans page. The Platform card shows the limit and catalogue size.

*Labels: scalability, enhancement.*

**Title:** Readiness, inventory and coverage counts are silently bounded by `max_rows_per_query`; the join scan is not paged

**Body:**

> ## Context
> 0.8.9 (D-065) made the catalogue total say "50000 or more" and made joins refuse above the bound. Readiness,
> inventory and coverage counts use the same keys-only query and are not marked at the bound; the bookmark,
> availability and regulation joins scan at most 49,999 rows in one query.
>
> ## Why this is an issue
> Combined corpora can reach the bound; derived numbers (coverage, readiness totals, inventory totals) would then be
> wrong without a sign. This is the remainder of #14.
>
> ## Why it is not resolved
> The current corpora (about 16,700 Fenre records plus 2,200 ESCU detections) fit; paging is a broader refactor.
>
> ## Proposed approach
> Return `total_capped` from every count; page the scans that must be complete (facets, duplicate pass, coverage,
> join) with `skip`/`limit` loops; show the limit and catalogue size on the platform card ("max_rows_per_query = N;
> catalogue = M").
>
> ## Acceptance criteria
> - [ ] A unit test with a store that enforces the limit covers readiness, inventory and coverage.
> - [ ] The platform card shows the limit and the size.
> - [ ] No total is shown as exact when it reached the bound.

### N-09 Reindex is synchronous

*Labels: enhancement, catalogue.*

**Title:** Run **Reindex catalogue summaries** as a background job

**Body:**

> ## Context
> `POST catalog/reindex` re-derives every summary inside one REST call: about 5 ms per use case (12 s for 2,359
> documents, about 4 minutes at 49,000). A summary version change (0.9.0) asks every operator to press it.
>
> ## Why this is an issue
> One long REST call can hit proxy or browser timeouts on a large catalogue, blocks a handler thread and shows no
> progress.
>
> ## Why it is not resolved
> Looked at in 0.9.1 and left: it is not a small change with the existing job mechanism. It needs a new job type
> and document, a worker branch (the worker uses its own session and the system token, the handler uses the
> caller's), status and cancel endpoints, polling in Content Administration, an audit event, a decision on whether a
> concurrent sync blocks it, and tests for restart in the middle of a run.
>
> ## Proposed approach
> Model it on the discovery job: queue a `reindex` job (capability `ucm_manage_content`), process in batches of
> 500 with a progress counter, resume from the last key after a restart, and let the page poll.
>
> ## Acceptance criteria
> - [ ] The button queues a job and returns at once; progress is visible.
> - [ ] A worker restart resumes without re-deriving finished summaries.
> - [ ] Running it twice gives the same catalogue (as today).
> - [ ] Latency of other REST calls during a reindex is measured and does not regress.

### N-10 A comma in a facet name is lost

**Closed in 0.22.8 (D-116, #26).** Facet values keep commas. The UI writes `%2C`; a plain comma remains the separator.

*Labels: bug, catalogue.*

**Title:** Analytic story, data source and other facet values containing a comma cannot be filtered

**Body:**

> ## Context
> Facet filters pass several values as a comma-separated query parameter (D-059, D-066). A value that contains a
> comma (for some ESCU analytic stories and data sources) is split in two or dropped when the facet is stored.
>
> ## Why this is an issue
> Those use cases cannot be found with the story or data-source facet, which is the way to find ESCU use cases in
> the category *Unassigned*.
>
> ## Why it is not resolved
> The URL format is already in users' saved links and the parity tests; a new separator or an escape needs a
> decision so existing links keep their meaning.
>
> ## Proposed approach
> Accept `%2C` as an escaped comma inside a value (and write it that way from the UI), keep the plain comma as a
> separator, and test existing URLs unchanged.
>
> ## Acceptance criteria
> - [ ] A facet value with a comma can be ticked, filtered and bookmarked.
> - [ ] Existing URLs return the same results.
> - [ ] The facet document stores the full name.

### N-11 Validate the ES hand-off on a real Enterprise Security 8 instance

*Labels: validation, ES.*

**Title:** Validate the ES and ESCU hand-off with Enterprise Security installed (prerequisite for #4)

**Body:**

> ## Context
> 0.9.1 (D-067) detects ES and ESCU read-only, shows the state of ESCU's shipped saved search, links to ES Content
> Management and warns about a parallel copy. Only the ESCU-without-ES case ran on a real instance. Everything that
> needs ES installed is covered by mocked app lists and stanza states.
>
> ## Why this is an issue
> Unvalidated claims: the app id `SplunkEnterpriseSecuritySuite` for ES 8 (checked on the Splunkbase API and
> documentation only), the version string, whether the system token can read `apps/local` for it, the stanza
> state when ES manages the ESCU searches (ES may enable or rename them), the Content Management path, and whether the
> wording "enable it in ES Content Management" is right for ES 8.
>
> ## Why it is not resolved
> There is no ES lab.
>
> ## Proposed approach
> On an ES 8 instance: run the platform call and the use-case call for several ESCU detections (enabled and
> disabled in ES), check the link, check a viewer's view, and record the results. Correct `ES_APP_IDS` and
> `CONTENT_MANAGEMENT_VIEW` in `platform/security_content.py` if they differ. Then use this to design the ES
> output mode (#4).
>
> ## Acceptance criteria
> - [ ] A live test for ES installed passes and is committed.
> - [ ] The link opens Content Management on the tested ES versions, or the note says which versions it does not.
> - [ ] The operator guide and `docs/DECISIONS.md` say what was validated.

**Result on ES 8.8.0 (0.16.1, D-089).** `SplunkEnterpriseSecuritySuite` 8.8.0 and `DA-ESS-ContentUpdate` 6.11.1 are
read with the system token. ESCU ships 2,271 saved searches, all disabled. For ESCU use cases the card says
`enable_in_es`, shows the stanza state, schedule and actions, warns about the parallel copy and links to
`ess_content_management` (Security content, then Content management), which exists on ES 8.8.0; `es_link.verified` is
true for ES 8.8.x. A live test for the ES-installed branch is committed (`LiveSecurityContentTest`). Not checked: a
detection enabled in ES (enabling one changes ES configuration, which the validation did not do). `ES_APP_IDS` and
`CONTENT_MANAGEMENT_VIEW` were right and are unchanged.

### N-12 Alert action profiles (email, webhook) for deployed searches

*Labels: feature, deployment.*

**Title:** Alert action profiles for deployed searches (gated)

**Body:**

> ## Context
> Deployed searches have no email, webhook or script actions; the default alert mode only writes to Triggered
> Alerts (README, operator guide §1). Work package 5 listed alert actions as a gap and they were deliberately not
> built.
>
> ## Why this is an issue
> Operators need a notification path to make a deployed detection useful; today they add actions in Settings, which
> the app then reports as drift.
>
> ## Why it is not resolved
> Actions send data out of Splunk and can run code (script actions), so they need governance: who defines a
> profile, who approves it, which destinations are allowed, and how it is audited. None of this was decided. Any
> design must keep four-eyes approval, the disabled-first rule and the no-script rule, and must not add a bypass.
>
> ## Proposed approach
> A small set of named, admin-defined profiles (for example email to a list, webhook to an allowed host) that a
> draft can reference by name; the profile is part of the revision that is approved; script actions stay refused;
> destinations are validated against an allowlist; every use is audited.
>
> ## Acceptance criteria
> - [ ] A decision record names the allowed action types, who may define profiles and how approval works.
> - [ ] A deployed search with a profile does not appear as drift.
> - [ ] Unit and live tests cover refusal of a non-allowlisted destination and a script action.

### N-13 More SPL lint rules, evidence first

**Closed in 0.22.9 (D-117, #29).** Fourteen further eval functions are L001 as a search term, probed on 10.6.2.5 (0 rows as `| search` on two events). Fenre corpus: L001 82 (was 80; `now` in UC-10.11.76 and UC-22.3.21). L002–L006 unchanged. No new reject-rule. The lint stays advisory.

*Labels: enhancement, SPL lint.*

**Title:** Extend the SPL lint only with rules shown wrong on a real Splunk

**Body:**

> ## Context
> The lint (0.8.9, D-065) has six rules (`L001` to `L006`; `L006` since 0.12.1), each shown wrong on Splunk 10.2.9 with
> `/services/search/parser` or real searches. Rules that were considered and not shipped needed data, add-on fields
> or functions that were not probed.
>
> ## Why this is an issue
> The corpus run found 141 Fenre searches with findings; other classes of wrong SPL probably exist (for example the
> F-07 and F-06 variants), but a rule without evidence would produce false warnings, which costs trust.
>
> ## Why it is not resolved
> Each rule needs a probe on the lab and a corpus measurement before it ships.
>
> ## Proposed approach
> Pick the candidates from `docs/upstream/SPL_LINT_CORPUS.md` and the campaign's `content_error` results; probe each
> in the app namespace; add a rule only when Splunk's parser rejects it or two test events prove it never matches;
> measure the false-positive rate on the corpus.
>
> ## Acceptance criteria
> - [ ] Each new rule has a positive and a negative unit test, a lab probe recorded in `docs/DECISIONS.md`, and a corpus
>   measurement with 0 false positives against the parser where Splunk rejects the SPL.
> - [ ] The lint stays advisory: no score, approval, gate or refusal changes.

### N-14 CIM field reference and field-level checks (remainder of #13)

**Closed in 0.22.9 (D-117, #31).** Discovery stores each model's field list from `eai:data`, including eval-calculation outputs. Readiness names the count and lists `Model.field` names the definition does not have (advisory, stays met). Stale summaries need a last-complete stamp; this lab's listing has none. Tagging is not checked. Scoring is unchanged.

### N-15 KV Store queries do not match an element of an array field on the 10.6.2.5 standalone lab (fixed in 0.17.1, D-095)

*Update 7 Dec 2026 (D-107).* A second 10.6.2.5 lab (PostgreSQL KV Store backend) shows the opposite for a plain key: it matches any element. The app's filters query `_m.v` and give the same answers on both; the unit suite passes on both (`UCM_TEST_KV=element_match`). Which backend the 30 Nov lab used is not recorded.


*Labels: platform, validation.*

**Status: fixed for the standalone instance (Splunk Enterprise 10.6.2.5, KV Store `ready`, `wiredTiger`, 30 Nov 2026).
Not measured on other Splunk versions or on a search head cluster.**

*Root cause.* KV Store compares an array of strings as a whole value. `{"tags": "x"}` and `{"tags": {"$in": ["x"]}}` do not
match `["x", "y"]`; `$regex`, `$gt` and `$ne` do not look inside it either. A dotted path into an array of objects does
match element by element. The app queried the array fields as if KV Store matched elements, and the in-memory store used by
the unit tests matched elements too, so the unit suite passed. It is not a 0.17.0 regression: the same five tests fail on
0.16.1 (`7fda31c`) with the same assertion text.

*Fix (0.17.1, D-095).* Each array a filter uses is stored a second time as `<field>_m` = `[{"v": value}]` and queried as
`<field>_m.v`. The in-memory store now follows the measured rules, and refuses the forms KV Store refuses
(`$nin`, `$exists`, `$all`, `$size`, `$elemMatch`, a list argument to `$in`) with HTTP 400. Existing catalogues get the
copies from migration `0007_catalog_element_copies` on the first worker run after the upgrade. The measured truth table is
`tests/unit/test_kv_semantics.py`; the live parity test checks the same table against the live store
(`LiveKVStoreParityTest`).

*Evidence.* The five tests, before and after, on the standalone instance: see D-095 and `CHANGELOG.md` 0.17.1.

*Still open.* A search head cluster member and Splunk 10.2.9 were not probed with the element forms. Before relying on the
catalogue filters on a cluster, run `LiveKVStoreParityTest` there; a different result is a new issue.

*Availability test (checked for 0.17.1, 30 Nov 2026).* `test_availability_filter_matches_readiness_counts` is not one of the
five N-15 tests, but the 0.17.0 entry lists it with them. It failed once, in a full live run on 0.17.0 with GitHub off
(`AssertionError: 5 != 6 : partially_ready`: the catalogue total for the state against the readiness summary count).
On 0.17.1 on the standalone 10.6.2.5 instance it was run alone 10 times: 10 of 10 passed. It also passed in three full
live runs on 0.17.1 made earlier on the same Splunk version. Not reproduced in 10 runs, so the code is unchanged.
The test reads the readiness summary and the catalogue in two calls and does not call `wait_idle()`; a background
readiness pass between the two calls is one possible cause. That is not checked. Reopen if it fails again, and record the
assertion text and the run.

### N-16 The leader gate fails open: background jobs can run on more than one member when the cluster state cannot be read

*Labels: platform, reliability, security (suggested).*

**Status: open, accepted, not fixed (D-110, 0.22.4).** The maintainer kept the fail-open leader gate. Found in a review of the 0.17.x code on 30 Nov 2026 and
confirmed by reading the code and its unit tests. Not reproduced on a cluster. Validated only for normal captain election
and a planned captain transfer (0.16.1, D-089).

*Context.* The background worker (`sunavigator/bin/ucm_sync_worker.py`) passes each worker a leader callback. `_leader()`
(line 67) returns `None` when `PlatformProbe.is_shc_member()` returns `None`, `True` when it returns `False`, and
otherwise the result of `is_shc_captain()`. `is_shc_member()` (`sunavigator/lib/splunk_ucm/platform/capabilities.py`,
line 65) returns `True` on HTTP 200, `False` on 404, 503 or 400, and `None` on a transport error. `is_shc_captain()` (line
76) returns `None` when the member or captain information is missing or cannot be read. Every worker skips only when the
callback is exactly `False`: `maintenance/worker.py:44`, `content/worker.py:93`, `discovery/worker.py:116`,
`readiness/worker.py:84`, `deployment/worker.py:76`. So `None` (unknown) runs. The KV Store has no conditional update, so a
job has no atomic claim (`docs/ARCHITECTURE.md`, Concurrency).

*Effect.* When the membership endpoint answers 503, 400 or 404, or splunkd cannot be reached, a member acts as standalone and
runs its jobs (sync, discovery, readiness, coverage, control tests, deployment verification). When the captain cannot be
identified, the member runs them too. If more than one member is in such a state at the same time, the same job can run on
each of them. The enqueue refusal and the job timeout stop duplicate queued jobs of one provider on one store; they do not
stop two members that start the same job at the same moment. Effects of a duplicate run, not measured: duplicate discovery
and readiness work and duplicate writes to the same records.

*Tests that pin the current behaviour.* `tests/unit/test_hardening.py`, `LeaderElectionTest.test_standalone_is_leader`
(line 105) asserts `True` for HTTP 503 and 404. `test_unknown_when_splunkd_fails` (line 119) asserts `None`, which runs.
The source of the 503 and 404 answers is not recorded in this repository: check them on a standalone instance and on a
degraded cluster before changing the mapping.

*What was validated and what was not.* Validated on Splunk Enterprise 10.6.2.5, search head cluster with a deployer, three
members and three peers, 0.16.1 (D-089): normal captain election, captain-only jobs (one run), a job moved to the new captain
after `splunk transfer shcluster-captain`, and KV data the same on every member. Not validated: an unplanned captain loss, a
member whose splunkd cannot answer, a 503 from the membership endpoint, a captain-information outage, and two members in the
unknown state at the same time. No unplanned failover was run.

*Proposed policy (fail closed).*

| Observed state | Action |
|---|---|
| Membership endpoint 200, captain label equals this member's label | Run (captain) |
| Membership endpoint 200, captain label names another member | Skip, reason `not_shc_captain` (as now) |
| Positively standalone: the endpoint says this instance is not a cluster member. Verify the answer on a standalone 10.6.2.5 instance first; a 404 alone is not enough | Run (standalone) |
| 503, 400, timeout, transport error, captain information unreadable, empty label | Skip, reason `shc_state_unknown`; retry at the next interval; log a warning |

*Acceptance criteria.*

1. Unit: HTTP 503 and 400 from the membership endpoint make every worker skip with `shc_state_unknown`.
2. Unit: a timeout or transport error from the membership or captain endpoint makes every worker skip.
3. Unit: captain information with no label or an empty captain label makes every worker skip.
4. Unit: a positively standalone instance and a positively captain member still run (no behaviour change).
5. Unit: a positively non-captain member still skips (no behaviour change).
6. Live, on the cluster lab when one is available: a degraded run in which one member cannot answer its membership endpoint runs no job there and no job twice on the other members.
7. Live, standalone: the live suite passes unchanged.
8. The operator guide (§3.7, §12), `FEATURE_STATUS.md` and `SECURITY.md` describe the new behaviour, and this entry is closed.

*Decision for the owner.* Accept the risk for the beta, or make the fix a condition of 1.0. The fix changes behaviour only on
a degraded cluster or when the captain cannot be read; standalone and healthy-captain runs do not change.

### N-17 May a use case written in the app ever be deployed? (built D-113, 0.22.5)

*Built.* 0.18.0 lets an administrator write a use case in the app (provider `custom`). Through 0.22.4 it was assessed
and selected, but drafting a deployment was refused (`custom_not_deployable`). D-112 chose the existing workflow;
0.22.5 (D-113) lifts the refusal. Four-eyes, disabled-first and scheduler owner are unchanged. Live on Splunk Enterprise 10.6.2.5 (7 Dec 2026): `POST custom/save` then `POST deployment/draft` returned 200; the record was retired.

*Why it mattered.* A deployment turns text typed in a browser into a scheduled search that runs as the app's scheduling
account. The existing deployment workflow already governs that for provider content. The extra-strictness options
(mandatory second person when `require_approval` is off, or `ucm_admin` only) were not chosen (D-112 option b).

### N-18 App Administration: write path on a live Splunk (0.20.0, D-102; closed as known limit, D-110)

*Known limit, not a defect.* Live on Splunk Enterprise 10.6.2.5 standalone, 7 Dec 2026, 0.22.3: (1) a `ucm_admin` user
without Splunk `admin` can GET the 86 settings and is refused on write, HTTP 403 `conf_write_denied`; (2) as `admin`, a
stanza name with a colon (`provider:fenre`) is accepted; (3) a written value is on the next GET without a reload; (4) the
worker picking up a changed interval was not shown in 90 s. Reset writes shipped defaults as explicit lines in
`local/ucm.conf` (does not delete keys). The app already accepts `ucm_admin`; Splunk's conf ACL must also allow the write.
No code change.

## 4. Issues filed after the 10.4.3 walkthrough

Filed from the user guide run, as backlog. None is scheduled (see `docs/FEATURE_STATUS.md`).

| Issue | Title |
|---|---|
| #34 | A refused Check provider click says the provider could not be reached. **Closed in 0.22.6 (D-114).** |
| #35 | Audit chain refusal names `ucm_admin` although `ucm_manage_content` may also verify it. **Closed in 0.22.6 (D-114).** |
| #36 | Buttons are shown to roles that cannot use them. **Closed 7 Dec 2026.** Addressed in 0.22.0 (D-105); `GET ucm/me` live on 10.6.2.5 (0.22.5) |
| #37 | Platform card shows kvstore as unknown for users who cannot read it. **Closed in 0.22.6 (D-114).** |
| #38 | The enable note says enabling is blocked on use cases that are not blocked. **Closed in 0.22.6 (D-114).** |
| #39 | Deleting a local source mapping has no confirmation. **Closed in 0.22.6 (D-114).** |
| #40 | Control-test fixtures can only be imported through the REST API. **Closed in 0.22.7 (D-115):** Content sources, **Import fixtures**. |
| #41 | Unconfirmed: Splunk Web and the management API stopped answering during a discovery run (Splunk 10.4.3). **Closed as unreproduced (D-115).** |
| #42 | Run the live test suite on Splunk 10.4.x |

## 5. Issues filed in the beta review (26 Nov 2026)

| Issue | Title | Status |
|---|---|---|
| #43 | Run search stays disabled after a search returns zero rows | Fixed in 0.11.1; closed on GitHub 7 Dec 2026 |
| #44 | Remove the Splunk trademark from the product name in app metadata and the export header | Fixed in 0.11.1 (metadata, export header, NOTICE); the repository description is a manual setting (#47). Closed on GitHub 7 Dec 2026 |
| #45 | POA&M banner says the threshold is met while the system security plan is missing | Fixed in 0.11.1 (the POA&M module was retired in 0.14.0, D-086); closed on GitHub 7 Dec 2026 |
| #46 | Refusal audit limits as a checklist item for the human security review (#32) | Closed in 0.22.7 (D-115): cap accepted; operators use `splunkd_access`. Does not close #32 |
| #47 | Maintainer checklist before the beta announcement | Closed 8 Dec 2026 (repository settings) |

### #32 Human review — current-code checklist (0.22.10)

The GitHub issue body is the 0.11.0 snapshot. Review the paths as they exist now. Unit tests and an AI code review are not a substitute. **#32 stays open until a person works through this list.**

Keep from the original checklist:

- SPL guard, server (`spl/policy.py`) and browser (`ucm_common.js`, generated lists).
- Capability check on every POST route; roles in `authorize.conf`.
- Two-person rules: approval, enable, `override_second_person`, access-gap reason.
- Audit chain and refusal rows; `[audit]` limits (#46 accepted, D-115).
- System-token reads and writes; storage ACLs in `metadata/default.meta`.

Retired, still confirm there is no live write path:

- Assessment, POA&M and evidence snapshots (retired 0.14.0, D-086).

Add for the current code:

- Custom content becoming scheduled searches (D-113).
- Control-fixture import and its ingestion path (D-115).
- App Administration configuration writes (D-102); N-18 is the known `conf_write_denied` limit.
- Sigma's restricted YAML parser and upstream content handling (D-088).
- Current deployment, approval and override paths.
- Current system-token access (D-096) and REST capability enforcement.

Closed by documentation in this beta: the README clone URL and prerequisites, the Splunk trademark notice (README), the beta label (README and FEATURE_STATUS), the user guide notes for #43 and #45.

## 6. Issues filed from the external code review (27 Nov 2026)

| Issue | Title | Status |
|---|---|---|
| #48 | Drift check misses the alert trigger and email message settings | Fixed in 0.11.1; closed on GitHub 7 Dec 2026 |
| #49 | Outbound HTTP follows redirects past the host allowlist and forwards the token | Fixed in 0.11.1; closed on GitHub 7 Dec 2026 |
| #50 | Control-test scoping: a subsearch or append clause without an index runs on the default indexes | Fixed in 0.11.1; closed on GitHub 7 Dec 2026 |
| #51 | Hardening candidates from the external code review (11 low-severity items) | Done in 0.12.0 (item 4's optional capability check is not built); closed on GitHub 7 Dec 2026 |
