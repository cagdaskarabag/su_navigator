# Changelog

All releases of SUNavigator, newest first. The app was called Splunk Use Case Manager before 0.7.1; see the
migration note in the [operator guide](docs/OPERATOR_GUIDE.md#migrating-from-splunk-use-case-manager-070).

How this file was written: every entry is taken from the headings and version lines of
[docs/DECISIONS.md](docs/DECISIONS.md), from the release commits in the git history (the commit that set the
version in `sunavigator/default/app.conf`), and from the operator guide's "What changed" sections. Where a release has
no decision record, its entry names its commit. Nothing here is a summary of unrecorded work. Builds are the `build`
value in `app.conf` at the release commit. Build 29 is shared: `app.conf` has build 29 at the 0.14.0, 0.15.0 and 0.16.0 release
commits (`c125bb3`, `f6e657d`, `f1914c3`), so the headings are correct. Git tags exist for 0.7.0 to 0.7.3, 0.10.0 and 0.11.0 only
(created before this changelog); no tag exists for 0.12.0 and later, including 0.17.2. Tagging is the maintainer's decision.

## Known issues (not a release)

These apply to the current code and are not release entries. The release entries below say what changed.

- **The background-job leader gate fails open on a degraded search head cluster (N-16, accepted, not fixed).** When the
  cluster membership endpoint answers 503 or cannot be reached, or the captain cannot be identified, a member runs its
  jobs, so two members can run the same job. Normal captain election and a planned captain transfer were checked on
  0.16.1 (D-089); degraded states were not. Details, the proposed fail-closed policy and the acceptance tests:
  [ISSUES_PENDING.md](docs/ISSUES_PENDING.md), N-16. Kept as an accepted limit (D-110).
- **App Administration write needs Splunk's conf write (N-18, known limit).** A user with only `ucm_admin` (no Splunk
  `admin`) can read the settings page and is refused on write (`conf_write_denied`). An `admin` session writes, including
  stanza names with a colon. The worker picking up a changed interval was not shown. D-110.

## 0.22.10 (build 50), 8 Dec 2026

Decision D-118. Independent review of 0.22.9: scheduler reassessment retry; `source=` adaptation only in search clauses; #32 checklist for the current code.

- **Scheduler reassessment (P1).** `hash` in `uc_sync_state` is the last fingerprint a readiness job assessed successfully. Observed grants are compared to that hash; a failed job does not advance it, so the next worker pass retries. If grants revert to the last assessed fingerprint, the stuck `reassessing` flag is cleared. `scheduler_roles` is an allowed job source (queued jobs from 0.22.8 were rejected as `unknown job source` before they ran).
- **Control-test `source=` detection (P2).** `has_source_eq_filter` looks at search-clause spans, the same region `rewrite()` changes. `eval source=foo` is not labelled `adapted`.
- **#32.** The GitHub checklist is the 0.11.0 snapshot. The current-code paths (custom deploy, fixture import, App Administration writes, Sigma YAML, current deploy/approval/override, REST capabilities) are listed on the issue and in `docs/ISSUES_PENDING.md`. The human review itself is not done. #32 stays open.
- **SECURITY.md.** "Current status" is labelled as the 0.17.2 security-review baseline. The 0.22.10 status says #32 is still not done.
- **Not changed.** N-16, #42, deploy, four-eyes. No new features.
- **Tests.** 1399 unit tests of the failure lifecycle (grants change, job fails, retry; grants revert after a failed job) and of `eval source=foo`. Full live suite on Splunk Enterprise 10.6.2.5 standalone (8 Dec 2026, GitHub, remote sync and conf writes on): 87 tests, OK, 2 skipped (Windows TA sourcetype rewrite; CIM Authentication stand-in unused). KV array behaviour: `element_match`. Not 10.4.x, not a search head cluster, not Cloud.

## 0.22.9 (build 49), 8 Dec 2026

Decision D-117. Adapted control tests for `source=`; CIM field lists from live data models; extra L001 names measured on this lab.

