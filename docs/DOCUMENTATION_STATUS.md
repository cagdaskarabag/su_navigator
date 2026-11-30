# Documentation status

Every Markdown file in the repository, what kind of document it is, when it was last checked, and who updates it.

**Kinds.** *Current* documents state what is true today and must be kept true. *Historical* documents are dated records or plans; their text is kept as written, and each carries a status note at the top that points to the current document. *Investigation* documents are dated analyses or working data for the owner. *Generated or assets* are produced from the code or data.

**Last checked.** The version and date of the last sweep that checked the file's links, version strings, counts and status statements against the code and GitHub. For a historical record or an investigation, the check is that its status note is present and correct; its content is not re-audited.

Current state: SUNavigator 0.17.2 (build 33). Last full sweep: 30 Nov 2026.

| File | Kind | Last checked | Who updates it |
| --- | --- | --- | --- |
| `README.md` | Current | 0.17.2, 30 Nov 2026 | Maintainer, every release |
| `CHANGELOG.md` | Current (release history) | 0.17.2, 30 Nov 2026 | Maintainer, every release |
| `.github/CONTRIBUTING.md` | Current | 0.17.2, 30 Nov 2026 | Maintainer |
| `.github/SECURITY.md` | Current | 0.17.2, 30 Nov 2026 | Maintainer |
| `THIRD_PARTY_NOTICES.md` | Current (notices) | 0.17.2, 30 Nov 2026 | Whoever adds third-party content; must equal `sunavigator/THIRD_PARTY_NOTICES.md` (unit test) |
| `sunavigator/THIRD_PARTY_NOTICES.md` | Current (packaged copy) | 0.17.2, 30 Nov 2026 | Same as the root copy |
| `tests/fixtures/fenre/README.md` | Current (fixture provenance) | 0.17.2, 30 Nov 2026 | Whoever refreshes the Fenre fixtures |
| `docs/OPERATOR_GUIDE.md` | Current | 0.17.2, 30 Nov 2026 | Developer for any setting, route or behaviour change; maintainer each release |
| `docs/USER_GUIDE.md` | Current (screenshots partly from 0.11.0, noted in the guide) | 0.17.2, 30 Nov 2026 | Developer for any page change |
| `docs/FEATURE_STATUS.md` | Current (validation matrix) | 0.17.2, 30 Nov 2026 | Maintainer, every release and every validation |
| `docs/HANDOVER.md` | Current (developer handover) | 0.17.2, 30 Nov 2026 | Maintainer, every release |
| `docs/ARCHITECTURE.md` | Current | 0.17.2, 30 Nov 2026 | Developer for any collection, route or flow change |
| `docs/SECURITY.md` | Current (trust model, per-release patch notes) | 0.17.2, 30 Nov 2026 | Developer for anything touching trust, roles or guards |
| `docs/DECISIONS.md` | Current (authority for decisions; superseded entries are marked) | D-097, 30 Nov 2026 | Whoever takes a decision |
| `docs/ROADMAP.md` | Current (status of issues and direction) | 0.17.2, 30 Nov 2026 | Maintainer |
| `docs/ISSUES_PENDING.md` | Current (issue states and drafts) | GitHub states, 30 Nov 2026 | Maintainer when an issue changes state |
| `docs/AUTH_VERIFICATION.md` | Current (verification record and checklist) | 0.17.0 checks, 30 Nov 2026 | Developer when sign-in verification changes |
| `docs/LOCAL_TEST_PROMPT.md` | Current (test procedure) | 0.17.2, 30 Nov 2026 | Developer when the test plan changes |
| `docs/DOCUMENTATION_STATUS.md` | Current (this index) | 30 Nov 2026 | Whoever adds, removes or re-classifies a document |
| `docs/FINAL_REPORT.md` | Historical snapshot (0.11.0 report and 0.17.x sections) | Status note, 30 Nov 2026 | Not updated; add a new dated section for new work |
| `docs/IMPLEMENTATION_PLAN.md` | Historical (work packages to 0.11.0) | Status note, 30 Nov 2026 | Not updated |
| `docs/PROJECT_DISCOVERY.md` | Historical (Phase Zero, 19 Nov 2026) | Status note, 30 Nov 2026 | Not updated |
| `docs/STRATEGY_ROADMAP.md` | Historical proposal (28 Nov 2026) | Status note, 30 Nov 2026 | Not updated; the decisions it lists are in `DECISIONS.md` |
| `docs/ESCU_REMOTE_ROADMAP.md` | Historical proposal (29 Nov 2026, built in 0.15.0) | Status note, 30 Nov 2026 | Not updated |
| `docs/IN_APP_HELP_PLAN.md` | Plan (not built; build only if beta feedback asks for it) | Status note, 30 Nov 2026 | Maintainer, if the plan changes |
| `docs/LEGAL_COMPLIANCE_ANALYSIS.md` | Investigation (licence facts and open questions; not legal advice) | Status note, 30 Nov 2026 | Maintainer, when a licence fact or an open question changes |
| `docs/SIGMA_INVESTIGATION.md` | Investigation (29 Nov 2026, built in 0.16.0) | Status note, 30 Nov 2026 | Not updated |
| `docs/upstream/CONTROL_TEST_CAMPAIGN.md` | Investigation (0.8.8, 24 Nov 2026) | Status note not needed: dated record | Not updated |
| `docs/upstream/FENRE_FINDINGS.md` | Investigation (working list for the content owner) | Dated record; nothing filed upstream | Maintainer, if the findings are sent (issue #20) |
| `docs/upstream/FENRE_UPSTREAM_REPORT.md` | Investigation (report for the content owner) | Dated record; nothing filed upstream | Maintainer, if the report is sent (issue #20) |
| `docs/upstream/SPL_LINT_CORPUS.md` | Investigation (0.8.9 working data) | Dated record | Not updated |
| `docs/upstream/for-fenre-owner/FENRE_CONTENT_FINDINGS.md` | Investigation (courtesy report, 0.12.1) | Dated record; nothing filed upstream | Maintainer, if the report is sent (issue #20) |

Generated or asset files (images under `docs/images/`, including `docs/images/user-guide/manifest.json`) are not Markdown and are not listed. The user guide's screenshot table says which release each screenshot is from.

When a document changes status, update its row here, and add a dated status note to any historical record that the change affects.
