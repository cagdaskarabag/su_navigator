# SUNavigator

> **Beta.** SUNavigator 0.22.9 (build 49) is prepared for public testing. The live suite passed on Splunk Enterprise 10.6.2.5 standalone on 0.17.2; 0.17.3 (a bug fix) was checked live by the maintainer on a local install; 0.18.0 to 0.22.2 (use cases you write yourself, the settings page, the documentation inside the app, tabs and role-based hiding of buttons) are checked by unit and browser tests and by pictures rendered in a headless browser. A first live run of 0.22.0 on a local 10.6.2.5 (7 Dec 2026) installed it and ran the live suite: its findings are fixed in 0.22.1 (D-107). A second live run of 0.22.1 (7 Dec 2026) passed discovery, ESCU sync, a custom use case, a two-person deploy, restart persistence and AppInspect; its two failing live tests were test defects, fixed in 0.22.2 (D-108), and the browser checks were only partial. 0.22.3 was rechecked live on that lab (7 Dec 2026: 28 live tests OK, catalogue filters, App Administration writes as admin). 0.22.4 adds eligibility reasons on Recommended next (D-111); that change is unit-tested, not yet live. 0.22.5 lets a use case you wrote be deployed through the same workflow as other content (D-113); unit and Node tests, and a live `custom/save` then `deployment/draft` on 10.6.2.5 (7 Dec 2026). 0.22.6 is wording and layout for five GitHub issues (#34, #35, #37, #38, #39; D-114); unit and Node tests, not a live run. 0.22.7 adds fixture import on Content Administration (#40), Node in CI (#15) and the accepted refusal-cap note (#46; D-115); unit and Node tests, not a live run. 0.22.8 adds Fenre findings in Documentation, facet commas, the KV bound on more counts, internal-index presence, a scheduler-role hash and a weak control-test verdict (#20, #26, #24, #19, #17, #22; D-116); unit and Node tests, not a live run. 0.22.9 adds an adapted control-test verdict for `source=` searches, CIM field lists from live data models, and extra L001 lint names (#21, #31, #29; D-117); targeted live probes on 10.6.2.5, not a full live suite. A 10.6.2.5 search head cluster with a deployer, indexer peers and Enterprise Security 8.8 was validated on 0.16.1 and has not been re-run on 0.17.x. Splunk Enterprise 10.2.9 (standalone) and a walkthrough on 10.4.3 are earlier evidence. Splunk Cloud is not validated and not planned. The [Support statement](#support-statement) and the [validation matrix](docs/FEATURE_STATUS.md#validation-matrix) say what was run, where and when. Expect rough edges: the known issues are listed in [FEATURE_STATUS.md](docs/FEATURE_STATUS.md), the open work in [ROADMAP.md](docs/ROADMAP.md). Send feedback with the [feedback form](https://github.com/cagdaskarabag/su_navigator/issues/new?template=feedback.yml).
>
> SUNavigator is an aid for your own review. Its readiness and coverage results are not an audit and not a CMMC status determination. See the [Trademark notice](#trademark-notice) and [Licence](#licence-and-third-party-attributions).

[![Version](https://img.shields.io/badge/version-0.22.x-blue.svg)](docs/OPERATOR_GUIDE.md#what-changed-in-09x-to-022)
[![Splunk Compatibility](https://img.shields.io/badge/splunk-Enterprise%2010.6.2.5%20%7C%2010.2.9%20%7C%20Cloud%3A%20not%20validated-orange.svg)](docs/FEATURE_STATUS.md#validation-matrix)
[![Python Support](https://img.shields.io/badge/python-3.9%20%7C%203.13-brightgreen.svg)](docs/DECISIONS.md#d-005-stdlib-only-python-compatible-with-39313)
[![Tests](https://img.shields.io/badge/unit%20tests-1396%20passed-success.svg)](tests/)
[![AppInspect](https://img.shields.io/badge/Splunk%20AppInspect-Clean-brightgreen.svg)](docs/DECISIONS.md#d-019-packaging-constraints-from-appinspect)

**SUNavigator** is a native Splunk application for Splunk Enterprise (the package passes AppInspect precert; it is validated on Splunk Enterprise 10.6.2.5 standalone for 0.17.2, and on a search head cluster with a deployer and Enterprise Security 8.8 for 0.16.1; it is not validated on Splunk Cloud; see [Support statement](#support-statement)) that bridges the gap between external security detection catalogues and live production environments. It empowers SOC and detection engineering teams to **discover**, **assess**, **backlog**, **validate**, and **safely deploy** monitoring use cases with built-in four-eyes governance.

Content is ingested from pluggable detection providers, with out-of-the-box support for the [Fenre monitoring use-case catalogue](https://github.com/fenre/splunk-monitoring-use-cases) since 0.15.0 for Splunk's ESCU detections ([splunk/security_content](https://github.com/splunk/security_content) release packages) and, since 0.16.0, for [Sigma](https://github.com/SigmaHQ/sigma) rules (release packs, translated to SPL by the app; Detection Rule License 1.1). Administration has a **Content source** drop-down to choose between them. Since 0.18.0 an administrator can also write a use case of their own in Content Administration; it is assessed for readiness like the others and, since 0.22.5, deployed through the same draft, approve and enable steps.

---

![SUNavigator Home](docs/images/ui/home.png)
*SUNavigator Home: where things stand and what to do next. Rendered from the page script with made-up data; not a live Splunk session.*

---

## Table of Contents

- [Key Capabilities](#key-capabilities)
- [Visual Tour](#visual-tour)
- [How It Works](#how-it-works)
- [Architecture & Design Principles](#architecture--design-principles)
- [Quick Start & Installation](#quick-start--installation)
  - [Prerequisites](#prerequisites)
  - [Building from Source](#building-from-source)
  - [CLI Installation (Recommended)](#cli-installation-recommended)
  - [First-Run Setup](#first-run-setup)
- [Offline & Air-Gapped Deployments](#offline--air-gapped-deployments)
- [Deployment Workflow & Governance](#deployment-workflow--governance)
- [Support statement](#support-statement)
- [Documentation Map](#documentation-map)
- [Repository Layout](#repository-layout)
- [Development & Testing](#development--testing)
- [Upgrades & Migrations](#upgrades--migrations)
- [Security & Trust Model](#security--trust-model)
- [Licence and Third-Party Attributions](#licence-and-third-party-attributions)

---

## Key Capabilities

- 📥 **Curated Content Ingestion**: Synchronizes use cases from GitHub pinned to immutable commit hashes with per-record git blob SHA-1 verification. Each category is fetched and validated in full before anything is written (last-known-good), syncs are incremental, and records removed upstream are marked withdrawn. KV Store has no transactions: an interrupted write marks the category failed, and the next sync rewrites the affected records (D-009).
- 🔍 **Safe Bounded Data Discovery**: Discovers active index and sourcetype pairs, event volume, and data freshness using constructed, bounded `tstats` queries—never running untrusted imported SPL. Preserves local source mappings without overwriting operator customizations.
- 📊 **Evidence-Based Readiness Engine**: Evaluates whether required sourcetypes, fields, CIM data models, macros, and add-ons exist in your environment. Produces deterministic readiness scores (0–100) and enforces a veto when critical requirements are missing. Since 0.8.7 it also checks that the scheduler account (`[deployment] scheduled_owner`) is allowed to search the indexes a use case reads, so a scheduled search does not run blind (D-063). Since 0.9.1 a CIM data model requirement also shows whether the model held events in the last 24 hours at discovery (`populated: yes / no / unverified`, a separate chip that never changes a score, D-067).
- 🎯 **Operator Backlog & Syntax Validation**: Provides per-user selection, bookmarking, and triage. Validates SPL against Splunk's native search parser, adds an advisory lint for constructs Splunk accepts but never evaluates (an eval function used as a search term, D-065), inspects command syntax, and provides safe, bounded previews with `fieldsummary` sampling.
- 🛡️ **Four-Eyes Guided Deployment**: Maker-checker inside the app: a draft is submitted by one operator, approved by a second (unless `allow_self_approval` is set), and deployed as a disabled saved search. Live activation is gated on environment readiness and audited. The saved search is owned by a dedicated scheduler account (`ucm_scheduler`, D-051), so it runs as that account; administrators can still edit it in Splunk directly and the app reports such edits as drift. Since 0.9.1 an ESCU use case shows, read-only, the state of the search ESCU ships for it and what to do (enable it in ES Content Management when Enterprise Security is installed); SUN never creates ES-managed content and always deploys a plain scheduled search, with a non-blocking warning when a parallel copy would run. The ES-installed behaviour is unvalidated (no ES lab, issue #4).
- 🔄 **Drift Detection & Rollback**: Compares live saved searches against frozen deployment revisions. Automatically detects external modifications and provides one-click rollback to prior revisions or safe retirement.
- 🗺️ **Framework & Regulation Coverage**: Maps catalogue holdings and deployed detections against MITRE ATT&CK® Enterprise 20.1 and ICS 20.1 technique matrices, as well as compliance obligations, with execution run-status tracking.
- 📈 **Dynamic Domain Dashboards**: Generates Simple XML monitoring dashboards from vetted templates without embedding arbitrary upstream SPL.

---

## Visual Tour

The pictures are rendered from the app's own page scripts and style sheet in a headless browser, with made-up data and a stand-in for Splunk's menu and header (`python3 tools/render_screenshots.py`). They show what the pages say and offer; they are not a session on a live Splunk.

| View | Screenshot | Description |
| --- | --- | --- |
| **Content Catalogue** | ![Content Catalogue](docs/images/ui/catalogue.png) | Server-side filtered and paged view of all imported use cases with domain, category, criticality, difficulty, and MITRE ATT&CK facets. |
| **Data Inventory** | ![Data Inventory](docs/images/ui/inventory-discovery.png) | Discovered data sources, event counts, freshness age, and catalogue sourcetype / index mapping coverage. |
| **Readiness Assessment** | ![Readiness Assessment](docs/images/ui/readiness.png) | High-level readiness breakdown (Ready, Partially Ready, Not Ready, Blocked) and the most common unmet telemetry requirements. |
| **Deployment Management** | ![Deployments List](docs/images/ui/deployments.png) | Comprehensive tracking of all active, draft, and retired deployments with saved-search operational status and drift indicators. |
| **MITRE ATT&CK Coverage** | ![Coverage Matrix](docs/images/ui/coverage-attack.png) | Interactive technique coverage matrix spanning In Catalogue, Data Ready, Deployed, Enabled, and Running Successfully states. |

---

## How It Works

```
┌───────────────────────────────┐
│ Upstream Catalogue (Fenre/Git)│
└───────────────┬───────────────┘
                │ Pinned commit + git blob SHA verification
                ▼
┌───────────────────────────────┐        ┌───────────────────────────────┐
│   Background Sync Worker      │◄───────┤ Data Inventory Discovery      │
│  (ucm_sync_worker modular in) │        │ (Bounded tstats, active pairs)│
└───────────────┬───────────────┘        └───────────────┬───────────────┘
                │ Category upserts (last-known-good)     │ Telemetry facts
                ▼                                        ▼
┌────────────────────────────────────────────────────────────────────────┐
│                      KV Store State Collections                        │
│  (uc_catalog, uc_requirements, uc_inventory, uc_readiness, uc_deploy)  │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    ▼
┌────────────────────────────────────────────────────────────────────────┐
│                   SUNavigator REST API (/services/ucm/...)             │
│        Persistent Python Handler (Strict capability-based RBAC)        │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
         ┌──────────────────────────┴──────────────────────────┐
         ▼                                                     ▼
┌───────────────────────────────┐             ┌───────────────────────────────┐
│ Splunk Web Interface          │             │ Splunk Saved Searches Engine  │
│ (Simple XML 1.1 + JS Modules) │             │ (Disabled-first, SUN - <id>)  │
└───────────────────────────────┘             └───────────────────────────────┘
```

---

## Architecture & Design Principles

SUNavigator follows strict enterprise architectural constraints documented in [docs/DECISIONS.md](docs/DECISIONS.md):

1. **Zero External Python Dependencies (D-005)**: Built strictly with Python's standard library. Fully compatible with Splunk Enterprise 10.x running Python 3.9 through 3.13.
2. **Untrusted Upstream Content (D-006, D-007)**: All third-party detection definitions are treated as untrusted data. Schema validation, size caps, and commit-pinned blob checks occur before data enters the system.
3. **No Dynamic SPL Execution (D-020, D-026)**: Imported SPL is never dispatched or executed during discovery, catalogue viewing, or readiness checks. Read-only checks use Splunk's native parser and bounded `fieldsummary` queries.
4. **Splunk-Native Storage (D-004)**: All operational state, summaries, discovery metrics, and audit entries reside in Splunk KV Store collections; no non-standard local filesystem caches are used.
5. **Caller-Scoped Authorization (D-011, amended by D-096)**: REST endpoints run under the calling user's session token and enforce granular Splunk capabilities (`ucm_view_content`, `ucm_manage_content`, `ucm_run_discovery`, `ucm_select_usecases`, `ucm_deploy`). Some handlers also write the record store and the audit trail with the system token after their capability check; D-096 lists them.

---

## Quick Start & Installation

### Prerequisites

- **Splunk Enterprise 10.2+**, single instance, or a search head cluster with a deployer (validated on 10.6.2.5, [Operator Guide §3.7](docs/OPERATOR_GUIDE.md#37-search-head-cluster-with-a-deployer-d-089)). Splunk Cloud is not validated; see the [Support statement](#support-statement).
- **KV Store status**: `ready` (`$SPLUNK_HOME/bin/splunk show kvstore-status`).
  - *macOS Note*: If KV Store is stuck on `starting` with `CSSMERR_TP_CERT_SUSPENDED`, add `[kvstore] ocspValidation = false` to `server.conf` (see [Operator Guide §9.2](docs/OPERATOR_GUIDE.md#92-administration-kvstorestatus-unavailable--kv-get-failed)).

### Building from Source

Package the production `.tar.gz` bundle from this repository:

```bash
git clone https://github.com/cagdaskarabag/su_navigator.git
cd su_navigator
./tools/package.sh
# Output: dist/sunavigator-0.22.9.tar.gz
```

### CLI Installation (Recommended)

Splunk Web's UI upload times out on packages over standard browser HTTP limits. Install via the Splunk CLI:

```bash
$SPLUNK_HOME/bin/splunk install app dist/sunavigator-0.22.9.tar.gz \
  -auth "$SPLUNK_USER:$SPLUNK_PASSWORD"

$SPLUNK_HOME/bin/splunk restart
```

Verify installation:

```bash
$SPLUNK_HOME/bin/splunk display app sunavigator \
  -auth "$SPLUNK_USER:$SPLUNK_PASSWORD"
```

### First-Run Setup

1. Log into Splunk Web and navigate to **Apps → SUNavigator**.
2. Open **Administration**: verify that KV Store, Remote Content Sync, and Platform checks show green `available` badges.
3. Under **Remote synchronization**, choose the **Content source** (Fenre use cases, Splunk ESCU or Sigma), click **Check provider for categories**, select Category `9` (Identity & Access Management), and click **Synchronize selected**.
4. Go to **Data Inventory** and click **Run discovery** to catalog active indexes and sourcetypes in your environment.
5. Visit **Readiness** to see automatic telemetry match rates, or open **Content Catalogue** to start selecting detections.

*(Optional)* Configure a GitHub personal access token to prevent API rate limiting:

```bash
curl -k -u admin https://localhost:8089/servicesNS/nobody/sunavigator/storage/passwords \
  -d name=github_token -d realm=sunavigator --data-urlencode password="YOUR_GITHUB_TOKEN"
```

---

## Offline & Air-Gapped Deployments

For environments without direct outbound internet access to GitHub, build an offline bundle on an internet-connected workstation:

```bash
git clone https://github.com/fenre/splunk-monitoring-use-cases /tmp/fenre
python3 tools/ucm_cli.py validate --repo /tmp/fenre --categories 9,10
python3 tools/ucm_cli.py build-bundle --repo /tmp/fenre --categories 9,10 --output bundle.json
```

In SUNavigator, navigate to **Administration → Offline import**, upload `bundle.json`, and click **Import bundle**. Every record is validated against its git blob SHA hash, matching remote sync integrity.

Splunk ES Content Update detections can be imported the same way as a second provider (`escu`), from the release package:

```bash
python3 tools/ucm_cli.py build-escu-bundle --package DA-ESS-ContentUpdate-latest.tar.gz --output escu.json
```

With `--security-content <checkout of github.com/splunk/security_content>` the ESCU bundle also carries each detection's data sources, supported add-ons, event types, drilldowns, risk entities, test-data links, macro definitions and upstream status (0.9.6, D-073); discovery then checks whether those event types exist in your data.

Since 0.11.0 the browser's search guard refuses commands it does not know unless the server clears them, approving a search the scheduler cannot read needs a reason, overriding a gate needs a second person by default (`override_second_person`), refused governance requests are written to the audit trail under rate limits, and POA&M items for CMMC Level 2 carry an informational 32 CFR 170.21 eligibility note (D-080). Since 0.10.0 a user with the `ucm_assess` capability can record whether each control is met (per objective for SP 800-171 Rev. 3), track a plan of action and milestones, take hashed evidence snapshots and see the DoD-methodology score for CMMC Level 2 (D-077). Since 0.9.9 Coverage lists the whole of NIST SP 800-53, SP 800-171 and CSF 2.0, so controls that no use case maps to are visible (D-076); the catalogues carry identifiers and titles only, attributed to NIST.

Since 0.9.8 every audit row is linked to the one before it by a hash, and **Verify audit chain** reports edited or deleted rows; approvals can be withdrawn, enabling can require a second person, overrides expire, and a deployed use case can be marked *needs tuning* or *waiting on data* (D-075).

Since 0.9.7 discovery also lists the saved searches in other apps and proposes which catalogue use cases they already implement (by the hash of the search text, or by title and technique). You accept or reject each proposal in Data Inventory; accepted matches show as *enabled elsewhere* in coverage and never count as deployed by SUNavigator. Only names and a hash are stored (D-074). Coverage also shows a graded score and gap lists, and the catalogue has a data maturity facet.

After a deployment, a control test can replay the Fenre sample events through the deployed search. Build the fixtures with `python3 tools/ucm_cli.py build-control-fixtures --samples <fenre>/samples --output fixtures.json`, import them as a content manager, then use **Run control test** on the deployment (see the operator guide, §6.6a). Since 0.8.8 the test window follows the sample's timestamps, the manifest's `max_count` and `fields` checks are applied, and a search that errors on the test data is reported as `content_error` (D-064). `tools/controltest_campaign.py` runs all fixtures on a lab; the results for the 94 Fenre fixtures and the findings for the content owner are in `docs/upstream/`.

Since 0.11.0 `python3 tools/fenre_report.py --fenre <fenre> --output <dir>` writes the findings about the Fenre content (SPL lint plus the control-test results) as one Markdown report and one CSV for the content owner; the copy for Fenre `0e21f019` is in `docs/upstream/for-fenre-owner/`, and nothing is filed upstream (D-072, D-080). `python3 tools/sync_guard_lists.py` regenerates the browser's command lists from the server's.

Since 0.8.9 validation and the deployment card show an advisory SPL lint (six rules, each shown wrong on Splunk 10.2.9; it changes no score, approval or gate, D-065). `python3 tools/spl_lint_corpus.py --fenre <fenre> --escu <package>` measures a content collection; the Fenre results are in `docs/upstream/SPL_LINT_CORPUS.md`. A bundle over the 50 MB import cap can be split by category or by record ids (operator guide, §5.2).

Since 0.9.0 the catalogue is provider-aware (D-066): a provider badge and facet, ESCU analytic-story and data-source facets (the way to find the ESCU use cases in the category *Unassigned*), Fenre's maturity wave, a *Hide quality flag* filter (also an opt-in for Recommended next), and a link between a Fenre and an ESCU use case whose primary SPL is identical. The deployment form on the use-case page sits behind a **Plan deployment** button. After upgrading from 0.8.x, press **Reindex catalogue summaries** in Content Administration to fill the new fields (operator guide, *What changed in 0.9.x*).

---

## Deployment Workflow & Governance

SUNavigator implements a safe, four-eyes deployment state machine:

```
[Draft] ─── Submit ───► [Pending Approval] ─── Approve ───► [Approved]
                             │                                   │
                             └── Reject                          └── Deploy (Disabled)
                                                                     │
                                                                     ▼
                                [Active / Enabled] ◄─── Enable ─── [Deployed]
                                        │                             │
                                        ├── Verify Drift              ├── Rollback
                                        └── Retire                    └── Retire
```

- **Separation of Duties (in the app)**: The operator who drafts/submits a detection cannot approve it unless `allow_self_approval = true` is explicitly configured. Splunk permissions still let the owner of a deployed saved search, or an admin, edit it outside the app; the drift check (`[deployment] verify_interval_minutes`) reports such changes.
- **Disabled-First**: Newly deployed searches are always created in a `disabled = 1` state under the naming convention `SUN - <record_id> - <title>`.
- **Gated Activation**: Enabling a search whose readiness state is blocked (`[deployment] block_enable_states`), or whose scheduler account cannot search the indexes it reads, requires an audited override reason and, by default, a second person (`override_second_person`).
- **Continuous Drift Verification**: Periodic background jobs verify live saved search definitions against frozen KV Store deployment revisions to detect manual tampering.

---

## Support statement

Validation for SUNavigator 0.17.2 unless a row says otherwise. The full matrix, with dates and what was run, is in
[FEATURE_STATUS.md](docs/FEATURE_STATUS.md#validation-matrix).

- **Splunk Enterprise 10.6.2.5, standalone:** full live suite on 0.17.2 (87 tests, OK, 3 skipped; all three skips need ESCU, which is
  not installed on that lab).
- **Splunk Enterprise 10.6.2.5, search head cluster** (three members and a deployer, three indexer peers at replication
  factor 3 and search factor 2, Enterprise Security 8.8.0, ESCU 6.11.1): validated on **0.16.1 only** (D-089). It has not
  been re-run on 0.17.x. Not tested on a cluster: Add macro (0.17.0), the array-field element copies (0.17.1), external
  sign-in (0.17.0), the empty-model cap (0.17.2), and degraded cluster states, where the background-job leader gate fails
  open (accepted, not fixed; N-16 in [ISSUES_PENDING.md](docs/ISSUES_PENDING.md)).
- **Splunk Enterprise 10.2.9, standalone:** the full live suite was last run at 0.11.0.
- **Splunk Enterprise 10.4.3:** a walkthrough of every page by role (0.11.0). Part of the live suite ran there on 27 Nov 2026 (D-083); the full live suite was not run there (issue #42).
- **External sign-in (LDAP, SAML):** checked on a standalone 10.6.2.5 instance (0.17.0, D-094). Not on a cluster, not over
  HTTPS, not a production configuration. The runbook is in [AUTH_VERIFICATION.md](docs/AUTH_VERIFICATION.md).
- **AppInspect.** The package passes AppInspect precert, plain and with the `cloud` tag (0.17.2: 0 errors, 0 failures).
  That is a packaging check. It is not Splunkbase certification and not a runtime check on Splunk Cloud or any other
  platform.
- **Splunk Cloud:** not validated and not planned (D-078, D-090). Nothing has been run on a Cloud stack.
- **Enterprise Security:** the read-only hand-off was checked on ES 8.8.0 (0.16.1). SUNavigator has no ES output mode
  (findings, notable events, risk). Other ES releases are reported as unverified.

If you run SUNavigator on Splunk Cloud, treat it as untested and check the results yourself.

---

## Documentation Map

Since 0.22.0 the app shows its own documents (user guide, operator guide, feature status, security, architecture, roadmap, changelog) under **Documentation** in the menu, so a Splunk without internet access has them too. The files below are the same text.

| Guide | Description |
| --- | --- |
| 📖 **[Operator Guide](docs/OPERATOR_GUIDE.md)** | Comprehensive manual covering installation, configuration, role assignment, first-run sync, view-by-view usage, upgrading, and troubleshooting. |
| 🧭 **[User Guide](docs/USER_GUIDE.md)** | Step-by-step use of every page, by role. Also inside the app (menu **Documentation**), without screenshots. The pictures are rendered from 0.22.0 with made-up data; a few older ones from live labs remain and are marked. The guide says which is which. |
| ✅ **[Feature status](docs/FEATURE_STATUS.md)** | What works, what does not, what is planned. Feedback goes through the [feedback form](https://github.com/cagdaskarabag/su_navigator/issues/new?template=feedback.yml). |
| 🏗️ **[Architecture Specification](docs/ARCHITECTURE.md)** | Technical reference for software components, KV Store collection schemas, and REST endpoints. |
| 🔒 **[Security & RBAC Model](docs/SECURITY.md)** | Detailed trust boundaries, Splunk capability definitions, and credential handling. |
| 🧾 **[Final report](docs/FINAL_REPORT.md)** | Dated snapshots: the 0.11.0 sprint report and the 0.17.x release sections. Sections marked superseded describe 0.11.0. |
| 🗂️ **[Pending issues](docs/ISSUES_PENDING.md)** | The state of each issue on GitHub, the closing comments of 25 Nov 2026, drafts of new issues (N-01 to N-16) and the accepted risks. |
| 🗃️ **[Documentation status](docs/DOCUMENTATION_STATUS.md)** | Every Markdown file: current, historical or generated, and when it was last checked. |
| 📜 **[Architecture Decision Records (ADRs)](docs/DECISIONS.md)** | Recorded technical decisions and trade-offs (D-001 through D-108). |
| **[Developer handover](docs/HANDOVER.md)** | For a developer taking over the project: what exists, how to build, test and release it, open work and gotchas. |
| 🔐 **[External sign-in verification](docs/AUTH_VERIFICATION.md)** | LDAP and SAML checks on a throwaway instance (D-094): what was verified, the runbook, the checklist and the limits. |
| 🗒️ **[Changelog](CHANGELOG.md)** | Release history, reconstructed from the decision records and the git history. |
| 📋 **[Implementation Plan](docs/IMPLEMENTATION_PLAN.md)** | Historical work plan: work packages WP0 to WP10 through 0.11.0, what was deferred or dropped and why. Its validation table is superseded. |

---

## Repository Layout

```
su_navigator/
├── sunavigator/                   # The packaged Splunk App
│   ├── app.manifest              # App packaging manifest
│   ├── default/                  # Default Splunk configurations (app, restmap, collections, etc.)
│   ├── bin/                      # REST entrypoints and modular input worker
│   ├── lib/splunk_ucm/           # Core Python engine (stdlib only)
│   │   ├── catalog/              # Catalogue search, summary, and query engine
│   │   ├── content/              # Ingestion, normalization, and bundle verification
│   │   ├── deployment/           # Four-eyes workflow, savedsearch writer, drift verifier
│   │   ├── discovery/            # Bounded tstats data discovery
│   │   ├── frameworks/           # MITRE ATT&CK & regulatory matrix engines
│   │   └── readiness/            # Deterministic requirement and score evaluator
│   └── appserver/static/         # Simple XML JS modules and styles
├── tools/                        # Development, packaging, and bundle CLI tools
├── tests/                        # Automated test suites
│   ├── unit/                     # 1396 mocked unit tests (runs without Splunk)
│   ├── js/                       # Node tests of the browser modules (run by the unit suite when Node is present)
│   ├── fixtures/readiness/       # Readiness regression corpus and its baseline
│   └── live/                     # Integration tests against live Splunk instances
└── docs/                         # Specifications, ADRs, operator guide, and screenshots
```

---

## Development & Testing

Unit tests run out of the box with standard Python 3.9+ without needing Splunk installed:

```bash
cd tests
python3 -m unittest discover -s unit -t .
```

The readiness regression corpus (`tests/fixtures/readiness/corpus.json`) scores
synthetic use cases against a synthetic environment and compares every
requirement with its ground truth. `test_readiness_corpus.py` fails when the
counts move from `baseline.json`; print the per-case report with
`python3 unit/test_readiness_corpus.py` and rewrite the baseline with `--write`
in the same change.

The Node tests of the browser modules (`tests/js/`, no dependencies; they use a small fake DOM that throws on `innerHTML`) run inside the unit suite when `node` is on the path, and CI installs Node 20 and runs them before the unit suite (0.22.7). A static test fails the build if any view script uses `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write` or `eval`. Run one directly with `node tests/js/test_handoff.js`. They are not browser tests; Splunk Web itself is checked by hand on the lab. Playwright is not built.

To run live integration tests against a test Splunk Enterprise instance (the ESCU tests need the ES Content Update app on that instance and skip without it; with Enterprise Security installed they also check the ES hand-off. On a search head cluster run them against the captain and against another member; discovery with ES can take five minutes, `UCM_LIVE_DISCOVERY_TIMEOUT` sets the wait):

```bash
UCM_LIVE_SPLUNK=1 \
UCM_SPLUNK_USER=admin \
UCM_SPLUNK_PASSWORD="your-password" \
UCM_SPLUNK_VERIFY_TLS=0 \
python3 -m unittest discover -s live -t .
```

For rapid local search-head deployment during development:

```bash
SPLUNK_HOME=/opt/splunk ./tools/dev_deploy.sh --restart
```

---

## Upgrades & Migrations

- **Upgrading from 0.7.0 (`splunk_use_case_manager`)**: Version 0.7.1 introduces the official `sunavigator` app ID. Because Splunk treats this as a distinct application, follow the migration procedure in [Operator Guide §8](docs/OPERATOR_GUIDE.md#8-upgrade-and-uninstall) (retire previous deployments, remove old app, install SUNavigator, and resync).
- **Upgrading to 0.9.1**: install over the existing app as in the operator guide. No schema change. Run discovery once so data models get their `populated` value, and (from 0.8.x) press **Reindex catalogue summaries** once for the 0.9.0 filters. `[discovery] populated_check = false` turns the new per-model search off.
- **Upgrades within 0.7.1+**: Upgrades preserve `local/` configurations and automatically execute pending KV Store migrations via the background maintenance worker.

---

## Security & Trust Model

- **Least Privilege**: Pre-bundled roles `ucm_analyst`, `ucm_content_manager`, and `ucm_deployment_operator` enforce strict privilege separation.
- **Audit Logging**: All administrative actions (sync, discovery, approvals, overrides, deployments) generate records in both the `uc_audit` KV collection and `_internal` logs (`sunavigator.log`).
- **Interactive search runs as the user**: from the use-case page a user can run a use case's SPL in their browser with their own Splunk permissions, after an explicit click. This is outside the server-side preview guard rails and is not audited by the app; see [docs/SECURITY.md](docs/SECURITY.md#interactive-search-runs-as-the-user-d-058).
- **Credential Storage**: External API keys and tokens are stored solely in Splunk's native `storage/passwords` encrypted endpoint.

---

## Trademark notice

SUNavigator is an independent project. It is not made, sponsored or endorsed by Splunk, and the name SUNavigator does not contain a Splunk trademark. Splunk, Splunk>, and Turn Data Into Doing are trademarks or registered trademarks of Splunk LLC in the United States and other countries. All other brand names, product names, or trademarks belong to their respective owners. © 2023 Splunk LLC. All rights reserved.

## Licence and Third-Party Attributions

SUNavigator is licensed under the [Apache License 2.0](LICENSE) ([NOTICE](NOTICE)). You may use, modify, redistribute and sell it, including as part of a commercial product, provided you keep the licence and notices. Third-party parts keep their own licences; [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) lists them with the licence texts.

- Detection content provided by the [Fenre Monitoring Use Cases project](https://github.com/fenre/splunk-monitoring-use-cases), Copyright (c) 2026 Fredrik Lima Sudmann, licensed under the MIT License. The app ships Fenre's use-case schema verbatim with that licence; the test fixtures are verbatim Fenre records.
- Splunk ES Content Update (`DA-ESS-ContentUpdate`) and [splunk/security_content](https://github.com/splunk/security_content), Copyright Splunk Inc., licensed under the Apache License 2.0. SUNavigator ships no ESCU content; it reads the ESCU package an operator supplies, or downloads the release package when the operator asks for a remote ESCU sync, and bundles built from it stay under the Apache License 2.0.
- [Sigma](https://github.com/SigmaHQ/sigma) rules, Copyright the rule authors (named in each rule), licensed under the [Detection Rule License 1.1](https://github.com/SigmaHQ/Detection-Rule-License/blob/main/LICENSE.Detection.Rules.md). SUNavigator ships no Sigma rule and no pySigma code; when the operator asks for a Sigma sync it downloads a release pack, translates each rule to SPL itself and keeps the author, licence and a link with every rule and every translated search. SUNavigator is not endorsed by SigmaHQ.
- MITRE ATT&CK® Enterprise and ICS matrices © The MITRE Corporation. Reproduced and distributed with the permission of The MITRE Corporation under the [ATT&CK terms of use](https://attack.mitre.org/resources/legal-and-branding/terms-of-use/).