- **Adapted control tests (#21).** A `source=` filter is rewritten to the per-run marker. A successful run is `adapted`, not `passed`. The Search tab and Scope say so. `source!=` / `source IN` stay not runnable. Option A (per-run index) is not built. Lab, Fenre `0e21f019` on 10.6.2.5: the six IDs that were not runnable only for `source=` became runnable (five failed on add-on sourcetype rewrite or empty rows; UC-1.2.6 inconclusive); UC-1.2.4 and UC-1.2.29 stay not runnable (lookup / regex).
- **CIM fields (#31).** Discovery stores each model's field list, including eval-calculation outputs (`user`/`src`/`dest` on CIM 8.8 Authentication). Readiness names the count and lists SPL fields the model does not define (advisory, stays met). Stale summaries need a last-complete stamp; this lab's listing has none.
- **SPL lint (#29).** Fourteen further eval functions are L001 as a search term. Two-event probe on 10.6.2.5: 0 rows as `| search`. Fenre corpus: L001 82 searches (was 80; `now` in UC-10.11.76 and UC-22.3.21). L002–L006 unchanged.
- **Not changed.** Deploy, four-eyes, N-16, N-18. #42 and #32 stay open.
- **Documentation.** The README beta note and the FEATURE_STATUS opening point at the validation matrix instead of listing every 0.22.x release. FINAL_REPORT is labelled as snapshots through 0.17.2.
- **Tests.** 1396 unit tests of the `source=` rewrite, `adapted` verdict, calculation field parse, extra L001 names. Node tests of the adapted card and the standing note. Targeted live: `LiveCimFieldsTest` (Authentication fields including `user`/`src`/`dest`), `LiveAdaptedSourceTest` (`adapted` and `source!=` not runnable). Not a full live suite.

## 0.22.8 (build 48), 8 Dec 2026

Decision D-116. Fenre findings in the app; facet commas; KV bound; internal-index presence; scheduler-role hash; weak control-test verdict.

- **Fenre findings (#20).** Documentation includes **Fenre findings** (`docs/FENRE_FINDINGS.md`): F-01 to F-11, corrections, lint counts. Nothing has been filed on Fenre. The working list stays in `docs/upstream/`.
- **Facet commas (#26).** A comma inside a story or data-source name is stored and filtered. The UI writes it as `%2C`; a plain comma is still the separator, so existing URLs stay two values.
- **KV bound (#24).** Readiness, inventory and coverage totals say "or more" at the row limit. Joins and coverage scans page instead of stopping. The Platform card shows `max_rows_per_query = N; catalogue = M`.
- **Internal indexes (#19).** With the default `include_internal = false`, a listed `_internal` / `_audit` requirement is met as present, with the note that events were not scanned. No new search over internals.
- **Scheduler roles (#17).** The worker hashes roles and index grants. A change queues a re-assessment; Overview says "scheduler roles changed, re-assessing". Filter text is not stored. Not proven across two live worker intervals.
- **Weak control-test verdict (#22).** A pass that also returns rows on an empty window is `weak`. Strong passes unchanged. The six Fenre IDs were not re-run live.
- **Not changed.** Deploy, four-eyes, N-16, N-18, Recommended next, custom deploy (D-113). #21, #29, #31, #32, #42 stay open.
- **Tests.** 1391 unit tests. New tests for facet commas, KV paging, internal-index presence, scheduler-role hash and the weak control-test verdict. Node tests of the encoder, the platform card, scheduler copy and the Fenre findings document. Not a live run.

## 0.22.7 (build 47), 8 Dec 2026

Decision D-115. Fixture import on Content Administration, Node in CI, refusal-cap accepted.

- **Import fixtures (#40).** Content Administration, Content sources: choose a `ucm-control-fixtures/1` file and **Import fixtures**. Needs `ucm_manage_content`. Posts to `POST ucm/controltest/import`. The page reports the count and the provider; importing again replaces that provider's fixtures.
- **Node in CI (#15).** The workflow installs Node 20 and runs `tests/js/test_*.js` before the unit suite, so the browser-module tests cannot skip. Playwright is not built; Splunk Web stays a hand check.
- **Refusal audit limits (#46).** The D-080 cap is accepted. Operators who need every refused call read Splunk's `splunkd_access`. Does not close the human review (#32).
- **#41.** Closed as unreproduced (0.12.2 on 10.2.9). No 10.4 lab.
- **Not changed.** Deploy, four-eyes, N-16, N-18, Recommended next, custom deploy (D-113).
- **Tests.** 1381 unit tests. New Node tests of Import fixtures (happy path, missing file, invalid JSON, 403) and that a reader does not get the button.

## 0.22.6 (build 46), 7 Dec 2026

Decision D-114. Five wording and layout defects, no product change.

- **Check provider (#34).** A 403 or a missing-capability refusal is "You cannot check the provider.", not "The provider could not be reached." A 400 is still a refused ref; anything else is still a reachability error.
- **Audit-chain refusal (#35).** `GET audit` and `POST audit/verify` now say `missing capability ucm_manage_content or ucm_admin`. The page titles a 403 "You cannot verify the audit chain."
- **Platform kvstore (#37).** HTTP 401/403 on `kvstore/status` is `unavailable` with evidence "not readable by this role". Other failures stay `unknown`. The Platform card shows that badge.
- **Enable note (#38).** "Enabling is blocked while readiness is …" is shown only when the use case's readiness state is in `[deployment] block_enable_states`.
- **Delete mapping (#39).** Deleting a local mapping asks first (`ucm.confirmAction`), same helper as retire.
- **Not changed.** Deploy, four-eyes, N-16, N-18, Recommended next, custom deploy (D-113).
- **Tests.** 1381 unit tests. The three new ones are `KvstoreRoleTest` (403/401 vs 500). The audit-chain 403 message is asserted on the existing verify test. Node tests of the five pages.

## 0.22.5 (build 45), 7 Dec 2026

Decision D-113. A use case written in the app goes through the same deploy workflow as provider content.

- **Custom use cases (D-113).** `deployment/draft` for provider `custom` is no longer refused. The use case page offers
  Save draft, Submit, Approve, Deploy (disabled) and Enable under the same four-eyes, disabled-first and scheduler-owner
  rules as Fenre, ESCU and Sigma. Preview marks the record deployable. The Content Administration copy and the user guide
  say to deploy from the use case page.
- **Not changed.** Approval settings, the scheduler owner, N-16, N-18, Recommended next eligibility (D-111).
- **Tests.** 1378 unit tests. `CustomDeploymentTest` in `tests/unit/test_custom_content.py` would fail with the old
  refusal. Node tests of the use case page cover Save draft on a custom record. **Live on Splunk Enterprise 10.6.2.5
  (7 Dec 2026):** `POST custom/save` then `POST deployment/draft` returned 200; `GET usecase` offered `draft`; the record
  was retired. GitHub issues that already shipped (#25, #33, #36, #43–#45, #48–#51) were closed the same day.

## 0.22.4 (build 44), 7 Dec 2026

Decisions D-110, D-111, D-112. Phase 0 closed; Recommended next shows why a use case is eligible.

- **Phase 0.** The 0.22.3 live recheck on Splunk Enterprise 10.6.2.5 standalone (Prompt 2): 28 live tests OK (GitHub skipped),
  catalogue 18233 / ready 1340 / lockout 8 after the table loaded, App Administration writes as `admin`. N-18 is recorded as
  a known limit, not an open check. N-16 stays the accepted fail-open leader gate (D-110).
- **Recommended next (D-111).** A use case with an unmet required product is left out (`needs_product_not_installed`). Each
  listed item has an `eligibility` object (why it is on the list) separate from the ranking reasons. Data that was never
  checked stays eligible with a note; a twin in another provider stays eligible with a note unless the existing quality
  option includes `provider_twin`. The draft-score formula is unchanged (`ucm.recommend/2`). The Home card shows the
  eligibility sentences and the left-out counts. No new page, no schema change.
- **Custom use cases (D-112).** They may later be deployed through the existing draft / approve / deploy-disabled / enable
  workflow. Not built in this release: drafting a custom use case is still refused (`custom_not_deployable`).
- **Not changed.** N-16 behaviour, custom deploy refusal, the ranking weights, no new KV collection.
- **Tests.** 1378 unit tests. The six new ones are in `tests/unit/test_recommend.py` (`EnvironmentEligibilityTest`). Node
  tests of the Home page cover the new wording. **The 0.22.4 eligibility change was not run on a live Splunk.**

## 0.22.3 (build 43), 7 Dec 2026

Decision D-109. Stabilisation: the CI run had been red since Sigma landed (last green run 29 Nov, 0.15.0). Release commit: see the git log for "Version 0.22.3 (build 43)".

- **CI.** The GitHub runner had no PyYAML, so 7 Sigma tests errored and one failed (1361 tests run). The unit job now installs
  `pyyaml==6.0.2`, and `fail-fast: false` lets the Python 3.9 and 3.13 jobs finish independently (3.9 had been cancelled, never run).
- **Repeated downloads.** The failure `3 != 1` was the same cause seen differently: a package that downloaded but could not be read was not
  remembered, so each category downloaded it again. `release_base._provider` now remembers a read failure for the life of the provider
  (one sync run) and raises the same error; integrity failures still retry. Applies to Sigma and ESCU. Two tests (the first fails without the fix).
- **Not changed.** N-16, N-17, N-18, migration 0008, no feature.
- **Tests.** 1372 unit tests. GitHub Actions on the branch (run 47817578717): unit (3.9) and unit (3.13) pass, the package job builds and AppInspect (cloud tags) passes; 0.22.3 package locally: AppInspect plain 0 errors, 0 failures (6 warnings), cloud 0 errors, 0 failures (5 warnings). **Not run on a live Splunk.**

## 0.22.2 (build 42), 7 Dec 2026

Decision D-108. Follow-up to the live run of 0.22.1 on a local Splunk Enterprise 10.6.2.5 (macOS). Release commit: see the git log for "Version 0.22.2 (build 42)".

- **Documents inside the app named 0.22.0.** The opening lines of the user guide, Security and Architecture said 0.22.0 after 0.22.1.
  They name the current version now, and `test_release_consistency.py` checks the opening of every in-app document.
- **Live test: twin probe.** It asserted that the new twin pair was in the first 50 of 222 twin rows, and that no twin existed
  afterwards; both only hold on an empty lab. It reads every page, and compares the count before, during (plus two) and after.
- **Live test: availability.** One summary read before the catalogue reads differed by 4 `ready` use cases (1427 against 1423,
  no orphan rows) while the worker was writing. The test now takes a snapshot only when the summary is identical before and after
  the catalogue reads, retries for two minutes, and still fails on a stable difference.
- **Live test: KV parity.** The two forms the PostgreSQL-backed lab accepts have recorded results (`$in` with an array: `a`; an object
  as equality value: `a`, `e`, `g`); the live test asserts them.
- **What the 0.22.1 live run showed.** Discovery, the ESCU sync (twice, the second changes nothing), a custom use case and its retire
  (readiness row gone), a two-person deploy, restart persistence and AppInspect passed. Migration `0008` removed 0 rows there, so
  the 27-row gap of 0.22.0 is not explained by orphan rows on that lab. The browser checks were partial.
- **Packaging.** AppInspect precert on the 0.22.2 package (0.63 MB): plain 0 errors, 0 failures (6 warnings, 143 success); `cloud` tag 0 errors, 0 failures (5 warnings, 140 success). Same warnings as before.
- **Tests.** 1370 unit tests; one new in `test_release_consistency.py`. **The changes of this release were not run on a live Splunk.**

## 0.22.1 (build 41), 7 Dec 2026

Decision D-107. Fixes from the first live run of 0.22.0 on a local Splunk Enterprise 10.6.2.5 (macOS). Release commit: see the git log for "Version 0.22.1 (build 41)".

- **Readiness summary and catalogue disagreed.** A sync or import that withdrew a use case left its readiness row behind, so
  `readiness/summary` (and the Overview and Home figures built on it) counted use cases that the catalogue hides. Withdrawing
  now deletes the row, and a one-time migration (`0008_readiness_orphans`) removes the rows already left behind.
- **KV Store array behaviour (N-15 follow-up).** A second Splunk lab showed that a plain key can match inside an array of strings,
  where the lab of 30 Nov compared the whole value. The app never depended on the difference (catalogue filters use the `_m.v`
  copies); this release proves it: the catalogue filter tests and the whole unit suite also pass on an in-memory store with the
  second behaviour (`UCM_TEST_KV=element_match`). The live parity test names both behaviours and still fails on a third.
- **Live tests on a populated lab.** The twin probe picks an ESCU use case that has no twin; the external-match probe falls back
  to a one-record fixture when every ESCU search uses macros; the availability test names the orphan rows when it fails.
- **Documentation.** Local test notes: Splunk's own Python for the unit tests (PyYAML), Node for the JS tests, the management URL
  (8089) for the live suite, and `[deployment] scheduled_owner` before any deploy test.
- **Tests.** `tests/unit/test_readiness_consistency.py` (5), the profile tests in `test_kv_semantics.py`. **Not run on a live Splunk.**
- **Packaging.** AppInspect precert on the 0.22.1 package (0.64 MB): plain 0 errors, 0 failures (6 warnings, 143 success); `cloud` tag 0 errors, 0 failures (5 warnings, 140 success), the same warnings as 0.22.0. `tools/package.sh` works without `rsync` and sets `COPYFILE_DISABLE=1` so a package built on macOS carries no `._*` files.

## 0.22.0 (build 40), 4 Dec 2026

Decisions D-105 (simplify the pages) and D-106 (all documents inside the app, new pictures). Release commit: see the git log for "Version 0.22.0 (build 40)".

- **Tabs.** The use case page is five tabs (Summary, Requirements and data, Search, Deploy, Details); Data Inventory, Content
  Administration and Coverage are tabs too. The tab is in the address (`?tab=`) and old links still land on the right tab.
  The Summary names the next step.
- **Small print behind a fold.** Legends and "how to read this page" blocks are closed by default. Nothing was deleted.
- **Buttons your role cannot use are not drawn (issue #36).** The page asks the new read-only route `GET ucm/me` and shows a
  one-line note naming the missing capability. The server still checks every request. If the route cannot be read, every
  button is shown.
- **Menu regrouped:** Home; Content; Data; Deployments; Insights; Administration; Documentation.
- **Documentation.** *User guide* is now *Documentation* and shows seven documents (user guide, operator guide, feature
  status, security, architecture, roadmap, changelog), still without pictures. `tools/build_guide.py` writes one file per
  document.
- **New pictures.** `docs/images/ui/` has 37 pictures rendered from the real page scripts with made-up data
  (`tools/render_screenshots.py`); not a live Splunk. The user guide, operator guide and README use them; 39 older pictures
  that no page script can reproduce stay, marked as 0.11.0 or 0.17.1.
- **Small fixes.** The deployment panel said no action was available while a draft could be saved; toolbar drop-downs on
  Coverage and Deployments were full width and stacked.
- **Tests.** `tests/unit/test_me_route.py` (3), `tests/js/test_simplify.js` (11), `tests/unit/test_guide_bundle.py` (7), and
  updates to the use case, Home and guide tests. **Not run on a live Splunk.**
- **Packaging.** AppInspect precert on the 0.22.0 package: plain 0 errors, 0 failures (6 warnings, 143 success); `cloud` tag 0 errors, 0 failures (5 warnings, 140 success), the same warnings as 0.21.1. Package 0.64 MB.

## 0.21.1 (build 39), 4 Dec 2026

Decision D-104 (change to D-103). Release commit: see the git log for "Version 0.21.1 (build 39)".

- **User guide without screenshots (D-104).** The 87 screenshots are no longer in the package (about 6 MB less). The guide
  text is unchanged except that lines holding only a picture are left out; the page footer links to the guide with
  screenshots on GitHub. No picture is ever loaded.
- **Links into the app.** Each chapter about a page or a task starts with **Open in the app** and links to the pages it is
  about (30 chapters, 12 pages). A test checks that every linked page exists and is in the menu and that every chapter the
  map names is still in the guide.
- **Build step.** `python3 tools/build_guide.py` no longer needs Pillow.
- **Tests.** `tests/js/test_guide.js`, `tests/unit/test_guide_bundle.py` (6). **Not run on a live Splunk.**
- **Packaging.** AppInspect precert on the 0.21.1 package: plain 0 errors, 0 failures (6 warnings, 143 success); `cloud` tag 0 errors, 0 failures (5 warnings, 140 success), the same as 0.21.0 (one warning is the Splunk version 10.6.2.5 read as a private IP).

## 0.21.0 (build 38), 4 Dec 2026

Decision D-103 (feature). Release commit: see the git log for "Version 0.21.0 (build 38)".

- **User guide inside the app (D-103).** *User guide* in the menu and a section on Home show `docs/USER_GUIDE.md` with its
  87 screenshots: contents, search, previous and next, `?c=<chapter>` links. No GitHub or network needed. A *Read the quick
  start* link joins the getting-started box. Operator guide stays on GitHub (linked).
- **Build step.** `python3 tools/build_guide.py` turns the guide and `docs/images` into `static/guide/text.js` and
  optimized PNGs; `tests/unit/test_guide_bundle.py` fails when they are out of date. The package grows by about 6 MB.
- **Tests.** `tests/js/test_guide.js` (renders every chapter of the real guide and follows every internal link),
  `tests/unit/test_guide_bundle.py` (7), Home tests. **Not run on a live Splunk.**
- **Packaging.** AppInspect precert on the 0.21.0 package: plain 0 errors, 0 failures (6 warnings, 143 success); `cloud` tag 0 errors, 0 failures (5 warnings, 140 success). The one new warning is `check_hostnames_and_ips` reading the Splunk version "10.6.2.5" in the guide text as a private IP address; it is a version number.

## 0.20.0 (build 37), 4 Dec 2026

Decision D-102 (feature). Release commit: see the git log for "Version 0.20.0 (build 37)".

- **App Administration (D-102).** A page under Administration to view and change the settings of `ucm.conf`: 86 settings
  in nine groups, each with its value, shipped default, allowed range, Save and Reset to default. Governance settings
  (self-approval, approval rules, alert-action allowlists, extra safe SPL commands, audit and audit retention) need a reason and
  the setting's name typed as confirmation. Every change is audited before and after the write with old value, new value,
  who and why, and the value is read back to catch an override. Needs `ucm_admin`; written to `local/ucm.conf` with the
  caller's own session. Secrets, proxy, CA bundle and content-source settings stay in the file.
- **Self-approval banner.** App Administration, the Deployments page and the use case deployment card show it while
  `allow_self_approval` is on.
- **Tests.** `tests/unit/test_app_settings.py` (30, including a test that compares every range and default with every read
  in the code), `tests/js/test_app_admin.js` (14), banner tests. **Not run on a live Splunk.**
- **Packaging.** AppInspect precert on the 0.20.0 package: plain 0 errors, 0 failures (5 warnings, 144 success); `cloud` tag 0 errors, 0 failures (4 warnings, 141 success).

## 0.19.0 (build 36), 4 Dec 2026

Decision D-101 (usability). Release commit: see the git log for "Version 0.19.0 (build 36)".

- **Getting started guide on Home.** A box "Getting started: step N of 3" (Choose content, Discover your data, Check
  readiness) with the instructions and a button for the current step; gone once all three are done.
- **Refresh buttons.** Home, Content Administration, Data Inventory and Readiness have a Refresh button with the time of
  the last update; Home polls every five seconds while a job is queued or running.
- **Tests.** Five new Node tests for Home, three for the Refresh buttons. **Not run on a live Splunk.**
- **Packaging.** AppInspect precert on the 0.19.0 package: plain 0 errors, 0 failures (5 warnings, 144 success); `cloud` tag 0 errors, 0 failures (4 warnings, 141 success).

## 0.18.0 (build 35), 4 Dec 2026

Decisions D-099 and D-100 (features). Release commit: see the git log for "Version 0.18.0 (build 35)".

- **Readiness can be filtered by provider (D-100).** A Provider drop-down on the Readiness page (Fenre, ESCU, Sigma,
  Custom, with counts), a "By provider" table that splits the five states per provider, and the provider badge next to
  each title. `GET readiness` takes `provider`; `GET readiness/summary` returns `by_provider`. Readiness engine
  `ucm.readiness/8`: stored assessments recompute once on upgrade, with the same scores and states.
- **Write your own use case (D-099).** Content Administration has a new section, "Your own use cases": type or paste a
  search, check it (what the app read from it, warnings, lint), change the requirements it derived, and save. The use
  case is stored as provider `custom`, appears in the catalogue and is assessed on Readiness like any other. It is
  assessed only: drafting a deployment for it is refused. Preview, save, retire and list need `ucm_manage_content`. A
  bundle with provider `custom` can be imported and never withdraws the use cases it does not list. **Open question for
  the owner (N-17):** whether such a use case may ever be deployed.
- **Tests.** `tests/unit/test_custom_content.py` (24), Node tests for the admin section, the readiness filter and the
  use case page. **Not run on a live Splunk:** the lab was decommissioned before this release.
- **Packaging.** AppInspect precert on the 0.18.0 package: plain 0 errors, 0 failures (5 warnings, 144 success); `cloud` tag
  0 errors, 0 failures (4 warnings, 141 success). No tag.
- **Documents.** Operator guide "What changed" (0.18.0), §6.2d and §6.4; user guide (Readiness, Content
  Administration, "Task: write my own use case"); ARCHITECTURE route table; SECURITY; FEATURE_STATUS; HANDOVER.

## 0.17.3 (build 34), 3 Dec 2026

Decision D-098 (bug fix). Release commit: see the git log for "Version 0.17.3 (build 34)".

- **Discovery no longer fails on a splunkd listing with bytes that are not UTF-8 (D-098).** On a local macOS 10.6.2.5
  install every discovery job failed with "invalid JSON from splunkd": a lookup CSV in another app was saved in a
  single-byte encoding, and splunkd copies its header into the lookup-table-files listing. splunkd bodies are now
  decoded with invalid bytes replaced (logged with the path and offset), in `SplunkdTransport.json()` and in the two
  `configs/conf-macros` reads. The invalid JSON error names the method and path.
- **Tests.** `tests/unit/test_splunkd_encoding.py` (6 tests). The unfixed code fails with the job record's message and
  path. Live: the maintainer's local macOS install of Splunk Enterprise 10.6.2.5 (standalone), which failed every
  discovery job on 0.17.2, installed 0.17.3 on 4 Dec 2026, and discovery completed.
- **Documents.** Operator guide "What changed" (0.17.3), troubleshooting §9.16 (this error) and §9.17 (KV Store does not
  start because another program holds Splunk's ports on `127.0.0.1`, seen during the same investigation).
- **Packaging.** AppInspect precert 0.17.3: plain tag 0 errors, 0 failures (5 warnings, 144 success); `cloud` tag 0 errors, 0 failures (4 warnings, 141 success). Unit suite: 1292 tests, OK; 21 Node test files for the browser code, all exit 0. No tag.

## 0.17.2 (build 33), 30 Nov 2026

Decision D-097, which supersedes the scoring statement of D-093. Release commit: see the git log for "Version 0.17.2 (build 33)".

- **An installed data model with no events caps the use case below ready (D-097).** While any CIM data model of a use
  case is installed and stored with `populated: no`, the state is never `ready`: it is `partially_ready` at most. The
  requirement keeps status partial (`model_empty`) and half credit, so the score is not capped. The cap is one condition
  in `readiness/scoring.py` (`empty_model_caps`). A missing model stays not met, `unverified` stays neutral, and
  `populated: yes` is met. The result text says the model is installed but has no events in the last 24 hours and how
  to check it. Readiness engine `ucm.readiness/7`: stored assessments recompute once on upgrade, so a use case with an
  installed, empty model can move from `ready` to `partially_ready`. Scores do not change.
- **Regression corpus.** `tests/fixtures/readiness/baseline.json` is unchanged: the corpus has no data-model requirement,
  so its metrics do not move.
- **Tests.** Unit: `EmptyModelScoringTest` (cap at partial for every level, size and confidence; critical empty is partial,
  not blocked; unverified neutral; missing unchanged; yes and switched-off ready; any-of exception) and
  `test_uc_9_1_1_with_an_empty_model_is_partially_ready`. Live: `LivePopulatedTest` asserts UC-9.1.1 is `ready` with an
  installed model and `partially_ready` with an empty one.
- **Live suite on the standalone 10.6.2.5 lab (30 Nov 2026).** Before (0.17.1 export, GitHub, remote sync and conf writes
  on; 0.17.1 export, same lab): 87 tests, OK, 3 skipped, 0 failed. After (0.17.2): 87 tests, OK, 3 skipped, 0 failed. The 3 skips are the ESCU tests: DA-ESS-ContentUpdate is not installed on this lab. `LivePopulatedTest` asserts UC-9.1.1 `ready` with the installed model and `partially_ready` with the empty one only in the after run; the before run used the 0.17.1 test file.
- **Documents.** Operator guide "What changed" (0.17.2) and the populated-check section; user guide readiness chapter and
  verification table; FEATURE_STATUS, ARCHITECTURE, ROADMAP, SECURITY, HANDOVER, ISSUES_PENDING (#13).
- **Packaging.** AppInspect precert 0.17.2: plain tag 0 errors, 0 failures (5 warnings, 144 success); `cloud` tag 0 errors, 0 failures (4 warnings, 141 success). Unit suite: 1286 tests, OK. No tag.

## 0.17.1 (build 32), 30 Nov 2026

Decision D-095 (issue N-15). Release commit: see the git log for "Version 0.17.1 (build 32)".

- **Array fields in KV Store (N-15, D-095).** On the standalone Splunk Enterprise 10.6.2.5 instance, KV Store compares an
  array of strings as a whole value, so a catalogue filter on one domain, MITRE id, sourcetype, regulation, quality flag,
  analytic story or data source returned nothing or the wrong records, and so did the readiness quality-flag filter. Each
  such array is now also stored as a list of objects (`<field>_m`) and queried as `<field>_m.v`. Migration
  `0007_catalog_element_copies` adds the copies to existing summaries on the first worker run after the upgrade. The
  in-memory store used by the unit tests now follows KV Store's rules and refuses the forms KV Store refuses (`$nin`,
  `$exists`, `$all`, `$size`, `$elemMatch`, a list argument to `$in`). Summaries move to version 8; Reindex is optional
  for the filters and clears the "Reindex needed" hint.
- **Tests.** The five live tests of N-15 failed on 0.16.1 (`7fda31c`) and on 0.17.0 (`201ec8c`) on the same instance, with
  the same assertion text, and pass on this release. New unit tests (`tests/unit/test_kv_semantics.py`) hold the measured
  truth table. Unit suite: 1278 tests, OK. Live suite, the same standalone instance, 30 Nov 2026: run A (GitHub off) 87 tests, OK, 9 skipped; run B (GitHub, remote sync and conf write on) 87 tests, OK, 3 skipped. Before this release, on 0.17.0 (`201ec8c`), run A was 86 tests with 6 failures (the five of N-15 and one availability count that passed on three repeats) and run B was 86 tests with 5 failures. The 11-test run recorded under 0.17.0 was a selection; it is not comparable with these full runs.
- **Not measured.** Splunk 10.2.9, a search head cluster, other Splunk versions. The search head cluster used for 0.16.1
  is no longer available.
- **Not changed.** Scoring, readiness states, the populated check, the SPL guard, Add macro, sign-in and every screen.

## 0.17.0 (build 31), 30 Nov 2026

Decisions D-090 to D-094. Release commit: see the git log for "Version 0.17.0 (build 31)".

- **Add macro (issue #10, D-092).** A `ucm_admin` user can create a search macro that a use case requires and the
  instance lacks, after a preview, a review and a digest check. The macro is created in SUNavigator's app only; a
  same-name macro in any app is a conflict, never an overwrite. Creates and removals are audited. `[macros]
  create_enabled` switches creation off.
- **SPL guard expands macros before the parser (D-091; closes the D-083 limit).** Macros the user can read are expanded,
  recursively, and the expanded search is checked for write commands and non-read-only subsearch commands before any
  parse. A computed macro is expanded only when its definition is one plain string (Splunk's `comment(1)`).
- **Empty data models (issue #13, D-093).** The populated check's text now says what `yes`, `no` and `unverified` do to
  a score. Scoring is unchanged. The field-presence check stays open as issue #31.
- **External sign-in (D-094).** For an owner whose roles come from LDAP or SAML, the index-access finding says the
  grant belongs in the group mapping. LDAP and SAML were checked on a standalone instance; the runbook and checklist
  are in [docs/AUTH_VERIFICATION.md](docs/AUTH_VERIFICATION.md).
- **Documents.** This changelog, the licence and community files, and the decision and issue records.
- **Tests.** Unit suite: 1262 tests, OK. Live suite on a standalone Splunk Enterprise 10.6.2.5 instance, 30 Nov 2026,
  two full runs of 86 tests: GitHub off, 6 failed (the five KV Store element-match tests of N-15 and
  `test_availability_filter_matches_readiness_counts`), 9 skipped; GitHub on, 5 failed (the five N-15 tests), 3 skipped.
  A separate selection of 11 tests passed with GitHub enabled, including the populated, ESCU and Sigma tests; it is not
  a full run. The five N-15 tests also failed on the 0.16.1 code (`7fda31c`) on the same instance, in a five-test
  selection (N-15 in `docs/ISSUES_PENDING.md`).
- **Superseded.** 0.17.1 replaces this entry's test counts and its statement about 0.16.1. The earlier wording
  ("72 passed, 5 failed, 9 skipped", and "three of them also fail on 0.16.1") did not match the logs and is withdrawn.

## 0.16.1 (build 30), 30 Nov 2026

Release commit `7fda31c`; decision D-089.

- **Search head cluster, indexer peers and Enterprise Security 8.8 validated (D-089).** Splunk Enterprise 10.6.2.5: three
  search head cluster members with a deployer, a three-peer indexer cluster (replication factor 3, search factor 2),
  ES 8.8.0 and ESCU 6.11.1. Five defects fixed: discovery now lists indexes that exist only on the indexer peers,
  deployment health ignores the captain's delegation lines, Sigma Windows searches use the add-on sourcetype and
  source, the Sigma source panel shows its own description, and control-test messages name a missing test index.

## 0.16.0 (build 29), 29 Nov 2026

Release commit `f1914c3`; decision D-088.

- **Sigma as a content source: in-app translator, release packs, attribution in the search.** A third source in the
  Content source drop-down. The app reads Sigma release packs, digest-checked, and translates the rules to SPL in the app.

## 0.15.0 (build 29), 29 Nov 2026

Release commit `f6e657d` (remote ESCU sync from the GitHub release package, Content source drop-down, provider-neutral
plumbing). Decision D-087: content-source drop-down and remote ESCU synchronization (release package).

Build numbers in history. `app.conf` says build 29 in three releases: 0.14.0 (`c125bb3`), 0.15.0 (`f6e657d`) and
0.16.0 (`f1914c3`). The build was not incremented in those commits. 0.16.1 (`7fda31c`) is build 30, the first build after
29. The released commits are not rewritten. No code reads the build number; the version in `app.conf`, and the
`app_version` recorded by the migrations, identify a release.

## 0.14.0 (build 29), 28 Nov 2026

Release commit `c125bb3`; decision D-086: compliance module retired (assessments, CMMC score, POA&M and evidence
snapshots).

## 0.13.0 (build 28), 28 Nov 2026

Release commit `e1c8e19`; decision D-085: compliance module off by default (`[features] compliance`), API handlers split
by domain.

## 0.12.2 (build 27), 28 Nov 2026

Release commit `234e9e5`; decision D-084: close the confirmed review items, name the scheduler reach, background
Reindex, never touch Splunk Security Essentials (SSE).

## 0.12.1 (build 26), 27 Nov 2026

Release commit `ec87059`; decision D-083: subsearches that write are not parsed; control-test sourcetype note; lint
rule L006. Macro-hidden writes were not covered; that limit was closed in 0.17.0 (D-091).

## 0.12.0 (build 25), 27 Nov 2026

Release commit `75d9330`; decision D-082: hardening release, the eleven low-severity items of the external review (#51).

## 0.11.1 (build 24), 27 Nov 2026

Release commit `6fa487c`; decision D-081: redirects, drift coverage, control-test scoping and three small fixes (#43,
#44, #45, #48, #49, #50 from the beta and external reviews).

## 0.11.0 (build 23), 25 Nov 2026

Release commit `ae8dc0e` (Sprint 21); decision D-080: stabilisation. The browser guard fails closed, access gaps and
overrides need a second look, refusals are audited.

## 0.10.0 (build 22), 25 Nov 2026

Release commit `9ad193c` (Sprint 20). Decisions D-077 (assessed state, objectives, POA&M, evidence snapshots, CMMC score;
retired in 0.14.0), D-078 (platforms without a lab are not validated and not planned) and D-079 (delivery scope).

## 0.9.9 (build 21), 25 Nov 2026

Release commit `7136a3e` (Sprint 19); decision D-076: `ucm.framework/2` control catalogues (NIST 800-53, 800-171, CSF 2.0)
and unmapped controls made visible.

## 0.9.8 (build 20), 25 Nov 2026

Release commit `5509f5c` (Sprint 18); decision D-075: lifecycle refinements and a tamper-evident audit trail.

## 0.9.7 (build 19), 25 Nov 2026

Release commit `9e15134` (Sprint 17); decision D-074: brownfield and navigation (graded coverage, data maturity,
detections that already run).

## 0.9.6 (build 18), 25 Nov 2026

Release commit `6c2d7c7`; decision D-073: ESCU depth (enrichment from security_content, event-level data check).

## 0.9.5 (build 17), 25 Nov 2026

Release commit `6d75ac8`; decision D-072: owner decisions of 25 Nov 2026. No data lowers the score; macro help; email and
webhook actions; Fenre findings.

## 0.9.4 (build 16), 25 Nov 2026

Release commit `5897ef8` (Sprint 15). Decisions D-070 (data evidence beside readiness, 30-day freshness, the environment
health panel and the summary check) and D-071 (Apache License 2.0 for SUNavigator's own code, content and documentation).

## 0.9.3 (build 15), 25 Nov 2026

Release commit `456425c` (Sprint 14); decision D-069: operational health (dispatch failures, health and schedule advisories,
cron jitter).

## 0.9.2 (build 14), 25 Nov 2026

Release commit `bd0c8ad` (Sprint 13); decision D-068: leading command names in the SPL guard, a scheduler role that
cannot write, acceleration read from the listing.

## 0.9.1 (build 13), 24 Nov 2026

Release commit `33f2e01`; decision D-067: ES and ESCU read-only hand-off, and the populated check for CIM data models.

## 0.9.0 (build 12), 24 Nov 2026

Release commit `e6b7f56` (Sprint 11); decision D-066: provider-aware navigation, twin lineage, quality-aware discovery and
the Plan deployment step.

## 0.8.9 (build 11), 24 Nov 2026

Release commit `91585aa`; decision D-065: advisory SPL lint, bounded-total warning and the documentation pass.

## 0.8.8 (build 10), 24 Nov 2026

Release commit `a54957c`; decision D-064: control-test precision and the 94-fixture campaign.

## 0.8.7 (build 9), 24 Nov 2026

Release commit `33abf9e`; decision D-063: scheduler-principal visibility, scheduled-run proof and the Settings listing.

## 0.8.6, 24 Nov 2026

Commit `8149285` (S7); decision D-062: nested-SPL guard, interactive-search switch and handler-only selection writes.

## 0.8.5, 24 Nov 2026

Commit `f2833e0` (S6); decision D-061: requirement result counts, wording, and selections as shared metadata.

## 0.8.4 (build 6), 24 Nov 2026

Commit `3bcc120` (S5); decision D-060: recommended next use cases.

## 0.8.3, 24 Nov 2026

Commit `aad6dec` (S4); decision D-059: catalogue facets, bookmarks, readiness availability and KPI cards.

## 0.8.2, 24 Nov 2026

Commit `2056a7b` (S3); decision D-058: use-case page summary, interactive search under the user's permissions.

## 0.8.1, 24 Nov 2026

Commit `16325c3` (S2); decision D-057: Home page as the default landing view.

## 0.8.0, 24 Nov 2026

Commit `104a82b` (S1); decision D-056: select-all for categories, readiness glossary and cache busting. A Splunk Lantern
import on the `cursor/lantern-provider` branch was not part of this line; the main line dropped it on 23 Nov 2026
(commit `647a90f`).

## 0.7.3, 24 Nov 2026

Commit `b1dfe8c` (sourcetype any-of groups). Decisions D-040 to D-055 are marked 0.7.3+ in the decision record; each
names its own task (T-05 to T-25).

## 0.7.2, 24 Nov 2026

Release commit `7ed74bb`. Decisions D-037 (oneshot result contract), D-038 (SPL execution policy) and D-039 (evidence and job
collections written with the system token).

## 0.7.1, 20 Nov 2026

Commit `3ffca28` (rename the app to SUNavigator and release 0.7.1). The tag `v0.7.1` points at `647a90f`, the commit
that restored the 0.7.1 state of the main line.

## 0.7.0, 20 Nov 2026

Commit `1b241a1` (WP7: hardening and 0.7.0 release); operator guide in `48ef754`.

## Earlier work, 19 to 20 Nov 2026

Work packages WP0 to WP6 (commits `7ac493a` to `d46e2e7`): app skeleton, Fenre content provider, sync engine, searchable
catalogue, readiness engine, selection backlog, guided deployment, framework coverage and run status. Decisions before
D-037 are recorded in `docs/DECISIONS.md`.
