# SUNavigator: developer handover

Audience: a developer who has not seen this project and has to run it, change it, or fork it. Sections 1 to 6 are the core reading; section 5 is a lookup table for later.

This document says what exists, why, how it fits together, how to build and test it, and what to be careful about. It does not repeat the specifications; it points to them. Where this document and a decision record (`docs/DECISIONS.md`) disagree, the decision record wins and this document needs fixing.

It describes the state of the code at **SUNavigator 0.22.10 (build 50), 8 Dec 2026**. Version numbers and test counts change every release: read them from `sunavigator/default/app.conf`, `CHANGELOG.md` and the CI run.

Coding agents: read [AGENTS.md](../AGENTS.md) first, then [LOCAL_AGENT_HANDOVER.md](LOCAL_AGENT_HANDOVER.md) for the current state of the work.

Contents

1. What SUNavigator is
2. Ground rules of the project
3. Repository map
4. How it runs
5. Where do I change X? (lookup table)
6. Module guide
7. Content providers and how to add one
8. Security model and roles
9. The browser side
10. Configuration
11. Set up a development environment
12. Testing
13. Build, package, release
14. Upgrades and migrations
15. Deployment topologies and validation scope
16. Documentation and decision conventions
17. History and current state
18. Open work and what to do next
19. Gotchas
20. People, licences, upstream projects
21. First-week checklist
22. Glossary

---

## 1. What SUNavigator is

A native Splunk Enterprise app (`sunavigator`) that sits between published detection catalogues and a real Splunk environment. A SOC or detection-engineering team uses it to answer: which of these thousands of use cases can we run on the data we actually have, and can we deploy the chosen ones safely?

The lifecycle the app supports:

| Step | What happens | Main code |
| --- | --- | --- |
| Import | Detection content is pulled from a provider (Fenre use-case catalogue, Splunk ESCU, Sigma rules), validated, normalised into one canonical model and stored in the KV Store. | `content/` |
| Discover | Bounded `tstats` searches inventory indexes, sourcetypes, apps, data models and how fresh and populated they are. Imported SPL is never executed for this (D-020). | `discovery/` |
| Assess | A deterministic engine compares each use case's requirements (sourcetype, field, add-on, CIM model, macro, scheduler access and so on) with the inventory and produces a state and a 0 to 100 score. | `readiness/` |
| Choose | Per-user bookmarks, backlog, recommendations. | `selection/`, `readiness/recommend.py` |
| Validate | The SPL goes through a guard, Splunk's own parser (D-026), a static analysis and an advisory lint, and optionally a bounded preview. | `spl/`, `validation/` |
| Deploy | Maker-checker workflow: draft, submit, approve by a second person, deploy as a disabled saved search owned by a dedicated scheduler account, enable behind a readiness gate, verify drift, roll back or retire. | `deployment/` |
| Monitor | Run status of deployed searches, ATT&CK and control-catalogue coverage, generated dashboards. | `deployment/`, `frameworks/`, `dashboards/` |

What it is not: it is not an audit or compliance determination; it is not an ES correlation-search manager (it deploys plain scheduled searches and hands ES content to ES Content Management, read-only, D-067); it does not generate SPL with AI; and it is not validated on Splunk Cloud, which is not planned (D-078; see section 15).

Naming. The product was called "Splunk Use Case Manager" until 0.7.0 and was renamed SUNavigator in 0.7.1 (D-036). The app id changed to `sunavigator`, so Splunk treats it as a different app. The old name survives inside the code on purpose: Python package `splunk_ucm`, REST prefix `/services/ucm`, KV Store collections `uc_*`, settings file `ucm.conf`, roles and capabilities `ucm_*`, modular input `ucm_sync_worker`. Do not rename these; they are persisted data and API.

## 2. Ground rules of the project

These are decisions, not preferences. Each is recorded in `docs/DECISIONS.md`; breaking one needs a new decision record first.

1. **Standard library for the app's Python** (D-005), on the interpreters Splunk Enterprise 10.x bundles (CI runs 3.9 and 3.13). One exception exists: the Sigma reader (`content/yamlsafe.py`) is a restricted loader built on the PyYAML that ships in Splunk's own Python (D-088). It imports PyYAML inside a `try` and reports "unavailable" when it is missing. No other third-party code is allowed in `sunavigator/`. Workstation tools may use more and must say so (`tools/security_content.py` uses PyYAML).
2. **Upstream content is untrusted data** (D-006, D-007). Size limits, JSON or restricted-YAML parsing, schema and safety validation, HTML-escaped rendering. Imported SPL is never dispatched by the content subsystem.
3. **No dynamic SPL execution for discovery, catalogue or readiness** (D-020, D-026). Discovery uses constructed `tstats` templates and metadata REST calls.
4. **State lives in the KV Store** (D-004). Filesystem caches do not replicate across a search head cluster.
5. **Calls run with the caller's session** (D-011). D-011 once said the system token is used for exactly two things. D-096 (0.17.1) records the actual uses; see the list in section 8 and the open item in section 18. Writes also check an app capability.
6. **Disabled first** (D-003). A deployed saved search is created disabled, enabled only through a gated, audited step, and owned by a dedicated scheduler account (D-051).
7. **Beta honesty.** Readiness and coverage are aids for review, not an audit or a CMMC status determination. Keep that wording.
8. **Never touch Splunk Security Essentials (SSE)** content, saved searches or configuration. `tests/unit/test_no_sse.py` guards it. Reading ES and ESCU state is allowed; writing ES configuration is not.
9. **No credentials, tokens, private hostnames or keys** in the repository, in tests, in docs or in logs. Secrets come from environment variables or `storage/passwords`.
10. **Release tags are created by the maintainer**, never by a script or an agent.
11. **Every defect fix comes with a test that would have caught it.**

## 3. Repository map

```
su_navigator/
├── sunavigator/                 the Splunk app (this is what ships)
│   ├── app.manifest, LICENSE, NOTICE, THIRD_PARTY_NOTICES.md
│   ├── README/                  ucm.conf.spec, inputs.conf.spec
│   ├── bin/
│   │   ├── ucm_rest.py          persistent REST handler, mounted at /services/ucm
│   │   └── ucm_sync_worker.py   modular input: the background worker (every 60 s)
│   ├── default/                 app.conf, restmap.conf, inputs.conf, collections.conf,
│   │                            authorize.conf (roles), ucm.conf (settings), macros.conf,
│   │                            transforms.conf, server.conf, web.conf,
│   │                            data/ui/nav and data/ui/views (Simple XML pages)
│   ├── metadata/default.meta    permissions of app objects
│   ├── appserver/static/        ucm_*.js (one per page), ucm_common.js, ucm.css
│   ├── static/                  app icons
│   └── lib/splunk_ucm/          the engine, see section 6
├── tests/
│   ├── unit/                    72 files, mocked, no Splunk needed
│   ├── js/                      Node tests of browser modules with a fake DOM (11 suites)
│   ├── live/test_live_splunk.py integration tests against a real Splunk
│   ├── fixtures/                escu, fenre, readiness (regression corpus), rest, ui
│   └── helpers.py               sets sys.path, test doubles
├── tools/                       workstation tools, not shipped (see below)
├── docs/                        all documentation (see section 16)
├── .github/                     CI workflow, issue templates, CONTRIBUTING.md, SECURITY.md
└── LICENSE, NOTICE, THIRD_PARTY_NOTICES.md, README.md, CHANGELOG.md
```

Tools (`tools/`), none of which ship in the package:

| Tool | Use |
| --- | --- |
| `package.sh` | Builds `dist/sunavigator-<version>.tar.gz` (no `local/`, no bytecode). |
| `dev_deploy.sh` | Copies the app into a local Splunk (`SPLUNK_HOME`); `--restart` restarts it. It copies instead of symlinking because modular-input discovery does not follow symlinks. |
| `ucm_cli.py`, `ucm_bundle_builder.py`, `security_content.py` | Build offline content bundles (Fenre, ESCU) for air-gapped installs. `security_content.py` loads a pinned `splunk/security_content` checkout with PyYAML on the build machine. |
| `splunkd_http.py` | Management-port HTTP transport for tools and live tests. |
| `sigma_regression.py` | Translates Sigma rules with the app's translator, indexes Sigma's own test events into a throwaway index on a lab and compares the match counts. |
| `controltest_campaign.py` | Runs Fenre control-test fixtures on a lab. |
| `spl_lint_corpus.py`, `fenre_report.py` | Measure the SPL lint over a corpus and write findings for the upstream owner. |
| `sync_guard_lists.py` | Regenerates the browser's command lists from the Python policy (see section 9). |
| `attack_builder.py`, `control_catalogue_builder.py`, `cmmc_catalogue_builder.py` | Build the bundled ATT&CK and control catalogues. |
| `perf_catalog.py`, `usage_census.py`, `compliance_export.py` | Performance check, usage counts from the audit log, export of the retired compliance records. |

