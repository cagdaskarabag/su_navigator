# SUNavigator 0.22.9: feature status

**Beta.** Version 0.22.9, build 49. Releases 0.18.0 to 0.22.1 were checked by unit tests, Node tests and (0.22.0) pictures rendered in a headless browser; 0.22.0 and 0.22.1 were then run on a local live Splunk (matrix below), 0.22.2 only changes tests and documents; 0.22.4 adds eligibility on Recommended next (unit and Node tests, not live); 0.22.5 deploys custom use cases through the existing workflow (unit and Node tests; live `custom/save` then `deployment/draft` on 10.6.2.5, 7 Dec 2026); 0.22.6 is wording and layout (#34, #35, #37, #38, #39; D-114; unit and Node tests, not live); 0.22.7 is fixture import on Content Administration, Node in CI and the accepted refusal-cap note (#40, #15, #46; D-115; unit and Node tests, not live); 0.22.8 is Fenre findings in Documentation, facet commas, the KV bound on more counts, internal-index presence, a scheduler-role hash and a weak control-test verdict (#20, #26, #24, #19, #17, #22; D-116; unit and Node tests, not live); 0.22.9 is adapted `source=` control tests, CIM field lists from live data models, and extra L001 lint names (#21, #31, #29; D-117; targeted live probes on 10.6.2.5, not a full live suite). The validation dates below are those of the last live runs. Tagging is the maintainer's. The open work is in [ROADMAP.md](ROADMAP.md).
**Validation (30 Nov 2026, 0.17.2).** Splunk Enterprise 10.6.2.5 standalone: full live suite on 0.17.2 (87 tests, OK, 3 skipped). Splunk Enterprise 10.6.2.5 search head cluster with a deployer, three indexer peers and ES 8.8.0 with ESCU 6.11.1: validated on 0.16.1 only (29 Nov 2026, D-089), not re-run on 0.17.x. Splunk Enterprise 10.2.9 standalone: full live suite last run at 0.11.0. Splunk Enterprise 10.4.3: walkthrough of every page by role (user guide); the full live suite was not run there (issue #42). LDAP and SAML sign-in: standalone 10.6.2.5 only (0.17.0, D-094). Splunk Cloud: not validated and not planned; an AppInspect precert with the cloud tag is not a Cloud runtime check. The full matrix is below.

## Validation matrix

The one statement of what is validated, where and on which release. Other documents repeat this table or link to it.

| Platform | SUNavigator release | Date | What was run | Status |
|---|---|---|---|---|
| Splunk Enterprise 10.6.2.5, standalone, macOS arm64, KV Store on the PostgreSQL backend | 0.22.3 | 7 Dec 2026 | Prompt 2 live recheck on `e53cbc3`: 1372 unit tests OK under Splunk's Python; Node tests exit 0; 28 live tests OK, 1 skipped (GitHub). Catalogue after load 18233, Availability ready 1340 matching the summary, search `lockout` 8. App Administration as `admin`: operational and governance writes, colon stanza `[provider:fenre]`, next GET without reload; `ucm_admin`-only user 403 `conf_write_denied`; worker pickup not shown in 90 s (N-18, D-110) | **Mostly validated.** N-18 closed as a known limit. 0.22.4 eligibility change not in this run |
| Splunk Enterprise 10.6.2.5, standalone, macOS arm64, KV Store on the PostgreSQL backend | 0.22.1 | 7 Dec 2026 | Install from the package, 1369 unit tests under Splunk's Python (OK, also with `UCM_TEST_KV=element_match`), live suite without GitHub: 84 tests, 2 failures, 7 skipped (the failures are two test defects, fixed in 0.22.2, D-108); ESCU remote class 4 of 4 OK; full ESCU sync of categories 1 to 7 twice (the second changes nothing); discovery (2 min 14 s, no encoding error); custom use case and retire; two-person deploy (self-approval refused, deployed disabled, owner `ucm_scheduler`); restart persistence; AppInspect plain and cloud 0 errors, 0 failures. Migration 0008 removed 0 rows. Pages opened with Playwright over HTTP (HTTPS on 8000 not offered on that lab); the catalogue was still loading at the first screenshot | **Mostly validated.** Catalogue filters in the browser, HTTPS, and a clean rerun of the two corrected tests are open |
| Splunk Enterprise 10.6.2.5, standalone, macOS arm64, KV Store on the PostgreSQL backend | 0.22.0 | 7 Dec 2026 | Install from the package, 1356 unit tests under Splunk's Python (OK), live suite without GitHub: 82 tests, 15 failures, 1 error, 8 skipped; ESCU remote class 4 of 4 OK. Failures: the KV array probe (a second behaviour, D-107), the readiness summary against the catalogue (27 rows, fixed in 0.22.1), three deploy tests (`scheduled_owner` was not set), and two tests that assumed an empty lab. Discovery, custom use case, two-person deploy and every browser check did not run | **Partial.** The 0.22.1 fixes and the 0.22.0 pages are not yet validated live |
| Splunk Enterprise 10.6.2.5, standalone | 0.17.2 | 30 Nov 2026 | Full live suite, GitHub, remote sync and conf writes on, before and after the empty-model cap: 87 tests, OK, 3 skipped (the ESCU tests; ESCU is not installed on the lab) | **Validated** |
| Splunk Enterprise 10.6.2.5, standalone | 0.17.1 and 0.17.0 | 30 Nov 2026 | Full live suite 87 tests (GitHub on: OK, 3 skipped; GitHub off: 9 skipped); external sign-in checks (0.17.0) | Validated |
| Splunk Enterprise 10.6.2.5, search head cluster: three members and a deployer, three indexer peers (RF 3, SF 2), ES 8.8.0, ESCU 6.11.1 | 0.16.1 only | 29 Nov 2026 | Deployer install, captain-only jobs (one run), planned captain transfer, KV data the same on every member, rolling restart, peer indexes, live suite on the captain and on another member (D-089) | **Validated for 0.16.1. Not re-run on 0.17.x.** Not tested on a cluster: Add macro (0.17.0), the array-field element copies (0.17.1), external sign-in (0.17.0), the empty-model cap (0.17.2), and degraded cluster states (N-16) |
| Splunk Enterprise 10.2.9, standalone | last full live suite at 0.11.0 | by 25 Nov 2026 | Full live suite 78 tests, OK, 2 skipped | Validated for 0.11.0. Not measured for later releases |
| Splunk Enterprise 10.4.3, macOS arm64 | 0.11.0 (screenshots); parts of 0.12.x | 25 to 27 Nov 2026 | Walkthrough of every page by role (user guide); part of the live suite ran on 27 Nov and found the parser subsearch issue (D-083) | Walkthrough only. The full live suite was not run on 10.4.x (issue #42) |
| LDAP and SAML sign-in | 0.17.0 | 30 Nov 2026 | Standalone 10.6.2.5 with OpenLDAP and Keycloak 26.1.0 (D-094) | Standalone only. Not on a cluster, not over HTTPS, not a production setup |
| Sigma translation | 0.16.0 | 29 Nov 2026 | Sigma's own regression events through the translated searches (`tools/sigma_regression.py`, D-088); the Splunk version is not recorded in D-088 | Lab run; not on a cluster |
| Enterprise Security 8 output (findings, risk) | not built | | | Not built (D-078). The read-only hand-off is validated on ES 8.8.0 (0.16.1) |
| Splunk Cloud | none | | AppInspect precert with the `cloud` tag: 0 errors, 0 failures (0.17.2) | **Not validated and not planned** (D-078, D-090, issue #3, closed as not planned) |

**AppInspect is a packaging check.** A precert pass is not Splunkbase certification and not a runtime check on Splunk
Cloud or any other platform.

Changes after the last cluster run are listed in the table above. Where a value is "not tested on a cluster", it is not known
to fail there; it is not known to work there either.

This page is the feature list for feedback. Each item links to the decision record (`docs/DECISIONS.md`), the
operator guide (`docs/OPERATOR_GUIDE.md`) or an issue. Every "working" line was checked on the lab, and every
"not working" line is a limit the project already knows about. Feedback on either kind is welcome.

Legend: **Working** = built and checked on the lab. **Built, limited** = works, with a limit that matters to some users.
**Not working / not built** = missing or known to be wrong. **Nice to have** = backlog, not promised.

## Working

| Area | What works | Reference |
|---|---|---|
| Content | Content-source drop-down; sync of the Fenre catalogue from GitHub (pinned ref); sync of Splunk ESCU from the GitHub release package (digest checked, pin = release tag, 0.15.0); offline bundle import, ESCU bundle import | §5 |
| Content: Sigma | Sigma release packs from GitHub (digest checked, pin = release tag `r<date>`, packs Core, Core+, Core++, All, Emerging threats; 0.16.0); in-app translation of Sigma detections to SPL; about 20 log-source profiles (Sysmon, Windows Security 4688, PowerShell, Windows logs, AWS CloudTrail, Okta); author, licence and link kept in the record and in every translated search; Windows profiles select `sourcetype=XmlWinEventLog` with the channel in `source`, as the stock add-ons index it (0.16.1); Sigma's own regression events on the cluster lab: 442 of 450 cases pass, 8 without a profile | §5.2a2, D-088, D-089 |
| Content: your own use cases | Write or paste a search in Content Administration; preview of what the app read (requirements, warnings, lint); change, ignore or add requirements; stored as provider `custom`, listed in the catalogue, assessed on Readiness; edit and retire; bundles with provider `custom` never retire what they do not list. **Deployed through the same draft / approve / deploy-disabled / enable path as provider content (0.22.5, D-113).** Live custom save/retire on 0.22.1; live `POST custom/save` then `POST deployment/draft` 200 on 10.6.2.5 (7 Dec 2026); record retired | §6.2d, D-099, D-113 |
| Documentation | Page *Documentation* (menu, Home section, quick-start link; *User guide* until 0.21.1): eight documents (user guide, operator guide, feature status, security, architecture, roadmap, Fenre findings, changelog) without pictures (about 0.6 MB shipped in the app), shown with contents, search, previous/next, `?doc=` and `?c=` links, and an **Open in the app** bar on 30 page and task chapters; regenerated with `tools/build_guide.py`, freshness enforced by a unit test. Browser and unit tests only, not run on a live Splunk | D-103, D-104, D-106, D-116 |
| Simpler pages | Tabs on the use case page, Data Inventory, Content Administration and Coverage; small print in closed blocks; a next-step line on the use case Summary; buttons a role cannot use are not drawn (read-only route `GET ucm/me`; the server still checks every request); regrouped menu (0.22.0). Node tests and rendered pictures; `GET ucm/me` live on 10.6.2.5 (0.22.5, 7 Dec 2026) | D-105 |
| Pictures of the pages | `python3 tools/render_screenshots.py` draws the pages from the real scripts and style sheet with made-up data and the real deployment service in memory (`docs/images/ui/`). Not a live Splunk session: no Splunk menu, header or data | D-106 |
| App Administration | Page under Administration to view and change 86 `ucm.conf` settings (nine groups, ranges taken from the code); 18 governance settings need a reason and a typed confirmation; audited before and after the write with old and new value; read-back check; banner while self-approval is on (0.20.0, D-102). Live as `admin` on 10.6.2.5 (0.22.3): writes, colon stanzas, next GET without reload. A `ucm_admin` user without Splunk `admin` cannot write the file (`conf_write_denied`). Known limit (N-18, D-110). | §6.2e |
| Guided first run and Refresh | Home shows "Getting started: step N of 3" until content, discovery and the readiness check have happened; a Refresh button with last-updated time on Home, Content Administration, Data Inventory and Readiness (0.19.0, D-101). Node tests only; not run on a live Splunk. | §2, §6 |
| Readiness by provider | Provider filter and a per-provider breakdown on the Readiness page; `provider` on every assessment (engine `ucm.readiness/8`). Unit and Node tests only, not run on a live Splunk (0.18.0) | §6.4, D-100 |
| Catalogue | Search, multi-select facets with counts, criticality, difficulty, MITRE, provider, wave, maturity, data source, quality flags, bookmarks, availability filter | D-059, D-066, D-074 |
| Use-case page | Description, SPL, requirements, readiness card, MITRE and regulation mapping, provider and twin links | §6.2 |
| SPL lint | Six rules, each shown wrong on Splunk 10.2.9; advice only, changes no gate | D-065, §6.2b |
| Interactive search | Runs the SPL in the browser with the user's own rights; the app expands macros before the parse and refuses side-effect commands it finds (D-091); refuses commands it cannot show | D-058, D-091, §6.2a |
| Add macro (use-case page) | `ucm_admin` only; preview with the exact stanza, same-name check, digest-confirmed create into SUNavigator's app, conflict refusal, audit, removal of macros SUNavigator created, switch `[macros] create_enabled`. Sharing defaults to global (all apps); see §6.2c | D-092, §6.2c, issue #10 (closed on GitHub as completed on 25 Nov 2026, before this was built; see ROADMAP) |
| External sign-in (LDAP, SAML) | Owner type read from the user record; an external owner's index-access finding points at the group mapping. LDAP and SAML verified on standalone 10.6.2.5 | D-094, [AUTH_VERIFICATION.md](AUTH_VERIFICATION.md) |
| Discovery | Indexes, sourcetypes, apps, data models; populated check for data models | §6.3, D-063 |
| Readiness | Deterministic requirement checks, states and score, evidence list, staleness, scheduler access check | §6.4, D-069 to D-070 |
| Backlog and recommendations | Per-user selections; Recommended next with eligibility reasons and left-out counts (0.22.4, D-111): unmet required product excluded; unknown data and twins stay eligible with a note; ranking formula unchanged | §6.5, D-060, D-111 |
| Deployment | Draft, validate, submit, approve, deploy as a disabled saved search, enable, disable, rollback, retire | §6.6, D-051 |
| Four-eyes | Submitter cannot approve by default; enable can need a second person; overrides expire | D-075, §6.6 |
| Drift | Edits to a deployed search in Splunk are detected by Verify; the app does not repair them | §4, D-051 |
| Control tests | A fixture is replayed through a deployed search on a test index; verdicts pass, adapted, fail, weak, content error, not runnable | §6.6a, D-054, D-064, D-117 |
| Coverage | MITRE ATT&CK matrix and regulatory coverage with gap lists | §6.7, D-074 |
| Control catalogues | NIST SP 800-53 Rev. 5.2.0, SP 800-171 Rev. 3, CSF 2.0; unmapped controls visible | D-076 |
| Assessments, CMMC score, POA&M and evidence snapshots | Retired in 0.14.0 (D-086). The records are kept and can be exported with `tools/compliance_export.py` | D-077, D-085, D-086 |
| Audit trail | Hash-chained audit rows; "Verify audit chain" reports edited or missing rows | D-075 |
| Refused requests | Refused governance requests are recorded under rate limits; listed on Content administration | D-080 |
| Dashboards | Domain dashboards and generated dashboards, create, regenerate, delete | §6.8 |
| Roles | Viewer, analyst, content manager, deployment operator, scheduler, admin; denied actions return 403 | §4 |
| Search head cluster | Splunk 10.6.2.5 (validated on 0.16.1 only; see the matrix): three members and a deployer, three indexer peers (RF 3, SF 2), ES 8.8.0. Deployer install, jobs on the captain only (move after a captain transfer, no duplicates), KV data the same on every member, rolling restart without manual action, indexes on the peers listed by discovery, scheduler role reads, live suite on the captain and on another member | §3.7, D-089 |
| ES 8.8 hand-off | ES 8.8.0 and ESCU 6.11.1 detected; the state of ESCU's shipped search is read; the Content Management link (`ess_content_management`) verified; parallel-copy warning shown | §5.2b, D-089 |
| Packaging | AppInspect precert, 0.22.0: plain 0 errors, 0 failures (6 warnings, 143 success); `cloud` tag 0 errors, 0 failures (5 warnings, 140 success); same warnings as 0.21.1 (package 0.6 MB). Before, 0.21.1: plain 0 errors, 0 failures (6 warnings, 143 success); `cloud` tag 0 errors, 0 failures (5 warnings, 140 success); the sixth warning reads the Splunk version 10.6.2.5 in the guide text as a private IP | D-019, D-097 |
| Tests | 1396 unit tests (0.22.9); 22 Node test files for the browser code, all exit 0 and run in CI; lab live suite on 10.6.2.5 standalone, 0.22.1: 84 tests, 2 test defects, 7 skipped (see the matrix); 0.17.2: 87 tests, OK, 3 skipped (ESCU not installed on the lab), before and after the cap; earlier, in both configurations, see [FINAL_REPORT.md](FINAL_REPORT.md) §0.17.1 | `docs/IMPLEMENTATION_PLAN.md` |

## Built, limited

| Area | Limit | Reference |
|---|---|---|
| Browser search guard | Refuses commands it does not know, but is a convenience in front of Splunk's role checks, not a security boundary | D-080, `docs/SECURITY.md` |
| Scheduler access | Checks index access only: not search filters, time limits, quotas, macros, data models, or `index=*`; those are shown as not verified | §12, D-063 |
| Scheduler role changes | The worker hashes roles and index grants and queues a re-assessment; not proven across two live worker intervals | §12, issue #17 (closed in 0.22.8) |
| Counts | Catalogue, readiness, inventory and coverage totals say "or more" at the KV Store row limit; joins page | §12, issues #14, #24 (closed in 0.22.8) |
| Reindex | Background job since 0.12.2 (`POST catalog/reindex?background=1`, worker runs, `GET catalog/reindex` reports). The unscoped POST still blocks one REST call | §12, issue #25 (closed) |
| Facets | Values containing a comma are stored and filtered (`%2C`); values are capped at 30 stored | §12, issue #26 (closed in 0.22.8) |
| Control tests | A `source=` filter is rewritten and a successful run is `adapted` (not a test of the original source); `source!=` / `source IN` stay not runnable; a pass that also returns rows on an empty window is `weak` | §6.6a, issues #21 (closed in 0.22.9), #22 (closed in 0.22.8) |
| Control tests and Fenre | 12 Fenre searches use `match()` as a search term and never match; reported in `docs/upstream/for-fenre-owner/` | D-072, D-080 |
| Fenre content | 155 SPL lint findings in 143 searches of Fenre `0e21f019` (L001 82 as of 0.22.9); documented in-app as **Fenre findings**; not filed upstream | [FENRE_FINDINGS.md](FENRE_FINDINGS.md), issue #20 (closed) |
| Email and webhook actions | Built in 0.9.5, covered by tests; check the live behaviour in your own environment before relying on it | D-072, issue #28 (closed) |
| Recommendations | Ordering heuristic with uncalibrated starting weights; eligibility leaves out missing required products and data checked-and-absent, not a re-rank by data seen | §12, D-111 |
| Free-text search | Substring match over a precomputed field; first 1,500 characters of the description | §12 |
| Readiness and data | An installed data model with no data is partial, and the use case cannot be ready while it stays empty (D-072, D-093, D-097, 0.17.2); `populated` is a snapshot; live field lists are stored and missing SPL fields are listed (advisory); stale summaries need a last-complete stamp | §6.4, D-097, D-117, issue #31 (closed in 0.22.9) |
| Internal indexes | Listed internal indexes are met as present without an event scan unless `include_internal = true` | issue #19 (closed in 0.22.8) |
| Browser tests | Node logic tests run in CI (0.22.7); Splunk Web is checked by hand; Playwright is not built | known limit |
| Sigma translation | Rules with a `timeframe`, aggregation or correlation, the `expand` modifier and log sources without a profile are listed without a search; profiles assume the stock add-on sourcetypes and fields; releases lag Sigma `master`; the author is carried by the search's last `eval` only (counsel question) | §5.2a2, §12, D-088 |
| Install | Splunk Web upload can time out; use the CLI install | §3.2 |
| Background jobs on a degraded search head cluster | The leader gate runs a job when the cluster state cannot be read (membership endpoint 503, 400, a timeout, or an unknown captain), so two members can run the same job. Normal captain election and a planned captain transfer were checked on 0.16.1; degraded states were not | N-16 (accepted, not fixed), [SECURITY.md](SECURITY.md) current status, §3.7 |

## Known small defects

Found while writing the user guide. None changes data or exposes anything; all are wording or layout.

| Item | Reference |
|---|---|
| ~~A refused **Check provider for categories** says "The provider could not be reached"~~ 403 is "You cannot check the provider." (0.22.6) | issue #34 (closed) |
| ~~The audit-chain refusal names only `ucm_admin`~~ Names `ucm_manage_content or ucm_admin` (0.22.6) | issue #35 (closed) |
| ~~Buttons are shown to roles that cannot use them~~ Not drawn since 0.22.0 (the server refused them all along). Closed after `GET ucm/me` on 10.6.2.5 (0.22.5) | issue #36 (closed) |
| ~~The Platform card shows kvstore as unknown to roles that cannot read it~~ 401/403 is "not readable by this role" (0.22.6) | issue #37 (closed) |
| ~~The enable note appears on every use case~~ Shown only when readiness is in `block_enable_states` (0.22.6) | issue #38 (closed) |
| ~~Deleting a local source mapping has no confirmation~~ Asks first (0.22.6) | issue #39 (closed) |
| ~~Refusal audit limits (20 per user and 200 per instance per hour) are not in the security review checklist~~ Accepted (D-080, D-115); operators use `splunkd_access` for a flood. Does not close #32 | issue #46 (closed) |
| One use case's control-test fixture fails (UC-1.1.8); it is a known content finding in the Fenre corpus | [FENRE_FINDINGS.md](FENRE_FINDINGS.md), F-02 |
| ~~Unconfirmed: Splunk Web and the management API stopped answering for about six minutes during a discovery run on 10.4.3~~ Closed as unreproduced (0.12.2 on 10.2.9: API 0.02 s). No 10.4 lab | issue #41 (closed) |

## Not working / not built

| Item | Why | Reference |
|---|---|---|
| Splunk Cloud | Not validated and not planned | D-078, D-090, issue #3 (closed on GitHub as not planned) |
| Enterprise Security 8 output (findings, risk) | Not implemented. The read-only hand-off was validated on ES 8.8.0 (D-089); other ES releases are reported as unverified | D-078, D-089, issues #4, #27 (closed) |
| CMMC conditional status | Not built: no status, no 180-day clock, no closeout record | D-079, D-080 |

## Nice to have (backlog, not promised)

| Item | Why it matters | Reference |
|---|---|---|
| Help next to each control (the documents are in the app since 0.22.0; the per-field help panels are not) | New users have to leave Splunk to learn the pages | [IN_APP_HELP_PLAN.md](IN_APP_HELP_PLAN.md) |
| ~~Import control for control-test fixtures on Administration~~ Content sources: **Import fixtures** (0.22.7) | People without REST access | issue #40 (closed) |
| Run the live suite on Splunk 10.4.x | Confirms the walkthrough result | issue #42 |
| Playwright smoke of Splunk Web | Catch Splunk Web regressions automatically | known limit (Node tests are in CI; #15 closed) |
| ~~Re-assess readiness when scheduler roles change~~ Worker hashes grants and queues a pass (0.22.8); two live intervals not shown | issue #17 (closed) |
| ~~Say whether an internal index has data, without a full scan~~ Listed internals are present, not scanned (0.22.8) | issue #19 (closed) |
| ~~Counts beyond the KV bound, paged join scan~~ Readiness/inventory/coverage flag the bound; joins page (0.22.8) | issue #24 (closed) |
| ~~Facet values with commas~~ `%2C` encoding (0.22.8) | issue #26 (closed) |
| ~~More SPL lint rules, only with lab evidence~~ Extra L001 names measured on 10.6.2.5 (0.22.9) | issue #29 (closed) |
| ~~CIM field reference~~ Live field list and advisory missing names (0.22.9); tagging not checked | issue #31 (closed) |
| Re-run the 94 control-test fixtures with add-ons | Not done in this repository (D-079). Issue #23 is closed on GitHub; the open follow-up is N-07 in `ISSUES_PENDING.md` | D-079, N-07 |

## What we want feedback on

- Which pages you used, and which you could not work out without help.
- Whether the deployment and approval flow matches how your team works.
- Whether the readiness result matches what you know about your data.
- Whether the coverage pages and control catalogues answer a question you have.
- Anything in the "Not working" or "Nice to have" lists that blocks you.

Use the **SUNavigator feedback** issue form. Include the SUNavigator version, your Splunk version and the role you
used. Do not include real index names, host names, IP addresses, user names, or data.
