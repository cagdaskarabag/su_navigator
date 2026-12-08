# Roadmap

Status: 0.22.10 beta. The code freeze was lifted by the maintainer on 27 Nov 2026; the maintainer decides what goes into each release. Every item links to its issue. Nothing here is a promise of a date.

## Where things stand at 0.22.10 (8 Dec 2026)

- 0.22.10 (8 Dec 2026): scheduler reassessment retries after a failed job; `adapted` only for search-clause `source=`; #32 checklist names the current paths (D-118). Full live suite on 10.6.2.5 standalone: 87 tests, OK, 2 skipped. #32 stays open; the human review is not done. #42 stays open (this run is 10.6, not 10.4).
- 0.22.9 (8 Dec 2026): adapted `source=` control tests (#21), CIM field lists from live data models (#31), extra L001 lint names (#29) (D-117). Targeted live probes on 10.6.2.5; not a full live suite.
- 0.22.8 (8 Dec 2026): Fenre findings in Documentation (#20), facet commas (#26), KV bound (#24), internal-index presence (#19), scheduler-role hash (#17), weak control-test verdict (#22) (D-116). Unit and Node tests; not a live run.
- 0.22.7 (8 Dec 2026): fixture import on Content Administration (#40), Node in CI (#15), refusal-cap accepted (#46), #41 closed as unreproduced (D-115). Unit and Node tests; not a live run.
- 0.22.6 (7 Dec 2026): wording and layout for #34, #35, #37, #38, #39 (D-114). Unit and Node tests; not a live run.
- 0.22.5 (7 Dec 2026): custom use cases use the same deploy workflow as provider content (D-113). Unit and Node tests; live `custom/save` then `deployment/draft` on Splunk Enterprise 10.6.2.5 (7 Dec 2026). Next: D6–D8 of adoption wait until Recommended next is used.
- 0.22.4 (7 Dec 2026): Phase 0 closed (D-110). Recommended next shows eligibility reasons and leaves out an unmet required product (D-111). N-16 stays the accepted fail-open leader gate. N-17 decided (D-112) and built in 0.22.5.
- 0.22.3 (7 Dec 2026): CI reliability (PyYAML in the runner, both Python versions run) and one download per run for an unreadable release package (D-109). Live recheck the same day (28 tests OK, catalogue filters, App Administration as admin; N-18 known limit).
- 0.22.2 (7 Dec 2026): the two live-test defects from the 0.22.1 run and document versions (D-108). The next validation: rerun `LiveApiTest` and `LiveProviderNavigationTest` on the lab and check the catalogue filters in a browser after the table has loaded.
- 0.22.1 (7 Dec 2026): fixes from the first live run of 0.22.0 (D-107): readiness rows of withdrawn use cases, and two named KV Store array behaviours. The next validation: rerun the live suite on that lab with `scheduled_owner` set, then discovery, the two-person deployment and the browser steps.
- Since 0.17.2: use cases you write yourself (0.18.0), the Getting started box and Refresh (0.19.0), App Administration for the settings (0.20.0), the documents inside the app (0.21.0, seven since 0.22.0, eight including Fenre findings since 0.22.8), and in 0.22.0 tabs, folded small print, buttons hidden by role (#36) and a regrouped menu (D-105, D-106). The 0.22.10 full live suite on 10.6.2.5 standalone covers the 0.18–0.22 paths that have live tests. It is not a browser walkthrough of every page.

As at 0.17.2 (30 Nov 2026):

- Issues [#10](https://github.com/cagdaskarabag/su_navigator/issues/10) (macro assistance) and [#13](https://github.com/cagdaskarabag/su_navigator/issues/13) (empty data models) are closed on GitHub as completed on 25 Nov 2026. That closure came before the work: Add macro was built in 0.17.0 (D-092), the populated check in 0.17.0 (D-093), and the owner's scoring decision for empty models in 0.17.2 (D-097). The owner decides whether to reopen or to record the later work on the issues.
- LDAP and SAML sign-in checked on a standalone Splunk 10.6.2.5 lab (D-094, [AUTH_VERIFICATION.md](AUTH_VERIFICATION.md)).
- Not planned: Splunk Cloud ([#3](https://github.com/cagdaskarabag/su_navigator/issues/3), closed on GitHub as not planned; D-078, D-090).
- Fixed in 0.17.1 for the standalone 10.6.2.5 instance: the five KV Store element-match failures (N-15 in `docs/ISSUES_PENDING.md`, D-095). Not measured on a search head cluster or other Splunk versions.
- Changed in 0.17.2 (D-097): an installed data model with no events keeps its use case below ready (partially ready at most). The owner's decision for #13 on empty models; the field checks remain open.
- Closed in 0.22.9: field lists for #13 ([#31](https://github.com/cagdaskarabag/su_navigator/issues/31)). Remaining under Coverage and validation: tagging is not checked.

What the beta is for: finding out which parts people use (readiness and governed deployment; the compliance pages were retired in 0.14.0),
and what breaks on their Splunk. Feedback goes through the [feedback form](https://github.com/cagdaskarabag/su_navigator/issues/new?template=feedback.yml).

## Direction (proposal of 28 Nov 2026)

After an external product review the proposal is to narrow the app to the detection-readiness and governance wedge, and to
settle the legal position on ESCU and SSE content before anything is distributed. Not decided yet:
[STRATEGY_ROADMAP.md](STRATEGY_ROADMAP.md) (phases and decisions S1 to S5) and
[LEGAL_COMPLIANCE_ANALYSIS.md](LEGAL_COMPLIANCE_ANALYSIS.md) (verified licence facts, open questions, work plan).

Built since then, from the proposals of 29 Nov 2026: the content-source drop-down and remote ESCU synchronization from
Splunk's GitHub release package (0.15.0, D-087; plan in [ESCU_REMOTE_ROADMAP.md](ESCU_REMOTE_ROADMAP.md)), and Sigma rules as a
third content source (0.16.0, D-088; investigation in [SIGMA_INVESTIGATION.md](SIGMA_INVESTIGATION.md)).

## Maintainer checklist (done, 8 Dec 2026)

These were repository settings and documentation. Tracked in [#47](https://github.com/cagdaskarabag/su_navigator/issues/47) (closed 8 Dec 2026).

- Enable private vulnerability reporting (Settings, Security). Done on the website (7 Dec 2026); `.github/SECURITY.md` already points reporters to it.
- Create the `feedback` label used by the feedback form. Done.
- Set the repository description to "SUNavigator: a use-case navigator for Splunk Enterprise". Done.
- Decide whether release `v0.11.0` stays the latest release or is marked as a pre-release for the beta. Done: marked as a pre-release (8 Dec 2026).
- Add the feedback link to the release notes. Done.

## Order proposed after the external code review (status at 0.17.2)

An external code review of the application code (16 bundles, every finding checked against the code) found three defects and eleven low-severity hardening items. The order was proposed at 0.11.0; the status of each step is given here. The steps are kept as written.

1. **Now, no code.** Finish the maintainer checklist ([#47](https://github.com/cagdaskarabag/su_navigator/issues/47), closed). The Fenre files stay in this repository and are not filed upstream ([#20](https://github.com/cagdaskarabag/su_navigator/issues/20), closed as not planned, D-072). Announce the beta with the notices already in the README.
2. **Patch release 0.11.1: the three confirmed defects. Released in 0.11.1 (not tagged).** [#49](https://github.com/cagdaskarabag/su_navigator/issues/49) (redirects and the token), [#48](https://github.com/cagdaskarabag/su_navigator/issues/48) (drift coverage), [#50](https://github.com/cagdaskarabag/su_navigator/issues/50) (control-test scoping). Each is a change to one or two functions with unit tests. Add the user-visible fixes that are already small and understood: [#43](https://github.com/cagdaskarabag/su_navigator/issues/43), [#45](https://github.com/cagdaskarabag/su_navigator/issues/45), and [#44](https://github.com/cagdaskarabag/su_navigator/issues/44) with the matching `NOTICE` change. Run the live suite on Splunk 10.4.x ([#42](https://github.com/cagdaskarabag/su_navigator/issues/42)) before tagging.
3. **Human security review on the current code** ([#32](https://github.com/cagdaskarabag/su_navigator/issues/32), still open at 0.22.10). The GitHub checklist was the 0.11.0 snapshot; 0.22.10 lists the paths added since then. Review the current code. Unit tests and an AI review are not a substitute. The external review of 0.11.x makes the original items shorter: the confirmed and rejected findings are written down.
4. **Hardening release 0.12.0. Released in 0.12.0 (not tagged).** The eleven items in [#51](https://github.com/cagdaskarabag/su_navigator/issues/51). The first three (the `ucm_admin` write right, throttled audit rows, the save token) are the most useful. Most of the rest are a few lines each.
5. **After beta feedback.** The usability and scale items below, in the order the feedback asks for them.

What the review did not cover: the tests, the documentation and the data files; the Splunk platform itself; and behaviour on a live system. It is a reading of the code. It does not replace #32.

## Known defects (open at 0.17.2)

The defects of the external code review and the small fixes #43 to #45 are fixed in 0.11.1, and #48 to #51 are fixed in 0.11.1 or 0.12.0. Closed on GitHub on 7 Dec 2026. The items below are the ones still open.

| Item | Issue | Notes |
|---|---|---|
| ~~Web and API unresponsive during a discovery run on 10.4.3~~ Closed as unreproduced (D-115) | [#41](https://github.com/cagdaskarabag/su_navigator/issues/41) | 0.12.2: API 0.02 s at most during a 12 s discovery on a single-host 10.2.9. No 10.4 lab. |
| ~~Wrong or misleading wording and layout~~ Closed in 0.22.6 (D-114) | [#34](https://github.com/cagdaskarabag/su_navigator/issues/34), [#35](https://github.com/cagdaskarabag/su_navigator/issues/35), [#38](https://github.com/cagdaskarabag/su_navigator/issues/38), [#37](https://github.com/cagdaskarabag/su_navigator/issues/37) | Cosmetic. Closed. |

## Security

- The hardening items from the external code review are in 0.12.0 ([#51](https://github.com/cagdaskarabag/su_navigator/issues/51), closed); `docs/SECURITY.md` lists what each one does. Left as they were: drafting over a pending or approved revision needs only `ucm_run_discovery`.
- Complete the human review of the security paths. It is open in [#32](https://github.com/cagdaskarabag/su_navigator/issues/32). The refusal-audit limits ([#46](https://github.com/cagdaskarabag/su_navigator/issues/46)) are accepted (D-115); they do not close #32.
- A public beta is reasonable while #32 is open, as long as the beta label is clear (see the README).

## Usability (after beta feedback)

- Controls a role cannot use are hidden since 0.22.0 ([#36](https://github.com/cagdaskarabag/su_navigator/issues/36), closed; D-105). The server refused them already. Live: `GET ucm/me` on 10.6.2.5 (0.22.5).
- Confirmation before deleting a local source mapping ([#39](https://github.com/cagdaskarabag/su_navigator/issues/39), closed in 0.22.6).
- Control-test fixture import on Content Administration ([#40](https://github.com/cagdaskarabag/su_navigator/issues/40), closed in 0.22.7).
- In-app documents: done in 0.21.0 and 0.22.0 (the Documentation page). Help panels next to each field ([IN_APP_HELP_PLAN.md](IN_APP_HELP_PLAN.md)) are still not built; build them only if feedback shows people get lost.

## Scale and reliability

- Background Reindex ([#25](https://github.com/cagdaskarabag/su_navigator/issues/25), closed). Done in 0.12.2: the page queues a job, the worker runs it, the page polls. Live: `GET catalog/reindex` on 10.6.2.5 showed a succeeded job.
- Counts above the KV bound ([#24](https://github.com/cagdaskarabag/su_navigator/issues/24), closed in 0.22.8): readiness, inventory and coverage totals say "or more"; joins page; Platform card shows the limit.

## Coverage and validation

- Run the full live suite on Splunk 10.4.x ([#42](https://github.com/cagdaskarabag/su_navigator/issues/42), open).
- Splunk Cloud: not validated and not planned ([#3](https://github.com/cagdaskarabag/su_navigator/issues/3), closed on GitHub as not planned; D-078, D-090).
- Search head cluster with a deployer ([#2](https://github.com/cagdaskarabag/su_navigator/issues/2), closed on GitHub as not planned on 25 Nov 2026): validated on 0.16.1 (D-089), after that closure. Not re-run on 0.17.x. Add macro, the element copies, external sign-in, the empty-model cap and degraded cluster states are not tested on a cluster (see the matrix in [FEATURE_STATUS.md](FEATURE_STATUS.md#validation-matrix)).
- The control-test campaign re-run with the add-ons installed ([#23](https://github.com/cagdaskarabag/su_navigator/issues/23), closed on GitHub as completed on 26 Nov 2026). This repository does not record an add-on re-run; the owner confirms whether one was made (N-07 in [ISSUES_PENDING.md](ISSUES_PENDING.md)).
- ~~Read the CIM field reference~~ Live field list and advisory missing names (0.22.9) ([#31](https://github.com/cagdaskarabag/su_navigator/issues/31), closed).
- Degraded search head cluster: the leader gate fails open (N-16 in [ISSUES_PENDING.md](ISSUES_PENDING.md), accepted, not fixed; see [SECURITY.md](SECURITY.md) current status).

## Upstream content

- The Fenre findings (F-01 to F-11) are in the app as **Fenre findings** ([FENRE_FINDINGS.md](FENRE_FINDINGS.md), 0.22.8). The working list stays in `docs/upstream/`. They are not filed on the Fenre project ([#20](https://github.com/cagdaskarabag/su_navigator/issues/20), closed as not planned, D-072).

## Not planned without evidence of demand

- ES 8 output mode ([#4](https://github.com/cagdaskarabag/su_navigator/issues/4), closed on GitHub as not planned). Needs an ES 8 lab (D-078).
- CMMC conditional status, assessment objectives and signed snapshots (D-079).
- More compliance frameworks.
- AI-generated SPL.
- A second round of feature work before the beta feedback is read.

## Documentation housekeeping

- The "Since 0.x" history moved into [CHANGELOG.md](../CHANGELOG.md) in 0.17.0.
- Keep `docs/FEATURE_STATUS.md` in step with each issue above.