## 4. How it runs

```
Splunk Web (Simple XML + ucm_*.js)                Modular input (every 60 s)
        │ /splunkd/__raw/services/ucm/*           bin/ucm_sync_worker.py
        ▼                                                      │
 bin/ucm_rest.py  (persistent handler; caller's session)       │ one job per run, leader only
        │                                                      ▼
        └──────────────► lib/splunk_ucm  (services; only storage/transport.py imports splunk.rest)
                                 │
                                 ▼
                 KV Store (uc_* collections), storage/passwords, saved searches, search jobs
```

Request path. `ucm_rest.py` builds a `Context` (`api/app.py`), looks the route up in the route table (`build_router`, one place for every route), calls a handler in `api/routes_<domain>.py`, which calls a service. Services take interfaces (`SplunkdTransport`, `ContentProvider`, repositories) rather than Splunk modules, which is what makes the unit tests possible. Dependency direction: `api → services → (storage, platform, content providers)`.

Worker. `bin/ucm_sync_worker.py` runs five workers in this order. Each invocation repeats up to the configured job limit; in each round it runs the first worker that has work and stops there, and it returns early when a worker reports `skipped`:

1. **maintenance**: pending migrations (`maintenance/migrations.py`), retention, and the queued Reindex job (`content/reindex_job.py`);
2. **sync**: queued and scheduled content sync;
3. **discovery**;
4. **readiness**;
5. **deployment** verification and deployment jobs.

Every worker checks the leader gate first: on a search head cluster only the captain runs jobs (D-035). The gate fails open: when the membership endpoint answers 503 or cannot be reached, or the captain cannot be identified, the job runs, because the workers skip only on an explicit `False`. This is an accepted, open risk (N-16 in `docs/ISSUES_PENDING.md`; section 20). Jobs are KV Store documents with statuses. `enqueue` refuses a second job for the same provider while one is queued or running; a stale `running` job is marked failed after `job_timeout_seconds`. The KV Store has no conditional update, so races are prevented by these guards, not by an atomic claim.

Data. All state is in KV Store collections defined in `default/collections.conf` and described in `docs/ARCHITECTURE.md` section 5. Content collections (`uc_content`, `uc_catalog`, `uc_categories`) are written by the sync worker and by the summary and Reindex code (`catalog/summary.py`, `content/reindex.py`). Customer-owned state (selections, readiness, deployments, mappings, audit) is in separate collections that sync never writes.

Pre-parse guard. An SPL string is checked by `spl/parser.py` `guard()` before anything parses it. Macros the user can read are expanded first (`spl/expand.py`, section 19). A search the guard refuses is not sent to Splunk's parser; the refusal says so ("not sent to Splunk's parser: ...").

## 5. Where do I change X?

| I want to... | Start here | Tests to extend |
| --- | --- | --- |
| Add or change a REST route | `api/app.py` (`build_router`), then `api/routes_<domain>.py` | `test_api_worker.py`, `test_write_paths.py`, `test_collection_acl.py` |
| Change search macros (preview, create, remove) | `macros/service.py`, `api/routes_macros.py`, `spl/expand.py` | `test_macros.py`, `test_spl_guard_parity.py`, the macro cases in `tests/live/test_live_splunk.py` (`LiveMacroTest`) |
| Change what the SPL guard refuses | `spl/parser.py` (`guard`), `spl/expand.py`, `spl/policy.py`, then `python3 tools/sync_guard_lists.py` | `test_spl_policy.py`, `test_spl_guard_parity.py`, `tests/js/` guard tests |
| Add an SPL lint rule | `spl/lint.py`, `spl/findings.py` | `test_spl_lint.py` (rules are advisory and must be shown wrong on a real Splunk first, D-065) |
| Add a KV Store collection | `default/collections.conf`, `storage/collections.py`, `metadata/default.meta`, collection ACL entry | `test_collection_acl.py` (every collection must be covered) |
| Change the KV query semantics or the element copies | `storage/kvstore.py`, `storage/elements.py`, `maintenance/migrations.py` (new migration, never edit an applied one) | `test_kv_semantics.py`, `test_catalog_storage.py`, `LiveKVStoreParityTest` in the live suite |
| Add a readiness requirement type | `readiness/evaluators.py`, `readiness/scoring.py`, `content/requirements.py` | `test_readiness.py`, `test_readiness_corpus.py` (update `baseline.json` with `--write` in the same change) |
| Add a provider | section 7 | `test_sync.py`, provider tests |
| Change the deployment workflow | `deployment/service.py`, `deployment/spec.py`, `deployment/actions.py` | `test_deployment.py`, `test_actions.py` |
| Change discovery | `discovery/service.py`, `discovery/inventory.py`, `discovery/query.py`, `discovery/populated.py` | `test_discovery.py`, `test_populated.py`, `test_event_checks.py` |
| Add a setting | `default/ucm.conf`, `README/ucm.conf.spec`, `config.py` | `test_hardening.py`, config tests |
| Add a page | view XML in `default/data/ui/views`, nav in `default/data/ui/nav/default.xml`, JS in `appserver/static`, test in `tests/js` | the static view-script test in the unit suite |
| Add a role or capability | `default/authorize.conf`, `docs/SECURITY.md` | `test_collection_acl.py`, `test_write_paths.py` |
| Add a migration | `maintenance/migrations.py` (append; never edit an applied migration) | maintenance tests |
| Bump the version | section 13 | `test_release_consistency.py` |

## 6. Module guide

All paths below are relative to `sunavigator/lib/splunk_ucm/`.

| Package | Purpose | Key files |
| --- | --- | --- |
| `api/` | Request context, route table, handlers by domain. | `app.py` (table, 242 lines), `base.py` (capability constants, JSON body parsing), `routes_content.py`, `routes_environment.py`, `routes_deployment.py`, `routes_frameworks.py`, `routes_dashboards.py`, `routes_macros.py` |
| `content/` | Providers, validation, normalisation, sync, offline bundles, reindex. | `provider.py` (ABC), `registry.py`, `sync.py`, `validation.py`, `release_base.py`, `fenre/`, `escu/`, `sigma/`, `bundle.py`, `reindex.py`, `reindex_job.py`, `requirements.py`, `yamlsafe.py` |
| `model/` | The canonical `UseCase` model (`ucm.usecase/1`). | `canonical.py` |
| `catalog/` | Catalogue summaries, filters and paged queries over KV, detail view, quality flags, lineage. | `summary.py`, `query.py`, `derived.py`, `quality.py`, `detail.py`, `lineage.py` |
| `discovery/` | Inventory of indexes, sourcetypes, apps, data models; mappings; data evidence; external saved-search matching; environment health; the populated check. | `service.py`, `inventory.py`, `mapping.py`, `populated.py`, `profile.py`, `events.py`, `external.py`, `health.py`, `worker.py` |
| `readiness/` | Evaluators, scoring with critical-requirement veto, scheduler-account principal checks, recommendations. | `evaluators.py`, `scoring.py`, `principal.py`, `recommend.py`, `service.py`, `snapshot.py`, `worker.py` |
| `selection/` | Per-user intent (bookmark, select, defer, reject, backlog). | `service.py` |
| `spl/` | SPL guard, macro expansion, static analysis, advisory lint, parser client. | `parser.py` (`guard`, `parse`), `expand.py`, `policy.py`, `analysis.py`, `lint.py`, `findings.py` |
| `macros/` | Search macro preview and creation for missing macro requirements (D-092). | `service.py` |
| `validation/` | Parse, preview and field sampling orchestration. | `service.py` |
| `deployment/` | The maker-checker state machine, saved-search writer, schedule, drift verification, control tests, export, worker. | `service.py` (1,083 lines), `controltest.py` (991 lines), `savedsearch.py`, `revisions.py`, `schedule.py`, `spec.py`, `actions.py`, `export.py`, `worker.py` |
| `frameworks/` | ATT&CK matrices, control catalogues (NIST 800-53, 800-171, CSF 2.0, CMMC), coverage, evidence packs, run status. | `registry.py`, `coverage.py`, `controls.py`, `operations.py`, `evidence.py`, `data/` |
| `dashboards/` | Vetted Simple XML templates and the generated-view writer. | `templates.py`, `service.py` |
| `platform/` | Capability probe (Enterprise or Cloud, KV Store, rights), the single search client, ES and ESCU presence. | `capabilities.py`, `search.py`, `security_content.py` |
| `storage/` | KV client, transport, repositories, job documents, collection names, element copies. | `transport.py`, `kvstore.py`, `repositories.py`, `jobs.py`, `collections.py`, `elements.py` |
| `maintenance/` | Migrations and retention (audit purge, job history). | `migrations.py`, `retention.py`, `worker.py` |
| top level | `audit.py` (hash-chained audit, D-075), `config.py`, `conf.py`, `secrets.py`, `errors.py`, `refusals.py`, `log.py`, `util.py` | |

