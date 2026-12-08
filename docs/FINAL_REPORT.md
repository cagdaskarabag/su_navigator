# Final report

> **Status note (8 Dec 2026, 0.22.10).** This file is a set of dated snapshots through 0.17.2. Nothing in those
> snapshots was rewritten. It is **not** the current validation record. For 0.18.0 to 0.22.10 use
> [CHANGELOG.md](../CHANGELOG.md), [FEATURE_STATUS.md](FEATURE_STATUS.md#validation-matrix) and
> [DECISIONS.md](DECISIONS.md) D-099 to D-118. The current state is in [HANDOVER.md](HANDOVER.md). Open items:
> [ISSUES_PENDING.md](ISSUES_PENDING.md) (#32 and #42 stay open). Sections marked *superseded* describe 0.11.0.

## 0. Releases 0.18.0 to 0.22.10 (pointer, 8 Dec 2026)

Not a live-suite report. Pointers only, so this file is not mistaken for current status.

| Item | Where |
|---|---|
| Current package | 0.22.10 (build 50) |
| What each 0.18–0.22.10 release changed | [CHANGELOG.md](../CHANGELOG.md), [DECISIONS.md](DECISIONS.md) D-099 to D-118 |
| What was run, where and when | [FEATURE_STATUS.md](FEATURE_STATUS.md#validation-matrix) |
| Last full live suite | 0.17.2 on Splunk Enterprise 10.6.2.5 standalone (section below) |
| Later live checks on that lab | 0.22.0–0.22.3 in the matrix; 0.22.9 targeted probes (#21, #31, #29); 0.22.10 unit tests only |
| Search head cluster | 0.16.1 only |
| Unit tests | 1399; 22 Node files, in CI |
| Closed in 0.22.9 | #21, #31, #29 |
| Still open on purpose | #32 (human security review; checklist updated in 0.22.10), #42 (live suite on 10.4.x) |

## 0a. Release 0.17.1 (build 32, 30 Nov 2026)

Decision D-095 (N-15). The five live tests that failed on 0.16.1 and on 0.17.0 now pass on the same standalone instance.
The 0.17.0 section below is kept as it was written.

| Check | Result |
|---|---|
| Unit suite, `cd tests && python3 -m unittest discover -s unit -t .` | `OK`, 1278 tests |
| JavaScript, every `tests/js/test_*.js` with `node` | 19 files, all exit 0 |
| Live suite, standalone Splunk Enterprise 10.6.2.5, run A (GitHub off) | 87 tests, OK, 78 passed, 9 skipped |
| Live suite, same instance, run B (GitHub, remote sync, conf write on) | 87 tests, OK, 84 passed, 3 skipped |
| AppInspect precert, plain | 0 errors, 0 failures, 5 warnings, 144 success |
| AppInspect precert, `--included-tags cloud` | 0 errors, 0 failures, 4 warnings, 141 success |
| Tags | None created |

**N-15 before and after, same instance.** Five tests, with the first assertion line of each failure:

| Test | 0.16.1 (`7fda31c`) | 0.17.0 (`201ec8c`) | 0.17.1 |
|---|---|---|---|
| `LiveKVStoreParityTest.test_operators_match_in_memory_semantics` | FAIL `Lists differ: [] != ['a']` | FAIL, same | ok |
| `LiveApiTest.test_facets_match_filters` | FAIL `Tuples differ: (200, 0) != (200, 1)` | FAIL, same | ok |
| `LiveApiTest.test_offline_import_and_read_paths` | FAIL `False is not true` | FAIL, same | ok |
| `LiveProviderNavigationTest.test_twin_links_both_ways_with_and_without_the_twin` | FAIL `False is not true : 0` | FAIL, same | ok |
| `LiveProviderNavigationTest.test_wave_story_and_data_source_facets_equal_filter_totals` | FAIL `0 != 1 : ('story', ...)` | FAIL, same | ok |

Command (the same for each commit; the password is read from `UCM_SPLUNK_PASSWORD` and is not written to any file):
`cd tests && UCM_LIVE_SPLUNK=1 UCM_SPLUNK_URL=<management URL> UCM_SPLUNK_USER=admin UCM_SPLUNK_VERIFY_TLS=0 PYTHONPATH=.:live:../tools python3 -m unittest -v live.test_live_splunk.LiveKVStoreParityTest.test_operators_match_in_memory_semantics live.test_live_splunk.LiveApiTest.test_facets_match_filters live.test_live_splunk.LiveApiTest.test_offline_import_and_read_paths live.test_live_splunk.LiveProviderNavigationTest.test_twin_links_both_ways_with_and_without_the_twin live.test_live_splunk.LiveProviderNavigationTest.test_wave_story_and_data_source_facets_equal_filter_totals`.

**Root cause.** KV Store compares an array of strings as a whole value; only a dotted path into an array of objects matches
element by element (measured, 30 Nov 2026). The app and the in-memory test store both assumed element matching. Fixed by
element copies queried as `<field>_m.v` (D-095). The in-memory store now refuses what KV Store refuses.

**Other results in the runs.** Run A on 0.17.0 also failed `LiveApiTest.test_availability_filter_matches_readiness_counts`
once (`5 != 6 : partially_ready`). The same test passed three times in a row on the same lab state, and the cause is not
known. It compares two separate API calls, so a readiness change between them would explain it; not reproduced, not
attributed. It passed in both final runs.

**Upgrade check on the lab.** The lab catalogue was put back to summary version 7 without copies, and the migration
`0007_catalog_element_copies` ran on the worker's next cycle: 1250 summaries, no mismatches between an array and its
copy, and the domain and MITRE filters returned the counts of a Python scan (3 and 6). The summaries stay at version 7 until
Reindex.

**Not measured.** Splunk 10.2.9, a search head cluster and other versions. The cluster used for 0.16.1 is no longer
available.

---

## 0. Release 0.17.0 (build 31, 30 Nov 2026)

Decisions D-090 to D-094. The 0.11.0 sprint report follows in section "Sprints 13 to 21" and is not updated.

| Check | Result |
|---|---|
| Unit suite, `cd tests && python3 -m unittest discover -s unit -t .` | `OK`, 1262 tests |
| JavaScript suites, every `tests/js/test_*.js` with `node` | 22 files, all exit 0, no FAIL line |
| Live suite, standalone Splunk Enterprise 10.6.2.5 (30 Nov 2026), run A (all tests, GitHub off) | 86 tests: 72 passed, 5 failed, 9 skipped |
| Live suite, same instance, run B (GitHub on, conf write on) | 11 tests: all passed (populated yes/no/unverified and switched off, ESCU refuse and manifest, ESCU sync with repeat unchanged, Sigma provider list, Sigma sync, Sigma pin refusal, Sigma manifest, remote manifest) |
| AppInspect precert, plain | 0 errors, 0 failures, 5 warnings, 144 success |
| AppInspect precert, `--included-tags cloud` | 0 errors, 0 failures, 4 warnings, 141 success |
| Tags | None created |

The five failures in run A are `LiveKVStoreParityTest.test_operators_match_in_memory_semantics`,
`LiveApiTest.test_facets_match_filters`, `LiveApiTest.test_offline_import_and_read_paths`,
`LiveProviderNavigationTest.test_twin_links_both_ways_with_and_without_the_twin` and
`LiveProviderNavigationTest.test_wave_story_and_data_source_facets_equal_filter_totals`. Their first assertion
messages: facets `Tuples differ: (200, 0) != (200, 1)`; offline import `False is not true`; operators
`Lists differ: [] != ['a']`; twin links `False is not true : 0`; wave story `0 != 1 : ('story', {'id': 'Brute Force',
'count': 1})`. Three of them (operators, facets, offline import) were also run on the 0.16.1 code (`7fda31c`) on the
same instance and failed the same way; the other two were not run on 0.16.1 (N-15 in `docs/ISSUES_PENDING.md`). They are
reported as failures, not as flaky tests.

### Decisions

| Decision | Built | Evidence |
|---|---|---|
| D-092, issue #10: Add macro | Preview, digest-confirmed create, same-name conflict refusal, rollback, audit, removal of created macros only, `[macros] create_enabled` | `tests/unit/test_macros.py` (27 tests); live `LiveMacroTest` (five tests, in run A) |
| D-091: SPL guard expands macros before the parse; closes the D-083 limit | Recursive expansion, fail-closed on unreadable or computed macros, plain-string `comment(1)` | `tests/unit/test_parse_guard.py` (41 tests, including `test_comment_macro_as_splunk_ships_it_is_sent`); live `test_write_commands_are_refused_and_nothing_is_written` ok in run A |
| D-093, issue #13: empty data models | Populated check text and tests; an empty model stays partial (D-072); field checks left to #31 | `tests/unit/test_populated.py`; live `LivePopulatedTest` in run B (ok, including the switched-off run) |
| D-094: external sign-in | Owner type read from the user record; group-mapping wording for LDAP and SAML owners | `tests/unit/test_principal.py` (71 tests); LDAP and SAML sign-in checked on the lab, see `docs/AUTH_VERIFICATION.md` |

### LDAP and SAML

Both were checked on a throwaway standalone Splunk 10.6.2.5 in its own directory, on non-default ports, with OpenLDAP
2.6.10 and Keycloak 26.1.0. LDAP signed in three users with type `LDAP` and the roles mapped from their groups. SAML
signed in the same three users with type `SAML`, with usernames `<name>@sun.lab` and the same roles. The problems found
(the role-map stanza name `roleMap_SAML`, the unsigned AuthnRequest setting, the single active `authType`, and
`sslVerifyServerCert` at its default) and the limits are in `docs/AUTH_VERIFICATION.md`, which also holds the LDAP
runbook and the SAML checklist. Recorded reads (no secrets) are outside the repository.

### Open items

- N-15: KV Store does not match an element of an array field on the 10.6.2.5 standalone lab; five live tests fail.
  Not known on a search head cluster. The D-089 cluster is no longer available.
- #31: field and acceleration checks for #13 are not built.
- Add macro and external sign-in are not tested on a search head cluster.
- Splunk Cloud: not validated and not planned (D-078, D-090). Issue #3 to be closed as not planned by the owner.
- Issues #10 and #13 to be closed by the owner after review of D-092 and D-093.

### Owner questions

1. Which identity provider and sign-in method does the production scheduled-search owner use?
2. Should SAML and Add macro be validated on a search head cluster before the next announcement?

---

## Sprints 13 to 21 (0.9.2 to 0.11.0)

*Status at 0.11.0, build 23, 2026-11-25. Everything below was checked against `main` and the lab results
recorded in `docs/IMPLEMENTATION_PLAN.md`.*

## 1. State of the repository

| Item | State |
|---|---|
| `main` | version 0.11.0, build 23 (`app.conf` and `app.manifest` agree); every remote feature branch is merged |
| Unit tests | 1074 passed (mocked, plus Node tests of the browser modules) |
| Lab live suite | 78 tests OK, 2 skipped, Splunk Enterprise 10.2.9, single instance |
| AppInspect (`cloud` tag, precert) | 0 errors, 0 failures, 4 warnings |
| Release tag | `v0.11.0` (`v0.10.0` before it; earlier tags stop at `v0.7.3`, and `0.8.0` to `0.9.9` were not tagged) |
| Licence | Apache License 2.0 for SUNavigator's own code, content and documentation (D-071); third-party notices in `THIRD_PARTY_NOTICES.md` |

The README version badge showed `0.9.x` after the 0.10.0 release because it was a hand-written static badge that no
test looked at. It now follows the app version (`0.11.x`), and `tests/unit/test_release_consistency.py` fails when the badge and
`app.conf` disagree on major and minor version.

## 2. What was delivered

One row per release; the decision record has the reasoning, the operator guide (`What changed in 0.9.x to 0.13`)
has the instructions. The same table is in `docs/IMPLEMENTATION_PLAN.md` (WP9).

| Version | Delivered | Record |
|---|---|---|
| 0.9.2 | SPL guard classifies the first word of a bracket, scheduler role cannot write, acceleration read from the listing | D-068 |
| 0.9.3 | Dispatch failures in run status, health advisories, schedule advice, cron jitter | D-069 |
| 0.9.4 | Data seen state, 30-day freshness, environment health, summary check, field profile; Apache-2.0 | D-070, D-071 |
| 0.9.5 | Owner decisions: empty model is partial, macro help, email and webhook actions, Fenre findings in the repository | D-072 |
| 0.9.6 | ESCU depth: `security_content` enrichment, event-level data check, deprecated flag | D-073 |
| 0.9.7 | Detections already running, graded coverage and gap lists, data maturity facet | D-074 |
| 0.9.8 | Audit hash chain with verification, withdraw approval, second-person enable, override expiry, outcomes | D-075 |
| 0.9.9 | NIST SP 800-53 Rev. 5.2.0, SP 800-171 Rev. 3 and CSF 2.0 catalogues; unmapped controls visible | D-076 |
| 0.10.0 | Assessed state, assessment objectives, CMMC Level 2 score, POA&M, evidence snapshots | D-077 |
| 0.11.0 | Stabilisation: fail-closed browser guard, access gap and override second look, audited refusals, POA&M eligibility note, upgrade notice | D-080 |
| 0.11.1 | Redirect checks, drift coverage, control-test scoping and small fixes (#43 to #50) | D-081 |
| 0.12.0 | Hardening release: the eleven low-severity items of issue #51 | D-082 |
| 0.12.1 | Subsearches that write are not parsed; control-test sourcetype note; lint rule L006 | D-083 |
| 0.12.2 | KV ACLs for six collections, background Reindex, scheduler reach note, ESCU bundle notices, usage census, SSE guard | D-084 |
| 0.13.0 | Compliance module off by default (`[features] compliance`); API handlers split by domain | D-085 |
| 0.14.0 | Compliance module retired: routes, UI, role and capability removed; records kept; export tool | D-086 |

## 2a. Sprint 21 in short (0.11.0, D-080)

An independent review of 0.10.0 raised seven points. Six were fixed and one is a hand-over: the browser guard fails
closed (parity test with the server lists), the scheduler access gap is shown at submit and approval, overriding a gate
needs a second person by default, refused governance requests are audited under rate limits, POA&M items carry an
informational 32 CFR 170.21 note, and an upgrade notice and the `all_assessed`/`can_pass` score fields were added. The
review's remark about Fenre's SPL is a report for the owner to send (`docs/upstream/for-fenre-owner/`), not a filing.
The live suite found one defect in the new code (refusal rows hid the specific reason of a conflict, so two different
refusals were treated as one); it is fixed and tested. A human review of the security paths before 1.0 is the owner's.

## 3. What was not done, and why

| Item | Why | Where it stands |
|---|---|---|
| CMMC conditional status and POA&M eligibility (32 CFR 170) | It is a legal-weight certification claim. The app records coverage and assessments, not certification, and a status would carry legal weight. The eCFR text of 170.21 was read for 0.11.0 and an informational eligibility note on POA&M items was built from it (D-080); the conditional status, the 180-day clock and the closeout record were not. | Status left as is; not planned (D-079). Eligibility note: built, D-080 |
| Assessment objectives for SP 800-53 and CMMC | The pinned NIST OSCAL content carries objectives only for SP 800-171 Rev. 3. The 800-53A and 800-171A Rev. 2 objectives exist as PDF and spreadsheet; transcribing them by hand risks errors in compliance data. | Not built; the assessment module was retired in 0.14.0 (D-086) |
| Signing snapshots | Needs a decision on key custody and rotation; Splunk has no key store for it. The SHA-256 of each snapshot, recorded outside Splunk, covers part of the need. | Moot: the snapshot feature was retired in 0.14.0 (D-086) |
| Deleting snapshots | Left out on purpose, so evidence cannot be removed from the app. Retention would need an export-then-delete design. | Moot: the snapshot feature was retired in 0.14.0 (D-086); the records are kept |
| CIM field reference, field presence, acceleration freshness | Needs a lab with `Splunk_SA_CIM` and a populated, accelerated model; the lab has neither. | Issue #31, unscheduled backlog |
| Re-run of the 94 control-test fixtures with add-ons | The fixtures name add-ons the lab does not have (see section 5). | Skipped (D-079); issue #23 is still to be closed as not planned |
| Splunk Cloud, SHC with a deployer, ES 8 | No lab, and none will be provided (D-078). | Dropped; issues #2, #3, #4, #18, #27 (closed) |

## 4. GitHub issues

Closed and verified closed as completed: #5, #6, #7, #8, #9, #10, #11, #12, #13, #14, #28. Their closing
notes are in `docs/ISSUES_PENDING.md` (the integration that wrote this code can read issues and create them, but
cannot comment on, edit or close them).

Closed by the owner as not planned: #2, #3, #4, #18, #27 (D-078). Closed as invalid: #30 (a stray test issue created while probing the integration). #16 (tracking) is closed; #33 replaces it. Still to close as not planned: #23 (D-079).

Open and kept:

| Issue | What it is | Next step |
|---|---|---|
| #15 | Browser tests | Owner decision: Node logic tests exist, Splunk Web is checked by hand |
| #32 | Human review of the security paths before 1.0 | Owner task, after the sprints |
| #33 | Status and roadmap at 0.11.0 | Tracking; replaces #16 |
| #17 | Mark readiness stale when scheduler roles change | Backlog |
| #19 | Say whether an internal index has data without scanning it | Backlog |
| #20 | Fenre findings F-01 to F-11 | Owner decision: not filed by the app (D-072); the report for the owner to send is in `docs/upstream/for-fenre-owner/`; close once it is handed over |
| #21 | Control tests: `source=` searches | Owner decision |
| #22 | Control tests: empty `timechart` buckets passing | Backlog |
| #24 | Counts bounded by `max_rows_per_query` | Backlog |
| #25 | Reindex as a background job | Backlog |
| #26 | Facet values containing a comma | Owner decision |
| #29 | Extend the SPL lint only with rules shown wrong on a real Splunk | Backlog |
| #31 | CIM field reference and field-level checks (remainder of #13) | Unscheduled; needs `Splunk_SA_CIM` on a lab |

## 5. What the lab would need for #31 (and #23, which is skipped)

The lab has only the ES Content Update app. The add-ons are free Splunkbase downloads; they must not be added to
this repository. Of the 94 fixtures, 61 use `citrix:*` sourcetypes, 10 use `WinEventLog`, 3 `uberAgent:*` and 2
`aws:cloudtrail`; the other 18 are a mix of `cpu`, `linux_secure`, `snort:alert`, `iis`, `azure:consume:export`,
`github:webhook`, `splunkd` and fixtures without a sourcetype. The campaign already names `Splunk_TA_nix`, `Splunk_TA_windows` and
`Splunk_TA_paloalto` as missing.

| Step | Add-ons | Unlocks |
|---|---|---|
| 1 | `Splunk_SA_CIM` (Splunk Common Information Model) | #31 and the CIM parts of #23 |
| 2 | `Splunk_TA_windows`, `Splunk_TA_nix` | `WinEventLog`, `cpu` and `linux_secure` fixtures; tagged data for #31 |
| 3 | `Splunk_TA_aws`, `Splunk_TA_paloalto` | `aws:cloudtrail`, `pan:threat` fixtures |
| 4 | The Citrix add-ons for the `citrix:*` sourcetypes | 61 fixtures; names to be confirmed per fixture |

Steps 1 and 2 would be enough to start #31. #23 is skipped (D-079); steps 3 and 4 only matter for it.

## 6. Platforms not validated

*Superseded at 0.17.2: a search head cluster was validated on 0.16.1 (D-089), and the matrix in FEATURE_STATUS.md is the current statement.*

Splunk Cloud, a search head cluster with a deployer and indexer peers, and Splunk Enterprise Security 8 are not
validated and not planned (D-078). The README support statement and operator guide §12 say so.

## 7. After the release

- A walkthrough of every page, by role, was run on Splunk Enterprise 10.4.3 (macOS) by a second operator and is published as [USER_GUIDE.md](USER_GUIDE.md) with 94 screenshots. Product names that are not part of this project were removed from three of them.
- It found small wording and layout defects (issues #34 to #41) and one unexplained outage of Splunk Web (#41, unconfirmed). Nothing changed data. None is scheduled; the feature list is [FEATURE_STATUS.md](FEATURE_STATUS.md).
- The app is not being changed until feedback has been collected. The next release adds how-to help inside the app: [IN_APP_HELP_PLAN.md](IN_APP_HELP_PLAN.md).
- Update (27 Nov 2026): 0.11.1 fixes #43, #44, #45, #48, #49 and #50 (see the operator guide, "What changed") and 0.12.0 holds the eleven hardening items of #51. The text below was written before that.
- Beta review (26 Nov 2026): the code is frozen for this beta. Open work, in priority order, is in [ROADMAP.md](ROADMAP.md): zero-row Run search (#43), the trademark in the product name (#44), the POA&M banner (#45), the security review (#32, #46) and the repository settings in #47.