Where a size matters: `deployment/service.py` and `deployment/controltest.py` are the largest modules and the most delicate. `api/app.py` was split by domain in 0.13.0 (D-085); keep the route table in one place.

## 7. Content providers and how to add one

Four providers exist (the fourth, `custom`, is not a remote source: see "Custom provider" below): `fenre` (Fenre use-case catalogue, MIT), `escu` (Splunk ESCU, Apache-2.0, from the GitHub release package of `splunk/security_content` or from an installed `DA-ESS-ContentUpdate`; remote sync since 0.15.0, D-087), and `sigma` (SigmaHQ release packs, Detection Rule License 1.1, translated to SPL by the app, since 0.16.0, D-088). The Administration page has a Content source drop-down (`ucm_content_admin.js`) to switch between them. Provider settings live in `default/ucm.conf` under `[provider:<id>]`.

Flow (`docs/ARCHITECTURE.md` section 3): `get_manifest()` → `SyncService.plan()` compares tree and blob hashes with stored state → `iter_records()` → validate (rejects never reach storage) → normalise to a `UseCase` → stage per category → mark vanished records `withdrawn`. Each category is fetched and validated in full before anything is written.

To add a provider:

1. Implement `ContentProvider` (`content/provider.py`): manifest, categories, record iteration with provenance (source URL, commit or release, blob or file hash, licence and attribution text).
2. Write a normaliser that maps the upstream record to the canonical model and derives requirements (`content/requirements.py` is shared). Keep unmapped upstream fields in `provider_extras`.
3. Register it in `content/registry.py` and add `[provider:<id>]` to `default/ucm.conf` and `README/ucm.conf.spec`.
4. For GitHub release packages reuse `release_base.py` (`GithubReleaseProvider`, `ReleaseConfig`); the Sigma and ESCU release providers are the examples.
5. Add the licence and attribution to `NOTICE` and `THIRD_PARTY_NOTICES.md` (`test_notices_inventory.py` compares the inventory with what ships), and show it in the UI next to the records.
6. Add the provider to the Content source drop-down logic (`ucm_content_admin.js`), the offline bundle format if relevant, and tests, including a sync that changes nothing on the second run.

Documents in the app (0.21.0, D-103; seven documents since 0.22.0, D-106; eight including Fenre findings since 0.22.8, D-116). `tools/build_guide.py` turns each document in its `DOCUMENTS` list (user guide, operator guide, feature status, security, architecture, roadmap, Fenre findings, changelog; minus lines that only hold a picture, D-104) into `appserver/static/guide/<id>.js`; run it after editing any of them, commit the output, and `test_guide_bundle.py` stays green. A new document needs an entry in `DOCUMENTS` and in the `DOCS` table of `ucm_guide.js`. `ucm_guide.js` is the viewer and its own small markdown reader (DOM nodes only, no `innerHTML`, no pictures); its `APP_LINKS` table says which app pages each chapter opens, and `test_guide.js` checks the table against the guide and the menu.

Settings from the app (0.20.0, D-102). `appsettings/registry.py` is the list of settings the App Administration page may change: `Setting(stanza, key, kind, label, help, group, tier, lo, hi, choices, unit)` and a normaliser per kind that returns the text written to the file or raises `ValidationError`. Defaults come from `default/ucm.conf` (`shipped_defaults()`); ranges must equal the ones at the `get_int`/`get_float` call sites, which `tests/unit/test_app_settings.py` `CodeAgreementTest` checks by reading the code with `ast` (so a new `get_int("stanza", "key", d, lo, hi)` for a key in the registry has to agree, and a key added to `default/ucm.conf` must be added to the registry or to `NOT_IN_PANEL` in that test and to `EXCLUDED`). `appsettings/service.py` `SettingsService.change` is the one write path: validate, compare with the value in effect (`expected`), governance needs reason and typed id, audit `settings.change_requested` and check it is stored, POST to `configs/conf-ucm` with the caller's session, read back, audit `settings.changed`. Routes in `api/routes_settings.py` (`ucm_admin`); `web.conf` `ucm/settings/*`; `settings/` is in `refusals.GOVERNED_PREFIXES` and `settings` in `RESTRICTED_GETS` of `test_hardening.py`. The page is `ucm_app_admin.js`. To make another setting editable: add it to `SETTINGS` (and a group if new), make sure the code reads it with the same range, run the tests. Not run on a live Splunk.

Custom provider (0.18.0, D-099; deploy in 0.22.5, D-113). `content/custom/normalizer.py` turns what a person typed (`id`, `title`, `spl`, optional fields and `requirement_overrides`) into a `UseCase`; `content/custom/service.py` previews, saves, lists and retires. A save builds a one-record partial bundle and runs it through `BundleImportService`, so storage, summaries, readiness and the catalogue have no special case; registry forces `partial` and the bundled schema for provider `custom`. Differences from the other providers: an index named in the search is `required`, requirement overrides are applied after derivation on every normalize. From 0.22.5 a custom use case uses the same `DeploymentService.save_draft` path as provider content (four-eyes, disabled-first, scheduler owner). Content ids are `custom:UC-<id>` with ids of lower-case letters, digits, dots and hyphens (an underscore does not match the content-id pattern in `catalog/detail.py`).

Sigma specifics.

- `content/sigma/translate.py` is an in-app compiler from Sigma's detection AST to SPL. Anything it cannot translate is refused with a reason code (for example `timeframe`, `aggregation`, `unsupported_rule_type`, `unknown_modifier`, `unsupported_modifier`, `bad_regex`, `bad_cidr`, `conflicting_modifiers`, `too_long`, `too_large`). A refused rule is listed, not silently dropped.
- `content/sigma/profiles.py` maps a rule's log source to indexes, sourcetype and field names for the stock add-ons (Windows Security, Sysmon, PowerShell, Task Scheduler, Windows Defender and others; read the file for the full list). A rule whose log source has no profile gets the status `no_profile`. It is not refused.
- `content/sigma/normalizer.py` adds the author, licence (`DRL 1.1`) and link to every translated search as `sigma_author`, `sigma_license`, `sigma_link`. The Detection Rule License requires attribution; the app ships no rule text.
- `content/sigma/release.py` and `package.py` select a release pack (`core` by default, `core+`, `core++`, `all`, `emerging_threats`), pinned by its tag `rYYYY-MM-DD` and checked against its digest.
- Sigma YAML is read by a restricted reader (`content/yamlsafe.py`) on Splunk's PyYAML (see rule 1 in section 2); it is not a general YAML parser.
- Regression measurement: `tools/sigma_regression.py`. On Sigma `master` at `ddf1d4f` (D-088): 450 test cases for 447 rules; 442 pass, 0 fail, 0 error, and 8 are skipped because their log source has no profile. Re-run it after any translator or profile change.

## 8. Security model and roles

Full model: `docs/SECURITY.md`. The short version:

| Role | Purpose |
| --- | --- |
| `ucm_viewer` | Read. Imports `user`. |
| `ucm_analyst` | Viewer plus `ucm_run_discovery` (discovery, readiness, validation, mappings, drafts). |
| `ucm_content_manager` | Analyst plus `ucm_manage_content` (sync, import, reindex, framework import). |
| `ucm_deployment_operator` | Analyst plus `ucm_deploy` (approve, deploy, enable, rollback, retire, dashboards, control tests). |
| `ucm_admin` | Content manager plus deployment operator, plus `ucm_run_discovery` and the `ucm_admin` capability. The capability gates macro creation and removal (D-092). Audit verification (`POST audit/verify`) accepts `ucm_admin` or `ucm_manage_content` (`api/routes_content.py`). |
| `ucm_scheduler` | Not a UI role: the rights a deployed saved search runs with. Assign it to one dedicated account and set `[deployment] scheduled_owner`. It deliberately does not import `user`: "user" grants `run_collect`, `run_sendalert` and others, and a role cannot disable a capability it imports (D-068). |

`admin` and `sc_admin` get `ucm_manage_content`, `ucm_run_discovery`, `ucm_deploy` and `ucm_admin`. The compliance capability `ucm_assess` and its pages were retired in 0.14.0 (D-086); there is no `ucm_assess` in `authorize.conf` any more.

Defence in depth: collection ACLs plus capability checks in the handlers; a server-side SPL guard before preview or deployment (`spl/parser.py`, section 4); a browser-side copy of its command lists for the interactive search; audit of every governed action in a hash-chained `uc_audit` (`audit.py`, D-075); refusals recorded as `refused.<route>`.

Four-eyes settings in `[deployment]`: `require_approval`, `allow_self_approval`, `enable_second_person`, `override_second_person`, `enable_request_hours`, `override_days`, `override_expiry_action`, `block_enable_states` (see `ucm.conf` and `routes_deployment.py`).

Where the system token is used. D-011 once said exactly two uses (audit append and the GitHub token). D-096 (0.17.1) lists the actual uses: the audit trail, the record store behind most handlers, saved-search and view writes after their capability checks, scheduler and ES/ESCU reads, the macro conflict check across all apps, and the GitHub token. `docs/SECURITY.md` has the same list, and `restmap.conf` says the same.

Macros (D-092). Only a `ucm_admin` holder reaches the macro routes. Creating a macro: preview, then a reviewed confirmation with a digest check, then the record is written first in `uc_macros` as pending, then the definition is written to `configs/conf-macros` with the caller's session, with the ACL owner `nobody`, read `*` and write `admin` and `sc_admin`, then read back. Conflicts are refused, never overwritten. Creates and removals are audited (`macro.created`, `macro.removed`). `[macros] create_enabled` (default `true`) switches creation off; `can_create` is `enabled and is_admin`.

Secrets: the GitHub token is read from `storage/passwords` and is never logged or written to conf or KV.

## 9. The browser side

Pages are Simple XML 1.1 views in `default/data/ui/views/` that load one script each from `appserver/static/` (`ucm_catalogue.js`, `ucm_readiness.js`, `ucm_deployments.js`, `ucm_content_admin.js`, `ucm_coverage.js`, `ucm_inventory.js`, `ucm_usecase.js`, and so on) plus the shared `ucm_common.js` and `ucm.css`. Navigation is `default/data/ui/nav/default.xml`.

Rules, all enforced by tests or CI:

- Build DOM with the helper functions. `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write` and `eval` are forbidden in view scripts (static unit test; the Node fake DOM throws on `innerHTML`).
- No `alert`, `confirm` or `prompt`; use the modal helper (a CI grep step fails on them).
- The browser keeps a copy of the server's SPL command lists. Change the list only in `spl/policy.py`, then run `python3 tools/sync_guard_lists.py`; `test_spl_guard_parity.py` fails when they differ.
- Splunk Web caches static assets by the app build number. After deploying changed JS under an unchanged build number, a browser (and sometimes every member of a cluster) keeps the old file. Open `/en-US/_bump` on each Splunk Web host, or bump the build in `app.conf` (D-089). This produced a false failure during lab testing.
- The Node tests are not browser tests. Splunk Web is checked by hand. Headless Playwright was used on the lab to take the 0.17.1 user-guide screenshots; it is not part of CI. Node tests run in CI since 0.22.7 (#15 closed). Playwright smoke of Splunk Web is not built.

## 10. Configuration

Defaults are in `default/ucm.conf`, documented in `README/ucm.conf.spec` and in the operator guide (section 7). Sections in `default/ucm.conf`: `[provider:fenre]`, `[provider:escu]`, `[provider:sigma]`, `[sync]`, `[import]`, `[controltest]`, `[catalog]`, `[interactive_search]`, `[discovery]`, `[readiness]`, `[validation]`, `[spl]`, `[deployment]`, `[actions]`, `[macros]`, `[audit]`, `[retention]`.

Settings are read from `ucm.conf` (the default file, overridden by `local/`). **The app does not write them**: no route saves `ucm.conf`. The only REST writes to `configs/conf-ucm` are in the live test harness. On a standalone instance, an operator edits `local/ucm.conf` and restarts. On a cluster, change the deployer's `default/ucm.conf` and push the bundle (operator guide §3.7). There is no settings page that saves to the file.

Settings worth knowing:

- `[discovery] populated_check` (default `true`), `populated_max_models` (30), `populated_timeout_seconds` (30): the populated check (D-093).
- `[macros] create_enabled` (default `true`): set `false` to switch off macro creation (D-092).
- `[deployment] scheduled_owner`: the scheduler account name. A saved search cannot be written without it.
- `[controltest] index`: a dedicated index for control tests (section 19).
- `[spl] extra_safe_commands`: read-only commands an administrator trusts for the guard.
- `[actions] enabled` is `true` by default, but the `email_domains` and `webhook_hosts` allowlists are empty, so no alert action can reach a destination until an administrator lists it.

`server.conf` sets `conf_replication_include.ucm = true`, which asks Splunk to replicate changes to `ucm.conf` made through its configuration endpoints in a search head cluster (see section 15). The app itself makes no such change. Never put credentials in conf.

## 11. Set up a development environment

Needed: Python 3.9 and 3.13 (both are tested in CI; the unit suite also needs PyYAML, which Splunk's own Python has: `$SPLUNK_HOME/bin/splunk cmd python3 -m unittest discover -s unit -t .` from `tests/` works where the system Python lacks it), Node.js for the JS tests (they run when `node` is on the PATH, and are skipped otherwise), `git`, and a Splunk Enterprise 10.x instance with KV Store `ready` for live tests (a developer licence is fine; the unit tests need no Splunk at all).

```bash
git clone https://github.com/cagdaskarabag/su_navigator.git
cd su_navigator

# unit tests (also run the JS suites when node is on the PATH)
cd tests && python3 -m unittest discover -s unit -t . && cd ..

# deploy into a local Splunk and restart
SPLUNK_HOME=<path-to-splunk> ./tools/dev_deploy.sh --restart

# live tests: set the URL, user and password through the environment variables
# named in tests/live/test_live_splunk.py; never commit values
export UCM_LIVE_SPLUNK=1 UCM_SPLUNK_URL=https://<splunkd-host>:8089 UCM_SPLUNK_USER=<user>
cd tests && PYTHONPATH=.:live:../tools python3 -m unittest live.test_live_splunk
```

Useful live switches: `UCM_LIVE_REMOTE=1` (reach GitHub through splunkd), `UCM_LIVE_REMOTE_SYNC=1` (real ESCU and Sigma import), `UCM_LIVE_CONF_WRITE=1` (tests that write conf), `UCM_LIVE_DISCOVERY_TIMEOUT` (seconds; discovery with ES can take five minutes), `UCM_LIVE_SCHEDULED_OWNER` (default `ucm_scheduler`), `UCM_LIVE_VERBOSE`. Tests that need one of these skip with the reason printed. The standard end-to-end plan, written as a prompt that an engineer or an AI agent can follow, is `docs/LOCAL_TEST_PROMPT.md`.

KV Store on macOS may hang on `starting` with an OCSP error; the fix is in the operator guide section 9.2.

## 12. Testing

Layers:

1. **Unit tests** (`tests/unit`, 72 files, 1,286 tests at 0.17.2, seconds to run, no Splunk, no network). The KV Store is replaced by an `InMemoryStore` that follows KV Store's rules and refuses the query forms KV Store refuses (section 19). A live parity test (`LiveKVStoreParityTest`) checks that the fake agrees with the real KV Store, so when you add a query operator, add it to both.
2. **JS tests** (`tests/js`, 11 Node suites) with a fake DOM, executed from the unit suite when Node is present.
3. **Readiness regression corpus** (`tests/fixtures/readiness`): synthetic use cases against a synthetic environment with ground truth per requirement. The test fails when counts move from `baseline.json`. Rewrite the baseline with `python3 tests/unit/test_readiness_corpus.py --write` in the same change, and say why in the commit.
4. **Guard tests** that protect the rules in section 2: `test_no_sse.py`, `test_collection_acl.py`, `test_write_paths.py`, `test_spl_guard_parity.py`, `test_release_consistency.py`, `test_notices_inventory.py`, `test_hardening.py` and `test_hardening_0120.py`.
5. **Live suite** (`tests/live/test_live_splunk.py`, 87 tests at 0.17.2 when every optional switch is on, 9 or 3 skipped by design depending on the switches). It writes only test-prefixed documents and cleans up. Tests skip by design when the instance lacks something (ES Content Update, a CIM add-on, a switch). Captain-only tests skip on a non-captain search head cluster member.
6. **Tool-level regression**: `tools/sigma_regression.py` (translator against Sigma's own events) and `tools/controltest_campaign.py`.

On a search head cluster, run the live suite against the captain and then against another member. Captain-only work (discovery, readiness, scheduler jobs) runs once, on the captain.

CI (`.github/workflows/ci.yml`): unit tests on Python 3.9 and 3.13 (PyYAML 6.0.2 is installed for them; `fail-fast` is off; D-109). **Read the CI result after every push**: it was red from 29 Nov to 7 Dec without anyone looking, because the tests passed on machines that have PyYAML. To reproduce a CI failure without PyYAML, put a `yaml.py` that raises `ImportError` first on `PYTHONPATH`; a compile check; a grep that forbids `subprocess`, `os.system`, `pickle` and unverified TLS contexts in `sunavigator/`; the browser-dialog grep; then package build and AppInspect with the cloud tags.

Evidence rule used throughout the project: report the command, the counts and the failing assertion text. Do not call a failure flaky without a reproduction.

## 13. Build, package, release

```bash
./tools/package.sh      # dist/sunavigator-<version>.tar.gz
splunk-appinspect inspect dist/sunavigator-<version>.tar.gz --mode precert
splunk-appinspect inspect dist/sunavigator-<version>.tar.gz --mode precert --included-tags cloud \
    --data-format json --output-file <file.json>
```

Expected: 0 errors and 0 failures (warnings are listed in the release notes). The CLI form that worked in 0.17.1 is `--data-format json --output-file`; `--output-format` is rejected. Install with the Splunk CLI (`splunk install app ...`; Splunk Web upload may time out on large packages).

The version is written by hand in several places and `test_release_consistency.py` fails when they disagree:

- `sunavigator/lib/splunk_ucm/__init__.py` (`__version__`);
- `sunavigator/default/app.conf` (version and build; both are checked);
- `sunavigator/app.manifest`;
- the package name in `README.md` and in `docs/OPERATOR_GUIDE.md`;
- the operator guide heading;
- the README badges (version and unit-test count);
- the latest decision record in `docs/DECISIONS.md`.

Bump all of them in one commit.

Release checklist (maintainer):

1. Unit and JS tests print `OK` and no `FAIL`.
2. Package and AppInspect (plain and cloud tags) show 0 errors and 0 failures.
3. Live suite on a lab; for a cluster-affecting change, also on a search head cluster.
4. Docs: operator guide "what changed", feature status, decision record, changelog, README badges, notices, this handover if the structure changed.
5. Push to `main`. The maintainer creates the tag and the GitHub release. Agents and scripts do not.

## 14. Upgrades and migrations

Migration state lives in `uc_sync_state` under the document `app::state` (`doc_type: app_state`, `state_schema`, `applied[]`, `app_version`, `previous_app_version`, `upgraded_at`, `last_migration`; D-033). Pending migrations run from the worker's maintenance step (`maintenance/migrations.py`). Applied migrations are pinned and never edited; add a new one at the end of the list.

Current migrations include `0007_catalog_element_copies` (0.17.1, N-15). It adds the element copies (`<field>_m`, section 19) to existing catalogue summaries on the first worker run after the upgrade, and the catalogue summary version moves to 8 (`ELEMENT_COPIES_VERSION`). Reindex is optional for the filters and clears the "Reindex needed" hint shown on readiness and catalogue pages (`ucm_common.js`).

Downgrades are not supported (D-033). Splunk drops a KV collection's data when its `collections.conf` stanza disappears, so installing a version older than the one that introduced a collection loses that collection.

Upgrade from 0.7.0 (`splunk_use_case_manager`) is a migration to a different app id. It is documented in the operator guide section 8 ("Upgrade and uninstall"), and the old app can remain installed and listed until it is removed by hand (operator guide section 9.13).

## 15. Deployment topologies and validation scope

What was validated, and where the evidence lives. Read `docs/FEATURE_STATUS.md` for the full matrix; the points that matter for a new developer:

| Platform | Status | Evidence and notes |
| --- | --- | --- |
| Splunk Enterprise 10.2.9, single instance | Validated for 0.11.0; not measured since | Last full live suite at 0.11.0 (78 tests, OK, 2 skipped). The 0.17.x changes were not measured on 10.2.9 (section 18). |
| Splunk Enterprise 10.6.2.5, single instance | Validated for 0.22.10 and 0.17.2 | Full live suite on 0.22.10 (8 Dec 2026): 87 tests, OK, 2 skipped. 0.17.2: 87 tests, OK, 3 skipped (ESCU not installed). Also 0.17.0 and 0.17.1 (section 17). |
| Splunk Enterprise 10.4.3, macOS arm64 | Walkthrough only | Every page by role (user guide, 0.11.0 screenshots). The full live suite was not run on 10.4.x (issue #42); part of it ran on 27 Nov 2026 (D-083). |
| Splunk Enterprise 10.6.2.5, search head cluster with a deployer | Validated for 0.16.1 only; not re-run on 0.17.x | Three search heads, a deployer, a three-peer indexer cluster (replication factor 3, search factor 2), ES 8.8.0 and ESCU 6.11.1; D-089, issue #2. Evidence collected on 29 Nov 2026 (the owner's record; the 0.16.1 release commit is timestamped 30 Nov 2026 UTC). The lab was decommissioned; nothing in the repository depends on it. The cluster was not available for re-testing 0.17.x. |
| Enterprise Security 8.8.0 with ESCU 6.11.1 | Validated for the read-only hand-off on the cluster above | D-067 and D-089; issue #4 is "not built" (no findings or risk output mode). |
| Splunk Cloud | Not validated, not planned | D-078; issue #3. The package passes AppInspect with the cloud tags; runtime on a Cloud stack is unvalidated. |
| LDAP or SAML sign-in | Verified on a standalone instance only | `docs/AUTH_VERIFICATION.md` (D-094). Cluster replication of IdP settings, signed requests, HTTPS and other identity providers are not verified. |

How to install on a cluster (operator guide section 3.7): unpack the package into `etc/shcluster/apps/sunavigator` on the deployer, with no `local/` folder and no secrets; push the bundle with `splunk apply shcluster-bundle`; run a rolling restart from the captain after the first install; check `splunk show kvstore-status` on every member and wait until each reports `ready`; create the scheduler account and set `[deployment] scheduled_owner` (operator guide section 3.5a). The app is not needed on the indexers. Any index a test needs must exist on the peers.

Cluster behaviour: the worker acts only on the captain; KV Store content replicates; a `ucm.conf` change reaches every member only after a rolling restart or `whitelist-reload`, as measured in D-089 (operator guide §3.7); REST-created objects such as users and test fixtures may exist on one member only.

Splunk Cloud, ES 8 output modes and more compliance frameworks are not planned (D-078). Do not start them without a decision record.

## 16. Documentation and decision conventions

Document map:

| File | What it is | Update when |
| --- | --- | --- |
| `README.md` | Public front page, install, support statement. | Any user-visible change, version, support matrix. |
| `CHANGELOG.md` | Release history with decision references. | Every release. |
| `docs/USER_GUIDE.md` | Page-by-page use by role, with pictures (`docs/images/ui/` rendered by `tools/render_screenshots.py`; older live ones in `docs/images/user-guide/`). Also in the app. | A page changes: re-render the pictures, then `python3 tools/build_guide.py`. |
| `docs/OPERATOR_GUIDE.md` | Installation, configuration, roles, clusters, upgrade, troubleshooting, "what changed" per release, known limitations (section 12). | Every release. |
| `docs/ARCHITECTURE.md` | Components, flows, canonical model, KV schema, REST table. | Any collection, route or flow change. |
| `docs/SECURITY.md` | Trust boundaries, roles, per-release hardening notes. | Anything touching trust, roles, guards. |
| `docs/DECISIONS.md` | Architecture decision records, D-001 to D-112. The authority. | Any decision, including reversals. |
| `docs/DOCUMENTATION_STATUS.md` | Every Markdown file: current, historical or generated, when it was last checked, and who updates it. | A document is added, removed or changes status. |
| `docs/FEATURE_STATUS.md` | What works, what does not, per feature, with the validation platform. | Every release. |
| `docs/ISSUES_PENDING.md` | Issue-by-issue status, draft issues N-xx, closing comments. | Issues change. |
| `docs/AUTH_VERIFICATION.md` | LDAP and SAML verification scope, runbooks and checklist (D-094). | Sign-in verification changes. |
| `docs/ROADMAP.md`, `STRATEGY_ROADMAP.md`, `IMPLEMENTATION_PLAN.md`, `FINAL_REPORT.md` | Plans and history. | Direction changes; reports are snapshots. |
| `docs/PROJECT_DISCOVERY.md`, `ESCU_REMOTE_ROADMAP.md`, `SIGMA_INVESTIGATION.md`, `LEGAL_COMPLIANCE_ANALYSIS.md`, `IN_APP_HELP_PLAN.md` | Investigations, licence analysis and plans behind decisions. | When decisions they support change. |
| `docs/LOCAL_TEST_PROMPT.md` | The full test procedure as an executable prompt. | The test plan changes. |
| `docs/upstream/` | Findings about the Fenre content for its owner. Not sent anywhere automatically. | Findings change. |
| `docs/HANDOVER.md` | This file. | Structure or process changes. |

Decision record format: `## D-0NN Title`, then context, decision, consequences; status Accepted unless stated. Write one whenever you choose between alternatives that a later developer would otherwise reopen, and when you reverse an earlier one (say which). Issues: file bigger work as GitHub issues; `ISSUES_PENDING.md` holds drafts (N-xx) written when the automation could not create issues.

Commits: one logical change per commit, an imperative subject that says what changed (for example `Discovery: list indexes that exist only on the indexer peers`), a body for the reason, and tests in the same commit as the fix.

Branches: the repository has per-work-package and per-sprint branches on origin (`cursor/wp1-…` to `cursor/wp7-…`, `cursor/s7-…` to `cursor/s20-…`, `cursor/sprint-21-…`). They are kept for history. Changes in the 0.16.x and 0.17.x series were pushed to `main`.

Authorship. Much of the code and documentation was written with AI coding agents under the maintainer's direction and rules (sections 2 and 16). The maintainer decides scope and creates the tags. The decision log and the tests are the evidence; the "validated" claims refer to named labs and dates.

## 17. History and current state

Timeline (CHANGELOG.md has the full entries):

| Version | Date | What |
| --- | --- | --- |
| 0.7.0 | 20 Nov 2026 | App id `splunk_use_case_manager`. |
| 0.7.1 | 20 Nov 2026 | Renamed SUNavigator; app id `sunavigator` (D-036). |
| 0.8.0 to 0.9.9 | 24 to 25 Nov 2026 | SPL lint (D-065), scheduler-account principal checks, the ES and ESCU read-only hand-off and populated check (D-067), the scheduler role that cannot write (D-068), the hash-chained audit (D-075). The licence changed to Apache License 2.0 in 0.9.4 (D-071). 0.9.2 is Sprint 13. |
| 0.10.0 to 0.11.1 | 25 to 27 Nov 2026 | Sprint work up to Sprint 21 (0.11.0, D-080): stabilisation, browser guard that fails closed, refusals audited, access gaps and overrides reviewed. |
| 0.12.0 to 0.12.2 | 27 to 28 Nov 2026 | Hardening after external review (D-082, #51); guard for writes in subsearches (D-083); background Reindex and the SSE rule (D-084). |
| 0.13.0 | 28 Nov 2026 | Compliance module off by default; API handlers split by domain (D-085). |
| 0.14.0 | 28 Nov 2026 | Compliance module retired (assessments, CMMC score, POA&M, evidence snapshots; D-086). |
| 0.15.0 | 29 Nov 2026 | Remote ESCU sync from the GitHub release package; Content source drop-down (D-087). |
| 0.16.0 | 29 Nov 2026 | Sigma as a content source with an in-app translator and release packs (D-088). |
| 0.16.1 | 30 Nov 2026 | Search head cluster, indexer peers and ES 8.8 validated; five defects fixed that only the cluster showed (D-089). |
| 0.17.0 | 30 Nov 2026 | Add macro (D-092); SPL guard expands macros before parse (D-091); populated check text and empty-model scoring (D-093); external sign-in explained through the group mapping (D-094). |
| 0.17.1 | 30 Nov 2026 | N-15: KV Store element-match fix (D-095). |
| 0.17.2 | 30 Nov 2026 | An installed data model with no events caps the use case below ready (D-097, supersedes the D-093 scoring statement). Current release. |

Build numbers: `app.conf` is authoritative. Build 29 is correct for 0.14.0, 0.15.0 and 0.16.0: `app.conf` has build 29 at the release commits `c125bb3`, `f6e657d` and `f1914c3`, so the build number was not raised for those three releases. The 0.7.1 to 0.7.3 releases also carry build 1 in `app.conf`. The changelog follows `app.conf`.

Recent changes that a developer will meet:

- **Add macro sharing (0.17.0).** The sharing defaults to global (`macros/service.py`, `sharing` = `global`; the page starts at *global (all apps)* in `ucm_usecase.js`). Global writes `export = system` and is visible to every app; readiness reads it as met. App writes `export = none` (SUNavigator's app only), and readiness reads it as partial (`app_scoped`). The default is a code default: do not change it without a decision record. Recommended for administrators: app-level unless other apps need the macro.
- **Add macro (0.17.0, D-092, issue #10).** A `ucm_admin` user can create a search macro that a use case requires and the instance lacks, after a preview and a digest-checked confirmation. The macro is created in SUNavigator's app only. A same-name macro in any app is a conflict. The "Remove macro" control undoes a create. Only the use-case page has the flow; the readiness page has no Add macro control. Live coverage (`LiveMacroTest`): preview, create and remove; a same-name private macro of another user is a conflict; a macro whose definition has write commands is refused with nothing written; a changed macro is not removed. The `[macros] create_enabled` switch has unit tests only.
- **SPL guard before parse (0.17.0, D-091).** Macros the user can read are expanded, recursively, and the expanded search is checked for write commands and non-read-only subsearch commands before any parse. This closes the D-083 limit: a write hidden in a macro is now refused. Computed macros expand only when their definition is one plain string literal (Splunk's `comment(1)`).
- **Empty data models (0.17.0, D-093, issue #13).** The populated check (`discovery/populated.py`, `tstats` over the last 24 hours) stores `yes`, `no` or `unverified` per data model. `no` (installed, no events) makes the requirement partial with the code `model_empty`. `unverified` changes nothing and is reported with the neutral `model_present` text. Scoring is otherwise unchanged. The field-presence check stays open as issue #31. Measured on the standalone 10.6.2.5 lab (30 Nov 2026): one use case, UC-9.1.1, scored `partially_ready` at 83 with its data model missing and `ready` at 92 after an installed but empty model was discovered and the use case re-assessed. Partial weighs more than not met, so an empty model scores higher than a missing one, and it is still not a populated model. Section 18 records the consequence.
- **External sign-in (0.17.0, D-094).** `readiness/principal.py` reads the owner's `type` (Splunk, LDAP or SAML). For an LDAP or SAML owner the index-access finding says the grant belongs in the group mapping. Verified on a standalone instance only (`docs/AUTH_VERIFICATION.md`).
- **Empty model caps the state (0.17.2, D-097).** While any CIM data model of a use case is installed with `populated: no`, `score()` never returns `ready`: the state is `partially_ready` at most. The requirement keeps status partial (`model_empty`, half credit), so the score is not capped. Missing models stay not met, `unverified` stays neutral, and `populated: yes` is met. The cap is one condition in `readiness/scoring.py` (`empty_model_caps`); the engine is `ucm.readiness/7`, so stored assessments recompute once on upgrade. The regression corpus has no data-model requirement and is unchanged.
- **N-15 (0.17.1, D-095): KV Store element matches.** On the standalone 10.6.2.5 instance, KV Store compares an array of strings as one whole value. Filters on a single domain, MITRE id, sourcetype, regulation, quality flag, analytic story or data source returned nothing or the wrong records, and so did the readiness quality-flag filter. The fix is described in section 19.

N-15 result. The five tests (`LiveKVStoreParityTest.test_operators_match_in_memory_semantics`, `LiveApiTest.test_facets_match_filters`, `LiveApiTest.test_offline_import_and_read_paths`, `LiveProviderNavigationTest.test_twin_links_both_ways_with_and_without_the_twin`, `LiveProviderNavigationTest.test_wave_story_and_data_source_facets_equal_filter_totals`) were measured on the standalone 10.6.2.5 instance on 30 Nov 2026.

| Run | Build | Tests run | Result |
| --- | --- | --- | --- |
| N-15 five-test selection | 0.16.1 (`7fda31c`) | 5 | 5 failed (all five N-15 tests) |
| Full live suite, GitHub off | 0.17.0 (`201ec8c`) | 86 | 6 failed (the five N-15 tests and `test_availability_filter_matches_readiness_counts`), 9 skipped |
| Full live suite, GitHub on | 0.17.0 (`201ec8c`) | 86 | 5 failed (the five N-15 tests), 3 skipped |
| Full live suite, GitHub off | 0.17.1 | 87 | OK, 9 skipped |
| Full live suite, GitHub on | 0.17.1 | 87 | OK, 3 skipped |
| Full live suite, GitHub on, before the change (0.17.1 export, same lab) | 0.17.1 | 87 | OK, 3 skipped |
| Full live suite, GitHub on, after the change | 0.17.2 | 87 | OK, 3 skipped |

The availability test failed once on the 0.17.0 run, passed on three isolated repeats and in the 0.17.1 runs. It is not reproduced and not attributed (section 18). Unit suite on 0.17.1: 1,278 tests, OK. Unit suite on 0.17.2: 1,286 tests, OK. The 3 skips are the ESCU tests (DA-ESS-ContentUpdate is not installed on the throwaway lab). The lab for 0.17.2 had the `ucm_scheduler` account and `[deployment] scheduled_owner` set; a first baseline without them gave 3 failures and 1 error, all `scheduled_owner is not set` (a lab setup gap, not a product failure; the run log is not kept in the repository).

Authoritative lists of what is open: section 18.

## 18. Open work and what to do next

Authoritative lists: `docs/ISSUES_PENDING.md`, `docs/ROADMAP.md`, `docs/FEATURE_STATUS.md` (known limitations). Open items, as of 0.22.10:

0. **Two KV array behaviours (D-107).** `tests/kv_profiles.py` names them (`whole_value`, `element_match`). Run the whole unit suite on the second with `UCM_TEST_KV=element_match` (only the tables of the first are skipped). `LiveKVStoreParityTest` prints which one an instance shows; a third behaviour fails it.
1. **Element-match behaviour not measured** on Splunk 10.2.9, on a search head cluster, or on other Splunk versions. Measure it before claiming the N-15 fix there. The unit tests pin the measured standalone 10.6.2.5 truth table.
2. **Search head cluster re-run.** Re-validate on a cluster after any change that touches captain gating or KV replication. The cluster used for 0.16.1 is decommissioned.
3. **Availability test (`test_availability_filter_matches_readiness_counts`).** It failed again on 0.22.0 on a lab with 20317 catalogue rows (`2762 != 2789 : partially_ready`, summary larger, as in the 0.17.0 failure). A mechanism was found and fixed in 0.22.1 (D-107: withdrawn use cases left their readiness row). The 0.22.1 live run removed 0 rows with migration 0008 and showed `ready` 1427 against 1423 once, with 0 orphan rows: the mechanism was not confirmed as the cause of the 27 rows, and the remaining difference is probably a worker write during the suite (not proved). 0.22.2 compares only a stable snapshot (D-108); rerun it on the lab. History: not reproduced in 10 isolated runs on 0.17.1 (30 Nov 2026, standalone 10.6.2.5). One failure on the 0.17.0 GitHub-off full run (`5 != 6 : partially_ready`) is not explained. Recorded under N-15 in `docs/ISSUES_PENDING.md`. Reopen if it recurs.
4. **System token and D-011.** Recorded as D-096 (0.17.1): the uses are listed, and `restmap.conf` and `docs/SECURITY.md` match them. The code is unchanged, so the token is still used for more than D-011 says. Narrowing the uses would be a separate decision.
5. **Field-presence check (#31)** built in 0.22.9 (D-117): live CIM field list including calculation outputs; missing SPL fields are listed and stay met. Tagging is not checked. Stale summaries need a last-complete stamp this lab does not send.
6. **Sigma attribution question for counsel**: `docs/LEGAL_COMPLIANCE_ANALYSIS.md` section 6.
7. **LDAP and SAML** on a cluster: replication of IdP settings and certificates, signed AuthnRequests, HTTPS and other identity providers (`docs/AUTH_VERIFICATION.md` section 2).
8. **Scale and usability items**: counts above the KV row bound (#24 in GitHub, N-08 in `ISSUES_PENDING.md`); in-app help (`docs/IN_APP_HELP_PLAN.md`). Role-aware buttons shipped in 0.22.0 (#36, closed). Confirmation before deleting a local mapping shipped in 0.22.6 (#39, closed). Fixture import on Content Administration shipped in 0.22.7 (#40, closed).
9. **A human security review** (#32) of the paths listed on the issue and in `docs/ISSUES_PENDING.md` (0.22.10 current-code list). Do not describe the app as reviewed.
10. **Playwright smoke of Splunk Web** is not built. Node tests of the browser modules run in CI (0.22.7, #15 closed).
11. **Leader gate fails open on a degraded search head cluster (N-16, accepted, not fixed, D-110).** Fail-closed policy, acceptance tests and the cluster checks needed are in N-16. Validated: normal captain election and a planned captain transfer (0.16.1, D-089). Not validated: any degraded state.
12. **Custom use case deploy (N-17 / D-113).** Built in 0.22.5. Same draft / approve / deploy-disabled / enable path as provider content. Live on 10.6.2.5 (7 Dec 2026): `POST custom/save` then `POST deployment/draft` 200; record retired. Approve / enable of a custom search was not run.
13. **Adoption D6–D8.** Parked until Recommended next (D-111) is used: first-run path, coverage view, environment-aware ranking.

Phase 0 is closed (D-110). N-18 is a known limit (`ucm_admin` without Splunk `admin` cannot write `ucm.conf`).

Explicitly not planned unless there is demand: Splunk Cloud (#3, D-078), an ES 8 findings or risk output mode (#4), more compliance frameworks, AI-generated SPL, CMMC conditional status. Do not start these without a decision record.

Known limits you will meet quickly (full list: operator guide section 12): total counts are bounded by the KV row limit (`total_capped` in `catalog/query.py`, with `max_rows_per_query` as the bound); derived requirements are lexical hypotheses, not evidence; discovery results are a snapshot of the last run; run status and some inventory need `_internal` read access.

## 19. Gotchas

New routes need three things at once (each has a test that fails without it): a `[expose:...]` pattern in `default/web.conf` (a pattern `ucm/x/*` matches one more segment only), an entry in `refusals.GOVERNED_PREFIXES` when it writes, and, for a read that needs a capability, an entry in `RESTRICTED_GETS` in `tests/unit/test_hardening.py`.

KV Store (measured on standalone Splunk Enterprise 10.6.2.5, 30 Nov 2026):

- **Keys with `$` or `.` are rejected** with HTTP 400 ("Document may not contain '$' or '.' in keys"; D-016). Every Fenre record has a top-level `$schema`, so whole records are stored as JSON text in `raw_json` (`storage/repositories.py` reads it back).
- **Field names cannot contain a dot.** Objective results are stored as lists for this reason (D-077).
- **An array of strings is compared as a whole value.** `$in`, `$regex`, `$gt` and `$ne` do not look inside an array, so `{"domain": "x"}` misses a record whose `domain` is `["x", "y"]`. This is N-15 (D-095).
- **Element copies.** Each array the catalogue filters on is also stored as a list of objects, `<field>_m = [{"v": value}]`, and queried as `<field>_m.v` (`storage/elements.py`). A dotted path into an array of objects matches element by element. Summaries are version 8 and migration `0007_catalog_element_copies` adds the copies.
- **Refused query forms** (HTTP 400 on standalone 10.6.2.5, 30 Nov 2026): `$elemMatch`, `$all`, `$size`, `$exists`, `$nin`, a list argument to `$in`, and dict equality. `$nor` and `$nin` were also invalid on 10.2.9 (D-066). Write an exclusion as a conjunction of `$ne`. `storage/kvstore.py` `check_query` refuses these forms in the in-memory store too, before reading documents.
- There is no conditional update. Counts are bounded by `max_rows_per_query`.
- A KV Store that reports `initializing` (HTTP 503) right after a restart is normal for a while; wait and retry the live suite.

SPL guard and macros:

- **The guard runs before the parser** (`spl/parser.py` `guard()`). A search it refuses is never sent to Splunk's parser; the message says "not sent to Splunk's parser".
- **Macros are expanded before the guard checks them** (`spl/expand.py`): recursion depth 10, 400 expansions, 16 argument variants, 400,000 characters. Exceeding a limit refuses the search. Only a plain string literal can be a computed macro's definition (`comment(1)`).
- **A same-name macro in any app blocks a create.** The conflict check reads all apps with the system token (section 8), so a private macro elsewhere also blocks it.

Other behaviour:

- Splunk Web caches static assets by app build (section 9). `/en-US/_bump` after a JS change, or bump the build.
- Modular-input discovery does not follow symlinked app directories; copy, do not link.
- Splunk roles inherit the capabilities they import and cannot remove them. `ucm_scheduler` must not import `user` (D-068).
- Truncated search results: an absence in a truncated result means unknown, never absent (D-037). Keep that discipline in any new evidence producer.
- The Windows add-on (`Splunk_TA_windows`) rewrites `sourcetype=WinEventLog:Security` to `WinEventLog` at index time (confirmed on 10.4.3; D-083). A control test or a Sigma sample must look like what the add-ons index. The Sigma regression tool sends events the way the add-ons index them.
- On a cluster, REST-created objects (apps, users, test fixtures) may exist on one member only; write tests accordingly.
- A control-test index that is also a default search index is refused (`test_index_is_default`). Set `[controltest] index` to a dedicated index.
- The ESCU `DA-ESS-ContentUpdate` package and the `splunk/security_content` release differ in what they carry. The offline bundle builder reads one pinned checkout.
- Generated documents quote versions, test counts and screenshots. `test_release_consistency.py` catches some, not all. After a release, search the docs for the previous version string.

## 20. Review findings and their status

Status at 0.17.2 (30 Nov 2026) of the findings from the independent review of the code and of the documentation. A documentation-only change does not bump the version, the build number or the tag: the release is still 0.17.2 (build 33), and no tag exists for it.

| Finding | Status | Where |
|---|---|---|
| The background-job leader gate fails open on a degraded search head cluster | **Open, accepted for the beta, not fixed.** Normal captain election and a planned captain transfer were validated on 0.16.1 (D-089). Degraded states (503, timeout, unknown captain) were not validated, and the fix is not built. | N-16 in `docs/ISSUES_PENDING.md`; `docs/SECURITY.md` (current status); `docs/OPERATOR_GUIDE.md` section 12; `CHANGELOG.md` (known issues) |
| Human security review of the security paths | **Open.** Not done. The 0.11.0 checklist is on the issue; 0.22.10 names the paths added since then. Do not describe the application as reviewed. Refusal-audit limits (#46) are accepted (D-115) and do not close this. | [#32](https://github.com/cagdaskarabag/su_navigator/issues/32) |
| Legal and commercial questions: Splunk General Terms, ownership and employment of the code, the Sigma attribution reading, the SSE question | **Open.** No legal conclusion is drawn in the repository. The ESCU notice gap (L2a) was closed in 0.12.2. | `docs/LEGAL_COMPLIANCE_ANALYSIS.md` sections 5 and 6 |
| The validation claims did not agree across documents (which Splunk version and which topology each feature was checked on) | **Done.** One matrix in `docs/FEATURE_STATUS.md`; the other documents use the same statements. Not validated: Splunk Cloud, the cluster on 0.17.x, ES output mode. | `docs/FEATURE_STATUS.md` (validation matrix) |
| Stale documentation: old versions and counts, issue states that differed from GitHub, broken links, historical records without a status note | **Done in this change.** Historical records keep their text and get a dated status note; the state of each issue follows GitHub. | `docs/DOCUMENTATION_STATUS.md` |
| The Add macro sharing default is global | **Documented, not changed.** Global exports the macro to every app; an administrator should choose app-level unless global reuse is intended. A change of default is a code change and needs a decision record. | `docs/OPERATOR_GUIDE.md`, `docs/USER_GUIDE.md` (Add macro) |
| Element-match behaviour (N-15) on other Splunk versions and on a cluster | **Open.** Measured on the 10.6.2.5 standalone instance only (D-095). | section 18, item 1 |

Proposals that need a code change or a lab, not made in this change: the fail-closed leader policy and its tests (N-16); the macro default (a decision for the owner); a test of unplanned captain loss on a cluster; recording the Splunk version in the Sigma regression run.

## 21. People, licences, upstream projects

- Maintainer and repository owner: GitHub user `cagdaskarabag`, repository `su_navigator`. Issues are on GitHub (issue templates in `.github/ISSUE_TEMPLATE`). Security reports go through GitHub's private report, not a public issue (`.github/SECURITY.md`).
- Licence: Apache License 2.0 (`LICENSE`, `NOTICE`; D-071). Keep notices in sync with what ships (`THIRD_PARTY_NOTICES.md`; `tests/unit/test_notices_inventory.py`).
- Upstream content and their licences: Fenre catalogue (MIT; the use-case JSON schema is shipped verbatim from the pinned commit, D-012); Splunk ESCU and `splunk/security_content` (Apache-2.0; the app downloads ESCU content when asked and does not ship it); SigmaHQ rules (Detection Rule License 1.1; the app fetches release packs and keeps author, licence and link with every translated search); MITRE ATT&CK (bundled matrices under MITRE's terms); NIST catalogues (see `THIRD_PARTY_NOTICES.md`). The legal reasoning is in `docs/LEGAL_COMPLIANCE_ANALYSIS.md`.
- Trademark: SUNavigator is an independent project, not made, sponsored or endorsed by Splunk. Keep the trademark notice in the README.
- Findings about the Fenre content are documented in this repository (`docs/upstream/`, N-04 in `ISSUES_PENDING.md`). They are not sent to the content owner (#20 closed as not planned, D-072).

## 22. First-week checklist

Day 1: read sections 1 to 5 here, the README, and `docs/ARCHITECTURE.md`. Clone, run the unit tests on both Python versions.

Day 2: install a local Splunk, `dev_deploy.sh --restart`, open the app, run the Administration checks, sync one ESCU or Fenre category, run discovery, open Readiness and a use-case page. Skim `docs/USER_GUIDE.md` for the screens.

Day 3: read `docs/SECURITY.md` and sections 2, 8 and 9 here; trace one write route end to end (for example `POST ucm/deployment/draft`: route table → handler → `DeploymentService` → repositories → audit) with the tests open.

Day 4: run the live suite; read `docs/LOCAL_TEST_PROMPT.md`; read the decision records D-003, D-005, D-011, D-020, D-051, D-063, D-065, D-075, D-080, D-089, D-091, D-092, D-093, D-094 and D-095.

Day 5: pick a small open item from section 18, write the failing test first, fix it, and commit with the test in the same commit.

## 23. Glossary

- **UCM**: the old name of the app; still the prefix of code, REST and collections.
- **Use case**: one detection or monitoring item in a catalogue, stored in the canonical model.
- **Provider**: a content source (`fenre`, `escu`, `sigma`).
- **Canonical model**: `ucm.usecase/1`, the internal schema every provider maps to.
- **Readiness**: the state and 0 to 100 score from comparing a use case's requirements with the discovered environment; a critical requirement that is not met vetoes the score.
- **Populated check**: whether an installed CIM data model has events in the last 24 hours (`yes`, `no`, `unverified`; D-093).
- **Element copy** (`<field>_m`): a list-of-objects copy of an array field, queried as `<field>_m.v` (N-15, D-095).
- **Macro (search macro)**: a named search fragment used by SPL; SUNavigator can create one for a missing requirement (D-092).
- **Scheduler owner**: the dedicated account (role `ucm_scheduler`) that owns every deployed saved search.
- **Captain**: the leader of a search head cluster; the only member that runs the worker's jobs.
- **Deployer**: the Splunk instance that pushes apps to search head cluster members.
- **Four-eyes**: the maker-checker rule that the submitter of a deployment cannot approve it.
- **Drift**: a deployed saved search that differs from its frozen revision.
- **Control test**: replaying sample events through a deployed search in a test index to check that it fires.
- **SSE**: Splunk Security Essentials. Out of bounds for this project.
- **ESCU**: Enterprise Security Content Update, Splunk's detection content.
- **D-nnn**: a decision record in `docs/DECISIONS.md`. **N-nn**: a drafted issue in `docs/ISSUES_PENDING.md`.
