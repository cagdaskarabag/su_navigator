# Decision Log

Each entry: context → decision → consequences. Status is `Accepted` unless noted.
Decisions D-001..D-005 restate the non-negotiable product decisions; the rest were
made during implementation.

## D-001 Modular monolith, single Splunk app
One installable app `sunavigator`. Internal Python package
`splunk_ucm` (in `lib/`) with service modules behind explicit interfaces.

## D-002 Provider-independent canonical model
Upstream JSON is never the internal schema. Providers return `ProviderRecord`
(raw bytes/obj + provenance); a provider-specific normalizer produces the
canonical `UseCase`. See `docs/ARCHITECTURE.md` §4.

## D-003 Evidence-based readiness, guided disabled-first deployment
Unchanged from product requirements. Not implemented in WP1.

## D-004 KV Store for operational state; no filesystem caches
Filesystem caches do not replicate across SHC members (R7). All content, state,
sync history and audit live in KV Store collections owned by this app.

## D-005 Stdlib-only Python, compatible with 3.9–3.13
Splunk 10.2 bundles 3.9 and 3.13; 9.x bundles 3.7/3.9. Cloud vetting and
AppInspect discourage compiled dependencies. All runtime code uses the standard
library plus Splunk-provided modules. Conf files declare
`python.required = 3.9, 3.13` (10.x) and `python.version = python3` (9.x fallback).
*Python 3.7 (Splunk ≤ 9.1) is out of scope.*

## D-006 Fenre transport: git sidecars at a pinned commit
**Context.** Pages serves only manifests/thin indexes; full detail exists in
`content/**/UC-*.json` (source of truth per upstream ADR-0007) and in unversioned
abbreviated helpers (`/api/cat-N.json`) that upstream says not to build on.
**Decision.** Resolve the configured ref (branch, tag, or SHA) to a commit SHA,
walk `content/` via the git trees API, download sidecars from
`raw.githubusercontent.com` at that commit, and verify each file's git blob SHA.
**Consequences.** Exact incremental sync by tree/blob SHA; reproducible pins;
integrity check without signatures. Depends on a layout outside the `/api/v1`
contract (risk R1) — paths are configuration.

## D-007 Validate against the schema of the same commit; tolerant consumer
Validation uses `schemas/uc.schema.json` fetched at the pinned commit (bundled
1.11.0 copy is the fallback, offline). Findings are classified:
* **error** — record rejected: not an object, missing/invalid `id`/`title`,
  wrong type on a field the normalizer consumes, oversize record or SPL, NUL
  bytes in SPL, duplicate id, id not matching its file name.
* **warning** — record accepted: unknown properties (upstream additive changes),
  enum values not in the schema (upstream tolerant-consumer rule), other schema
  keyword violations on fields not consumed, and non-http(s) reference URLs
  (88 upstream records use repository-relative links; they are never rendered
  as links, see D-018).
A schema `version` major change blocks sync for that provider until an
administrator confirms (prevents silent mis-normalization).

## D-008 Store the raw record once; canonical summary for search
`uc_content` holds the verbatim upstream record + provenance; the canonical
detail is produced by the versioned normalizer on read. `uc_catalog` holds a
compact canonical summary with all filterable fields. Avoids duplicating ~200 MB
of text and allows re-normalisation after normalizer upgrades without refetching.

## D-009 Category-level, last-known-good sync
A category is fetched, validated and staged completely before any write. A
fetch or validation failure leaves the previous content of that category
untouched; the job ends `partial`/`failed`; provider state (`last_good_ref`)
only advances when all requested categories succeed.
*Correction (T-09).* The write phase is not atomic: KV Store has no
transactions, and `batch_save` writes in chunks. Content is written before the
catalogue, and the category's `tree_sha` only advances after a successful
write. If a write fails part-way, the category is marked failed and some
records may already carry new content; the catalogue still holds the old blob
SHAs for the rest, so the next sync fetches and rewrites them. Tested with
writes interrupted in either collection (`test_interrupted_write_self_heals_on_next_sync`). Records that disappear upstream are marked
`withdrawn`, never deleted (local state may reference them).

## D-010 Sync runs in a background worker, not in REST requests
REST requests create a sync *job* in `uc_sync_state`; a modular input
(`ucm_sync_worker`) claims and executes queued jobs and scheduled syncs. Keeps
REST latency bounded and works for long category imports. Offline bundle
imports of modest size run inline (they need no network).

## D-011 REST handlers use the caller's session; system token only for audit and secrets
*Amended during WP1. Amended again by D-096 (0.17.1): the system token has more uses than this text lists; D-096 has the list.*
Persistent REST handler with `passSystemAuth = true`.
Catalogue, content, sync-state and configuration access use the caller's token,
so Splunk enforces collection ACLs (`metadata/default.meta`) and app
capabilities. The system token is used for exactly two things: appending to
`uc_audit` (which ordinary roles cannot write, so users cannot forge or erase
audit entries) and reading the GitHub token from `storage/passwords`. The
background worker runs with the modular-input session key and only executes
jobs whose requester was authorised at enqueue time; the requester is recorded
in the audit log.

## D-012 UI: Simple XML 1.1 + small JS modules
Native Simple XML for count/overview panels (KV lookups via `inputlookup`).
The catalogue/detail view uses one Simple XML dashboard with an HTML panel and
app JS modules calling the app REST API with server-side paging and filtering.
No custom frontend framework or build toolchain in the MVP. Revisit (React via
`@splunk/react-ui`) if the deployment workflow UI outgrows this.

## D-013 Requirements derived from SPL are low/medium confidence
Static analysis extracts `index=`, `sourcetype=`, `datamodel=`, macros
(`` `name` ``), lookups and `inputlookup`. Exact literal values → `medium`;
wildcards/macros → `low`; provider-structured fields (`requiredFields`,
`cimModels`, `splunkbaseApps`) → `high` provenance. Readiness (WP3) must not
treat derived requirements as proof.

## D-014 Monitoring-domain mapping is data, not code
Fenre categories map to canonical domains via a JSON resource
(`fenre/domain_map.json`), overridable per deployment later (WP2 registry).
`splunkPillar=Security` and `securityDomain` add `security`.

## D-015 Modular input spec must declare at least one setting
**Context.** With a spec stanza containing only comments, splunkd 10.2.9 never
registered the `ucm_sync_worker` scheme (no log line, `print-modinput-config`
reported "not initialized"); queued jobs never ran. Moving the app from a
symlink to a real directory did not help.
**Decision.** `README/inputs.conf.spec` declares a real optional setting
(`max_jobs_per_run`, 1..10, default 1), python settings sit on the scheme
stanza `[ucm_sync_worker]`, and the scheme uses `use_single_instance = false`
(one short-lived process per interval). These three changes were made together,
so which one was required is not isolated; the spec setting matches the
pattern of every working Splunk-shipped modular input. Verified live: splunkd logs "Found
external scheme definition ... parameters=max_jobs_per_run" and runs the worker
with python3.13. A KV Store `503` (not ready during startup) ends the run
quietly; the next interval retries.

## D-016 Raw provider records stored as JSON text
**Context.** KV Store rejects documents with `$` or `.` in any key (live:
HTTP 400 "Document may not contain '$' or '.' in keys"). Every Fenre record has
a top-level `$schema`, and upstream keys are untrusted anyway.
**Decision.** `uc_content.raw_json` holds the record as canonical JSON text
(`repositories.encode_raw` / `decode_raw`); nothing upstream-controlled becomes
a KV key. The in-memory test store enforces the same rule so unit tests catch
regressions.

## D-017 Regulation ids come from `obligationRef`
**Context.** In upstream 8.28.0, `compliance[].regulation` mixes registry ids
and display names: 114 distinct strings (for example `NIST-800-53` and
`nist-800-53`, `Cyber Essentials` and `uk-cyber-essentials`) where
`obligationRef` (`<id>@<version>#<clause>`, present on every entry) has 81
consistent ids. Some records list the same obligation twice under both names.
**Decision.** The framework id is `regulation:<id from obligationRef>`, with a
slugified `regulation` as fallback; the original label is kept in
`attributes.regulation_label`. Mappings are de-duplicated on
(regulation, clause, version). Normalizer version bumped to `fenre-1.1.0`,
which re-normalizes stored content on the next sync without downloads
(verified live: 140 records re-normalized, 0 fetched).

## D-018 Partial bundles never withdraw records
**Context.** A bundle built for selected records (`--records`) lists only part
of a category; the category-level sync would have marked every other record
`withdrawn`.
**Decision.** The bundle builder sets `"partial": true` when records are
filtered; `ProviderManifest.partial` disables withdrawal. Full-category
bundles and remote sync keep withdrawal semantics.

## D-019 Packaging constraints from AppInspect
`collections.conf` declares multi-valued fields as `string` (AppInspect allows
only `number`, `bool`, `string` and `time`; with `enforceTypes = false` the KV
Store still stores and matches arrays, verified live). `app.conf` has an `[id]`
stanza; `server.conf` replicates `ucm.conf` on search head clusters. The
packaged app contains no process spawning and no unverified-TLS code; the
splunkd HTTP transport for tools and tests lives in `tools/`. AppInspect
4.4.0 (precert, cloud tags): 0 failures, 0 errors.

## D-020 Metadata via management REST, counts via constructed tstats
**Context.** The WP2 spec named `| rest` for indexes/apps/data models and
`tstats` for index/sourcetype counts. `| rest /services/data/indexes` is a
search wrapping the management endpoint.
**Decision.** Index, app and data-model metadata are read with GET
`/services/data/indexes`, `/services/apps/local` and `/services/data/models`
(verified on Splunk 10.2.9). Event counts use a generating `| tstats count
min(_time) as first_time max(_time) as last_time where (index=a OR index=b)
earliest=-7d latest=now by index, sourcetype` over **validated** index names
from that listing, chunked at 40 indexes, with `max_pairs` and a search
timeout. Imported SPL is never interpolated. `index=*` is not used.
Internal indexes are excluded unless `include_internal` is true. Metric
indexes are recorded from REST but not sent to `tstats`.

## D-021 Discovery jobs run in the existing modular input
Discovery jobs (`doc_type=discovery_job`) are queued like content sync jobs
and executed by `ucm_sync_worker` after the worker is idle of content work.
They use the modular-input session (typically admin) so results reflect that
identity's index permissions; the requester is recorded on the job and in
the audit log. On a search head cluster only the captain runs them (same
leader gate as content sync; SHC still unvalidated).

## D-022 Local mappings are never overwritten by discovery
Auto mappings (`auto_exact` / `auto_heuristic`) match discovered values to
catalogue fields and are labelled medium/low confidence. A mapping with
`origin=local` is left untouched. Auto mappings cannot be deleted; create a
local override instead. Presence of a source is inventory evidence, and not a
readiness score (WP3).

## D-023 Discovery records knowledge objects; absence is only proven by complete searches
Readiness needs macros, lookups and eventtypes (derived from SPL) and the
Splunk version. Discovery therefore also lists `/servicesNS/-/-/admin/macros`,
`data/transforms/lookups`, `data/lookup-table-files`, `saved/eventtypes`
(name, app, sharing) and `server/info` version, and stores **all** enabled apps
(not only add-on-like ones) so premium products and add-ons can be matched.
Fix carried in WP3: an index/sourcetype pair is marked `missing` only if its
index was in a `tstats` chunk that succeeded and the result was not
truncated. Before, a failed chunk would have marked healthy sources missing.

## D-024 Readiness scoring and veto
* Statuses: `met` (1.0), `partial` (0.5, e.g. stale data, add-on below
  minimum version, app-scoped macro), `not_met` (0), `unknown` (0, evaluator
  could not decide), `unverified` (type not checkable from inventory: fields,
  event conditions, permissions, SPL validity other than "no SPL") and
  `not_applicable`.
* Weight = level (critical 3, required 2, recommended 1, informational 0) x
  confidence (high 1.0, medium 0.75, low 0.5), so SPL-derived hypotheses count
  less than provider-structured requirements.
* Score = weighted mean over scored requirements; `unverified` and zero-weight
  requirements are excluded and reported (`unverified` count). Coverage =
  share of scored weight with a decided status (not `unknown`).
* **Veto:** any `critical` requirement `not_met` ⇒ `blocked`, whatever the
  score. A `required` requirement `not_met` prevents `ready`.
* States: `blocked`; `insufficient_evidence` (no scored requirement or
  coverage < `min_coverage`); `ready` (score ≥ 90 and no unmet required);
  `partially_ready` (≥ 50); `not_ready`. Thresholds in `ucm.conf [readiness]`.
* "Ready" means inventory evidence only. The UI states this and shows the
  number of unverified requirements; WP4 adds field sampling and SPL checks.
* Data model presence is "met" for `cim_model` (definition installed);
  populated data is not verified. Acceleration is a separate requirement.

## D-025 Assessment execution, freshness and capability
* Full assessment runs as a job (`doc_type=readiness_job`) in
  `ucm_sync_worker` after content sync and discovery are idle. The environment
  is loaded once per job; ~0.5 ms CPU per use case (16k in ~8 s CPU, measured
  in memory); KV Store I/O dominates.
* `auto_assess` (default on) queues a job when discovery or content sync
  completed after the last assessment; a failed job is not retried until new
  discovery or content arrives.
* Single use cases can be assessed synchronously from the detail page.
* Results record `discovery_at`, `source_hash` and `engine_version`; a read
  flags them `stale` (`newer_discovery`, `content_changed`, `engine_upgraded`).
* Running assessments reuses `ucm_run_discovery` (no new capability):
  assessment reads only app-owned data and dispatches no searches.
* Readiness for withdrawn or removed use cases is deleted at the end of a
  full run.

## D-026 SPL is parsed with Splunk's search/parser; dispatch is opt-in
`POST /services/search/parser?parse_only=true` is the syntax authority
(verified on 10.2.9). A leading `index=` is not a command; candidates tried
in order are the original string then `search ` + original, so
`` `comment(...)` | multisearch `` and `index=... | stats` both parse.
Imported SPL is dispatched only by **preview**, and only after:
* the parser accepted it, and
* neither the parser command list nor the static analyser reports
  side-effect commands (`delete`, `outputlookup`, `collect`, `script`, …).
Preview forces `earliest_time`/`latest_time`, a row limit (D-037) and a timeout.
*Amended in 0.7.2:* validation parses (primary and CIM SPL) with
`app=sunavigator` and preview dispatches through
`/servicesNS/nobody/sunavigator/search/jobs`, the namespace deployment parses
in and the saved search runs in. Before, an app-scoped macro failed to parse
in validation yet parsed at deploy (verified on 10.2.9). The search still runs
as the caller. The Search app's `comment(1)` macro is not exported, and 277
upstream primary searches use it, so the app ships the same no-op
`comment(1)` in `default/macros.conf`, not exported.
Event payloads are not stored; only counts, field names and messages.
A runtime error (missing lookup) is recorded on the validation document
(`preview.ok=false`), not raised as a 5xx.

## D-027 Field sampling uses a constructed fieldsummary, not imported SPL
For each required field, the app runs
`| search index=<validated> sourcetype="<validated>" | head N | fieldsummary`
over at most a few active index/sourcetype pairs from discovery. The
imported pipeline is never used for sampling. Presence updates readiness
(`met` / `not_met`); if no active sourcetype exists the field stays
`unverified`. `spl_validity` is injected at assessment time for use cases
that have primary SPL (not stored in the provider record).

**Amendment (T-06).** The sample is
`| search index=… sourcetype="…" | head N | eval sun_sample_marker=1 | fields sun_sample_marker "<f1>" … | fieldsummary`.
- The time window is the `[validation] sample_window_minutes` (default 60)
  that ends at the newest event discovery recorded for the pair, so a
  sourcetype that last sent data hours ago is sampled where its events are.
  A pair without a recorded last event falls back to `[validation] earliest/latest`.
- `fields` restricts the summary to the requested fields (names validated
  against `[\w.\-]{1,100}`), so the result has at most one row per field and
  cannot be truncated by unrelated fields. `fields` hides `_time` from
  `fieldsummary`; the marker field counts the sampled events instead.
- A field is `not_met` (`sampled_absent`) only when at least one pair returned
  a complete sample that held events. A window with no events gives
  `unverified` / `sample_empty`, like `sample_truncated` and `sample_failed`.
Measured on 10.2.9: an idle test sourcetype three hours old reads
`sample_empty` with the old 15-minute window and `present` with the anchored one.

## D-028 Deployed searches are owned by the deploying user
*Superseded by D-051 (0.7.3+): the owner is `[deployment] scheduled_owner`.*
**Context.** Saved searches created through `/servicesNS/nobody/<app>/saved/searches`
are owned by the caller (verified on 10.2.9). Changing the owner to `nobody`
needs `admin_all_objects` ("You do not have permission to change the owner").
A search owned by `nobody` runs as `splunk-system-user`, which would let an
operator schedule a search with more access than they have.
**Decision.** The saved search is written with the operator's session and
stays owned by them (`sharing = app`). `metadata/default.meta [savedsearches]`
gives `ucm_deployment_operator` and `ucm_admin` write access in this app, and
the role gets `schedule_search` (the `user` role on Splunk 10 does not have
it; without it Splunk rejects `alert.*` arguments). The deployment record
shows the observed owner. An admin can reassign ownership in Splunk.
**Consequences.** A search stops (orphaned) if its owner is removed; the
verifier reports the owner so this is visible. Deployment operators can also
edit saved searches of this app directly in Splunk; such edits are reported
as drift.

## D-029 Deployment workflow: four eyes, frozen SPL, disabled first
* One `uc_deployments` document per use case: workflow `state` of the latest
  revision (`draft → pending_approval → approved → deployed`, plus `rejected`,
  `failed`, `retired`) and the observed saved-search status `live`
  (`absent`, `disabled`, `enabled`, `missing`, `unmanaged`) with drift.
* A revision copies the SPL (primary, CIM or a custom edit) and schedule. The
  approved text is what gets deployed; later upstream changes only raise a
  `content_changed` flag.
* Drafts are parsed with `/services/search/parser`; submit, approve and
  deploy refuse unparsable SPL and side-effect commands (D-026). Deploy
  re-parses.
* The submitter cannot approve their own revision unless
  `allow_self_approval = true`; `require_approval = false` auto-approves on
  submit (recorded as `approval: not_required`).
* *Scope (T-09).* Four eyes applies to the app's workflow. The deployed saved
  search is owned by the deploying operator (D-028), who, like any admin, can
  edit it in Splunk directly. The verifier reports such edits as drift; it
  does not prevent them. Restricting saved-search write access is a
  deployment-level control outside the app.
* Every deploy and rollback writes the search **disabled**; enabling is a
  separate action. Enabling while readiness is in `block_enable_states`
  (default `blocked`) needs an override reason of at least 10 characters,
  which is stored in the audit record.
* After every write the saved search is read back and compared (search hash,
  cron, time window, scheduled, disabled, no alert actions). A mismatch marks
  the deployment `failed` and disables the search.
* The app only modifies saved searches whose description carries its marker
  and content id; an existing search with the same name is never overwritten
  (`name_conflict`).
* Alerts add to Triggered Alerts only (`alert.track`); email, webhook or
  script actions are not configured by the app.
* `uc_deployments` is writable only by `admin`/`sc_admin`; the REST handler
  writes it with the system token after the capability check, so analysts and
  operators cannot forge approvals through the KV REST API (verified live).
  KV Store has no compare-and-swap; a `version` counter re-read before each
  write rejects most concurrent edits.
* The worker re-verifies deployed searches every `verify_interval_minutes`
  (default 60) and audits only changes.

## D-030 Framework definitions are versioned files, not upstream feeds
* Frameworks use a compact format `ucm.framework/1`: tactics, techniques
  (with parent for sub-techniques), `revoked` (old id → replacement) and
  `deprecated` ids. `tools/attack_builder.py` reduces a MITRE STIX bundle to
  this format.
* MITRE ATT&CK Enterprise and ICS 20.1 ship in
  `lib/splunk_ucm/frameworks/data/` with MITRE's attribution. No network
  fetch is needed and nothing is fetched at runtime.
* Content managers (`ucm_manage_content`) can import another version as JSON
  (at most 5 MB, strictly validated) and choose which version is active per
  framework. Imported versions live in `uc_frameworks`, written with the
  system token after the capability check; bundled versions cannot be
  overwritten.
* Catalogue mappings are resolved against the chosen version: revoked ids
  count towards their replacement and are listed as remapped; deprecated and
  unknown ids are listed as unresolved, not counted. A sub-technique mapping
  also counts towards its parent, once per use case.
* Regulations and other frameworks have no bundled control catalogue; their
  coverage is computed from the catalogue's own mappings
  (`framework_controls`, summary version 2).

## D-031 Coverage levels and run status
* Each active use case has one level: `catalogue` < `ready` (readiness state
  `ready`) < `deployed` (deployed revision, search disabled) < `enabled` <
  `operational`. A technique or control takes the best level of its use cases.
* `operational` needs scheduler evidence: a constructed search over
  `index=_internal sourcetype=scheduler` for this app's `SUN - *` searches in
  a chosen window (1 h to 7 d), run with the caller's token. An enabled search
  whose last run succeeded is operational; no runs is `no_runs`; failures or
  skips are `unhealthy`.
* Roles that cannot read `_internal` get `available: false` with a reason
  instead of misleading "no runs": when the scheduler search returns nothing,
  a `tstats count` probe over the last hour checks that `_internal` is
  visible (splunkd always writes to it). Verified live with `ucm_viewer` and
  `ucm_deployment_operator`, which do not search `_internal` by default.

## D-032 Generated dashboards come from fixed templates
* Templates (`domain_overview`, `deployed_searches`) render Simple XML in
  code. Parameters are validated against allowlists (the domain list) and
  every value is XML-escaped; imported text appears only as escaped labels and
  saved-search references (`<search ref>`), never as SPL.
* Views are named `ucm_gen_<template>_<domain|all>`, written to this app with
  the system token by users holding `ucm_deploy`, and carry a "Generated by
  SUNavigator" marker. An existing view without the marker is
  never overwritten (`name_conflict`), and only views recorded in
  `uc_dashboards` can be deleted.
* A static `ucm_domain` dashboard covers the common case without generating
  anything; it reads the app's KV Store lookups.

## D-033 Upgrades run as versioned migrations in the worker
* App state lives in `uc_sync_state` under `app::state`
  (`doc_type: app_state`, `state_schema`, `applied[]`, `app_version`,
  `previous_app_version`, `upgraded_at`, `last_migration`,
  `last_migration_at`).
* `maintenance/migrations.py` holds an ordered list of migrations. Each has
  an id, a check and an apply step; ids are never reused or reordered. The
  worker runs pending migrations before any other job, re-checks each one
  (so a fresh install records it as `not_needed`) and audits it
  (`app.migration`).
* `0001_catalog_summary_v2` re-derives catalogue summaries older than
  `SUMMARY_VERSION` from the stored raw records, without network access.
  Verified live: 0.4.0 package → 0.7.0 package upgraded 164 summaries within
  one worker interval, and `local/ucm.conf` was kept.
* Downgrades are not supported. Splunk drops a KV collection's data when its
  `collections.conf` stanza disappears, so installing a version older than
  the one that introduced a collection loses that collection (observed live
  for `uc_deployments` on 0.4.0). Saved searches written by the app survive
  as unmanaged searches and must be removed or re-adopted by hand.

## D-034 Retention is enforced by the worker
* `[retention]`: `audit_days` (default 365, 0 keeps forever), `job_history`
  (finished jobs kept per type, default 50) and `interval_hours` (default 24).
* Purges delete audit records older than the cutoff with one KV delete query,
  and the oldest finished jobs beyond `job_history` per job type. Queued and
  running jobs are never deleted. Each purge that removes something writes a
  `retention.purged` audit record.
* Services still trim job history at write time (sync 200, discovery and
  readiness 50); these act as upper bounds.

## D-035 Leader election and RBAC review
* All background jobs (maintenance, sync, discovery, readiness, deployment
  verification) run only where `_leader()` is not `False`: a standalone
  search head (member/info returns 404, 503 or 400), or the SHC member whose
  label equals the captain's label. When splunkd cannot answer, the result
  is unknown and the worker runs, so a broken probe never stops a single
  instance; on a cluster this can duplicate a run, which every job tolerates
  (idempotent upserts and per-provider job guards). Covered by unit tests
  with simulated member/captain responses; not validated on a real cluster.
* RBAC review: a unit test calls every POST route as a user without app
  capabilities. All return 403 except the caller-scoped ones (selections and
  dashboard preview). Every GET is open to app users except audit and the
  provider manifest. Collections written for other users (`uc_audit`,
  `uc_deployments`, `uc_frameworks`, `uc_dashboards`) are writable only by
  `admin`/`sc_admin` and written by the handler with the system token.

## D-036 Product name SUNavigator; app ID changes in 0.7.1
* The product is named SUNavigator (short for Splunk use case navigator). The
  app ID, folder and package become `sunavigator`. Splunk treats that as a new
  app, so 0.7.1 is not an in-place upgrade of `splunk_use_case_manager`
  (operator guide §8).
* Internal identifiers keep the `ucm` prefix: `ucm.conf`, `/services/ucm`,
  `UCM_*` variables, the `splunk_ucm` package, `ucm_*` views and `uc_*`
  collections. Renaming them would change REST and config contracts without a
  user-visible benefit.
* Deployed saved searches are named `SUN - <id> - <title>`. Generated
  dashboards and managed markers say SUNavigator. The secret realm follows
  `APP_NAME`.

## D-037 Oneshot result contract: exact limit, explicit truncation
*0.7.2. Supersedes the row-count inference in D-023 and D-026.*
* Measured on 10.2.9: `POST search/jobs exec_mode=oneshot` returns `count`
  rows (default **100**) whatever `max_count` says; `max_count` bounds only
  the events an event search retains; nothing above `[restapi] maxresultrows`
  (50000) is returned. Before 0.7.2 the client sent no `count` and inferred
  truncation from `len(rows) >= max_count`, so results were cut at 100 rows
  and reported complete. Discovery then dropped pairs and marked them
  `missing`, and run status and field sampling were capped the same way.
* `SearchClient` sends `count` and `max_count` as limit + 1 (limit clamped
  below `maxresultrows`), returns at most `limit` rows and sets `truncated`
  only when the extra row arrived. No server-side job statistics are needed.
* Consumers: discovery marks nothing missing after a truncated run (D-023);
  run status reports `truncated` and shows searches without a row as
  `unknown`; field sampling reports a field absent only from a complete
  sample. A truncated or failed sample makes the field `unverified`
  (`sample_truncated`, `sample_failed`). The inventory and coverage views
  show the truncation.

## D-038 SPL execution policy: allowlist, indirect execution, acknowledgment
*0.7.2. Extends D-026 and D-028. Operator decision D3 (a).*
* Every command is classified. **Side-effect** (denylist; adds
  `summaryindex`, `dbxoutput`, `runshellscript`, `deletemodel`, `dump`,
  `crawl`, `outputtelemetry` and `fit … into`): preview, submit and deploy
  refuse, as before. **Indirect** (`map`, `savedsearch`, `loadjob`, `rest`,
  `dbxquery`, `dbxlookup`, `savedsearch:` datasets): runs SPL or reaches data
  the search text does not show. **Unknown**: not on the built-in read-only
  allowlist (custom and add-on commands such as MLTK `apply`).
* Indirect and unknown commands ("review commands") refuse preview. Approval
  needs `acknowledge_commands=true`. The acknowledged list and approver are
  stored on the revision and in the audit record. Without approval
  (`require_approval = false`), the submitter acknowledges at submit. Deploy
  re-parses and refuses when the search now has review commands nobody
  acknowledged, for example after a macro changed.
* Commands are taken from the raw SPL (static analysis sees subsearches) and
  from the pipeline Splunk's parser returns, which has macros expanded,
  including macros inside subsearches. Before 0.7.2 only the parser's top-level
  command names were used, so `outputlookup` in a macro inside a subsearch
  passed the gate (verified on 10.2.9).
* Splunk's parser rejects unknown commands, including those in subsearches. So
  when the whole search parses, an unknown name that only static analysis
  reported is kept only if a one-command probe (`| makeresults | <name>`) does
  not say "Unknown search command". This drops tokenisation artefacts such
  as `$tok|s$` and never drops a command Splunk can run.
* `[spl] extra_safe_commands` in ucm.conf adds trusted read-only commands to
  the allowlist; side-effect and indirect names in it are ignored.
* Readiness: a parsed search with review commands is `partial`
  (`review_commands`) for the SPL-validity requirement, like side effects.
* Measured against the upstream catalogue (19,771 searches, static pass): 128
  flagged. Of those, 42 use `rest`, 12 `map`, 6 `dbxquery` and 14 MLTK `apply`;
  24 `collect` and 18 `fit … into` are side effects.
* Scripted and external lookups execute code through `lookup`. They are out
  of scope here; the lookup definition, not the search, is the control point.

## D-039 Evidence and job collections are written with the system token
*0.7.2. Extends the D-028 pattern to readiness, validation, discovery and jobs.*
* Before 0.7.2, `ucm_analyst` (and `ucm_admin`, `ucm_content_manager` for
  jobs) could write `uc_readiness`, `uc_validation`,
  `uc_environment_sources`, `uc_source_mappings` and `uc_sync_state` directly
  through the KV REST API. That let them lift the readiness gate on enable,
  forge validation evidence or inventory, and enqueue jobs with arbitrary
  parameters for the worker, which runs as the system user.
* These collections are now writable only by `admin` / `sc_admin`. The REST
  handler's `Context` gives the sync, discovery, readiness, validation and
  mapping services the system-token store (`records()`). Every handler that
  writes checks the capability first. Searches (parse, preview, field
  sampling) still run with the caller's session, so nobody sees data they
  could not search themselves. Discovery is the exception: the worker runs it
  with the system session, so the inventory is not filtered by the caller's
  index permissions (D-044; corrected in D-062, the earlier text listed
  "discovery dispatch" among the caller-session searches).
* Workers check each queued job's structure before running it (`storage/jobs.py`:
  type, id/key, requester, source, provider, categories, ref, flags, time
  bounds). A malformed job is failed with `invalid_job` and audited.
* `uc_selections` stays user-writable: it is per-user intent, not evidence.
  Provider collections stay writable by content managers (known limitation in
  SECURITY.md). *Superseded by D-062: selections are now written only through
  the REST handler.*

## D-040 Fields the search produces are not raw-data requirements
*0.7.3 (T-05, finding F-02). Normalizer `fenre-1.2.0`.*
* Provider `requiredFields` mix raw fields with fields the search creates
  (`eval age_days=…`, `stats count as failures`, `rename src_ip as src`,
  `rex "(?<user>…)"`, `spath output=…`, `lookup … OUTPUT owner`). Sampling raw
  events for created fields reported them missing; in the readiness corpus
  19 of 74 requirements were false `not_met` for this reason alone.
* The static analyser records, per produced name, the first command that
  creates it and whether the name is read earlier (in an earlier command, or
  in the producing command itself, as in `eval user=lower(user)`). Values after
  `=` in search clauses are literals, not reads.
* A required field that is produced and not read before is kept, as
  `informational`, confidence `medium`, attribute `derived_in_spl: <command>`.
  It is not sampled; readiness reports it `not_applicable` (`derived_in_spl`).
  A field read before it is produced stays `required` / `high`: the raw data
  must carry it.
* Static analysis only. Fields created by macros, `inputlookup`, `extract`,
  `kv`, `foreach` or wildcard renames are not recognised and stay required.
* Migration `0002_normalizer_fenre-1.2.0` re-derives catalogue summaries from
  stored raw records (no network). Readiness always re-normalizes stored raw
  records, so the next readiness run uses the new requirements.
* Corpus delta: false `not_met` from derived fields 19 → 0; ready cases
  falsely not ready 9 → 2 (the two OR / IN sourcetype cases, T-07).

## D-041 Alternative sourcetypes in one search clause are an any-of group
*0.7.3 (T-07, finding F-03). Readiness engine `ucm.readiness/2`.*
* An event has one sourcetype, so several positive sourcetype constraints in
  one search clause (`sourcetype=A OR sourcetype=B`, `sourcetype IN (A, B)`,
  also inside `tstats … where`) can only be alternatives. Clauses in
  subsearches, `join`, `append` and `multisearch` are separate: each of their
  sourcetypes is needed (all-of).
* The normalizer gives each member the attribute `any_of: [A, B]`. If a member
  is also the only sourcetype of another clause, it stays required on its own
  and the other members become `recommended` ("alternative to …").
* Scoring collapses a group to its best member (met > partial > unverified >
  unknown > not_applicable > not_met). The others are marked `collapsed` and
  are left out of the score, counts and gaps. A group with no member present is
  one gap, "any of A, B".
* Static analysis only: groups built by macros, eventtypes or tags are not
  recognised. `NOT sourcetype IN (…)` is not detected as negated (existing
  limitation of the analyser).
* Corpus delta: OR / IN cases falsely not ready 2 → 0; every metric is now 0.
  The none-present OR case scores 50 instead of 33 (still `partially_ready`,
  not ready).

## D-042 Scheduling defaults, schedule window and suppression
*0.7.3+ (T-10, finding F-14).*
* New drafts default to `-20m@m` → `-5m@m` instead of `-15m` → `now`. The
  window matches the default 15-minute cron, is snapped to the minute so runs
  do not overlap or leave gaps, and ends 5 minutes ago so events that arrive
  late are still searched.
* Each revision records `schedule_window` (`auto` or 0–1440 minutes, default
  `[deployment] default_schedule_window = auto`) so a busy scheduler delays the
  search instead of skipping it.
* Alerts (`alert_mode = track`) can set suppression: `suppress_period`
  (`30m`, `1h`, `1d`) and optional `suppress_fields` (up to 10 names).
  Written as `alert.suppress`, `alert.suppress.period`, `alert.suppress.fields`.
  Scheduled reports reject suppression. No suppression writes
  `alert.suppress = 0`.
* Revisions record `spl_time_bounds` when the SPL sets `earliest`/`latest`
  itself; the card warns because that overrides the scheduled range. It is a
  warning, not a block.
* Drift checks the new keys only for revisions that have them. Revisions
  frozen before this change keep Splunk's values and show no new drift.
  Splunk keeps period and fields when suppression is off, so they are compared
  only while suppression is on.

## D-043 Which upstream refs a sync may use
*0.7.3+ (T-12, finding F-13).*
* `[provider:fenre] allowed_refs` (default `main`) lists the branch and tag
  names a sync or manifest request may use; `*` is a wildcard. The configured
  `ref` is always allowed when it is a name, so an empty list means "the
  configured ref only".
* A name outside the list is refused by the REST handler and again by the
  provider, with no network request.
* A 40-character commit is accepted only if `GET compare/<allowed>...<sha>`
  returns `identical` or `behind` for one of the listed names without a
  wildcard, i.e. the commit is an ancestor of that branch or tag. Otherwise it
  is refused before any tree or blob is fetched. Wildcard entries cannot
  vouch for a commit: there is no single ref to compare against.
* Rate limiting during the check is reported as rate limiting, not as an
  unreachable commit. Other compare errors (404, size cap) count as "not
  reachable from this ref".
* The Content admin page posts the commit its manifest resolved, so each
  manual sync costs one compare call. Offline bundles are not affected.
* Verified against GitHub: an old `main` commit and tips of merged branches
  are accepted; the tip of an unmerged (diverged) branch is refused.

## D-044 The environment inventory is shared app metadata
*0.7.3+ (T-13, finding F-14, decision D2 = b).*
* Index and sourcetype names, counts, times, installed apps, data models,
  knowledge objects, source mappings, readiness evidence and validation
  results are readable by every user who can open the app, through the views,
  the REST API and the KV collections. They are not filtered by the caller's
  index permissions: discovery runs as the system user.
* Accepted because the app is installed for the people who plan detection
  coverage, and index names already appear in imported SPL. SECURITY.md lists
  exactly what is visible and how to restrict who can open the app.
* Field sampling no longer keeps example values (it kept up to three per
  field, 80 characters each, in `uc_validation` and copied them into readiness
  evidence). Those were event contents, not metadata, and no view showed them.
  Samples keep presence, counts and the index / sourcetype only. Existing
  documents lose the values the next time a use case is sampled.
* Not chosen: option (a), redacting names for viewers. It would need
  per-caller filtering in inventory, readiness, validation and detail
  responses and tighter collection ACLs.

## D-045 Compliance substance and imported fields on the use-case page
*0.7.3+ (T-14, findings F-22 to F-24). Normalizer `fenre-1.3.0`.*
* Regulation mappings keep, per clause: `control_objective`,
  `evidence_artifact`, `assurance_rationale`, `sme_caveat` (each capped at
  4,000 characters), `requires_sme_review` (booleans only) and `clause_url`
  (absolute http/https only; anything else is dropped).
* New canonical fields: `wave` (`crawl`, `walk`, `run`; other values dropped),
  `control_test` (the five schema keys, strings only), `exclusions`,
  `equipment` (also still in `tags`) and `hardware` (free text, not a tag,
  because upstream writes sentences there).
* Every remaining provider field (for example `evidence`,
  `grandmaExplanation`, `owner`, `cost`) is listed verbatim under
  "Other provider fields", rendered as text only.
* The detail view normalizes from the stored raw record on read, so the new
  fields appear without re-downloading. The normalizer bump runs the existing
  reindex migration for catalogue summaries once (verified on the lab: 122
  summaries moved to `fenre-1.3.0`).
* Upstream measurement (16,726 records): every compliance entry has the
  objective, evidence and rationale; 679 of 3,870 have a `clauseUrl`; 3,256
  carry `requires_sme_review`.

## D-046 Content quality flags
*0.7.3+ (T-15, finding F-25). Normalizer `fenre-1.4.0`, catalogue summary v3.*
* Flags are deterministic and derived from the provider record only:
  `unreviewed` (status missing or `draft`), `reviewer_na` (reviewer "N/A"),
  `ai_reviewed` (reviewer names an AI or agent: ai, llm, gpt, copilot, cursor,
  claude, anthropic, openai, gemini, agent-…, auto-generated/drafted, bot),
  `sme_review_pending` (a regulation mapping with `requires_sme_review`),
  `unbounded_index` (the analyser's existing `index=*` / no-index result),
  `es_required` (Enterprise Security in `premiumApps`, unless its note starts
  with "optional"). They are stored in `uc_catalog.quality_flags`, shown as
  badges and filterable (`GET catalog?quality=<flag>`).
* `duplicate_spl` needs the whole catalogue: summaries store a SHA-256 of the
  whitespace-normalized primary SPL (`spl_hash`), and a post-pass after every
  sync, offline import and reindex flags active records sharing a hash.
  Withdrawn records neither count nor keep the flag.
* Upstream measurement (16,726 records): reviewer N/A 161, AI reviewer 304
  (134 distinct strings; reviewer strings without an AI marker such as
  "documentation-only editorial review …" are not flagged), `index=*` 17,
  Enterprise Security listed 3,085, 756 records in 103 duplicate-SPL groups.
* Verified on the lab with 16 category 22 records imported from a bundle: each
  flag filter returned exactly the expected records.
* Not covered: ES dependencies only visible in SPL (notable or risk indexes)
  and near-duplicate SPL.

## D-047 Catalogue search, review and regulation filters, facets
*0.7.3+ (T-16, findings F-26 and F-27). Catalogue summary v4.*
* Search also matches the first 1,500 characters of the description
  (whitespace collapsed), still as a case-insensitive substring over one
  precomputed field per record. The cap keeps summary documents small; terms
  only later in a long description are not found.
* New filters: review status (`GET catalog?review=<status>`, repeatable) and
  regulation (`GET catalog?regulation=<id>`, matching the `regulation:<id>`
  framework tag). Values must match `^[a-z0-9][a-z0-9._-]{0,79}$`; anything
  else is a 400.
* `GET catalog/facets` returns the review statuses, regulations (with labels)
  and quality flags present in the active catalogue, with counts. It is
  computed in the same post-pass as duplicate SPL (after every sync, offline
  import and reindex) and stored in `uc_sync_state` as `catalog::facets`;
  when the document is missing it is computed on request.
* `[expose:ucm_api_catalog]` in `web.conf` allowed only POST, so the
  catalogue page could not reach `catalog/facets` through Splunk Web. It now
  allows GET and POST, and a unit test checks every REST route against the
  `web.conf` expose patterns.
* Verified on the lab (138 records): 26 regulations offered, FedRAMP 4 use
  cases, FedRAMP + verified 3, `q=pipeline` 7 including description matches.

## D-048 Add-on detection: package ids and a verified Splunkbase list
*0.7.3+ (T-17, finding F-19). Readiness engine `ucm.readiness/3`, catalogue summary v5.*
* Investigation: `/services/apps/local` exposes folder name, label, version
  and `details`. `details` is `https://apps.splunk.com/apps/id/<package id>`,
  built from `[package] id` in `app.conf` (verified on 10.2.9 with a renamed
  probe app). No installed-app field carries the numeric Splunkbase id, so
  the static id map cannot be replaced, only extended.
* Discovery stores the package id (`package_id`) for every app. Readiness,
  the use-case "present in environment" overlay and the inventory coverage
  cards now share one matcher (`discovery/apps.py`): folder name, package id
  or label, then a local `addon` mapping. Evidence rows record `matched_by`.
* `SPLUNKBASE_APPS` grew from 5 to 32 ids. Each entry's package id and title
  were read from `https://splunkbase.splunk.com/api/v1/app/<id>/` and kept
  only when the provider's add-on name agrees with the Splunkbase title.
* Upstream measurement (16,726 records, 2,870 add-on references to 65 ids):
  32 ids (2,705 references) agree with Splunkbase. 26 ids (152 references)
  name a different app, for example 4467 "Splunk Connect for Kubernetes" is
  Docker Simple, 4413 "Splunk SOAR" is Puppet Report Viewer, 5680 "Oracle
  Cloud Infrastructure" is a Windows performance app. 7 ids (13 references)
  do not exist. Those references are matched by name only, so an unrelated
  app is never reported as the required add-on.
* The upstream `data/splunkbase-catalog.json` was not used: it omits archived
  apps (29 of the 65 ids) and lists the ES installer rather than
  `SplunkEnterpriseSecuritySuite`.
* No network access at runtime; the list changes only with an app release.

## D-049 Clause-level compliance view and evidence pack
*0.7.3+ (T-18).*
* Chain: regulation → clause → use case → readiness → deployment. Rows join
  the catalogue (active use cases), the mapping substance normalized from
  the stored raw record (mode, assurance, objective, evidence artifact,
  rationale, clause link, SME flag), `uc_readiness` (state, score, evaluated
  time, staleness by the same rules as the readiness API) and
  `uc_deployments` (state, live status, saved search, deployed revision,
  drift). Provenance comes from the stored record.
* A clause is a gap when its best use-case level is below "data ready".
  The clause list (`frameworks/controls`) and the pack compute gaps from the
  same KV documents; a unit test recomputes them from raw collection queries.
* Determinism: rows are sorted by natural clause order, framework version
  and use-case id; JSON uses sorted keys and fixed separators; CSV uses a
  fixed column list and CRLF line ends. No wall-clock time is included, so
  the same state yields the same bytes and SHA-256 (verified on the lab:
  the downloaded file hashes to the value the page reports).
* Long text is capped at 4,000 characters per cell, the normalizer's own
  cap. CSV cells that a spreadsheet would treat as a formula get a leading
  apostrophe.
* Readable by every app user (D-044): the pack contains catalogue,
  readiness and deployment state that the views already show. It is a read,
  so it is not audited.
* Cost: about 0.45 s in memory for NIST 800-53 upstream (1,194 use cases,
  1,214 rows, 116 clauses, 0.9 MB CSV). Content is read in batches of 200;
  a regulation with more than 5,000 use cases is refused with a hint to
  export per clause.
* Not covered: clauses that no imported use case maps to (no bundled clause
  catalogue), and attestation or sign-off workflow.

## D-050 ATT&CK Navigator layer export
*0.7.3+ (T-24).*
* `GET frameworks/navigator` turns the coverage matrix into a Navigator layer
  (format 4.5, Navigator 5.1.0, `versions.attack` = the major version of the
  selected definition, `enterprise-attack` or `ics-attack`). Only techniques
  with a level are listed, sorted by id; score = level rank (1 = in
  catalogue), colour = the coverage page colour, comment = counts per level.
  Techniques are listed without a tactic, so a technique in several tactics
  is coloured in each.
* "Running successfully" is a level (and legend entry) only when run status
  is requested and available. *Relabelled "Ran without error (not a statement
  about data)" by D-063; the level and its meaning are unchanged.*
* Verified: the lab layer (41 techniques) loads in the public ATT&CK
  Navigator with no console errors and the expected colours.

## D-051 Deployed searches are owned by a dedicated scheduler account
*0.7.3+ (T-20). Supersedes D-028 for writes and ownership.*
* Operator direct edit was possible on the lab: a `ucm_deployment_operator`
  user could edit and delete a search the app had deployed, because the app
  ACL granted that role write access. The roadmap's acceptance was "operator
  direct edit refused".
* Writes now go through the REST handler's system token after its capability
  check (as the worker already did). `metadata/default.meta [savedsearches]`
  no longer grants `ucm_deployment_operator` write, and
  `ucm_deployment_operator` no longer gets `schedule_search`.
* Each write reassigns the owner to `[deployment] scheduled_owner` with
  `POST .../saved/searches/<name>/acl` (`owner`, `sharing=app`). The owner
  must hold `ucm_scheduler` (`importRoles = user`, `schedule_search`).
  Writes are refused until it is set. Drift reports an owner that differs.
* Why a dedicated account and not `nobody`: a search owned by `nobody` runs
  as `splunk-system-user` (D-028), which has far more rights than any
  operator. The scheduler account runs searches with the rights of one
  reviewed role. Alternatives considered: keeping the operator as owner
  (operators could then edit their own searches through the ACL they were
  given, and the system token would still have to create them).
* Verified on the lab (10.2.9): before the change the operator edited and
  deleted an app search (200). After it, edit returned 403 and delete was
  refused for a new search; the owner was changed to the scheduler account
  and the scheduler account can read its own search. The live lifecycle test
  asserts the owner, the 403 on edit, and that delete is not allowed.
* Not covered: an admin can still edit or reassign the searches (admins own
  Splunk), and the scheduler account's index access is whatever its role
  grants. Removing the scheduler account orphans its searches; `verify`
  reports the owner.

## D-052 Deterministic export of deployed revisions
*0.7.3+ (T-25).*
* Output: `savedsearches.conf` text plus a JSON manifest, built from the
  deployed revision of each deployment (approved by a reviewer, deployed at
  least once). Each stanza uses the same settings as the deploy path, with
  `disabled = 1` and the app's managed-search description. Stanzas sort by name;
  no export time is recorded; the same records always give the same bytes
  (unit-tested for order independence and live-state independence; live test
  checks the same bytes on two fetches).
* Why this shape: git-based review and diff without giving the export a second
  deployment path. The user commits the file; the app remains the only writer
  to Splunk. A zip or a Splunk package was not chosen because a zip needs a
  binary transport for one text file and the package would imply an owner the
  file cannot carry.
* `ucm.conf` writer and reader (`splunk_ucm/conf.py`) are stdlib. The writer
  refuses values that would not read back unchanged (a line ending in a
  backslash, a carriage return, leading or trailing whitespace on a line),
  so such use cases are listed as skipped instead of being written wrongly.
  Whitespace per SPL line is normalised; the manifest flags it.
* Audit: each export writes `deployment.export` with the count, skipped list and
  SHA-256 of the file.
* Web exposure: `default/web.conf` exposes `ucm/deployments/export` explicitly
  (the `ucm/deployment/*` pattern does not cover it).

## D-054 Control tests replay Fenre fixtures against the deployed search
*0.7.3+ (T-23).*
* Input: `samples/UC-<id>/positive.log` and `negative.log`, built with
  `tools/ucm_cli.py build-control-fixtures --samples <dir>` (94 use cases in the
  Fenre tree on 2026-11). The bundle (`ucm-control-fixtures/1`) is uploaded with
  `POST ucm/controltest/import` (content-manager capability). It is stored in
  `uc_control_fixtures` (admin write). A re-import replaces the fixtures of that
  provider; the `batch` hash decides what is stale.
* Action: `deployment/controltest` (deploy capability) runs on the **deployed**
  revision, not on the draft. The result is stored on the deployment as
  `control_test` and audited as `deployment.controltest`. It does not change
  workflow state or the saved search.
* Run: each fixture event is sent to `services/receivers/simple` in
  `[controltest] index` (default `ucm_controltest`) with the manifest sourcetype,
  host and a per-run `source` marker. The SPL's index filter is rewritten to
  `index=<test> source="<marker>"`. The positive run needs `expected.min_count`
  rows, the negative run needs none. Events that are not all searchable in time
  make the result inconclusive, not failed.
* Event boundaries: blank-line blocks when the file uses them, otherwise one
  line per event. All 94 samples meet their `min_count` under this rule.
* Time: the sample timestamps are fixed (April 2026). The search's own
  `earliest=`/`latest=` terms are removed from the test copy and the test window
  (`-10y` to `+1d`) is used. The logic is tested, not the production window.
* Refused without a run: searches that cannot be scoped to the test index
  (`tstats`, `datamodel`, `from`, `rest`, `mstats`, `map`, `savedsearch`,
  negated or list index filters, a `source=` filter, no index) and deployed
  searches with side effects. These report `not_runnable`. A search that errors
  on the test index is `inconclusive`.
* Why not HEC or a time-bounded search: the HEC token and port were not usable
  on the lab (HEC on 8088 unreachable; the token was rejected on 8089). The raw
  receiver cannot set event time, so each run is isolated by its marker, not by a
  time window. Events accumulate in the test index; retention is an operator
  setting.
* Lab result (Splunk 10.2.9, 2026-11-24): `fenre:UC-9.1.2` passed (2 rows for
  the positive fixture, the negative fixture is absent). `fenre:UC-1.1.1` failed:
  0 rows for 3 `cpu` events. The SPL filters `cpu=all` and computes
  `cpu_load_percent`, which the sample lines do not contain. The verdict is
  correct for the content as written; the sample and the SPL disagree on the
  data shape.
* Not covered: the verdict does not prove alerting, suppression, or the
  schedule. Only the 2 deployed use cases above were run on the lab; the
  remaining 92 fixtures were imported and not deployed.
* **Amended by D-064 (0.8.8):** a search that errors on the test data is now
  `content_error`, not `inconclusive`; the window is derived from the fixture
  timestamps instead of the fixed `-10y` to `+1d`; `expected.max_count` and
  `expected.fields` are asserted; the index rewrite touches search clauses only;
  `1.1.1` is explained there (its manifest cannot pass even with the add-on).

## D-055 SHC captain detection on Splunk 10.2.9
*0.7.3+ (T-19).*
* Finding: on Splunk 10.2.9, `GET shcluster/member/info` no longer returns a
  `label`. `PlatformProbe.is_shc_captain()` returned `None` on every member, and
  `_leader()` treats `None` as "run". So every member ran the sync, discovery,
  readiness, maintenance and deployment-verify jobs, which are meant for the
  captain only (D-035).
* Fix: the member's name is `server/info` `serverName` when `member/info` has no
  label. SHC members must have unique server names, so the comparison with
  `captain/info` `label` is exact. Old splunkd builds that do return a label
  keep the old path.
* Validation (local three-member SHC, see T-19 below): captain `True`, members
  `False`, `False` after the fix; `None` on all three before it.
* Unknown still runs the job. That is deliberate for standalone instances and
  for splunkd errors, which keeps single instances working.

### T-19 SHC validation on this VM (lab only)
* Topology: three Splunk 10.2.9 copies of the lab install (`/opt/sh1`..`/opt/sh3`,
  ports 8100/8200/8300 web, 8189/8289/8389 management, 9887-9889 replication,
  8491/8591/8691 KV Store), one SHC `shc_sun`, replication factor 3, no deployer.
  The app was copied into each member (identical code, no deployer push).
* Results: the cluster formed with captain `sh1` and KV Store `ready` on all
  three. App REST answered on every member. An offline import on `sh1` was
  visible in the catalogue on `sh2` and `sh3`. A deployment drafted and
  submitted on `sh2`, approved on `sh3` and deployed on `sh2` appeared as a
  disabled saved search owned by `ucm_scheduler` on all three. A control test
  passed on `sh2` and `sh3`.
* Not validated: Splunk Cloud (no environment); a deployer-managed bundle push;
  real indexer peers (the members searched only their own indexes); scheduled
  execution of deployed searches across members; ESCU on the cluster.
* Blocked by the environment: none for the local SHC. The first attempt used the
  lab's default kvstore and appserver ports, which clash on one host; the copies
  use distinct ports.

## D-053 ESCU as an offline-bundle provider
*0.7.3+ (T-22).*
* Source: the Splunk ES Content Update package (`DA-ESS-ContentUpdate`, 6.11.1
  on the lab, 2,230 correlation searches, 16 deprecated). The package is conf
  files only, so the parser is stdlib (`splunk_ucm/conf.py`). No YAML.
* Shape: a `ucm-content-bundle` v1 (`provider = escu`), so the existing import,
  validation, withdrawal and reindex paths handle it. No remote transport: the
  release is fetched by the operator and built with
  `tools/ucm_cli.py build-escu-bundle` (directory or `.tar.gz`, read in memory,
  never extracted, size-capped). Splunkbase downloads need login (404
  anonymously), so the GitHub release asset is the documented source.
* Identity: `content_id = escu:UC-<detection_id>` (UUID). The content id regex
  accepts UUIDs now; the record id pattern for `escu` is a UUID.
* Categories: fixed ids (1 endpoint, 2 network, 3 threat, 4 identity,
  5 access, 6 audit, 7 unassigned) so keys stay stable across releases.
* Requirements: the derivation moved from the Fenre normalizer into
  `content/requirements.py` (no behaviour change; Fenre tests unchanged) so
  both providers use one implementation.
* Discovery: `DA-ESS-ContentUpdate` (Splunkbase 3449, title "Splunk ES Content
  Update") was added to the verified Splunkbase list (D-048).
* Validation: ESCU records go through the same validator (schema subset,
  id pattern, title, SPL size). Full package on the lab: 2,214 records, 0
  invalid, 0 warnings; reimport unchanged.
* Not covered: ESCU's own macro definitions are not imported (the installed
  ESCU app provides them); drilldowns, risk scores and the `fbd` finding-group
  settings are **not imported** (D-062 correction: the bundle keeps severity,
  schedule, detection type, analytic stories, data sources and ATT&CK ids, but
  none of the `action.risk.*` or `action.notable.*` parameters other than the
  security domain and severity); `cis20`, `nist`,
  `cve` and kill-chain phases are kept in `provider_extras`, not mapped to a
  framework (no ATT&CK-style registry for them in the app).

## D-056 Usability: select-all, glossary and static-asset cache busting
*0.8.0.*
* Select all: the Content Administration category list gets a tri-state header
  checkbox, Select all / Deselect all and a count (`ucm.selectAll`). It only
  changes the checkboxes it was given and never a disabled one. It does not touch
  the separate "Re-download all records" and "Allow schema" options, so selecting
  categories cannot trigger a forced re-download.
* Glossary: one set of texts (`READINESS_HELP`, `STATUS_HELP`) in `ucm_common.js`
  feeds tooltips and legends on the Readiness and use-case pages. The wording
  follows `readiness/scoring.py` and `evaluators.py`; `unverified` is "not checked
  yet", "left out of score and coverage", and explicitly not "data is absent". A
  unit test asserts the glossary keys equal `STATES` and `STATUSES`, so a new
  state cannot ship without an explanation.
* Cache busting (verified on the lab, Splunk 10.2.9): static files are served
  at `/en-US/static/@<splunk build>[.<push>]-<app build>/app/sunavigator/<file>`
  with `Cache-Control: max-age=31536000`. The app build is `app.conf [install]
  build`, so it must be raised in every change that touches `appserver/static`.
  Two traps were found and handled:
  1. The views loaded the shared module with the RequireJS id
     `../app/sunavigator/ucm_common`, which is requested as
     `/static/@<splunk build>/app/sunavigator/ucm_common.js` with no app build.
     That file would stay cached for a year across upgrades while the view
     script (which has the build) changed, so a new view could run against an old
     `ucm_common.js`. `splunk.util.make_url` in the browser does not help: it
     always writes `:0` as the app build. Each view script now derives the module
     URL from the `<link>` of `ucm.css`, which the dashboard XML loads under the
     busted URL, so all three files share one cache key. If the link is missing it
     falls back to the old id. A unit test pins the pattern and the `script` and
     `stylesheet` attributes of every view.
  2. Splunk Web also keeps static files in a server-side cache. After copying
     files into a running instance the old content is still served until a
     restart or `/en-US/_bump` (an operator action; the lab uses restart).
* Observed: with build 2, the script, stylesheet and `ucm_common.js` are all
  requested under `@41bebfa38eb4-2`.
* Browser logic tests: `tests/js` holds dependency-free Node tests with a minimal
  fake DOM and AMD stub (`fake_dom.js`); `tests/unit/test_js_logic.py` runs them
  inside the Python suite and skips when Node is not installed. The fake DOM
  throws on any `innerHTML` use, so the tests also enforce the safe-DOM rule for
  the code they load.

## D-057 Home page as the default landing view
*0.8.1.*
* Decision (OD-1): a new `ucm_home` view is the default landing page;
  `ucm_overview` is unchanged, stays in the nav and is linked from Home. Only
  `nav/default.xml` changes (`default="true"` moves). Static nav, as before.
* Content: a status strip, the six-step journey, a placeholder slot for
  recommendations (filled in a later 0.8.x release), a static user-guide section
  (OD-2) and links to the Domain dashboard for the 13 domains.
* Data: the strip reads existing endpoints only (`catalog`, `sync`, `discovery`,
  `readiness/summary`). No new route, no schema change, no search. Each card
  fails independently, and the "next step" marker is derived only from stored
  results and is withheld while the state it depends on is unknown.
* User guide (OD-2): static and deliberately thin. It says the guide is in
  development and lists the existing views and the topics of
  `docs/OPERATOR_GUIDE.md` in generic terms. It makes no claim about content that
  does not exist yet. The operator guide is not packaged with the app, so the
  page names the file rather than linking to it.
* Domain links: the Domain dashboard takes the form token `domain`
  (`?form.domain=<id>`; `*` is "All domains"). A unit test keeps the Home list
  (ids, labels, order) equal to that dropdown and to `ucm.DOMAINS`.
* Tests: `tests/js/test_home.js` runs the real view against a scripted API in
  the fake DOM (all state combinations, partial failure, links).

## D-058 Interactive search from the use-case page (Alternative A)
*0.8.2 (OD-3).*
* Need: users want to see the output of a detection, not only parse results and
  the bounded preview.
* Alternatives: (A) the browser runs the search with `SearchManager` under the
  user's own permissions; (B) extend the server-side preview (rejected as the
  answer to this need: it is capped and refuses indirect commands by design);
  (C) dispatch from the app under its system token (rejected: it would run user
  clicks with the app's rights and widen what a viewer could reach). A was
  approved, knowing that it bypasses the server-side guard rails.
* What is built (`ucm_usecase.js`, `ucm_common.js`): a "Run this search" card in
  the SPL section with a visible notice, a time range select (15 m, 1 h, 4 h,
  24 h default, 7 d, no all-time and no real-time), **Run search** and **Cancel**
  buttons, a status line and a result table. SearchManager settings:
  `autostart false`, `preview false`, `cache false`, `status_buckets 0`,
  `max_time 120`, `cancelOnUnload true`, `app sunavigator`, and the option
  `tokens false`. The manager is created lazily on click, so nothing is loaded or
  run on page view. Results are fetched with `count 100` and rendered with
  `el()`/`textContent` only; cells are cut at 500 characters; underscore fields
  other than `_time` and `_raw` are hidden. The manager is cancelled and disposed
  on Cancel and on `pagehide`.
* Verified on the lab (Splunk 10.2.9, Chromium): a `$` in the SPL reaches Splunk
  unchanged with `tokens false` (`"a$b$c"`, `"$tok$"`, `"cost$"` came back as
  typed), so Splunk's token substitution does not rewrite imported SPL; a search
  without a leading `search` also runs, and the UI adds `search ` the way
  `spl.parser.parser_candidates` does; `| rest` works under the user; 150 results
  displayed as 100 with "Showing 100 of 150"; Cancel ends the job; a result cell
  containing `<img onerror>` is shown as text and creates no element.
* Guard (UI only): the side-effect list mirrors `analysis.SIDE_EFFECT_COMMANDS`
  and `fit … into`; indirect commands mirror `policy.INDIRECT_COMMANDS`. Tests:
  list equality, and a parity run of the Python and JavaScript command
  extraction over fixture SPL and every SPL-like string in the SPL tests
  (over 100 strings), which fails when either side changes. Macros: allowed only when
  the stored parse of the same `source_hash` is clean, because the browser cannot
  expand macros and a macro could hide `outputlookup`. This is stricter than the
  approved wording on purpose and has a visible reason; it can be relaxed later.
* Capability: the button is disabled with a reason when
  `authentication/current-context` shows no `search` capability. Splunk enforces
  the capability regardless, so a failed lookup leaves the button enabled.
* Consequences, accepted: no app audit (documented in `docs/SECURITY.md`); no
  server-side row cap; results exist only in the page; no export.
* Not done: a custom time range, editing the SPL before running it, running the
  deployed (approved) revision, or saving results.
* *Amended by D-062 (0.8.6):* the guard also reads the search inside `map
  search="..."`, refuses `savedsearch`, `loadjob`, `dbxquery` and the
  `savedsearch:` dataset, and an administrator can switch the feature off.

## D-059 Catalogue facets, bookmarks, readiness availability and KPI cards

*0.8.3 (OD-5, OD-6).*

* Context: the catalogue offered single-value drop-downs, no bookmark filter and
  no way to ask "which use cases can I run here". Readiness lives in `uc_readiness`
  and selections in `uc_selections`, not in `uc_catalog`.
* Decision: filter by readiness without a schema change (Option A, a bounded join
  by key). `CatalogQueryService` reads the keys that match from `uc_readiness`
  (state `$in` the chosen states) and, for `bookmarked=1`, from the caller's own
  `uc_selections` rows with intent `bookmark`. It intersects the sets and sends
  `{"_key": {"$in": [...]}}` together with the other filters, so KV Store still
  sorts, pages and counts. The user comes from `ctx.user` (the session), never
  from a request parameter; a `user=` parameter is ignored (unit test and lab
  check). `not_assessed` is "in the catalogue selection but without a readiness
  row", computed against the same base filter, so withdrawn entries (which have
  no readiness) are not counted as not assessed.
* Measurements (Splunk 10.2.9 lab, KV Store, 44-character keys like
  `escu_UC-<uuid>`):
  * Lab catalogue: 2,357 documents in `uc_catalog` (268 active, 2,089 withdrawn),
    268 readiness rows. `availability=ready` with 111 keys: 0.03 s end to end
    through the app REST endpoint.
  * Key-set limit, direct against a synthetic 20,000-document collection:
    `_key $in` works with 100, 250, 500, 1,000, 1,500, 2,000, 3,000, 5,000 and
    8,000 keys (median 8 ms to 36 ms; request line up to 432 KB), and splunkd
    answers HTTP 414 at 10,000 keys (540 KB). The limit is the URL, since KV
    Store queries are GET requests. In-app (through `splunk.rest`) the `$in` path
    was exercised at 250, 1,000 and 2,000 keys (0.03 to 0.06 s) and the scan path
    at 2,001 and 5,000; a run with `max_join_keys` raised to 5,000 returned
    correctly in 0.04 s but the lab could not show which path served it.
  * Reading all keys: a keys-only query of 20,000 documents takes 0.08 s; 13,306
    keys matching a state query 0.06 s.
  * KV Store refuses `limit` above `max_rows_per_query` (50,000). A first
    version asked for 50,001 in the scan path; the lab caught it and a test with a
    store that enforces the limit now covers it.
* Limits chosen: `[catalog] max_join_keys` default 2,000 (4x below the measured
  8,000, range 1 to 5,000). Above it the service does not fail: it reads the
  matching catalogue keys in order (keys only, at most 49,999), keeps those in
  the allowed set and fetches only the requested page by `_key $in` (at most 101
  keys). Both paths are tested to return the same items, order, total and
  `has_more` for every sort and page. Above 49,999 catalogue rows for one filter
  the request is refused with "narrow the other filters first". Option B (a
  readiness field on `uc_catalog`) was not needed and not built.
* Facet counts are global, not filter-aware. A filter-aware count needs one
  count query per facet value (about 55 for the current facets). Measured on the
  20,000-document collection: 55 counts took 1.8 s (32 ms each) because the
  store counts by reading matching keys. Global counts come from facets stored
  after every sync, import and reindex (`catalog::facets`, now version 2 with
  counts per domain, category, criticality and difficulty); the Availability
  counts come from `readiness/summary`. The page says so in words. A migration
  (`0003_catalog_facets_v2`) writes the new facets once; until then
  `catalog/facets` computes them from a catalogue scan.
* Bookmark semantics: a bookmark is the `bookmark` intent. The collection keeps
  one row per user and use case, so choosing **Select** on a bookmarked use case
  replaces the bookmark. The catalogue offers **Bookmark** only when the user has
  no selection on the row, so it cannot overwrite a select, defer or reject.
* Grouped browse: categories are listed under their first domain with the
  catalogue-wide domain count; a category with several domains appears once.
* KPIs: percentage cards carry their figures and their calculation in text
  (Overview, Readiness, Coverage). Readiness cards are built by one shared
  function so both pages use the same terms. Percentages are of assessed use
  cases, except Assessed (of active catalogue); with no denominator the card
  shows a dash.
* Not done (OD-6): export of any kind. Not done by design: filter-aware counts, a
  Sankey, "bookmark" meaning anything beyond the caller's own intent.

## D-060 Recommended next use cases

*0.8.4 (OD-7).*

* Context: after discovery and assessment a user still has to decide where to
  start. The decision is theirs; the app can only order what it already knows.
* Decision: `GET ucm/readiness/recommendations` (`readiness/recommend.py`),
  read-only and deterministic, with no state and no learning. It returns at most
  10 items, the formula and its weights, the counts it left out, and one of four
  distinct empty states (`no_catalogue`, `no_discovery`, `no_assessment`,
  `none_eligible`).
* Eligibility, in this order: an active entry in `uc_catalog`; a `uc_readiness`
  row; readiness state `ready`, or `partially_ready` with no blockers (blocked,
  not ready and insufficient evidence are never recommended); not rejected by the
  calling user (their own `uc_selections` rows, user from `ctx.user`, never from a
  parameter); not already deployed.
* "Already deployed" is `CoverageService.use_case_levels` itself, so the list and
  the coverage matrix cannot disagree. Checked on the lab and in the code
  (`deployment/service.py`): a deployment document carries a workflow `state`
  (draft, pending_approval, approved, rejected, deployed, failed, retired) and a
  `deployed_revision`. Deploy sets `deployed_revision`; **retire sets it to
  `None`** and removes the saved search; a failed deploy keeps the previous
  `deployed_revision`. The coverage level is *deployed* (or *enabled* when
  `live_status` is `enabled`) exactly when `deployed_revision >= 1`, whatever the
  workflow state. So: enabled or disabled deployed searches are excluded; retired,
  draft, pending approval, approved, rejected and never-deployed use cases are
  eligible, and a draft, pending or approved deployment is shown as a flag. Lab
  data: one retired deployment (`deployed_revision` null), one retired that had
  never been deployed, one pending approval. Note: the flat `live_status` field of
  a retired deployment can still read `disabled` (it is not reset on retire); no
  code in this feature reads it for deployed use cases, `deployed_revision` decides.
* Withdrawn catalogue entries (2,089 on the lab) have no readiness rows and are
  excluded because they are not in the active catalogue.
* Order: `ready` before `partially_ready`, then draft score descending, then
  `criticality_rank` descending, readiness score descending and `content_id`
  ascending. The state tiering is this record's reading of "prefer ready, then
  partially ready with zero blockers".
* Draft score = 0.40 x readiness score + 0.25 x criticality (rank/4 x 100) + 0.20
  x new MITRE gain x 100 + 0.15 x readiness coverage x 100, rounded to two
  decimals. New MITRE gain is the share of the use case's technique ids that are
  not in the set of technique ids of active use cases at deployed level or higher
  (deployed, enabled, operational). Ids are compared as stored: a deployed
  `T1110.001` does not count as covering `T1110` here, although the coverage matrix
  rolls sub-techniques up into their parent. A use case without technique ids has
  gain 0 and its reason says "No MITRE ATT&CK technique mapping is stored". The
  weights are product defaults, not measured; they are returned with every response
  so a later change is visible.
* Selected and deferred use cases stay eligible with a flag and no boost; a
  bookmark is flagged the same way. Rejected ones of other users have no effect and
  nothing about them is returned (unit test: no other user name appears in a
  response).
* Reasons come from stored fields: readiness state, score and coverage, criticality,
  the new technique ids, requirement counts, the unverified count (always stated),
  the first unmet required requirements, and for data models only "Data model
  definition installed (populated data not verified)" when a stored `cim_model`
  result has code `model_present`.
* Not done: weights editable by the user, any use of `uc_selections` of other
  users (for example "popular with your colleagues"), automatic selection, and
  filtering by the user's role or domain interest.

## D-061 Requirement result counts, wording, and selections as shared metadata

*0.8.5 (OD-8).*

* Context: the Readiness table showed one "Not verified" number although the
  assessment stores the count of every status, and some pages described the same
  state in different words. `uc_selections` had never been described as shared
  metadata.
* Decision, display: the Readiness table column "Not verified" became
  "Requirement results" (`ucm.resultBadges`): non-zero stored `counts` as status
  badges with the same labels and hover text as the requirement table. The
  use-case page uses `ucm.resultSummary` for the same sentence in both places it
  printed counts. Rows stored before `counts` existed fall back to `unverified`.
  Nothing is recomputed in the browser.
* Decision, wording: "not assessed" = no stored readiness result for the use case;
  "not verified" = a requirement the inventory cannot check yet, left out of score
  and coverage, never "missing". The out-of-date Overview notice (field and SPL
  checks "in a later release") and the Readiness page description were rewritten
  to say this.
* Decision, OD-8: `uc_selections` is documented as **app-shared metadata**,
  consistent with D2 (D-044). Checked on the lab: a user holding only
  `ucm_viewer` can list every user's rows and create a row for another user
  through `/servicesNS/nobody/sunavigator/storage/collections/data/uc_selections`
  (the test row was deleted). `metadata/default.meta` grants read to all roles and
  write to admin, sc_admin, ucm_admin, ucm_analyst and ucm_viewer. The ACLs were
  **not** changed. The app API only reads and writes the caller's rows, and
  recommendations and bookmark filters use only the caller's rows, so the
  isolation is application-level, not storage-level. A per-user storage boundary
  would need the REST handler to be the only writer, which is a larger change and
  is not made here.
* Consequences: operators are told not to put sensitive text in selection notes.
  No schema change, no new collection, no new route.
* *Write side superseded by D-062 (0.8.6):* the handler is now the only writer.
  Read access is unchanged.

## D-062 Nested-SPL guard, interactive-search switch and handler-only selection writes

*0.8.6 (assessment of 24 Nov 2026, decisions of the product owner: block hidden SPL, handler-only selections).*

* Context: an independent review and a follow-up check found that `map
  search="... | collect ..."` was classified only as `indirect` (`map`), in the
  Python policy and in the browser guard alike. The server preview refuses every
  indirect command, but the interactive search (D-058) only warned, so a
  poisoned catalogue record could make a click write a lookup, send mail or
  delete, within that user's permissions. D-061 had also shown that any
  `ucm_viewer` could write `uc_selections` rows for another user.
* Decision, nested SPL: the search string of every `map search="..."` is analysed
  with the same policy, recursively up to three levels (`MAX_NESTING`).
  Side-effect commands found inside it are side effects of the whole search
  (`PolicyResult.side_effects`), so preview, submit and deployment refuse
  them. Commands found inside are also listed in `PolicyResult.nested`; indirect
  commands inside it are indirect. `fit … into` and `savedsearch:` inside the
  string count as well. Escapes `\"` and `\\` are undone the way Splunk reads
  them. Allowlist extensions (`extra_safe_commands`) still cannot clear a nested
  finding.
* *Amended by D-068 (0.9.2):* this record and the 0.8.6 text said the guard caught side-effect
  commands in subsearches. It did not when the command was the **first** word of a bracket
  (`appendpipe [ collect ... ]`, `append [ outputlookup ... ]`), of a `map` string without a
  pipe, or of a search sent without `search`/`|`; Splunk 10.2.9 runs all of them. Fixed in both
  guards in 0.9.2.
* Decision, hidden SPL: `PolicyResult.hidden` lists what the page cannot show or
  check: `savedsearch`, `loadjob`, `dbxquery` (`HIDDEN_SPL_COMMANDS`), the
  `savedsearch:` dataset, a `map` whose search is not a readable quoted string
  (`savedsearch=`, an unquoted value), a macro inside a `map` string, and nesting
  deeper than three levels. The interactive search refuses all of them with a
  reason. `rest`, `dbxlookup` and `dbxinputs` stay warnings, and a `map` with a
  readable, clean search only warns. Server side nothing else changes: these
  commands were already indirect, so preview refuses them and approval needs an
  acknowledgment. The stored parse (macros expanded by Splunk) is also consulted:
  an indirect `savedsearch`, `loadjob` or `dbxquery` found there blocks the button.
* Known limit: a side effect nested deeper than three levels is not seen as a
  side effect; the search is reported as hidden, refused in the browser and
  preview, and needs the approver's acknowledgment at deployment like any `map`.
  Macros inside a `map` string are not expanded by Splunk's parser, so they stay
  hidden (blocked in the browser, acknowledged at deployment).
* Measured (no change expected in practice): Fenre `0e21f01` has 12 `map`
  records, none with a nested side effect; 6 contain a macro inside the string
  and 6 use `dbxquery` (hidden, so not offered in the browser). ESCU 6.11.1 has 7
  `map` searches (6 with a macro inside), none with a nested side effect. No
  record changes from allowed to refused for preview or deployment.
* Decision, switch: `[interactive_search] enabled` (default `true`) in
  `ucm.conf`. The use-case detail response carries it as `interactive_search`;
  when it is `false` the page shows a note instead of the button. A missing
  setting keeps the feature on. Removing the `search` capability from a role
  remains the per-role control.
* Decision, refusal hint: the preview refusal no longer suggests
  `extra_safe_commands` for indirect commands, which that list can never clear.
  It names the right remedy per case.
* Decision, selections: `uc_selections` is written only by the REST handler with
  the system token (`Context.selection_service()` uses `records()`), and
  `default.meta` limits KV write to `admin` and `sc_admin`. The handler still
  takes the user only from the session and ignores a `user` parameter. Reads
  stay open to every role so that the caller-scoped filters keep working;
  confidentiality at KV level is unchanged (D-061). No schema change and no
  migration. A site that overrode the ACL in `local.meta` keeps its override.
* Corrections to earlier records: D-039 listed "discovery dispatch" among the
  caller-session searches although discovery runs as the system user (D-044);
  D-053 said risk, drilldown and finding settings are kept as raw data, but the
  bundle does not store them.
* Wording: README, `app.conf` and `app.manifest` no longer claim Splunk Cloud
  support. The package passes AppInspect with the `cloud` tag; runtime on a Cloud
  stack is not validated (issue #3).
* Not done: reading the scheduler account's index access (next sprint), a
  server-side audit of interactive searches, treating `rest` as hidden.

## D-063 Scheduler-principal visibility, scheduled-run proof and the Settings listing

*0.8.7 (assessment of 24 Nov 2026, B-03, B-04, issues #7 and #9).*

* Context: a deployed search runs with the rights of `[deployment] scheduled_owner`
  (D-051). If that account cannot search an index the SPL names, Splunk returns no
  events and no error: the run is logged as `success` with `result_count=0`, so the
  Operations page showed `operational` for a search that never saw data. The readiness
  engine had a `permission` requirement type that always answered `unverified`
  (`not_evaluable`), and an index that discovery had not scanned (internal indexes
  with `[discovery] include_internal = false`) was reported as "index not defined".
* Spike (lab, Splunk 10.2.9, 24 Nov 2026), before any code:
  * With an `admin` session, `GET authentication/users/<owner>` and
    `GET authorization/roles/<role>` return `roles`, `srchIndexesAllowed`,
    `imported_srchIndexesAllowed`, `srchIndexesDisallowed`,
    `imported_srchIndexesDisallowed`, `srchIndexesDefault`, `imported_srchIndexesDefault`,
    `srchFilter` and `imported_srchFilter`. The `imported_*` values are already resolved
    through nested imports, so no recursion is needed.
  * The REST handler's own system token (`passSystemAuth = true`) reads the same data:
    after installing 0.8.7, `GET /services/ucm/readiness/summary` returns the scheduler
    card with `status = ok` for `ucm_scheduler`. The modular input's session key reads
    it too (the readiness worker job stores the principal summary).
  * A user without `admin_all_objects` reads only their own user and roles. A
    `ucm_viewer`-class user got `200` for itself and `403` for `ucm_scheduler`, for
    `authorization/roles/ucm_scheduler` and for `authorization/roles/admin`. The
    scheduler account therefore cannot be read with the caller's token, and the
    handler's system token is required.
  * Measured with throw-away roles and users (all deleted): `*` matches only
    non-internal indexes; `_*` or `_internal` is needed for internal indexes; a pattern
    that starts with `*` (for example `*audit`) never matches an internal index;
    `srchIndexesDisallowed` wins and applies across all of a user's roles; a role that
    imports `user` holds `*` and default `main`; a role with an empty
    `srchIndexesDefault` searching without `index=` sees nothing (no error); setting an
    index in `srchIndexesDisallowed` through REST removes it from the same role's
    `srchIndexesAllowed`; `srchFilter` hides events silently.
* Decision, resolver (`readiness/principal.py`): `read_principal(transport, owner)`
  reads the user and each of the user's roles and merges own and imported allowed,
  disallowed and default patterns and the filters. It never raises. A missing
  owner, an unknown user, a failed read or one unreadable role gives a principal with
  status `no_owner`, `user_not_found` or `unreadable`. `covers(index)` applies the
  rules above (disallowed first, internal indexes need an `_` pattern); wildcard SPL
  patterns (`index=web*`) are expanded against the indexes known from discovery.
* Decision, SPL side (`scan_spl`): the indexes come from the static `analyze` of the SPL
  plus the macro-expanded parse when validation stored one (`access_scan`, bound to the
  source hash). A search with no `index=` is checked against the default indexes. The
  result is `unverified`, never `met`, for `tstats ... from datamodel`, `tag=`,
  `eventtype=`, macros that were not expanded, `index=*`, and `map`, `savedsearch` or
  `loadjob`. A non-empty `srchFilter` adds a warning to the explanation. Only a literal,
  checkable shortfall gives `not_met`; a certain `not_met` is not weakened by a doubt
  about another part of the same search.
* Decision, requirement: every use case with SPL gets a derived requirement
  `permission:scheduler_index_access`, "runs as <owner>: index access", level
  `required` (a gap, not a blocker: the readiness state and the enable gate are separate,
  and the gate is evaluated live against the deployed SPL). Statuses: `met`, `not_met`
  (or `partial` when only some indexes are missing), `unverified`, `not_applicable`
  (no index is read). Each row has a plain explanation and the indexes observed. The
  engine version moved to `ucm.readiness/4` (D-024), so every stored assessment is
  re-run by the next worker cycle; run **Assess** to see it at once.
* Decision, deployment: submit stores `scheduler_access` on the revision and in the audit
  details and never blocks. Enable is gated when the access is `not_met`: it needs an
  override reason of at least 10 characters, the same audited `override_reason` path
  that the readiness gate uses (error code `scheduler_access_gate`, or
  `readiness_gate` if readiness is also blocked). No new capability, route or bypass.
  `unverified` (including a role-read failure) never blocks. The access is read live
  with the handler's system token on each view and each enable; nothing about the roles
  is stored on the deployment.
* Decision, UI: the Overview shows a scheduler card (owner, roles found, internal-index
  access yes or no, default-index count, whether discovery scans internal indexes) from
  `readiness/summary` with no extra request; the use-case page shows the access badge and
  an explanation, and the enable dialog asks for the override reason when the access is
  `not_met`.
* Decision, `include_internal`: X
  default is the one in `ucm.conf.spec`), internal indexes are not scanned. An internal
  index requirement is now `unverified` ("internal indexes are not scanned"), never
  "present" or "missing" and no longer `partial`; a sourcetype not found says so. The
  Inventory and the card state this. This lowers the score of use cases that name only
  an internal index and moves them toward `insufficient_evidence` until discovery scans
  internal indexes; that is the honest reading.
* Decision, issue #7 (B-04): `LiveScheduledRunTest` deploys a custom search as
  `ucm_test_sub_*` (submits) and `ucm_test_apr_*` (approves, four-eyes; the
  submitter's own approval returns 403), enables it with `cron = * * * * *`, waits
  for a real scheduler run and reads `index=_internal sourcetype=scheduler`. Result on
  the lab: `user = ucm_scheduler`, `app = sunavigator`, `status = success`,
  `result_count = 1`, and the saved search is still owned by `ucm_scheduler` with
  sharing `app`. The search is then disabled, retired and the users deleted. Scheduled
  execution as the scheduler account is proven on Splunk Enterprise 10.2.9.
* Decision, Coverage wording: `operational` is now labelled "Ran without error (not a
  statement about data)" everywhere (Coverage, Deployments, Navigator layer comment,
  documentation). The state name in the API stays `operational`. It means the
  scheduler logged `status=success`; as shown above, that includes runs that returned
  nothing. The new access check is the way to find the common cause.
* Finding, issue #9: not a SUN defect. Settings > Searches, reports, and alerts
  requests `servicesNS/<you>/<app>/saved/searches?search=(eai:acl.owner="<you>") AND
  (eai:acl.app="<app>")`: its default **Owner** filter is the signed-in user. Deployed
  searches are owned by `ucm_scheduler`, so they are hidden until the filter is changed
  (captured from Splunk Web 10.2.9 with a headless browser; app `sunavigator`,
  sharing `app`, owner `ucm_scheduler`, disabled). Choosing Owner **All**
  (`servicesNS/-/sunavigator/saved/searches`) or Owner `ucm_scheduler` lists the search.
  Before D-051 the owner was the approver, so the original lab observation was the same
  filter with a different owner. Nothing is changed in how searches are created. The
  use-case page now says to set Owner to All, and the operator guide §9.14 documents it.
* Accepted risks, documented: the check reads roles as they are at the time; a role change
  does not by itself mark stored assessments stale (assess again; the enable gate is
  always live). Macros, data models, tags, event types and `index=*` stay `unverified`.
  `srchFilter`, search-time-window limits (`srchTimeWin`) and per-role quotas are not
  evaluated. A Splunk Cloud or search head cluster stack may restrict role reads: that
  gives `unverified` and does not block (not validated, issues #2 and #3).
* Consequences: the system token now reads `authentication/users/<owner>` and
  `authorization/roles/<role>` (read-only, only for the configured owner;
  `docs/SECURITY.md`). The `readiness/summary` response is visible to every app user and
  carries the owner name, role names and booleans, never index lists. No schema change,
  no migration, no new collection, no new capability, no new route, no new setting.

## D-064 Control-test precision and the 94-fixture campaign
*0.8.8 (B-05, B-06, B-08; issues #5 and #6).*
* Context: D-054 gave a pass/fail from a row count over a fixed 10-year window and
  reported every search error as `inconclusive`. The campaign below ran all 94 Fenre
  fixtures on the lab and showed what that hid: errors indistinguishable from slow
  indexing, a window that made `timechart` fixtures pass on empty buckets or fail with
  "too many rows", events split in the middle of one Windows message, assertions in
  the manifest that were never read, and over-refusals.
* Decision, verdicts. `passed`, `failed`, `not_runnable` and `inconclusive` keep their
  meaning. New **`content_error`**: Splunk ran the search on the test data and reported
  an error (an `ERROR` message on the job, or HTTP 400 from the search endpoint). The
  result carries `phase` (`positive` or `negative`) and the Splunk message in `reason`.
  `inconclusive` is now only for data that was not searchable in time, a timeout, a
  transport failure or a receiver error: states where the search was not judged. Stored
  results are not migrated; a result without `window`, `fields` or `phase` renders as
  before.
* Decision, window. The search window is derived from the timestamps in the fixture's
  first 128 characters per event (Splunk's own look-ahead): `min - 1 h` to `max + 1 h`
  (`ControlTestRunner._replay`, `derive_window`). Formats: ISO 8601 (zone optional),
  splunkd (`MM-DD-YYYY HH:MM:SS.mmm +zzzz`), `YYYY/MM/DD`, Windows (`MM/DD/YYYY
  hh:mm:ss AM`), Snort (`MM/DD/YY-HH:MM:SS`), ctime, and syslog without a year (the
  current year, or the previous one when that would be over a day ahead). A zoneless
  time is read as UTC and the window is padded by **24 h**, not 1 h: splunkd reads it in
  its own zone, which the app cannot see. An event with no parseable time is indexed
  "now", so the end of the window becomes `+1d`; if no event parses the window is the
  old `-10y` to `+1d`. The window is stored on each run (`positive.window`). Settle
  counting still uses the wide window.
* Decision, assertions. `expected.max_count` and `expected.fields` (`name`, `values`,
  `min`, `max`, `regex`) are stored on the fixture (additive keys, same bundle format)
  and asserted on the **positive** run with the semantics of Fenre's
  `run_uc_tests.py`: `values` passes on any overlap; `min`/`max` run over the numeric
  values and fail when none is numeric; `regex` passes on any match; multivalue results
  count each value. A regex longer than 256 characters or with nested repetition is
  refused at import (the fixture is skipped with its reason), as are unknown keys. The
  hand-written YAML reader gained flow lists of scalars, YAML escapes in double quotes
  and block lists of mappings; anything else (anchors, tags, flow mappings, nested or
  multi-line flow lists, tabs) skips the fixture instead of being misread. Control tests
  run at search level `smart` (as Fenre's runner does), so a search that does not end in
  a transforming command returns its extracted fields.
* Decision, scoping. The index rewrite is applied to **search clauses only**: the base
  search, `search` and `where`-free pipeline heads, and the clauses of subsearches. Text
  in `eval`, `where`, `fields`, `rex` and the like, and inside quotes, is never touched.
  Breaker commands are recognised by command position, not by text, so `"map"` or `|REST`
  inside a quoted string no longer refuses a search (`UC-2.6.38` and `UC-5.3.35` were
  refused by D-054 for that reason). Everything D-054 refused is still refused. Two
  refusals were **added** (they only narrow what can run): a macro call (the expansion
  is not visible, so it could read any index; `` `comment` `` is allowed) and the
  breakers `typer`, `eventcount`, `walklex`, `metasearch`, `loadjob`, `history`, `audit`
  and `metadata`. No approval, capability or ACL changed.
* Decision, event boundaries. When the file's first block starts with a timestamp, a
  later blank-line block without one continues the event before it. `UC-1.2.6` is 4
  events (it was 9) and `UC-9.1.2` is 2 (it was 6), which are the `min_count` values in
  their manifests.
* Decision, UI. The use-case page shows `content_error` as its own verdict, the search
  window (and whether it was derived), `max_count`, and one line per field assertion
  with its failures. Administration shows the first error of a failed latest
  synchronization job above the job table (B-08), for example a commit that is not
  allowed. Field sampling no longer asks for `_time`, `host`, `sourcetype` and the other
  `INTRINSIC_FIELDS` (B-08).
* Campaign (B-06). `tools/controltest_campaign.py` sends each fixture to the
  `[controltest]` index with a per-run source marker and runs the SPL from the Fenre
  checkout with the same code the app uses. It deploys nothing and writes no KV row.
  A use case Splunk cannot parse in the app's namespace, or with side effects, is
  `not_runnable` exactly as the deploy step would refuse it. Result on Splunk 10.2.9
  without add-ons, 94 fixtures: **12 passed, 67 failed, 0 content_error, 0 inconclusive,
  15 not_runnable**. Reasons: SUN defect 0 left (see below), missing add-on 1, upstream
  content defect 20, fixture defect 53, not runnable 8, passed 12. Per fixture:
  `docs/upstream/CONTROL_TEST_CAMPAIGN.md`; upstream findings for the product owner:
  `docs/upstream/FENRE_FINDINGS.md` (nothing was filed on the Fenre repository).
* SUN defects found by the campaign and fixed here: (1) a quoted `map`, `REST` or
  `audit` made a search not runnable (2 of the 94); (2) the index rewrite changed
  `eval index=...`; (3) Snort, ctime and `YYYY/MM/DD` times were not read, so the fixed
  window gave a `timechart` "too many rows" error that the old code reported as
  `inconclusive` (`UC-10.2.1`; it is now `content_error` if it recurs); (4) events with
  blank lines inside were split; (5) manifest assertions were ignored.
* Findings that are not SUN's: 64 of the 94 fixtures are 13 generic templates reused
  across different use cases, so their events carry none of the terms or fields the SPL
  needs; 12 base searches use the eval function `match()` as a search term, which
  matches nothing (checked on the lab); 7 searches Splunk rejects (`timechart` with two
  split-by fields in 4, a bad regex, a bad time modifier, bad `match` arguments); manifests
  that assert fields the SPL does not return. Adding the Splunk add-ons and
  `KV_MODE = json` changed no verdict: a run with `KV_MODE = json` on 38 sourcetypes was
  identical per fixture to the run without (Splunk 10.2.9 extracts JSON automatically,
  `AUTO_KV_JSON`). `UC-1.1.1` (issue #6) fails because the events are a multi-line `top`
  table, `cpu_load_percent` is never derived and, with that field emulated, the SPL
  gives one aggregated row whose columns are not the ones the manifest names.
* Limitation, accepted and listed for the product owner: a search that filters on
  `source=` (8 of the 94 SPLs; 6 of them are refused for this reason alone) is `not_runnable`, because the per-run
  marker is the event `source`. Scoping by `_indextime` instead would lift this, at the
  cost of a time-based isolation that two overlapping runs would share; it is not done.
* Limitation: a `timechart` or other time-bucketing search can pass on empty buckets
  (`UC-10.2.1`, `UC-12.1.1`). The row count cannot tell; add `fields` or `min`
  assertions to such a fixture. Placeholder events can pass through `coalesce` defaults
  (`UC-2.6.48`, `2.6.55`, `2.6.76`).
* Cleanup and retention: events from control tests stay in the test index. The
  campaign script's `--delete` removes its own events with `| delete`, which needs the
  `can_delete` role (the app never asks for it). Otherwise set a short retention on the
  test index (`frozenTimePeriodInSecs`) and a size cap (`maxTotalDataSizeMB`); a full
  campaign adds about 300 events per run (308 fixture events in 94 fixtures).
* Consequences: no schema change, no migration, no new capability, route or setting, no
  new dependency; `docs/SECURITY.md` is unchanged because the picture is: new paths only
  add refusals. The build number changed to 10. Python 3.9 compatible, stdlib only.

## D-065 Advisory SPL lint, bounded-total warning and the 0.8.9 documentation pass
*0.8.9 (B-09, B-07 leftovers; issues #8, #13, #14).*
* Context: Splunk accepts SPL that never does what its author meant (an eval function
  in a search clause) and rejects SPL only when it is parsed. The control-test
  campaign (D-064) found both kinds in the Fenre content. The assessment counted 51 and
  54 cases with a text heuristic. A lint that reads the SPL structurally can say so at
  validation time, before a use case reaches the approval step.
* **Advisory only.** The lint adds findings to the validation result and the
  deployment revision. It changes no readiness score, no approval, no deployment gate,
  no SPL refusal and no capability. It never raises: a failure inside it gives an empty
  list. Findings carry `rule`, `severity` (always `warning`), `segment` (the n-th
  command of the top-level pipeline, from 1), `command`, the text found, a message, a
  rewrite and a count. A `map search="..."` string is read as SPL and its findings are
  marked `in_map`.
* **Method.** `spl/lint.py` (stdlib, Python 3.9) uses the quote masking and pipeline
  splitting that the SPL policy uses (`_mask_quotes`, `_split_pipeline`, the `map` string
  extraction). Pieces are command-sized at every bracket level; a piece after a `]`
  keeps the command that owns the subsearch; the first piece of a level is an implicit
  `search` unless its first word is a known command. Quoted text is never inspected, so
  `where match(...)`, `eval x=match(...)` and `if(match(...), ...)` raise nothing (unit
  tests, positive and negative for each rule).
* **Rules, each shown on the lab (Splunk Enterprise 10.2.9, app namespace, with
  `/services/search/parser` and with real searches over two test events):**
  * `L001` an eval function in a search clause. 25 functions were probed (`match`,
    `like`, `cidrmatch`, `isnull`, `isnotnull`, `isnum`, `isint`, `isstr`, `isbool`, `len`,
    `lower`, `upper`, `mvcount`, `mvindex`, `mvfind`, `mvfilter`, `searchmatch`,
    `tonumber`, `tostring`, `substr`, `replace`, `trim`, `ltrim`, `rtrim`, `coalesce`), both as a
    base-search term and after `| search`: each returned 0 rows where the same call in
    `where` returned the matching row, with no error. Under `NOT` four of them
    (`isnum`, `isint`, `isbool`, `searchmatch`) returned every row, so the wrong answer
    can go either way. In `(a=1 OR fn(...))` the call removes the rest of its group
    (F-03, UC-2.6.34). Not flagged: a call after `=`, `<`, `>`, `!` or inside a word
    (`user=*match(x)`), a call in `where`, `eval`, `fields`, `stats`, `if(` and the like,
    and functions outside the 25 (`strftime` was probed in `where` only and is not listed).
  * `L002` `timechart` or `sitimechart` with more than one `by` field. Comma and space
    separated forms, and three fields, were rejected ("The argument ... is invalid");
    one field with options, `where` or `eval` was accepted.
  * `L003` `match`/`like` with 1, 3 or 4 arguments and `cidrmatch` with 1, rejected in
    `where` and `eval` ("The arguments to the function are invalid"); 2 arguments
    accepted. The same call in a search clause is **accepted and never evaluated** (UC-2.6.45),
    so there only `L001` applies (the earlier F-07 wording was wrong, see below).
  * `L004` a regex string for `match` or `replace` that ends in one backslash after
    eval unescaping: an odd number of backslash pairs halves to a lone backslash. 2 and 6
    raw backslashes were rejected ("Regex: \ at end of pattern"), 4 and 8 accepted.
  * `L005` a snap modifier with a count (`-6h@5m`) or `@w8`/`@w9`: `tstats` rejects it
    ("Invalid value ... for time term"), and a plain search selects nothing.
  Rules that were considered and not shipped: anything that needs the data (field
  existence), anything about add-on specific fields, and functions that were not probed on the lab.
* **Corpus measurement** (`tools/spl_lint_corpus.py`, Fenre `0e21f019`: 16,689 records
  with SPL, 19,771 searches counting CIM variants; ESCU 6.11.1: 2,214): 141 Fenre searches
  have findings. `L001` 80 (`match` 61, `like` 12, `lower` 5, `isnotnull` 4, `cidrmatch` 2,
  `isnull` 2, `upper` 1), `L002` 56, `L003` 1 (UC-2.6.44), `L004` 3 searches with 7
  calls (UC-1.2.29, 1.2.66, 1.2.119), `L005` 1 (UC-3.2.1). ESCU: 0. All 61 searches
  flagged by `L002` to `L005` were sent to Splunk's own parser in the app namespace:
  all 61 were rejected, so those four rules had no false positive on this corpus.
  Lists: `docs/upstream/SPL_LINT_CORPUS.md`.
* **Difference from 51 and 54.** The assessment's heuristic reproduces 51 and 54 on
  this commit. The lint finds 61 searches with `match` as a search term (10 more: the call
  sits in a subsearch of `multisearch`, `append` or `join`) and 56 with two split-by
  fields (2 more: UC-15.4.4 and UC-15.5.8 separate the fields with a space). It also
  finds the other eval functions (19 more searches, 80 in all), which the heuristic did
  not look for. Its false-positive rate on `L002` to `L005` is 0 of 61 against Splunk's
  parser; for `L001` the evidence is the probes above, because Splunk gives no error.
* **Where it shows.** The validation result and `GET validation` carry `lint`
  (`validate` also lints the CIM variant, tagged `cim`). The use-case validation card
  lists the findings with a **Dismiss** button that hides one until the page is reloaded
  and stores nothing. The deployment card shows a non-blocking note from the revision's
  `lint`. Both are built with `ucm.el`/text nodes. A validation stored before 0.8.9 has
  no `lint`: the card says "lint has not run" and **Validate** again fills it. No
  migration; the field is optional.
* **Issue #14 (silent 50,000-row bound): implemented as surfacing, not as a limit
  change.** `DocumentStore.count` is a keys-only query, so totals stop at the KV
  Store's `max_rows_per_query`. The catalogue now returns `total_capped`; the page shows
  "50000 or more" and a note. Joined filters that must scan more than the bound refuse
  ("narrow the other filters first") instead of returning a partial set. Administration
  warns from 90 percent of the bound. `[catalog] kv_row_limit` (default 50000, 1000 to
  10,000,000) tells the app the platform value; it does not change the platform. Not done:
  readiness, inventory and coverage counts are not marked at the bound, and the
  join scan is not paged, so the issue stays open for those.
* **Issue #13 (CIM model met without a populated check): not done, plan recorded.**
  Not small: it needs one `tstats` per model through the system-dispatch discovery
  path (`datamodel=X where earliest=-24h`), and for a model that is not accelerated that
  search runs the model's whole constraint search, which can be slow on a large estate; it
  needs a bound and a per-search timeout in the discovery worker, a new additive field on
  the discovery data model document (`populated`: `yes`, `no`, `unverified`), a change in
  `eval_cim_model` and in `recommend.py` (which keys on the code `model_present`), and a
  decision on scoring. Plan: run the check inside the discovery job, cache the answer with
  the discovery data, mark `unverified` (never `no`) when it cannot run, and never block
  on it. Decision needed from the product owner: whether a model that is installed but
  not checked becomes `unverified` (excluded from the score, which moves existing
  readiness scores up or down) or stays `met` with the current wording
  "populated data is not verified". Until then the wording is the only guard.
* **B-07 leftovers.** Already done in 0.8.6 to 0.8.8: the corrections to D-039 and
  D-053 (written in D-062 and in the text of D-039), the README and `app.manifest` Cloud
  wording, the `map` refusal hint, the owner note for D-051. Done here: the operator note that
  `admin`, `sc_admin` and `ucm_admin` can edit deployed searches and that the edit
  shows as drift (D-051), a bundle-split guide for the 50 MB cap (below), the §11 wording
  (the owner is the scheduler account, not the operator who clicked Deploy), a version
  and test-count consistency unit test, and a rewrite of §12 so each item is current,
  appears once and points to its issue (#8).
* **Bundle splitting.** The Fenre `content/` tree is about 193 MiB as bundle JSON.
  Category 25 alone is about 65 MB (6,431 records), category 10 is 31 MB, category 22 is
  26 MB, so the default cap refuses the full corpus and category 25. `build-bundle
  --categories` takes whole categories (four groups of 21 to 40 MiB cover 1 to 24).
  `ucm_cli` cannot cut one category, but `--records` can: three id chunks of 2,200 give
  22 to 23 MB each. Records bundles are partial (`manifest.partial`), so they never withdraw. In a test run, importing the three chunks
  gave 6,431 records and 0 withdrawn. The alternative is `[import] max_bundle_mb` up to 500.
* **Corrections to the Sprint 9 upstream report** (`docs/upstream/FENRE_FINDINGS.md`):
  F-06 said `replace(TargetObject,"\\[^\\]+$","")` has the same defect as
  `"^.*\\"`; on the lab it is valid, only the first is invalid. F-07 listed UC-2.6.45 with
  UC-2.6.44; UC-2.6.45's three-argument `match` is in a search clause, which Splunk
  accepts and never evaluates, so it is an F-03 case only. Nothing was filed upstream.
* Security picture: unchanged. No new route, capability, setting that relaxes anything,
  dependency or collection. The lint only adds findings; the policy still refuses what it
  refused. `docs/SECURITY.md` is not changed. The build number is 11 because the JS and
  CSS changed. Python 3.9 compatible, stdlib only.

## D-066 Provider-aware navigation, twin lineage, quality-aware discovery and the Plan deployment step
*0.9.0 (B-11, B-12, B-13, B-18; assessment W4 and W10).*
* Context: the catalogue holds two providers. ESCU is 2,214 detections; 1,121 of them (51 percent)
  sit in the fixed category "Unassigned" and are therefore hard to find by category. Fenre
  category 10 repeats ESCU searches verbatim: on Fenre `0e21f019` and ESCU 6.11.1, 1,778
  primary-SPL hashes occur in both providers (1,780 Fenre records, 1,778 ESCU records), so a
  user can deploy the same search twice. The use-case page also put the deployment form
  first, before the content a reader needs to judge the use case.
* **B-11 provider-aware navigation.**
  * Provider badge (`Fenre`, `ESCU`) on catalogue rows, the use-case header and the recommended-next
    cards. Provider facet, multi-select, counts from the facets document.
  * Category labels carry the provider (`Fenre · 9. Identity & Access Management`, `ESCU · Endpoint`)
    only when more than one provider is in the catalogue; with one provider the labels are as
    before. ESCU ids are not shown as numbers (they are a fixed list, not a Fenre-style index).
    Category **ids** and the `category` URL parameter are unchanged, so every bookmarked URL works.
  * `analytic_stories` and `data_sources` are new summary fields filled from the ESCU annotation
    (normalizer `escu-1.1.0`). They are facets (top 30 stored per record, top 600 values
    stored per facet; the page shows a find box above 12 values) and filters (`story`,
    `data_source`). They are how ESCU use cases in Unassigned are found: all 1,121 of them carry a
    story. Unassigned records stay visible and filterable (category `escu_cat-unassigned` still
    exists and is listed). A name containing a comma has the comma replaced by a space, because
    `Request.args()` splits a parameter at commas; no name in ESCU 6.11.1 contains one.
  * Facet counts are still computed in the post-pass (`catalog/derived.py`, `FACETS_VERSION 3`) and
    read from `uc_sync_state`; no list query computes a facet. Facets also carry
    `summary: {version, outdated}`.
* **B-12 lineage.** A *twin* is a use case from another provider with the same `spl_hash`
  (SHA-256 of the whitespace-normalised primary SPL, an existing field). The post-pass sets a new
  derived quality flag `provider_twin` next to `duplicate_spl` (both are derived; summary
  rebuilds clear both and the post-pass sets them again). The flag makes "has a twin" a filter
  (`quality=provider_twin`) and a count at no extra cost. The use-case page shows `spl_twins`
  (up to 20, active only, found by an `spl_hash` query; *corrected by D-068:* the field was not declared or indexed in `collections.conf` until 0.9.2, so the query scanned the catalogue) as
  "Same detection in ESCU: <id>" with the title and a deploy-once note ("deploying both creates two
  saved searches"). Links work in both directions and the record is not required to have been
  summarised by 0.9.0: the lookup reads the hash that 0.8.x already stored.
  * **Authority.** `catalog/lineage.py` holds one table: ESCU = "Detection content source",
    Fenre = "Compliance and mapping context". It is a statement about what each provider is
    for, taken from the provider roles, **not** from comparing the two records. The page says that
    the twin test is only that the primary SPL is identical after whitespace is normalised, and that
    title, schedule, severity and compliance mappings can still differ. It does not claim copying,
    origin or equivalence of the whole record. `spl_duplicates` (same provider) keeps its old meaning
    and its own warning.
  * Not done: no merge of twin records, no hiding of a twin, no "deploy once" enforcement. Deploying
    both stays allowed and only warned about. That would be a workflow change.
* **B-13 quality-aware discovery.**
  * `wave` (crawl, walk, run) is a summary field, a facet and a filter. It is Fenre's rollout order;
    ESCU has none, so an ESCU record never matches a wave filter.
  * Quality flags are facets and filters as before. New: `exclude_quality` (hide records that carry a
    flag; nothing is hidden by default) as a "Hide quality flag" facet, and the same option on
    Recommended next (`GET readiness/recommendations?exclude_quality=ai_reviewed,unreviewed`), a
    checkbox that is off by default. Without the parameter the response and the list are as before;
    with it the response adds `exclude_quality` and an `excluded.quality_flagged` count, and a
    list with nothing left is the existing "none eligible" state.
  * `exclude_quality` is a conjunction of `{quality_flags: {$ne: flag}}`, because `$nin` and `$nor`
    are invalid on the KV Store ("The provided query was invalid"; checked on Splunk 10.2.9).
    `$ne` matches an array field that does not contain the value and a document without the field.
  * **Migration (no automatic summary rewrite).** `SUMMARY_VERSION` is 6. Migration 0001 used to
    embed the version in its id, so a bump rebuilt every summary on the first start after an upgrade.
    Its id is now pinned to `0001_catalog_summary_v5`; a 0.9.0 start therefore does **not** rewrite
    the catalogue. The new migration `0004_catalog_facets_v3` writes only the facets document
    (cheap, no catalogue write), which carries `summary.outdated`. The operator presses **Reindex**
    (Content Administration → Catalogue summaries, or `POST catalog/reindex`), which re-derives
    summaries from the stored raw records, with no download.
  * **Degradation before Reindex.** A document summarised before 0.9.0 has no `wave`,
    `analytic_stories` or `data_sources`, so those three filters skip it and never error. The
    catalogue, Overview and Administration show an amber hint ("Reindex needed ...", N of M) while
    `outdated > 0`, and an empty result under a wave/story/data-source filter says why. The provider filter,
    `exclude_quality`, `provider_twin` and the twin links work without Reindex because `provider`,
    `quality_flags` and `spl_hash` exist in the version 5 summary. Existing filter URLs are
    untouched: every parameter that existed keeps its meaning.
  * Invalid input is refused as before (`invalid wave`, `invalid quality flag`, tokens with control
    characters), never a server error.
* **D-059 parity.** Every new filter is part of `build_query` and therefore of both the join
  path (`_key $in`) and the scan path; the parity tests now run the join and scan paths with
  provider, wave, story, data source, `exclude_quality` and `provider_twin`, for every sort and a
  page that is not the first (`tests/unit/test_provider_navigation.py`). The row-limit and
  join-bound behaviour of D-059 and D-065 is unchanged.
* **B-18 Plan deployment.** The selection box, review state and deployment form are still the same
  code with the same permissions, guards and requests; they now sit in one panel after the content
  sections (after References, before Provenance), collapsed by default. A status row above the
  button shows selection, readiness, deployment state, live saved-search state, drift and
  "provider content changed" without expanding, together with the actions the user can take now.
  The button is a real `<button type="button">` with `aria-expanded` and `aria-controls`; the "Your
  selection" and "Plan deployment" jump links and the `#ucm-sec-selection` / `#ucm-sec-deployment`
  hash open it. Nothing about the deployment workflow, allowed actions or REST routes changed.
* **Latency, before (0.8.9) and after (0.9.0).**
  * Lab REST, 270 active use cases (141 Fenre, 129 ESCU), 2,359 documents, median of 9 runs:
    first page 20 ms before and 19 ms after; `domain=security` sorted by criticality 20 and 19;
    `quality=duplicate_spl` 20 and 18; `availability=ready` 27 and 27; `q=powershell` 20 and 20;
    status any, offset 2000: 28 and 28; `catalog/facets` 11 and 11. New filters after, median
    ms: `provider=escu` 20, `wave=crawl` 20, `story` 18, `data_source` 18, `exclude_quality` 20.
  * Synthetic corpus (`tools/perf_catalog.py --escu`, real KV Store, lab documents plus 20,000 and
    47,000 copies, so 22,359 and 49,359 documents, hashes salted so no copy twins a real record),
    median ms before → after, 5 runs. 22,359 documents: first page 89 → 85, `domain` sorted by
    criticality 78 → 78, `mitre` 64 → 64, sourcetype 62 → 63, offset 15,000 100 → 110, page
    without total 34 → 34. 49,359 documents: first page 204 → 177, domain sort 211 → 157,
    mitre 171 → 116, sourcetype 163 → 113, offset 15,000 237 → 198, page without total 92 → 64 (the
    0.8.9 figures were measured with the tool run from a second checkout; the difference at
    49,359 is noise between runs, not an improvement the change should be credited with). New
    filters at 49,359 documents: provider 113, provider plus domain 155, wave 179, story 106, data
    source 114, `exclude_quality` 163, provider plus availability 24.
  * Facets: reading the stored document 8 ms. Recomputing them (one fields scan of the catalogue,
    which now also reads provider, wave, stories and data sources) costs more: 375 → 514 ms at
    22,359 documents and 917 → 1,092 ms at 49,359. The post-pass (derived flags and facets) is
    1,092 → 1,125 ms and 3,006 → 2,303 ms (the larger corpus' 0.8.9 run had one slow write
    batch, max 5,076 ms). The post-pass runs on every sync, import and reindex, never on a list request.
  * Reindex on the lab: 12 s for 2,359 documents (5 ms per document); it is synchronous.
* **Migration verified on the lab.** 0.8.9 with 2,359 documents (270 active) upgraded to 0.9.0:
  the worker applied `0004_catalog_facets_v3` only, all summaries stayed at version 5,
  `summary.outdated` was 270, `wave`, `story` and `data_source` returned 0 results without error,
  `provider`, `exclude_quality` and `quality` filters returned results. After Reindex: all 2,359 at
  version 6, `outdated` 0, waves crawl 130, walk 10, run 1, 52 stories, 79 data sources, and a second
  Reindex left the catalogue identical.
* Risks and limits, stated: twin detection needs the same SPL after whitespace normalisation; a
  rewritten search with the same meaning is not a twin. Authority is a provider-level statement.
  Reindex is synchronous (about 5 ms per use case, about 4 minutes at 49,000) and blocks one REST
  call. Facet values are capped (top 600 stored, 30 per record), and names with a comma lose it.
* Security picture: unchanged. No new route, capability, setting, dependency or collection; no SPL
  refusal, approval control, capability check or ACL was relaxed. All new text is built with
  `ucm.el` and text nodes. Python 3.9 compatible, stdlib only. The build number is 12.

## D-067 ES and ESCU read-only hand-off, and the populated check for CIM data models
*0.9.1 (B-10, W1, W9, N5; issues #4 and #13).*
* Context: ESCU detections are alerts that Enterprise Security (ES) is built to run: their
  stanzas carry `action.notable` and `action.risk`, and ES Content Management enables, tunes
  and groups them. A SUN deployment is a plain scheduled saved search owned by the scheduler
  account (D-051). On an ES search head the two would run side by side and the SUN copy would
  have no notable or risk action. The product has no ES lab, so everything that needs ES to be
  installed is built from documentation and mocks and is stated as unvalidated.
* **Rule that does not move.** SUN does not create ES-managed content, writes nothing into
  another app, and adds no output mode. Alerts stay `es_only` in the sense of D-052 and #4:
  an ES output mode (findings, notable events, risk) is still not built; it needs an ES lab.
  No SPL refusal, approval control (four-eyes, no self-approval), capability check or ACL
  was relaxed, and no bypass was added. The only new policy surface is a read.
* **Detection (read-only, system token).** `platform/security_content.py`:
  `GET /services/apps/local/<app id>` for ES (`SplunkEnterpriseSecuritySuite`; the id and
  releases 8.x were checked on the Splunkbase API, app 263, and the ES 8 documentation; no
  different id was found for ES 8) and for ESCU (`DA-ESS-ContentUpdate`, 6.11.1 on the lab,
  verified). A disabled app is `disabled`, a 404 is `not_installed`, any other read failure
  (403 included) is `unverified` with a reason and is never read as "not installed". The
  reader runs only with the handler's system session (a viewer cannot read other apps) and
  never raises. Reads are cached for 60 seconds in the handler process. No new route: the
  result is `security_content` in `GET platform` and `escu_handoff` in `GET usecase`.
* **Platform card.** Content Administration → Platform has a row "Security content apps"
  ("Enterprise Security 8.x installed; ESCU 6.11.1 installed", "not installed" or
  "unverified (reason)"). The brief called it the Overview platform card; Overview has KPI
  cards and the scheduler card, and the platform capabilities card is in Content
  Administration, so the row is there. Both pages read the same `platform` response.
* **ESCU use-case card.** The saved search ESCU shipped for a record is read with
  `GET /servicesNS/nobody/DA-ESS-ContentUpdate/saved/searches/<stanza>`; the stanza name is the
  `stanza` the importer stored in `provider_extras`, else `ESCU - <title> - Rule`. The card
  shows `enabled`, `disabled`, `not_found` or `unverified`, the cron schedule, the time range
  and whether the stanza has the notable and risk actions. Wording by case: ES installed:
  "enable it in ES Content Management"; ESCU without ES: "the shipped search is disabled (or
  enabled) and nothing manages it; SUN can deploy an independent copy"; stanza missing in the
  installed ESCU: say so; ESCU not installed: no shipped search to enable; unreadable: "do not
  assume it is disabled". Cached for 60 seconds per stanza.
* **Deep link.** With ES installed the card links to the ES app's Content Management page,
  built from the app id and the view name `ess_content_management`, as a same-origin URL from
  the current page path (`isSafeHref` still only allows same-app view names, `?`, `#` and
  http(s), so a cross-app link is assembled in the card and refused for any app id that is not
  a plain identifier). The path is not verified on any ES version and the card says so ("the
  exact path varies by ES version"). The ES 8 menu route (Security content, Content
  management) is given in words.
* **Parallel-copy warning.** The Deployment panel shows a non-blocking warning for an ESCU
  use case when ESCU's stanza is enabled or ES is installed. It is text only: Deploy, Enable,
  four-eyes and every gate are the same. The existing acknowledgment is `review_commands`
  only, and no free-text acknowledgment exists, so no new one was added. What is recorded:
  the draft revision carries `parallel_copy` (`warned`, `es_installed`, `escu_enabled`,
  `stanza`, `stanza_state`, `read_at`) and the draft audit event carries the same key; they
  are absent when no warning applied. The approver sees it with the revision.
* **Coverage semantics (Q-3).** "Enabled in ES" and "enabled in ESCU" never count as enabled in
  SUN coverage. Coverage counts searches SUN deployed; the card says so in one sentence and
  Coverage is not changed.
* **What was validated, what was not.** Verified on the lab (Splunk 10.2.9, ESCU 6.11.1, no
  ES): ESCU detection and version, the real stanza state, cron, time range and actions of a real
  ESCU saved search (compared with the REST value), the not-found case, the viewer path
  (the viewer sees the card though cannot read the ESCU app), the draft without a warning. Mocked
  in unit and JS tests only: ES installed (ES 8 version strings, the link, the "enable it in ES"
  wording, the warning with ES), a 403 on the app list, a non-admin caller, unreadable stanza,
  a stanza that appears or disappears between reads. These cases are unvalidated. If ES is
  found to use another app id or another Content Management route, the constants
  `ES_APP_IDS` and `CONTENT_MANAGEMENT_VIEW` are the only places to change.
* **Issue #4.** The issue stays open for the ES output mode. Its decision note is: until an ES
  lab exists SUN hands off to ES Content Management instead of writing ES content; a future
  output mode must not weaken the governed deployment and must be built against a real ES 8.
* **Issue #13, populated check.** Decision on the open question in D-065: a CIM data model that
  is installed stays `met` with code `model_present`, whatever the check finds, so no score and
  no recommendation changes. The check adds a separate `populated` value shown next to it.
  * Where it runs: the discovery job (system dispatch path, same as the pair scan), after the
    model inventory. One search per model: `| tstats count from datamodel=<model> where
    earliest=-24h`, run in the model's own app namespace so app-scoped models are visible.
    The name must be a plain identifier (`[A-Za-z0-9_.-]`, up to 80 characters); no other name
    reaches the search string.
  * Which models: those a catalogue requirement or a local datamodel mapping references, then
    the models of the CIM app (`Splunk_SA_CIM`), by name, up to `populated_max_models` (30).
    Others are `unverified` with the reason `not_referenced`. On the lab, which has no CIM add-on,
    the two internal models are therefore `not_referenced`.
  * Bounds: a per-search time limit (`max_time = populated_timeout_seconds`, 30, the search is
    finalized by Splunk; `timeout` on the oneshot is only the job's time to live, measured), a
    total budget of half the discovery job timeout, and a stop after three consecutive
    failures. A finalized search that counted 0 is `unverified` (`timeout`), never `no`, because
    a partial count of 0 proves nothing; a finalized search that counted more than 0 is `yes`.
  * Result per model: `yes` (count above 0), `no` (the search ran to completion and the count
    is 0) or `unverified` with a reason (`check_disabled`, `not_referenced`, `model_cap`,
    `time_budget`, `timeout`, `search_failed`, `search_unavailable`, `stopped_after_failures`,
    `no_result`, `invalid_name`). Stored additively on the data model document of the
    discovery data (`populated`, `populated_reason`, `populated_count`, `populated_window`,
    `populated_at`) and as `totals.populated` on the job. Documents from before 0.9.1 have none
    of these and read as `unverified` ("predates the check; run discovery again"). No schema
    migration.
  * Shown: a separate chip on the CIM requirement ("populated: yes / no / unverified") with the
    sentence, a line in the readiness explanation and the same sentence in the recommendation
    reasons. `met` still means "the model definition is installed". A model with `no` is still
    `met`; it is a hint that the data is not CIM-tagged or the model is not accelerated.
  * Limits, stated: `yes` means events matched the model's constraints in the last 24 hours at
    discovery time; it does not say the fields a search needs exist, that acceleration is
    current, or that the sourcetype is tagged for the needed dataset. For a model that is not
    accelerated the search runs the model's constraint search, which can be slow; the limits
    above bound the cost. The window is the discovery time, not the assess time.
  * Setting: `[discovery] populated_check` (default `true`), `populated_max_models` (30) and
    `populated_timeout_seconds` (30), in `ucm.conf.spec`, the default `ucm.conf` and the config
    DEFAULTS. With the check off, the models are `unverified` with `check_disabled` and no model
    search runs.
  * Lab result: temporary models, one matching `index=_internal` and one matching a sourcetype
    that does not exist, were `yes` and `no`; a model nothing references was
    `unverified/not_referenced`; with the setting off, `unverified/check_disabled`; readiness for
    the same use case was `met` in both cases with the same score (live tests
    `LivePopulatedTest`). The models and mappings were removed.
* **Housekeeping.** The live macro-probe test now creates a uniquely named lookup and deletes it;
  the leftover `ucm_probe_own` saved search and `sun_live_probe.csv` were removed from the lab.
  **Reindex stays synchronous:** a background job needs a new job document type, a worker
  branch, status and cancel endpoints, polling in the UI and a decision about which token
  writes the catalogue, so it was not simple with the existing job mechanism (a draft is in
  `docs/ISSUES_PENDING.md`).
* Security picture: new system-token reads, all read-only: `apps/local/<ES and ESCU app id>`,
  and `saved/searches/<ESCU stanza>` in the ESCU app namespace (name length-limited, control
  characters refused). The result is visible to every app user (a viewer sees the card), carries
  names, versions and flags and never the stanza's search text. One new search shape in
  discovery (`tstats count from datamodel`) for a validated model name, with a time limit. No
  new route, capability, collection or dependency; no SPL refusal, approval control, capability
  check or ACL was relaxed. Python 3.9 compatible, stdlib only. The build number is 13.

## D-068 Leading command names in the SPL guard, a scheduler role that cannot write, acceleration read from the listing, licence

*0.9.2 (Sprint 13 of the 2026-11 roadmap; research findings N-1, N-2, N-6, N-7, N-8, N-9).*
* Context: an isolated research run on Splunk Enterprise 10.2.9 (2026-11-25) showed that Splunk
  runs the first word of a bracket as a command when it is a command name, and that neither guard
  saw it. `| makeresults count=3 | appendpipe [ collect index=x ]` wrote 3 events (interactive and
  scheduled), `append [ outputlookup f.csv ]` emptied an existing lookup, and `append`,
  `appendcols`, `union`, `join`, `multisearch` and an unpiped `map search="collect ..."` ran
  `collect` too. Splunk's `/services/search/parser` lists only the outer commands
  (`makeresults, eval, appendpipe`), so only the static analysis can see them. A role with only
  `search` and `schedule_search` could write because Splunk's `[default]` stanza grants
  `run_collect`; `ucm_scheduler` imported `user`, which also grants `output_file`, `run_dump`,
  `run_sendalert`. D-062's claim that subsearch side effects were refused was therefore wrong for
  this position.
* **Decision, guard.** `analysis._split_pipeline` marks the first segment of a bracket as `sub`
  (before: `level`, read as an implicit `search`). `_segment_command` resolves the command of every
  segment, and Python and JS share the rule:
  * `sub`: a word followed by a comparison (`delete=1`) stays a search term; otherwise a side-effect,
    indirect or generating command name (`analysis.GENERATING_COMMANDS`) is that command; inside
    `appendpipe [ ... ]` (a subpipeline, `_SUBPIPELINE_HOSTS`) every first word is a command, so an
    unknown one needs review.
  * `level` (start of the search, of a `map` string, of a search sent without `search`/`|`): a
    side-effect or indirect command name is that command; anything else stays `search`.
  * `INDIRECT_COMMANDS` moved to `analysis` (policy re-exports it); the JS guard carries
    `GENERATING_COMMANDS`, checked equal by `GuardListsTest`. `map` is found with the same resolver,
    so `[ map search="..." ]` is analysed as well.
* Evidence: unit tests for every variant run on the lab (`LeadingCommandTest`, uppercase and
  no-space forms, `delete`, `sendalert`, `dump`) and the Python/JS parity corpus extended with them.
  Corpus run (old and new code, static analysis): Fenre `0e21f019` and ESCU 6.11.1, 21,985 primary
  and CIM searches: **0** changes in side effects, indirect, unknown or hidden. 22 searches now list
  `mstats`, `tstats` or `inputlookup` instead of `search` for the first word of a subsearch, which is
  what Splunk runs; their lint findings are unchanged.
* Residual: an add-on command written as the first word of an `append`/`join`/`union` subsearch is
  still read as a search term (the guard cannot know every add-on command). The role below is the
  barrier for that case.
* **Decision, scheduler role.** `role_ucm_scheduler` no longer imports `user`. Measured on the lab:
  a role that imports `user` and sets `run_collect = disabled` / `output_file = disabled` still holds
  both (effective capabilities from `authentication/current-context`) and wrote with
  `appendpipe [ collect ]`. A role without imports that lists `search`, `schedule_search`,
  `get_metadata`, `input_file`, `list_metrics_catalog`, `run_custom_command`, `srchIndexesAllowed = *`,
  `srchIndexesDefault = main` and `run_collect = disabled`, `run_mcollect = disabled` searched normally
  and got "insufficient privileges" for `appendpipe [ collect ]` and `outputlookup`, and "capability
  run_sendalert required" for `sendalert`. That is the shipped role. `run_custom_command` stays because
  add-on commands in approved searches need it; they are reviewed at approval. Internal indexes
  stay excluded as before (`*` never matches them, D-063). `tests/unit/test_scheduler_role.py` and
  the live `LiveSchedulerRoleTest` check it. An operator who extended the role through `user` has to
  add those grants to `ucm_scheduler` directly (operator guide §4).
* **Decision, acceleration.** `GET /services/data/models` on 10.2.9 reports `acceleration` as a
  top-level boolean (and `acceleration.earliest_time`); `eai:data` has no `acceleration` key;
  `datamodel/model/<name>` returns it as a JSON string. Discovery read only a dict inside `eai:data`,
  so every model was `accelerated = false` and `summariesonly=t` requirements were `not_accelerated`.
  `_is_accelerated` now accepts the boolean, the JSON string and the old dict; the model's app is
  taken from `acl.app` first. A trimmed real response is `tests/fixtures/rest/data_models_10_2_9.json`
  (an accelerated temporary model, created and deleted on the lab). Discovery stores
  `acceleration_earliest` with the model. A CIM model in `Splunk_SA_CIM` was not available on the lab;
  the app attribution for it is unverified.
* **Paging (N-7).** Not a server defect: every list caps the page at `[catalog] max_page_size` (100)
  and returns the effective `count`; a client that advanced the offset by the requested 500 read 7
  pages of 100 from 3,271 rows (700) and stopped. Lists now return `next_offset` (the offset of the
  next page, or `null`) next to `has_more`; `tests/unit/test_paging.py`.
* **`spl_hash` (N-6).** D-066 said the twin lookup used an indexed field; `collections.conf` declared
  neither the field nor an index. Both are declared now (`accelerated_fields.by_spl_hash`).
* **Licence (N-8).** The repository and the package carry `LICENSE` (proprietary, all rights reserved,
  the owner's choice pending; equal to the legal position without a file) and
  `THIRD_PARTY_NOTICES.md`: Fenre (MIT; the app ships `uc.schema.json` verbatim, now with Fenre's
  `LICENSE` next to it; test fixtures are verbatim records) and ESCU/`security_content` (Apache
  License 2.0; no ESCU content is shipped; bundles built from an ESCU package keep that licence).
  `app.manifest` names the licence. `LicenceFilesTest` keeps the package copies equal. The product
  research of 2026-11 used other apps for ideas only; nothing of theirs is in the repository.
* Drift (N-9): `ARCHITECTURE.md` now says the first 1,500 characters of the description are
  searched; `config.py` defaults for the deployment time range equal `ucm.conf` (`-20m@m`, `-5m@m`).
* No route, collection or dependency was added; no refusal was relaxed. Python 3.9 compatible,
  stdlib only. The build number is 14.

## D-069 Operational health: dispatch failures, health and schedule advisories, cron jitter

*0.9.3 (Sprint 14 of the 2026-11 roadmap; research findings F-05, F-18).*
* Context: run status (D-031) counted scheduler lines with a `status`. On Splunk 10.2.9 a scheduled
  search that Splunk refuses before it runs writes an `ERROR` line in `sourcetype=scheduler` with
  only `savedsearch_id="<owner>;<app>;<name>"` and `message` (no `savedsearch_name`, no `status`).
  Measured on the lab with two probes owned by `ucm_scheduler`: `| makeresults | collect ...`
  ("Error in 'collect' command: You have insufficient privileges") and a missing lookup ("Could not
  construct lookup"), one line per minute each, nothing else. Both were shown as "no runs". A
  search Splunk's parser rejects (`nosuchcommand`) cannot be saved at all (400), so it never gets
  this far.
* **Decision, health.** `HEALTH_SPL` reads both forms (`savedsearch_name="SUN - *"` in the app, or
  `savedsearch_id="*;sunavigator;SUN - *"`), names the row from either, and counts lines without a
  status as `dispatch_errors` with `last_error` and `last_error_time`; it also returns the last skip
  reason and the p90 and maximum run time. `classify` returns the new status `failing_dispatch`
  when the latest dispatch error is newer than the latest run (or there are errors and no run).
  Coverage's *operational* level keeps requiring `operational`, so a failing search is no longer
  counted there. Advisories are findings with a code, severity, message and evidence
  (`spl/findings.py`, shared with the schedule advice): H001 dispatch errors, H002 skipped ≥ 20%
  of runs, H003 p90 run time above the cron interval, H004 maximum run time above it. They never
  change a status. Evidence: `LiveDispatchHealthTest` (missing lookup, read through `HEALTH_SPL`
  as `failing_dispatch` with H001), unit tests in `test_frameworks.py`; the lab's one healthy
  deployed search still reads `operational` with no advisory.
* **Decision, schedule advice.** Saving a draft stores `schedule_advisories` on the revision
  (`deployment/schedule.py`): S001 every-minute cron, S002 window shorter than the interval (gaps),
  S003 window longer than the interval without suppression (double alerts), S004 `latest=now`
  (late events), S005 interval not derivable. The interval is computed only for minute/hour step
  and list forms; anything else is S005, not a guess. Advice is informational and does not block
  submit or approval.
* **Decision, cron jitter.** `[deployment] cron_jitter = true` (default): a draft that does not set
  `cron` and whose default is `*/N * * * *` gets `o-59/N * * * *`, with `o = sha256(use case key) mod
  N`, so the offset is stable per use case and searches spread over the interval. An explicit cron
  is never changed; existing revisions are not rewritten. Drift checks compare against the stored
  revision, so jittered searches do not report drift.
* Not done: health for searches deployed outside SUNavigator, and alerting on a health change
  (both need a product decision on notification channels).

## D-070 Data evidence beside readiness, 30-day freshness, the environment health panel and the summary check

*0.9.4 (Sprint 15 of the 2026-11 roadmap; research findings F-04, F-06, F-08, F-19 part).*
* Context: readiness answers "is what the content needs installed and configured". It did not say
  whether the data the search reads was ever seen: a use case whose data model is installed but
  empty, or whose sourcetype stopped a month ago, read as ready. Research on the lab also showed
  that a data model can be accelerated with its summary built and still answer `summariesonly=t`
  searches with nothing when the summary is empty (the summary entry does not exist until the first
  build, which the old check never looked at).
* **Decision, data evidence (`readiness/evidence.py`).** A separate dimension, stored with each
  assessment as `data_state` and `data_evidence`: `seen`, `partial`, `none`, `unverified`,
  `not_applicable`. Built from the stored requirement results only (no search). Sourcetype and index
  requirements count as seen when present, missing when not found, stale when partial; a data
  model counts as seen only when its populated check says `yes`, missing when `no`; sampled fields
  count as seen or missing. Informational requirements, collapsed any-of members and non-data
  types are left out. It never changes a readiness state, score or coverage. The engine version is
  `ucm.readiness/5`, so every stored assessment is recomputed once (the worker queues it).
  The recommender leaves out use cases whose data state is `none` (`excluded.no_data_seen`) and
  its reasons say what data it found. Recommender formula `ucm.recommend/2`.
* **Decision, freshness (F-08).** Discovery runs two more bounded tstats passes over the indexes it
  already searched: events per pair over `[discovery] freshness_days` (default 30, `0` disables),
  and events stamped more than five minutes in the future (`earliest=+5m latest=+10y`). A pair seen
  only in the longer window is stored `stale_from_start` with `window_count` 0, so readiness reads
  the source as stale instead of not found. Index and pair documents gain `volume_30d`,
  `future_count`, `future_last_time`. A failed pass is counted in the totals and does not make the
  job partial. The pass adds at most two searches per index group of 40.
* **Decision, summary check (populated.py).** For an accelerated model whose populated check says
  `yes`, discovery runs `| tstats summariesonly=t count ... earliest=-24h` and stores
  `summary_count`. Measured on the lab (10.2.9, a temporary accelerated model created and deleted):
  the summary-only count was 318,485 against 319,119 for the full count, so the summary was built;
  a model whose summary is empty answers 0. The environment health panel reads
  `summary_built`, `summary_partial`, `summary_not_built`, `no_data`, `summary_unverified` or
  `not_accelerated`. A failed summary search leaves the count unset (unverified), never zero.
* **Decision, environment health (`discovery/health.py`, `GET ucm/environment/health`).** A read-only
  panel built from the last discovery: CIM add-on version and accelerated models, data-model summary
  states, CIM index macros (their definition is now stored, only for `cim_*_indexes` macros, and an
  unconstrained one is flagged), enabled indexes without data, sources that stopped before the
  window, future-dated sources, and active sourcetypes that no requirement and no mapping names
  (the review list for unmapped sourcetypes). Every list is capped at 50 and says so. Readable by
  every app user, like the other read routes; it reads no raw events.
* **Decision, field profile (`discovery/profile.py`, collection `uc_field_profile`; F-07).** Discovery
  profiles the fields that active use cases require, one search per sourcetype, against the index that
  holds most of its events in the discovery window. Each search takes the newest `profile_sample_events`
  (default 1000) events of the last 24 hours and counts, per field, the events where the field is
  present and non-blank (fill rate) and where it holds a placeholder (`-`, `N/A`, `0.0.0.0`, ... configurable).
  Only counts, rates and the sample size are stored; no event value leaves the search. Bounds:
  `profile_max_sourcetypes` (busiest first), `profile_max_fields`, `profile_timeout_seconds` per search and
  `profile_budget_seconds` per job; anything beyond a bound is counted as skipped in the job totals
  (`field_profile`). `field_profile = false` turns it off.
* Readiness uses the stored rates as field evidence: a field with a fill rate below 0.5, or a placeholder
  rate above 0.2, is treated as missing data and listed in `missing_fields`. A field that was never
  profiled stays unverified. Readiness reads the last profile; it does not run a search.
* Not done in 0.9.4 (listed as open): the "open in search" link with resolution hints (F-19) and the CIM
  field reference. They need their own review of what the drilldown may run.
* Evidence: `tests/unit/test_data_evidence.py`, `test_freshness.py`, `test_environment_health.py`,
  `test_populated.py` (summary search), `test_field_profile.py`; the lab check above, which ran the
  profile search against `_internal` `splunkd` on Splunk 10.2.9 (`tests/live/test_live_splunk.py`
  `LiveFieldProfileTest`).

## D-071 Licence: Apache License 2.0 for SUNavigator's own code, content and documentation

*0.9.4 (owner decision, 2026-11-25; supersedes the licence statements in D-068 and the Sprint 13 notes).*
* Context: the repository was public with no licence, and the first proposal (a proprietary
  "all rights reserved" licence) did not match the owner's aim: the app should be usable by everyone,
  without limits, including building on it and selling it.
* **Decision.** SUNavigator is released under the Apache License, Version 2.0 (`LICENSE`, the
  unmodified licence text; `NOTICE`, the copyright and third-party attribution). Reasons: it allows
  free use, modification, redistribution and commercial use without requiring derived works to be
  open; it grants patents explicitly; and it is the licence of ESCU, so ESCU-derived bundles
  (`tools/ucm_cli.py build-escu-bundle`) match the outer licence. MIT would also have been acceptable;
  Apache-2.0 was chosen for the patent grant.
* Unchanged: Fenre's use-case content stays under its MIT licence (`content/fenre/LICENSE`), and
  `THIRD_PARTY_NOTICES.md` lists it. The copyright line in `NOTICE` names the contributors and the
  repository, not an individual.
* Consequence: anyone may fork, modify, sell or embed SUNavigator. They must keep the licence and the
  `NOTICE` attribution, and state changes where the licence requires it (Apache-2.0 sections 4 and 5).
  No warranty is given (section 7).
* The repository visibility is public and stays public (owner decision, 2026-11-25).

## D-072 Owner decisions of 2026-11-25: no data lowers the score, macro help, email and webhook actions, Fenre findings stay in the repository

*0.9.5 (owner decisions; they close the open questions in the expanded assessment, section 12).*

* **Decision, an installed but empty data model is `partial` (supersedes the informational wording of D-067 and issue #13).**
  When discovery's populated check found no events in 24 hours, the CIM requirement is `partial` (code
  `model_empty`, weight 0.5) instead of `met`. The explanation and the recommendation reason say the model holds
  no events and tell the operator to check data ingestion: that the sources which feed it are sending, that their
  add-ons tag and normalise events to it, and that the scheduled account can read the indexes. `unverified` and
  `yes` are unchanged. Engine `ucm.readiness/6` recomputes every stored assessment once. The check is a
  24-hour snapshot taken at discovery; a model that is quiet at night reads `no` until the next discovery.
* **Decision, macro help, not macro creation (answers issue #10; Option 1 without a link).** No "Add Macro" button
  and no write path. A macro requirement that is not met or only app-scoped gets a "How to create this macro"
  section with the steps (where to open Search macros, the exact name and argument count, what the definition is,
  sharing, re-run discovery) and a warning that an empty definition would read as met while returning nothing. The
  status badge has a tooltip saying SUNavigator never creates or changes macros. No deep link is built because the
  Splunk Web path is not verified across versions.
* **Decision, email and webhook actions are chosen by the drafter and decided by the approver (answers issue #28).**
  * The draft may carry `actions`: an email (recipients, optional subject and message, link to results) and/or a
    webhook (URL). They are frozen in the revision like the SPL.
  * Destinations are limited by `[actions]` in `ucm.conf`: `email_domains` and `webhook_hosts` (exact or
    `*.example.com`), both empty by default, so nothing can be sent until an administrator names them. `enabled`
    is a master switch, `webhook_allow_http` is false (https only), `max_recipients` is 10, and
    `require_suppression` is true.
  * Rules: actions need the Alert type and a "Suppress repeats for" period (so one condition cannot send on every run);
    results are never attached (`sendresults`, `sendcsv`, `sendpdf` and `inline` are written as 0 and checked for
    drift); script, log-event and every other action kind is refused, not ignored; subject and message are single
    lines; webhook URLs may not carry credentials or fragments.
  * Approval: the approver sees every recipient and URL on the revision, and approving needs
    `acknowledge_actions` (the same mechanism as `acknowledge_commands`). The acknowledgment stores a digest of the
    actions; deploy refuses a revision whose actions changed after it. Without four-eyes
    (`require_approval = false`) the submitter acknowledges. The submitter still cannot approve their own revision.
  * The allowlists are checked again at deploy, enable and rollback, so tightening them stops an old approval.
  * Drift: the frozen actions, recipients, subject and webhook URL are compared with the saved search; a revision
    from before 0.9.5 keeps the old rule (any action is drift). The audit trail records counts, mail domains and
    the webhook host only, never the webhook path, which often carries a token. The revision, the export and the
    saved search do contain the full URL: treat them as secret-bearing.
  * Not built: result attachment, per-recipient approval, templates, and any change to Splunk's mail server.
* **Decision, the Fenre findings (answers issue #20).** The findings F-01 to F-11 stay documented in this repository
  (`docs/upstream/FENRE_FINDINGS.md`, issue #20). They are not sent to the Fenre project by SUNavigator's
  maintainers.
* Open and unchanged: an ES 8 lab (#4, #27) is provided by the owner later; the compliance scope (Sprints 19 and 20)
  and the lab scheduler role follow the recommendations in the assessment (coverage, not assessed compliance; the
  role change is made on the lab only).
* Evidence: `tests/unit/test_actions.py`, `test_populated.py`, `tests/js/test_actions.js`, `test_handoff.js`; the
  lab check on Splunk 10.2.9 (`LiveActionsTest`: draft, refusal without acknowledgment, deploy disabled, the keys read
  back, drift on a changed recipient, removal in a later revision).

## D-073 ESCU depth: enrichment from security_content, event-level data check (Sprint 16)

*0.9.6 (Sprint 16).*

* **Decision, the ESCU bundle may carry facts from `security_content` (answers findings on ESCU depth).**
  * `tools/ucm_cli.py build-escu-bundle --security-content <checkout>` loads a pinned checkout offline (PyYAML is a
    build-machine dependency only; the app never reads YAML) and merges, per detection id, additive fields into the record:
    `status`, `dataSourceDetails`, `supportedTA`, `drilldowns`, `riskEntities`, `tests` (links only), `macroDefinitions`,
    `howToImplement`, `knownFalsePositives`. Every field is length-bounded, links must be `https`, field and value names
    are pattern-checked, and the input record is never modified. A detection without a match is left as it was.
  * The checkout's commit id is appended to the bundle's `source_ref`. The normalizer is `escu-1.2.0`.
  * Nothing is copied from proprietary Splunk apps. `security_content` is Apache-2.0 (THIRD_PARTY_NOTICES.md); SUNavigator
    ships none of it, the bundle is built by the operator, and attack data is never downloaded.
* **Decision, data sources become recommended requirements.** A named data source gives a *sourcetype* requirement
  (confidence medium) and, when it has an event separator, an *event_condition* requirement (confidence low). A macro whose
  definition is exactly `sourcetype=<name>` gives a sourcetype requirement. Recommended, not required: the SPL remains the
  authority on what a search reads.
* **Decision, event-level check (finding F-10).** Discovery checks each distinct (sourcetype, field, value) the active
  catalogue names against the busiest index of the sourcetype: `search index=I sourcetype="S" "VALUE" FIELD="VALUE"
  earliest=-Nd | head 100 | stats count`. The quoted term lets the index narrow events before the field is evaluated.
  Bounds: `event_max_checks` 100, 30 s per search, 300 s in total, window `freshness_days` (7 if 0). Only the count
  is stored (`uc_event_check`). A failed or empty search is counted as an error and stores nothing.
* **Decision, never worse than partial.** Events seen: *met*. Sourcetype present, event type not seen: *partial*
  (`event_not_seen`), because rare events are normal. Sourcetype absent: *unverified*. Not checked (off, beyond the limit):
  *unverified*. Data evidence treats partial as missing, so the data state shows the gap and the recommendation names
  the add-on's input settings to check.
* **Decision, deprecated upstream.** A record whose upstream status is `deprecated` gets the quality flag
  `deprecated_upstream` (hide-able like the others) and a warning on the page. Deprecated detections that ESCU's own
  `.conf` marks are still left out of the bundle, as before.
* **Fix, the field profile never ran (found while building the event check).** `SearchClient.oneshot` accepts only
  generating searches (a leading `|`), and the profile search of 0.9.4 began with `search`, so each profiling search was
  refused, counted as an error and stored nothing. Readiness fell back to the older sample rule, which is why nothing
  looked wrong. Both searches now begin `| search`, and `LiveEventCheckTest` runs the profile and event passes through the
  real search client. After upgrading, run discovery once to fill the field profile.
* Not built: a download of test data or an automatic replay of it; an index-wide event search without a bound; reading
  `security_content` in the app.
* Evidence: `tests/unit/test_escu_enrich.py`, `test_event_checks.py`, `tests/js/test_guidance.js`; on the lab
  (`LiveEventCheckTest`, an enriched ESCU 6.11.1 bundle imported and checked).

## D-074 Brownfield and navigation: graded coverage, data maturity, detections that already run (Sprint 17)

*0.9.7 (Sprint 17).*

* **Decision, graded coverage (finding F-14).** Each technique cell gets a grade: the best single use case on it, its level
  weight times how directly it maps. Level weights: catalogue 0, ready 0.25, deployed 0.5, enabled 0.9, ran without error
  1.0. Match weights: this technique 1.0, through a sub-technique 0.6, through the parent technique 0.4. The best use case,
  not a sum, so many weak detections never add up to a strong one. The counts, the per-level percentages and the D-031
  roll-up are unchanged; the grade is shown beside them (cell tooltip, a *Graded coverage* card, the average over all
  techniques). The weights are SUNavigator's own judgement and are listed on the page, not a Splunk or MITRE measure.
* **Decision, coverage gaps.** The matrix response lists three buckets, first 300 each: data is ready and nothing is
  deployed (the shortest path to coverage), content exists and no use case is ready, and no content in the catalogue.
* **Decision, data maturity is SUNavigator's own scale.** *Raw* (events only), *normalized* (reads a data model),
  *enriched* (also reads a lookup) and *correlated* (reads Enterprise Security data or three or more sourcetypes). It is
  derived from the requirements of a use case, shown as a catalogue facet, and says nothing about Splunk's own definitions.
  A use case that reads no data has no level. Summary version 7 and facets version 4: run **Reindex** once (migration 0005).
* **Decision, catalogue and use-case navigation.** An information strip per provider (version, count, import date), a
  button that copies the address with the current filters, and on a requirement that is not met a specific hint and a
  bounded search (`tstats` or `| search`, built from validated names, opened in Search in a new tab).
* **Decision, detections that already run (finding F-13).** Discovery lists the saved searches the discovery account can
  read in other apps and, for each, computes the hash of its text (the catalogue's `spl_hash`). Candidates are catalogue use
  cases with the same hash (*same search text*), or the same normalised title (`ESCU - ` and ` - Rule` removed) with
  (*same title and technique*) or without (*same title only*) a shared ATT&CK id from the correlation search's
  annotations. The result is a **proposal**; a person with `ucm_run_discovery` accepts one candidate, rejects or resets it.
  * Only the app, name, owner, sharing, enabled and scheduled flags, the hash, technique ids and the candidates are stored
    (`uc_external_matches`). The search text is hashed and dropped, so no role can read another app's search through
    SUNavigator. Searches in SUNavigator's own app are skipped; a search with no candidate is counted, not stored.
  * An accepted match marks the use case *enabled elsewhere* (matrix cell outline, a card, a gap row, a note on the use-case
    page). It never changes `level`: a search SUNavigator did not deploy is not "enabled" in its coverage, because it has no
    revision, approval or drift check. Disabled matches count as matched but not as enabled elsewhere.
  * A decision stands while the search text is unchanged. If the hash changes the proposal is reset and the previous state is
    shown. A search that disappears is marked `missing` and stops counting. A truncated listing never marks anything missing.
  * The listing needs no new role: it is the saved-search endpoint the discovery account already reads. If it is refused,
    matching is skipped and the job is not marked partial. Reading the proposals needs `ucm_run_discovery`; the use-case page
    shows search names only to those holders and counts to everyone.
  * Settings: `[discovery] external_match` (default true), `external_max_searches` (default 20000).
* Not built: an import of another app's SPL, a match by anything but hash, title and technique, counting a foreign search
  towards SUNavigator's levels, and any write to another app's searches.
* Evidence: `tests/unit/test_external_matches.py`, `test_coverage_grading.py`, `test_data_maturity.py`;
  `tests/js/test_external.js`, `test_coverage.js`, `test_catalogue_f20.js`, `test_resolution.js`; on the lab
  (`LiveExternalMatchTest`; a discovery run listed 2436 saved searches and matched 125 to the ESCU bundle by hash).

## D-075 Lifecycle refinements and a tamper-evident audit trail (Sprint 18)

*0.9.8 (Sprint 18).*

* **Decision, the audit trail is a hash chain (finding F-15).** Each audit row carries `prev_hash` (the hash of the row
  written before it) and `hash` (SHA-256 over the row's own fields and `prev_hash`). **Verify audit chain** (Content
  administration, or `GET ucm/audit/verify`, `ucm_admin` or `ucm_manage_content`) re-computes every hash and reports:
  rows whose content changed (*modified*), rows whose predecessor no longer exists (*deleted from the middle*), and places
  where the chain restarts. Rows written before 0.9.8 are counted as *legacy* and are not failures. Two writers that read
  the same head produce a *branch*; branches are counted and are not failures. The oldest chained row may lack a
  predecessor, because the retention purge removes old rows. Each check is itself audited (`audit.verified`).
  * What it cannot do: it cannot see the newest rows being deleted, or the whole collection being rewritten by someone who
    can write it. It is evidence, not prevention. Record the reported `head` somewhere outside Splunk (a ticket, a
    change record) to cover those cases. Reading is paged (5000 rows per request) because the KV Store refuses a query
    for more than 50000 rows; the lab found this on the first live run.
* **Decision, withdraw an approval.** An approved or failed revision that is not yet deployed can be sent back with a note
  of at least 5 characters. The approval and the action acknowledgments are cleared; the revision goes back to
  *pending approval* (or *draft* if no approval was needed). Audited as `deployment.withdraw`.
* **Decision, optional second person to enable.** `[deployment] enable_second_person = true` turns *Enable* into a request
  that a different person confirms within `enable_request_hours` (default 24). The requester can cancel. Off by default.
* **Decision, an override has an end.** Enabling past a blocking readiness state needs a reason (D-050). It now also
  stores who, when and an expiry (`override_days`, default 14, 0 means none). When it expires the app reminds once
  (`deployment.override_expired`) or, with `override_expiry_action = disable`, switches the search off as
  `system:override-expiry`. An override whose gate no longer applies is cleared (`deployment.override_cleared`). The check
  runs in the verification worker and in *Verify all*.
* **Decision, outcomes.** A deployed use case can be marked *needs tuning*, *waiting on data* or *none* with a note. It is
  the owner's statement, not a measurement; it never changes levels or readiness. Retiring clears it.
* **Decision, the Deployments page shows the pipeline.** Counts for draft, pending approval, approved, deployed
  (disabled), enabled, and for needs tuning, waiting on data, override expired, failed and drift. Each is a filter
  (`outcome=`, `override=1`).
* **Decision, revision history and compare.** When the oldest revision is trimmed (`max_revisions`), a stub is kept
  (revision, SPL hash, who created and approved it, times). `GET ucm/deployment/diff` compares two revisions: changed
  settings, an action summary that never shows a webhook path, and a unified diff of the SPL (400 lines at most). If a
  revision is only a stub, the answer says so and lists what remains.
* **Decision, write then verify.** A deployment record is read back after every save; a different version means another
  writer won, and the call fails with `concurrent_update_detected` instead of reporting success.
* Not built: preventing deletion of audit rows (Splunk KV Store has no append-only mode), signing the head, an external
  anchor, and an outcome measured from run results.
* Evidence: `tests/unit/test_audit_chain.py`, `test_lifecycle_refinements.py`, `test_deployment.py`;
  `tests/js/test_lifecycle.js`, `test_admin.js`; on the lab `LiveLifecycleRefinementsTest`.

## D-076 Control catalogues: `ucm.framework/2`, three public NIST catalogues, unmapped controls made visible (Sprint 19)

*0.9.9 (Sprint 19).*

* **Context (finding F-16).** The regulation view lists only clauses that some use case maps to (D-031). A control that
  nobody mapped does not appear at all, so a gap in the standard looks like a smaller standard.
* **Decision, a second definition format.** `ucm.framework/2` (`kind: "controls"`) describes a control framework as a
  list of `{id, title, parent, kind, withdrawn}` in tree order (parents before children), with `regulation_ids` (the
  `regulation:<id>` frameworks of the content provider it applies to) and a `match` rule. `ucm.framework/1` (ATT&CK) is
  unchanged and still validated the same way; the registry accepts both, bundled or imported
  (`POST ucm/frameworks/import`, `ucm_manage_content`). The matrix, navigator and technique endpoints refuse a catalogue
  with a clear error.
* **Decision, the version has a label and a sort key.** `version_label` is text for people ("Rev. 5.2.0", "2.0",
  "Edition ten"); `sort_key` is one to four whole numbers that order versions and form the stored version
  (`[5,2,0]` becomes `5.2.0`). The newest by sort key is active until a content manager chooses another.
* **Decision, bundled catalogues.** NIST SP 800-53 Rev. 5.2.0 (1216 entries, 182 withdrawn), SP 800-171 Rev. 3 (147, 33
  withdrawn) and CSF 2.0 (225, of which 91 are CSF 1.1 subcategories marked withdrawn, leaving the 106 of 2.0), reduced from
  the public OSCAL content at a pinned commit by `tools/control_catalogue_builder.py`. Only identifiers, titles, hierarchy
  and the withdrawn flag are kept; the file records its source URL and the SHA-256 of what was read. Attribution is in
  every file, on the Coverage page and in `THIRD_PARTY_NOTICES.md`. No ISO, CIS or CMMC catalogue is shipped: those are
  not public in a form we may redistribute (CMMC is built on 800-171 and is handled in Sprint 20).
* **Decision, matching.** A mapping `regulation:<id>#<clause>` meets a control when the two have the same canonical
  spelling: with the `nist-800-53` rule `ac-2.1`, `AC-02(01)` and `AC-2(1)` are one control; with `exact` only case and
  spaces are ignored (`3.1.1` is not `03.01.01`; the rule is deliberately narrow because the two numberings differ between
  revisions). The summary of a catalogue row does not store the mapping's version, so matching ignores it: a mapping in an
  older numbering simply does not match.
* **Decision, what is shown.** Every control, with its best level, use cases and a roll-up per ancestor (controls,
  mapped, data ready or better, enabled); totals of controls, mapped, unmapped, ready, deployed and enabled; **controls
  with no mapped use case are listed and filterable**; a withdrawn control is hidden and not counted unless a use case maps
  to it, and the page says how many; clauses a use case maps that match no control are listed under *not in this
  catalogue* and are not counted. A mapped control opens the same use-case list as before.
* **Decision, wording.** "Mapped" is the content provider's mapping. It is not an assessment of the control; that is
  Sprint 20.
* Not built: control text, parameters or guidance; baselines (low, moderate, high); crosswalks between catalogues; a
  catalogue for a regulation whose clauses have no public identifiers.
* Evidence: `tests/unit/test_control_catalogues.py` (22), `tests/js/test_catalogue_controls.js`; on the lab
  (`LiveControlCatalogueTest`). Real upstream mappings sampled (`nist-800-53` `AU-2`, `nist-csf` `DE.CM-04`) match.


## D-077 Assessed state, assessment objectives, POA&M and evidence snapshots (Sprint 20)

*0.10.0 (Sprint 20).*

* **Context.** Until 0.9.9 the app said which controls use cases map to (D-076), never whether a control is met.
  "Mapped" is the content provider's statement; an assessment is a person's.
* **Decision, who may assess.** A new capability `ucm_assess` and a role `ucm_compliance_assessor` (imports
  `ucm_viewer`). `ucm_admin`, `admin` and `sc_admin` have it. Reading assessments, plan items and snapshots needs it too,
  because they contain the organisation's own findings. Everything is written server side with the system token after the
  capability check, and every write is audited.
* **Decision, an assessment is a statement with provenance.** One document per (framework, control) in `uc_assessments`
  with `status` (`implemented`, `partially_implemented`, `planned`, `not_implemented`, `not_applicable`), a mandatory note
  (5 characters, 10 for not applicable), who and when, who assessed first, the catalogue version it was made against, and
  the last 20 changes. After a catalogue upgrade an assessment is flagged *older catalogue version* instead of being
  dropped or silently carried over. Removing one needs a reason and keeps the audit row.
* **Decision, objectives.** SP 800-171 Rev. 3 now carries its 422 assessment objectives (`objectives` on a control, from
  the same NIST OSCAL file). For such a requirement the person records `met`, `not_met` or `not_applicable` per objective
  (not applicable needs 10 characters); the status is derived: every result not met gives not implemented, a mix of met
  and not met gives partially implemented, all met or not applicable (at least one met) gives implemented, all not
  applicable gives not applicable. While some objectives have no result the status is at most partially implemented and the
  requirement is flagged *incomplete*; an objective set back to *not assessed* is removed. The point is that a partly
  assessed requirement is never shown as met. Objective results are stored as a list, because the KV Store refuses a field name that contains a dot (found
  with the in-memory test store and fixed before the first live run).
* **Decision, CMMC Level 2 score.** `cmmc-l2` (110 requirements of 800-171 Rev. 2) is bundled with the point values and
  the partial-credit rules of the DoD assessment methodology v1.2.1 (start 110, floor -203, sum of values 313, cross-checked
  against the methodology's own lists by `tools/cmmc_catalogue_builder.py`). Not assessed counts as not implemented, so the
  score only rises as work is recorded; *best possible* assumes every unassessed requirement will pass. Planned still
  deducts. Only 3.5.3 and 3.13.11 give partial credit. 3.12.4 (system security plan) has value 0 and is a precondition:
  while it is not implemented the page says the assessment cannot be completed. The values come from a Web Archive copy
  of the methodology (the DoD site refused the build machine); the file records the URL and SHA-256.
  *Correction (D-080):* the statement in the first release notes that 32 CFR 170.21 "could not be verified" is withdrawn.
  The eCFR text was fetched and read for Sprint 21; D-080 records what it says and the one informational flag built on it.
* **Decision, POA&M.** `uc_poam` items per control: title, weakness, owner, due date (YYYY-MM-DD), up to 20 milestones,
  state `open`, `in_progress`, `closed`, `risk_accepted`. Closing needs a note, accepting a risk 10 characters. Changing a
  due date needs a note. A closed item is reopened, not edited. Overdue is computed from the date, never stored. A plan
  item does not change the control's status and does not reduce the CMMC deduction.
* **Decision, snapshots.** `uc_assessment_snapshots` holds an immutable canonical JSON of the assessment, the coverage of
  each relevant control and the plan items, with its SHA-256. Reading re-computes the hash and reports a mismatch. The app
  has no way to change or delete a snapshot (200 per framework, 6 MB each). Like the audit chain this is evidence, not
  prevention: someone who can write the KV Store directly can still replace a snapshot together with its hash, so record the
  hash outside Splunk.
* Not built: CMMC conditional status and POA&M eligibility rules (32 CFR 170); assessment objectives for 800-53 and CMMC;
  signing snapshots; deleting snapshots; control text or assessment procedures.
* Evidence: `tests/unit/test_assessment.py` (42), `tests/js/test_assessment_ui.js` (10), `LiveAssessmentTest` on the lab.

## D-078 Platforms without a lab are not validated and not planned

*0.10.0 (documentation; owner decision, 2026-11-25).*

* **Decision.** The owner dropped three validation items because there is no lab environment for them and none will
  be provided: Splunk Cloud (issue #3), a search head cluster with a deployer and indexer peers (issue #2), and
  Splunk Enterprise Security 8 (issues #4 and #27). Issue #18 (scheduler role reads on an SHC and on Splunk Cloud)
  depends on the first two and is dropped with them.
* **What the product says now.** The README support statement, the operator guide (§1 and §12) and the implementation
  plan say that these platforms are not validated and not planned, not "pending". Nothing is removed from the code:
  the cluster-aware leader gate (D-055), the cloud-tag AppInspect pass and the read-only ES and ESCU hand-off (D-067)
  stay as they are, and keep their earlier wording that they were tested without the real platform.
* **ES.** There is no ES output mode (findings, notable events, risk). No test or document in this repository relies
  on ES content, and no premium ES material is stored here.
* **Revisit.** A dropped item is reopened only if a lab for it becomes available. Until then the validation matrix
  shows "not validated" in those columns.
* **Not changed.** No code, schema, route or permission changed. The build number stays 22.

## D-079 Delivery scope: the Sprint 20 limits stay, the 94-fixture re-run is skipped

*0.10.0 (documentation; owner decision, 2026-11-25).*

* **Decision.** 0.10.0 is delivered as built. The four limits listed under D-077 stay as they are and are not
  planned: CMMC conditional status and POA&M eligibility (32 CFR 170), assessment objectives for SP 800-53 and
  CMMC, signing snapshots, and deleting snapshots. The re-run of the 94 control-test fixtures with add-ons
  (issue #23) is skipped.
* **Consequences.** Issue #23 is to be closed as not planned. The campaign results in
  `docs/upstream/CONTROL_TEST_CAMPAIGN.md` stay as the record of the run without add-ons. Issue #31 (CIM field
  reference and field-level checks) stays open as an unscheduled backlog item; it needs `Splunk_SA_CIM` on a lab.
* **Not changed.** No code, schema, route or permission changed. The build number stays 22.

## D-080 Stabilisation: the browser guard fails closed, access gaps and overrides need a second look, refusals are audited (Sprint 21)

*0.11.0 (Sprint 21).*

* **Context.** An independent review of 0.10.0 found six things that were true and one that was not a defect. Nothing in
  this sprint adds a feature; each item closes a gap between what the product says and what it does. Human review of the
  security paths is planned by the owner after the sprints, before 1.0.
* **1. The browser guard refuses what it does not know.** `splPolicy` in `ucm_common.js` returned "allowed" for a command
  that was in neither list. It now returns `unknown`, and `searchGuard` refuses unknown commands unless the server's
  validation (`/spl/validate`, the authoritative `classify()` in `spl/policy.py`) has cleared the search. The five lists in
  the JS (read-only, side-effect, indirect, hidden, generating) are generated from the Python lists by
  `tools/sync_guard_lists.py` (`--check` in the tests), and `test_spl_guard_parity.py` runs every command through both
  implementations. The guard remains a convenience; the server still decides what is offered.
* **2. The scheduler access check is shown where it matters.** Whether the scheduler role can read the indexes of a
  search (D-070) was a report on the readiness page. It is now shown when a request is submitted and in the approval
  dialog. Approving with an access gap needs a reason (`access_gap_reason_required`, audited as
  `approved_with_access_gap`); it does not block, because the approver may know the role is about to change.
* **3. Overriding a gate needs a second person by default.** `[deployment] override_second_person = true`. Enabling a
  search that a gate blocks (D-066, D-070) is requested by one person and confirmed by another, as for
  `enable_second_person`, and the same person cannot do both. Switch it off in `ucm.conf` for a one-person team. The
  default is true because the override is the one deliberate hole in the gates.
* **4. Refused governance requests are audited, with limits.** A refused POST (400, 403, 409) to a governance route
  writes `refused.<route>` to the hash chain (`outcome=refused`, error code, a message shortened to 200 characters
  with any URL query or credentials removed, no body). The limits exist so that refusals cannot flood the chain: a repeat
  of the same (user, route, object, code) inside `refusal_window_seconds` (300) is not written; at most
  `refusal_actor_per_hour` (20) rows per user and `refusal_total_per_hour` (200) in all; the first request over a limit
  writes one `refused.rate_limited` row for that hour and nothing after it. Counting uses one marker row per scope
  and hour. `[audit] refusals = false` turns it off. The Content administration page lists recent refusals.
  A refused row never counts as a change: it is evidence of an attempt, not of an outcome.
* **5. POA&M eligibility, informational only.** 32 CFR 170.21(a)(2): Conditional Level 2 status with a plan needs
  score/110 of at least 0.8, only requirements worth one point on the plan (3.13.11 at three points when encryption is not
  FIPS-validated), none of AC.L2-3.1.20, AC.L2-3.1.22, CA.L2-3.12.4, PE.L2-3.10.3, PE.L2-3.10.4, PE.L2-3.10.5; 170.21(b)
  requires closeout within 180 days. `frameworks/poam_rules.py` computes, for a plan item, whether its control is
  excluded, worth more than a point, or pushes the score under 0.8, and the Coverage page shows a note with the basis
  and "not a CMMC status determination". It never blocks an item and never changes a score. This does **not** build the
  conditional-status feature that D-079 left out; there is still no status, no 180-day clock and no closeout record.
* **6. Upgrade and score wording.** Records written by an older provider normaliser carry no analytic stories or data
  sources, and Reindex cannot add what the record does not hold. The catalogue summary now counts them
  (`normalizer_outdated`, facets version 5, migration `0006_catalog_facets_v5`) and Content administration says to
  import the ESCU bundle again or sync Fenre; the same hint is on the catalogue page. The scored-catalogue response has
  `all_assessed` (every requirement has an answer) and `can_pass` (no precondition requirement, 3.12.4, is
  standing in the way); `complete` stays as a deprecated alias of `all_assessed`, which is what it always meant.
* **Not a defect.** The review's remaining remark about Fenre's SPL (153 lint findings in 16,726 use cases) stays as
  D-072 says: the app does not file anything on the Fenre repository. `tools/fenre_report.py` writes the findings and
  the control-test results as one document and one CSV (`docs/upstream/for-fenre-owner/`) that the owner can hand over.
* **Not built, unchanged from D-079.** CMMC conditional status, objectives for 800-53 and CMMC, snapshot signing and
  deletion, and the 94-fixture re-run.
* **Issues.** #32 (the owner's human review checklist) and #33 (status and roadmap, replaces #16) were filed; #30 was closed as invalid by the owner.
* **Migration.** `0006_catalog_facets_v5` rebuilds the catalogue summary once. No collection or capability is added.
* Evidence: `tests/unit/test_sprint21.py`, `tests/unit/test_poam_rules.py`, `tests/unit/test_spl_guard_parity.py`,
  `tests/js/test_usecase.js`, `test_admin.js`, `test_assessment_ui.js`, and the live suite on the lab.

## D-081 Patch: redirects, drift coverage, control-test scoping and three small fixes

*0.11.1.*

* **Context.** An external code review of 0.11.0 (16 bundles, 45 findings, each checked against the code) confirmed three
  defects; 22 findings were false and the rest were hardening items, now in issue #51. The owner lifted the code freeze
  for a patch that fixes the three and the small user-visible issues already understood.
* **1. Redirects (#49).** `HttpFetcher` uses a redirect handler that calls `check_url` on the target before following
  it (HTTPS only, host allowlist) and removes `Authorization`, `Cookie` and `Proxy-Authorization` when the host changes.
  Reproduced before the change with two local servers: the fetcher followed the redirect and forwarded the header.
* **2. Drift (#48).** `spec.drift` compares the alert trigger when the revision records an alert mode, and
  `actions.drift` compares the email message and results-link flag. Keys are compared as lower-case text; the tracking flag accepts
  `1`, `true`, `0` and `false`. Not measured against a live Splunk; the live suite on 10.4.x must show that a clean deployment
  reports no drift.
* **3. Control-test scoping (#50).** `scope_to_test_index` raises `NotRunnable` when a clause has no index term, and
  records the first word of an unpiped search as a command, so a subsearch or `append` clause cannot run on the default
  indexes. The cost is that some searches become `not_runnable`; the count on the full corpus is not known yet.
* **4. Small fixes.** #43 (zero rows re-enables Run search), #45 (`can_pass` and `blocked_by` in the programme block and a
  warning banner), #44 (no Splunk trademark in the app description, the export header or the user agent; the
  trademark notice is in `NOTICE`, kept equal in the package).
* **Not done.** The eleven hardening items (#51); the live suite on Splunk 10.4.x (#42), which has to pass before the
  release is tagged.
* Evidence: `tests/unit/test_http.py` (`RedirectTest`), `test_deployment.py`, `test_actions.py`, `test_controltest.py`,
  `test_poam_rules.py`, `tests/js/test_usecase.js`, `test_assessment_ui.js`.

## D-082 Hardening release: the eleven low-severity items of the external review

*0.12.0.*

* **Context.** The external review (D-081) found eleven low-severity items. None gives a role more power than it should
  have; the owner asked for them in one release after the patch. Each is a small change with a unit test.
* **1. Roles.** `ucm_admin` is removed from `[savedsearches]` write in `default.meta`. D-051 documented the right as
  intended, but nothing in the app needs it: the REST handler writes deployed searches with the system token. A site
  that wants an operator to edit a deployed search keeps `admin` or `sc_admin` for that.
* **2. Verify audit.** The audit service has `written_within(action, object_id, seconds)`. A manual Verify writes a row
  only if the result changed or no `deployment.verified` row for that deployment exists in `[audit] verify_window_seconds`
  (300, any user). `audit/verify` is a POST (it writes), is exposed for POST in `web.conf`, and is throttled the same way
  unless the chain has a problem. The worker's own sweep already wrote only on change.
* **3. Save token.** `_save` writes `save_token` and compares it on read-back. This catches an interleaved write; it does
  not catch two saves that complete one after the other, which KV Store cannot prevent without compare-and-swap. The
  version check before the write still catches a stale document.
* **4. Draft audit.** `deployment.draft` carries `from` and `replaced_draft`. The optional rule that replacing a pending
  or approved revision needs `ucm_deploy` is not built: replacing sends the revision back to draft, which is the safe
  direction, and the audit row now shows who did it.
* **5. Readiness.** A wildcard is *partial* when the account covers only some matching indexes; the audit-chain result
  has `branch_rows`.
* **6. SPL split.** `_backtick_end` (and `backtickEnd` in `ucm_common.js`) pair a macro or a three-backtick comment; an
  unclosed one is read as ordinary characters so every later command stays visible. Before the change, a backtick inside
  a comment hid an `outputlookup` in a subsearch from the static check (reproduced). The parity corpus has the cases. A live
  test parses the case on the lab. *Correction (0.12.1, D-083):* a parse of a subsearch that writes does run it; the
  live test now asserts that such a search is refused before the parser.
* **7. Bundle tool.** Symlinked package files are refused; archives are capped at 100,000 members and 1 GiB unpacked.
* **8. Content.** A non-list `references` no longer raises; an invalid regular expression in a schema is skipped by the
  validator, and an upstream schema that has one is replaced by the bundled schema with a warning.
* **9. Test index.** The `controltest` action refuses `main`, `defaultdb` and any default index of the caller (read from the
  caller's roles with the system session). If the roles cannot be read the check is skipped, as the other principal
  checks are.
* **10. CSV.** The formula guard looks at the first character after leading whitespace; `tools/fenre_report.py` uses it.
* **11. Selections.** `count` is clamped to 1 to 500 (the browser asks for 500), `offset` to 0 or more.
* **Not done.** The live suite on Splunk 10.4.x (#42) has not run on this code.
* Evidence: `tests/unit/test_hardening_0120.py`, `test_principal.py`, `test_spl_guard_parity.py`, `tests/js/test_admin.js`,
  `tests/live/test_live_splunk.py` (the audit-chain tests now POST; one new test for item 6).

## D-083 Patch: subsearches that write are not parsed; control-test sourcetype note; lint rule L006

*0.12.1.*

* **Context.** The live suite on Splunk 10.4.3 (maintainer's instance, 27 Nov 2026) found that `POST /services/search/parser`
  with `parse_only=true` runs subsearches: a draft with `| makeresults | append [ | makeresults | outputlookup x.csv ]`
  came back `parse_ok` with `side_effects: ["outputlookup"]` and the lookup was written, by a subsearch search job of the
  calling user (`_audit`: `subsearch_searchparsetmp_...`). The static check named the side effect, but only after the parse
  had run, so the "a parse never runs the search" assumption in D-026 and D-082 item 6 was wrong for subsearches. It is not
  a privilege escalation (the job runs as the caller) and not new in 0.12.0.
* **Fix.** `spl.analysis.subsearch_side_effects` finds side-effect commands inside `[ ... ]` using the same quote masking,
  backtick pairing and segment split as the policy. `spl.parser.parse` raises `ValidationError` before it calls splunkd when
  any is found, so validation, deployment and the control-test pre-check show "not sent to Splunk's parser". A side-effect
  command at the top level is still parsed: Splunk does not run the main pipeline when it parses.
* **Not closed.** A macro whose body holds a subsearch that writes is expanded by the parser, not by the app, so it still
  runs (`test_policy_sees_commands_in_macros_inside_subsearches` shows it). Closing it needs the macro definitions
  resolved before the parse; macros are administrator-created configuration, so this is listed as a known limit.
* **Control test.** The Windows add-on (`Splunk_TA_windows`) rewrites `sourcetype=WinEventLog:Security` to `WinEventLog` at
  index time (confirmed on 10.4.3: `stats count by sourcetype` over the test index shows `WinEventLog`; a search on the
  original name finds 0 events, on the new name 4). It is the instance, not the search or the app. When the positive run is
  short, the runner asks the test index which sourcetypes the marker's events have and, if the fixture's is not among them,
  adds that to the reason and `positive.indexed_sourcetypes`. The verdict does not change. This is also Fenre report
  section 4: 158 use cases filter on `sourcetype="WinEventLog:..."` and would miss events on an instance with the add-on;
  whether that is a Fenre defect is for the Fenre owner, and the app does not rewrite use cases.
* **Lint.** `L006` flags `\u`, `\U`, `\l`, `\L`, `\F` in a `match`/`replace` regex after eval unescaping. Evidence: the
  parser answers "PCRE2 does not support \F, \L, \l, \N{name}, \U, or \u" for each of the five and accepts `\N` and `\E`
  and the four-backslash form. Fenre `0e21f019`: UC-1.2.66 and UC-1.2.29 (`"^\\registry\\user"`, a second defect in a search
  L004 already flagged); ESCU 0 of 2,214. Both Fenre hits were sent to the parser and rejected.
* **Tests.** The live suite now skips with a reason where the instance cannot run a test (Windows add-on, CIM add-on, no
  ESCU, GitHub rate limit) and no longer depends on earlier runs (scheduler-visibility refusal count, evidence-pack timestamps).
* Evidence: `tests/unit/test_parse_guard.py`, `test_controltest_sourcetype.py`, `test_spl_lint.py`,
  `tests/live/test_live_splunk.py`, `docs/upstream/FENRE_UPSTREAM_REPORT.md`.

## D-084 Patch: close the confirmed review items, name the scheduler reach, background Reindex, never touch SSE
*0.12.2.*

* **Context.** An external product review (Antigravity, 28 Nov 2026) was checked claim by claim (`docs/STRATEGY_ROADMAP.md`
  section 2.1). Confirmed: six collections without an ACL stanza, `developmentStatus: Alpha`, `srchIndexesAllowed = *`
  on the scheduler role, GRC scope larger in claims than in code. Refuted: the `web.conf` claim (a live GET through Splunk
  Web to a POST-only path gets Splunk Web's 405, so the narrow `expose` stanzas hold). The maintainer decided on the open
  questions the same day.
* **S1, compliance suite: hide, then decide.** The assessment, POA&M and snapshot features stay in the code and go behind
  `[features] compliance` (default off) in 0.13.0, with the server refusing the routes. The usage census
  (`tools/usage_census.py`) is the evidence for the later extract-or-retire decision. That decision is the maintainer's
  and is not taken here.
* **S2, dashboards: frozen.** No new work. No change in 0.12.2.
* **S3, scheduler reach: keep `*`, name it.** `ucm_scheduler` keeps `srchIndexesAllowed = *` because a first deployment
  needs index reach and readiness already refuses a use case the account cannot read. The install checklist (operator
  guide 3.5a) tells the administrator to narrow it, and the scheduler card says "can search every index" while it is
  `*`.
* **S4, handover: nothing yet.** No handover documents are written until the maintainer has spoken to his team.
* **S5, Splunk Security Essentials: never.** SSE is licensed under the Splunk General Terms and has no public source.
  No code reads, stores, bundles, parses or depends on it, no fixture contains it and no dependency lists it.
  `tests/unit/test_no_sse.py` fails on a reference in code, configuration or fixtures; documentation may name it only to
  say it is excluded. This is not revisited without the maintainer.
* **Fixes.** Stanzas in `default.meta` for `uc_field_profile`, `uc_event_check`, `uc_external_matches` (admin, `sc_admin`,
  `ucm_admin` read; admin and `sc_admin` write) and `uc_assessments`, `uc_poam`, `uc_assessment_snapshots` (the same plus
  `ucm_compliance_assessor` read), with a test that fails when a collection has none. `ExternalMatchService` uses the
  app's own store. Reindex can run as a worker job (`reindex::current`): `POST catalog/reindex?background=1`, `GET
  catalog/reindex`; one at a time, a running job older than 30 minutes is shown as failed; the inline form stays. The
  ESCU bundle builder writes a `notices` block (Apache-2.0 text, source package and version, change statement,
  non-endorsement). `app.manifest` says Beta.
* **Checks.** `tests/unit/test_notices_inventory.py` fails on a bundled data file without a recorded origin. Live:
  `LiveCollectionAclTest` (other roles are refused by the KV REST, the API still serves analysts and assessors) and
  `LiveBackgroundReindexTest`.
* **Not reproduced.** Issue #41: with discovery running, the API answered within 0.02 s on a single-host 10.2.9 lab. On
  that lab the background worker had failed with HTTP 401 on and off since 24 Nov (splunkd refused the session key it hands a
  scripted input; the cause is not established, it looks like an effect of the suspended lab VM); a restart restored it. The
  worker is not changed: it logs the failure and tries again the next minute.
* Evidence: `tests/unit/test_collection_acl.py`, `test_reindex_job.py`, `test_notices_inventory.py`, `test_no_sse.py`,
  `test_usage_census.py`, `tests/js/test_scheduler.js`, `tests/live/test_live_splunk.py`.

## D-085 Compliance module off by default
*0.13.0.*

* **Superseded by D-086 (0.14.0).** The module was retired. The switch, the wrapped routes and the role described
  below no longer exist.

* **Context.** The product review and the maintainer's own judgement agree that the assessment, CMMC score, POA&M and
  snapshot features (D-077, 0.10.0) go beyond a use-case navigator and carry claims with legal weight (D-077, D-079). They
  are about 9% of the backend and 16% of the browser code. Decision S1 (28 Nov 2026): hide the module, measure its use,
  decide later whether to move it to its own app or retire it. S2: the dashboards are frozen. Nothing is removed.
* **Change.** `[features] compliance = false` in `default/ucm.conf`. `Context.require_feature` raises `FeatureDisabled`
  (404, code `feature_disabled`); the router wraps the twelve routes of the module (`assessment`, `assessment/*`,
  `poam`, `poam/*`), so the refusal comes before the capability check and applies to administrators too. `GET frameworks`
  returns `features.compliance`; the Coverage page requests no assessment data and shows no assessment, plan or snapshot
  section unless it is true. Control catalogues, the ATT&CK matrix, the mapping of use cases to controls and regulation
  evidence packs are not part of the module and are unchanged. The role stays and is inert.
* **Upgrade.** Instances that recorded assessments will see them disappear from the page until an administrator sets
  `compliance = true`; the data stays. This is stated in the operator guide, the feature status and the README.
* **Not decided here.** Whether to extract or retire the module. The gate is the usage census
  (`tools/usage_census.py`, counts only) on the instances of the people who tried the app; the decision is the
  maintainer's.
* **Tests.** `tests/unit/test_compliance_feature.py`, `tests/js/test_assessment_ui.js`, live `LiveComplianceFeatureTest`;
  the live assessment classes switch the module on for their run and restore the setting.

* **Phase 3, code layout (same release).** `api/app.py` held 1,111 lines: the request context, the router and every handler.
  The handlers moved, unchanged, to `api/routes_content.py`, `routes_environment.py`, `routes_deployment.py`,
  `routes_frameworks.py` and `routes_dashboards.py`; the shared request, response, router and capability names are in
  `api/base.py`; `api/app.py` keeps `Context` and the route table (227 lines). `build_router()` yields the same 81 routes
  as 0.12.2 (checked against the committed version); every test passes unchanged except that the compliance routes are
  wrapped. Nothing outside `api/` changed.

## D-086 Compliance module retired: assessments, CMMC score, POA&M and evidence snapshots
*0.14.0.*

* **Context.** Decision S1 (28 Nov 2026) was to hide the module (D-085), measure its use, then extract it or retire it.
  The maintainer's answer on 28 Nov 2026 was to retire it. The census on the lab (`tools/usage_census.py`, counts only)
  had 23 compliance audit rows against 1,300 content and 1,337 deployment rows. That is lab traffic, not evidence of use
  by other people, and the decision does not rest on it. The claims with legal weight (D-077, D-079) stay out of the app.
* **Change.** Removed: the twelve assessment, POA&M and snapshot routes; `ucm/assessment*` and `ucm/poam*` in
  `web.conf`; the capability `ucm_assess` and the role `ucm_compliance_assessor` in `authorize.conf`; the `[features]`
  switch and `FeatureDisabled`; the CMMC score, assessment and POA&M code (`frameworks/assessment.py`,
  `frameworks/poam_rules.py`); the assessment, plan and snapshot pages in `ucm_coverage.js`; their refusal prefixes and
  their mentions in the README, the front page and the guides.
* **Kept.** The collections `uc_assessments`, `uc_poam` and `uc_assessment_snapshots` are defined and keep their
  records. Nothing in the app writes to them. Their KV ACLs (0.12.2) stay: only `admin`, `sc_admin` and `ucm_admin` read.
  The control catalogues, the mapping of use cases to controls, the ATT&CK matrix and the regulation evidence packs are
  not part of the module and are unchanged. Dashboards are unchanged (S2, frozen).
* **Export.** `tools/compliance_export.py` reads the three collections as JSON (format `sunavigator.compliance-export/1`),
  keeps each snapshot's stored text byte for byte and checks its SHA-256. It exits with 1 if a snapshot fails. It uses only
  the REST API and the admin credentials, so it works without the removed code.
* **Upgrade.** Nothing is migrated. Users lose the pages. A user whose only role was `ucm_compliance_assessor` can still
  sign in, but has no UCM access: on the lab (0.14.0) the platform route answered 502 `storage_error` to that user, because
  splunkd refused the read with 403 and the app maps every splunkd error on storage to 502 (`storage/transport.py`). The
  same path applies to any user without a UCM role. Splunk logs an ERROR for the missing role at each sign-in. The
  operator should give such users `ucm_viewer`. Whether a 403 for that case should be mapped to 403 is open.
* **Not decided here.** Deleting the collections or their records. That is not planned; any later decision needs an
  export-then-delete design (D-079).
* **Tests.** `tests/unit/test_retirement.py` (routes, roles, capabilities, expose stanzas, module files and browser
  endpoints must not return), `tests/unit/test_compliance_export.py`; the live suite has `LiveRetiredRecordsExportTest`
  and the rewritten `LiveCollectionAclTest`.

## D-087 Content-source drop-down and remote ESCU synchronization (release package)
*0.15.0.*

* **Context.** The maintainer asked (29 Nov 2026) for a drop-down on Content administration to choose between Fenre and
  `splunk/security_content`, and decided D1 to D6 of `docs/ESCU_REMOTE_ROADMAP.md`: release package first (A), build now and
  tag after counsel, scheduled sync included and off by default, refuse a release without a digest, a server-built list.
  The licence of `splunk/security_content` is Apache-2.0 (checked 29 Nov 2026), not MIT.
* **Change.** `content/escu/release.py` (`EscuReleaseProvider`) resolves a release through the GitHub API, refuses a missing
  or malformed `sha256:` digest, a missing or duplicate asset and an oversize asset, downloads the asset from a URL built from
  configuration, checks size and SHA-256 before parsing, builds the bundle in memory (`package.build_bundle` now accepts
  bytes) and serves it through `OfflineBundleProvider`. Category change tokens derive from tag and digest, so an unchanged
  release downloads nothing. The registry has `PROVIDER_INFO` and `remote_provider_ids()`; `GET providers` lists enabled
  sources with label, licence and pin hint; `sync`, `post sync` and `provider/manifest` take `provider`. The worker's
  scheduled sync loops over enabled providers. The page builds its drop-down from the server.
* **Why the release package.** It is the file the offline route already reads, needs no YAML, gives an immutable pin (the tag)
  and costs two API calls. Richer fields from the repository stay a later step (D3 after Sigma).
* **Security.** Only https; hosts from `allowed_hosts`, checked again on every redirect; the token is sent to the API
  only; owner, repository and asset name come from configuration; the API's own download URL is ignored; a pin must match
  `v<major>.<minor>.<patch>`. A truncated gzip is a clean refusal, not an `EOFError`.
* **Kept.** Fenre sync, the offline bundle tool, readiness, deployment, dashboards (S2) and the retired compliance module
  (D-086). Security Essentials is not involved (S5).
* **Not decided here.** Whether mode F (remote download on the operator's click) is acceptable is a counsel question
  (L2b). The release is built now and tagged after the answer; tagging is the maintainer's.
* **Tests.** `tests/unit/test_escu_release.py`, `tests/js/test_admin.js`; live: see the release notes.


## D-088 Sigma as a content source: in-app translator, release packs, attribution in the search
*0.16.0.*

* **Context.** `docs/SIGMA_INVESTIGATION.md` (29 Nov 2026) measured the Sigma rule set, the licence and the translation
  options. The maintainer accepted S1 to S7: build the translator in the app and read release packs (S1), Core as the default
  pack (S2), about 20 log-source profiles first (S3), the author carried in the translated search by a trailing `eval` (S4),
  no hunting, low or informational rules at first (S5), Sigma ordered before the richer ESCU fields (S6), the counsel
  questions added to the list (S7). Sigma's rules are under the Detection Rule License (DRL) 1.1; the specification is public
  domain.
* **Change.** A `sigma` provider. `content/release_base.py` holds the generic GitHub release provider and `ReleaseConfig`
  (refactored out of the ESCU provider, behaviour unchanged); `content/escu/release.py` and `content/sigma/release.py` are
  thin subclasses. `content/yamlsafe.py` is a restricted YAML reader on the PyYAML that ships in Splunk's Python (no anchors,
  aliases, merge keys, custom tags or duplicate keys; size, depth and node caps; dates stay text). `content/sigma/`:
  `package.py` reads `sigma_*.zip` with member, size and path caps and counts what it skips; `translate.py` turns a
  `detection` into a `search` expression or, when a leaf needs it (`?` wildcard, `re`, base64, `fieldref`), into one
  `where` expression; `profiles.py` maps a log source to sourcetype, event filter and field names; `normalizer.py` builds the
  canonical record. Packs: `core` (default), `core+`, `core++`, `all`, `emerging_threats`; the pin is a tag `r<date>`; the
  digest GitHub publishes is required.
* **Refused, never guessed.** `timeframe`, aggregation, correlation rules, `expand`, unknown modifiers, a regular expression
  that does not compile, a bad CIDR, conflicting modifiers, a field name outside `[A-Za-z_][A-Za-z0-9_.:@-]*`, a value with
  control characters, a rule that expands past 4,000 conditions or 60,000 characters. The rule is still listed, with the
  reason code and the flag `untranslated`. A rule whose log source has no profile says `no_profile`.
* **Attribution.** Every translated search, and every variant, ends with
  `| eval sigma_rule=..., sigma_rule_id=..., sigma_author=..., sigma_license="DRL 1.1", sigma_link=...` with the strings
  escaped. An author longer than 1,000 characters makes the rule untranslated rather than unattributed. The record keeps the
  author, the licence and a link to the rule file of the release; the import notices name the licence. The saved-search
  description is not changed for Sigma; whether that satisfies the DRL is counsel question 8 (`docs/LEGAL_COMPLIANCE_ANALYSIS.md`
  section 6).
* **Order against ESCU.** Sigma and ESCU are separate providers with separate keys (`sigma:UC-<rule id>`); identical SPL still
  links as a twin. Richer ESCU fields from the repository stay a later step.
* **Verification.** Unit tests on hand-written rules (`tests/unit/test_sigma_*.py`). A lab run of Sigma's own regression
  events through the translated searches (`tools/sigma_regression.py`; index `ucm_controltest`; temporary `KV_MODE = json`
  and `TRUNCATE = 0` props, removed at the end), against Sigma `master` at `ddf1d4f`: 450 cases for 447 rules, 442 pass,
  0 fail, 0 error, 8 skipped because the log source has no profile (AppX deployment, BITS client, Windows Firewall,
  WMI activity, Mimikatz-named logs). Of the 442, 24 cases carry no `match_count` in Sigma's `info.yml`; for those the
  test is that the rule matches at least once. A first run showed 40 failures and 11 errors, none in the translator: the
  tool did not read concatenated JSON samples (11 errors), took a missing count as zero (22 failures), and Splunk truncated PowerShell script
  blocks at 10,000 bytes at index time (18 failures, fixed with `TRUNCATE = 0` on the temporary stanza). The tool reads a Sigma
  checkout that the tester supplies; no Sigma content, no pySigma and no regression data enters the repository or the
  package. A live test imports the Core Windows category on the lab.
* **Security.** Only https; the same three hosts as ESCU; the digest is checked before the zip is opened; the pack name comes
  from a fixed list; the download URL is built from configuration; the YAML reader refuses constructs that expand or execute.
  A translated field name or value cannot end the quoted string (tests).
* **Not decided here.** The counsel answers (questions 8 to 11). Whether the first set of profiles is right for a given
  environment; profiles are defaults. Tagging the release is the maintainer's.
* **Tests.** `tests/unit/test_sigma_translate.py`, `test_sigma_package.py`, `test_sigma_release.py`;
  `tests/live/test_live_splunk.py::LiveRemoteSigmaTest`.

## D-089 Search head cluster, indexer peers and ES 8.8 validated; five defects fixed
*0.16.1.*

* **Context.** Issues #2 (search head cluster with a deployer and indexer peers), #18 / N-02 (scheduler role reads)
  and #4 / N-11 (ES hand-off) were dropped for lack of a lab (D-078). A lab now exists: Splunk Enterprise 10.6.2.5 on
  EC2, a cluster manager (also the licence manager), three indexer peers (replication factor 3, search factor 2), a
  deployer and three search head cluster members, Enterprise Security 8.8.0, ESCU 6.11.1, `Splunk_SA_CIM` and the
  Windows, Sysmon, AWS and Okta add-ons. The search heads forward all data to the peers. Sample data came from the
  `batch_data_eventgen` generator (`ex_*` indexes). Security Essentials is not installed and was not touched.
* **Install.** The package goes on the deployer under `etc/shcluster/apps/sunavigator` (no `local/`) and is pushed
  with `splunk apply shcluster-bundle`; the peers do not need it. Two platform findings: (1) a push that adds
  `conf_replication_include.ucm` does not activate it on running members, so `ucm.conf` written on one member did not
  reach the others until a rolling restart (or `replication/configuration/whitelist-reload` on every member); the
  operator guide says to restart after the first install (§3.7). (2) An update push restarted only the member named
  in `-target`; a push that removed an app restarted every member in turn. After a restart the KV Store reported
  `ready` only after about eight minutes; the app showed it as unavailable and recovered without action.
* **Defects found and fixed.**
  1. *Discovery did not see the peers' indexes.* `/services/data/indexes` on a search head lists only its own
     indexes. `SplunkInventory.list_indexes` now merges `| rest /services/data/indexes count=0 splunk_server=*` by
     name (disabled only if disabled everywhere, counts summed, widest time range, `servers` counted) and reports
     the merge in `totals.peer_indexes`; a failed peer listing keeps the local list and records the error. On the lab
     discovery went from 45 to 60 indexes (15 found only on peers, 4 servers answered); for `ex_windows` the summed
     count, 1,156,713, matched `| tstats count` exactly.
  2. *Deployment health counted the captain's delegation lines.* On a cluster the captain logs `delegated_remote` and
     `delegated_remote_completion` for every run it hands to a member; the member logs the run. The health search
     counted all three, so a healthy search showed 3 runs and 2 "other", and was `unhealthy` whenever the captain's
     line came last; a search that failed at dispatch showed 4 runs instead of 0. The health search and the
     generated "Scheduler runs" panel now drop status values starting with `delegated_remote`; status-less dispatch
     errors stay. Measured on the lab's scheduler log: 3/1/2 became 1/1/0 (runs/succeeded/other).
  3. *Sigma's Windows searches could never match where the stock add-ons are installed.* `Splunk_TA_windows` and
     `Splunk_TA_microsoft_sysmon` index every channel as sourcetype `XmlWinEventLog` with the channel in `source`, and
     `rename` the old per-channel sourcetypes (`XmlWinEventLog:<channel>`) at search time. The 0.16.0 profiles selected
     `sourcetype="XmlWinEventLog:<channel>"`, and readiness required that sourcetype. Profiles now select
     `sourcetype="XmlWinEventLog" source="XmlWinEventLog:<channel>"`, as ESCU's own macros select by `source`. The
     Sigma normalizer version moves to `sigma-1.1.0`, so the next sync rewrites imported records.
  4. *Administration showed ESCU's description for Sigma.* With Sigma selected the source panel said the content was
     the DA-ESS-ContentUpdate package, Splunk's, under Apache 2.0, and a refused Sigma pin was explained with an ESCU
     tag. The text is now `PROVIDER_INFO.release_note` per provider and the refusal uses the provider's pin hint.
  5. *Control tests: an unexplained HTTP 400.* The event receiver on a search head checks the search head's own
     index definitions even when it forwards everything. The error now says to define the test index on the search
     heads as well as on the peers.
* **Search head cluster checks (issue #2).** KV data written through one member was read back identically on the
  other two. A sync queued through sh3 ran once, on the captain sh1. After `splunk transfer shcluster-captain` the new
  captain ran the worker and no job ran twice. A rolling restart from the captain CLI and a deployer-triggered
  rolling restart both completed; the app came back on every member without manual action. The Content source
  drop-down was checked in Splunk Web on a non-captain member with a headless browser (Playwright, Chromium): three
  sources with their licences, a manifest from each, and after the fix for defect 4 each source's own description.
  That last check first failed although the member served the fixed file: Splunk Web caches static files under a
  path keyed by the app build, and the test package had been reinstalled with the same build number. After
  `/en-US/_bump` on each member the page loaded the new script. Released packages always change the build; the
  operator guide says what to do otherwise (§3.7).
* **Scheduler role reads (N-02).** On every member a viewer gets 403 on `authentication/users/ucm_scheduler`
  ("Insufficient permissions to list user") and 200 on `authorization/roles/<role>`; admin gets 200 on both, so the
  owner read needs the system token, as on a single instance. A user created on one member could sign in on the
  others within 20 seconds. `LiveSchedulerVisibilityTest` (system-token reads; `not_met`, then `met` after a role
  change, then `not_met`) passed on the cluster. Roles were local to the cluster; LDAP or SAML mapping was not tested.
* **ES 8.8 (N-11).** The app read ES as `SplunkEnterpriseSecuritySuite` 8.8.0 and ESCU as `DA-ESS-ContentUpdate`
  6.11.1 with the system token. ESCU ships 2,271 saved searches, all disabled; 2,230 carry
  `action.correlationsearch.enabled = 1`. ES Content Management is the view `ess_content_management`, in the menu
  under Security content, then Content management. For ESCU use cases the card said `enable_in_es`, showed the shipped
  stanza's state, schedule and actions, warned about a parallel copy, and linked to the view. `es_link.verified` is now
  true for ES 8.8.x only. Not checked live: a detection enabled in ES, because enabling one changes ES configuration,
  which this validation did not do; that branch stays covered by unit tests.
* **Live suite.** `tests/live/test_live_splunk.py` (78 tests). Against the captain on the first 0.16.1 build: 68
  passed, 5 failed, 7 skipped. The failures were defect 2 (`runs` `'2' != '0'`), the KV parity tests (MongoDB 7
  stores a nested `$` key), the macro-policy probe left behind (D-083 timing) and the scheduled-run test reading the
  captain's delegation line (`'delegated_remote' != 'success'`); each was reproduced alone before the fix. Against
  the non-captain member sh2 on the final build: 70 passed, 1 failed, 7 skipped. The failure was the add-on probe
  (`[] != ['Splunk_TA_nix']`; see Test changes); it now skips on a non-captain member. The rerun against the
  captain of the six changed classes (`LiveApiTest`, `LiveKVStoreParityTest`, `LiveOneshotContractTest`,
  `LiveScheduledRunTest`, `LiveSecurityContentTest`, `LiveDispatchHealthTest`): 31 tests, OK, 1 skipped (GitHub). The
  scheduled run ran on sh3 as `ucm_scheduler` with status `success`. The 7 skips: five GitHub tests (run separately,
  below), `LiveControlTestTest` (`Splunk_TA_windows` rewrites the fixture's sourcetype) and `LivePopulatedTest`
  (`Splunk_SA_CIM` is installed).
* **ESCU from GitHub.** `LiveRemoteEscuTest` against the captain: 4 tests, OK; GitHub did not rate-limit. Then a sync
  of categories 1 to 7 through `POST /services/ucm/sync` (`provider` `escu`, latest release v6.11.1, SHA-256 checked)
  ran in 7 seconds on the captain: 2,214 listed, 2,113 added, 0 updated, 101 unchanged (category 2, which the remote
  test had just imported), 0 invalid, 3 withdrawn (fixture records left by the live tests in categories 1, 4 and 7),
  0 categories failed. The repeat ran in 3 seconds: 2,214 unchanged, 0 added, updated, withdrawn or invalid. The
  next discovery matched all 2,214 records to their shipped stanzas (3,211 saved searches listed). Four sampled
  records (Kerberos, G Suite, WMI and AWS ECR detections) showed `enable_in_es`, the disabled shipped stanza with
  its hourly schedule and its notable and risk actions, the parallel-copy warning and a verified link.
* **Sigma regression.** `tools/sigma_regression.py` against sh3, Sigma `master` at `ddf1d4f`, throwaway index
  `ucm_controltest`, `--props-app search --settle 120`. Before the profile fix: 0 pass, 442 fail (every Windows case
  matched nothing: Sysmon 366, PowerShell 67, Defender 6, Security 2, Task Scheduler 1), 8 skipped. After it: 442
  pass, 0 fail, 0 error, 8 skipped, the same as the single-instance baseline (D-087): the same 8 rules without a
  profile, and 24 passes on cases without a `match_count`. No rule differs from the baseline. The tool reported
  that `Splunk_TA_windows` defines the `XmlWinEventLog` stanza its temporary props shadow, and removed those props
  on every member.
* **Test changes.** Discovery polls up to `UCM_LIVE_DISCOVERY_TIMEOUT` (900 s); the bookmark test imports its own
  records; the KV parity test accepts that Splunk 10.6.2.5 (MongoDB 7 or later) stores a nested `$` key that 10.2.9
  refuses, as long as it round-trips (the app stores raw records as JSON text either way); the scheduled-run test
  ignores the captain's delegation lines and reads only lines written after the enable; the macro-policy probe waits
  for the parse-time write (D-083, still open) before deleting it, because on a member it landed after the parse
  returned. The add-on probe test runs only against the captain: an app created through REST stays on the member
  that created it (201 on sh2, 404 on sh1 and sh3), and discovery runs on the captain. `tools/sigma_regression.py` gains `--props-app` and `--settle` and sends Windows samples as the add-ons
  index them.
* **Kept.** No ES output mode (#4 stays a design question). Splunk Cloud stays unvalidated (D-078). Security
  Essentials is not involved.
* **Tests.** `tests/unit/test_discovery.py`, `test_frameworks.py`, `test_sigma_package.py`, `test_sigma_release.py`,
  `test_sigma_regression_tool.py`, `test_security_content.py`, `test_controltest.py`; `tests/js/test_admin.js`,
  `test_handoff.js`; `tests/live/test_live_splunk.py`.

## D-090 Owner decisions for 0.17.0: macro creation, empty data models, the SPL guard, external sign-in
*0.17.0.*

* **Context.** The owner decommissioned the AWS lab that validated 0.16.1 (D-089). No decommissioned host was used
  for this release. Every live check ran on a throwaway Splunk Enterprise 10.6.2.5 standalone instance on the build VM,
  in its own directory on non-default ports, with OpenLDAP and Keycloak 26.1.0 beside it for external sign-in. The
  instance under `/opt` was not touched. Splunk Cloud is out of scope and not validated (D-078); issue #3 is not
  planned.
* **Decisions, by owner item.**
  1. Issue #10, Add macro: a reviewed, audited, conflict-safe write path with a setting to switch creation off (D-092).
  2. Issue #13, empty data models: an empty model stays partial as D-072 set it, unverified changes nothing, the
     wording now says so, and the opt-in field-presence check stays with issue #31 (D-093).
  3. D-083, the full fix: macros are expanded before anything reaches Splunk's parser, and the guard fails closed
     (D-091). This closes the known limit recorded in D-083 and D-089.
  4. External sign-in: LDAP and SAML verified on the throwaway instance, time-boxed, with a runbook and a checklist
     in `docs/AUTH_VERIFICATION.md`; the readiness wording for external owners follows from it (D-094).
  5. Documentation sweep, licence and community files, a CHANGELOG reconstructed from the decision records and git
     history, and the 0.17.0 release (build 31).
* **Rules kept.** No credential was committed, printed or written to the repository; lab passwords sit in mode 600
  files outside it. No release tag was created. Splunk Security Essentials was not touched.
* **Release state.** The release is not tagged. Tagging stays the maintainer's decision.
* **Owner actions.** Close issues #10 and #13 after reading D-092 and D-093. Close issue #3 as not planned. Decide
  on issue #31 (the field-presence check) and on the open findings listed in `ISSUES_PENDING.md`, including N-15 (KV
  Store element matching on the standalone lab).

## D-091 SPL guard: macros are expanded before the parser, computed string macros included (closes the D-083 limit)
*0.17.0.*

* **Context.** D-083 (0.12.1) refused a subsearch that writes when the write is in the text. A write hidden in a macro
  reached Splunk's parser first, and D-089 recorded that as still open.
* **Built.** `spl/expand.py` expands every macro the caller can read, in every app and at every sharing level, with the
  arguments substituted, recursively, up to the depth and size limits. The guard (`spl/parser.py`) checks the expanded
  text, the map strings and the subsearch command names before any parse or search is sent. A macro it cannot expand
  with certainty fails closed, as does a macro list it cannot read. A refused search still lists the commands its
  macros hide. The live macro probe now writes nothing (the D-083 wait for the parse-time write is gone).
* **Found on the live run and fixed.** Splunk's `comment(1)` is `iseval = 1` with the definition `""`, and catalogue
  SPL uses it, so the first version of the guard refused every search that used a comment. A computed definition that
  is one plain string literal evaluates to that text, and the guard now expands it; any other computed definition stays
  opaque (commit `d63a866`). The fix is covered by `ExpandTest.test_computed_string_literal_expands_to_its_text`,
  `GuardTest.test_computed_string_literal_that_writes_is_refused` and
  `ParseGuardTest.test_comment_macro_as_splunk_ships_it_is_sent`.
* **Evidence.** Unit: `tests/unit/test_parse_guard.py`, `test_spl_guard_parity.py`, `test_spl_policy.py` (104 tests
  passed before the release bump). Live, 30 Nov 2026, 10.6.2.5 standalone: `LiveOneshotContractTest` (both tests),
  `LiveMacroTest.test_write_commands_are_refused_and_nothing_is_written`: ok.
* **Limits.** The guard sees the macros the calling identity can read. A computed macro other than one string literal
  is refused, not checked. Expansion is textual; a command built at search time by `eval` is not analysed.
* **Not validated.** The guard was not run on a search head cluster in this release.

## D-092 Add macro: a reviewed, audited, conflict-safe macro for a use case (issue #10)
*0.17.0.*

* **Context.** Since D-072 a use case that needs a macro the instance lacks only names it. Issue #10 asked whether to
  offer an Add macro action; the owner chose a write path with preview, confirmation, audit, undo and a setting.
* **Built.** The use-case page lists each missing macro. Users with `ucm_admin` see Add macro; the others see it
  disabled. Preview (`POST ucm/macros/preview`) shows the exact `macros.conf` stanza, the target app (always SUNavigator's
  own), the sharing and permissions, every macro with the same name in any app or sharing level, the other arities,
  the refused and opaque commands and the lint findings. Creation (`POST ucm/macros/create`) needs the preview's digest
  and the review tick. Then the record is written first to `uc_macros` as `pending`, the macro goes to splunkd with the
  caller's session, the ACL is set (owner `nobody`, read `*`, write `admin` and `sc_admin`), the result is read back and
  compared with the preview, and the record becomes `created`. Any failure removes the splunkd macro and the record.
  Nothing is overwritten. Removal (`POST ucm/macros/remove`) refuses when the definition or the arguments changed since
  creation. Each create and remove is audited (`macro.created`, `macro.removed`); a refusal is audited as
  `refused.macros.create`. `[macros] create_enabled` (default `true`) turns creation off.
* **Access.** Every macro route requires `ucm_admin` (or `admin`). The system token reads every user's macros for the
  conflict check and writes the `uc_macros` record; the caller's session performs the splunkd write.
* **Evidence.** Unit: `tests/unit/test_macros.py` (27 tests), `tests/unit/test_js_logic.py`, `test_hardening.py`.
  JS: `tests/js/test_usecase.js` (macro cases), `test_handoff.js`. Live, 30 Nov 2026, 10.6.2.5 standalone: `LiveMacroTest`
  (preview, create and remove; a conflict with another user's private macro; write commands refused with nothing
  written; a changed macro not removed; a viewer denied on every route): five tests ok.
* **The first live run found** a record written after the splunkd write. A KV Store that was still starting refused the
  record, which left a macro the app could no longer remove. The record now goes first (commit `b746b17`).
* **Limits.** Not run on a search head cluster: macro replication and the ACL on the other members are unchecked. Macros
  are created in SUNavigator's app only; a macro that another app already defines with the same name is a conflict,
  never an overwrite.

## D-093 Empty data models: what the populated check says, and what it does not (issue #13)
*0.17.0. The scoring statements (the "Decision" and "Scores" bullets) are superseded by D-097 (0.17.2).*

* **Context.** D-067 (0.9.1) stored `populated` as `yes`, `no` or `unverified` for each checked model. D-072 made an
  installed model with no events in the last 24 hours partial. The check's own text still said the check never changed
  a status, which was wrong for `no` and misleading for the rest.
* **Decision.** An empty model lowers the requirement to partial (D-072, kept). `unverified` changes nothing: the check
  did not run or did not finish, and the score stays as it was. With `[discovery] populated_check = false` every model
  is `unverified` with the reason `check_disabled`, and readiness says so.
* **Built.** The docstring of `discovery/populated.py`, the populated badge and the summary line on the use-case page
  state those rules. Tests: `tests/unit/test_populated.py` (`test_check_switched_off_keeps_met_and_says_so`),
  `tests/js/test_handoff.js` (the populated chip title).
* **Scores.** The scoring engine is unchanged, so no stored assessment needs rescoring. The populated value in the stored
  discovery data refreshes on the next discovery run.
* **Not built.** The field-presence check (opt-in) and the tagging and acceleration checks stay in issue #31, which is
  the follow-up for the unbuilt part of #13.
* **Evidence.** Live, 30 Nov 2026, 10.6.2.5 standalone: `LivePopulatedTest.test_populated_yes_no_unverified_and_an_empty_model_scores_lower`
  ok. The switched-off test writes a local `[discovery]` setting, so it runs only with `UCM_LIVE_CONF_WRITE=1`; its
  result is in the 0.17.0 release notes.
* **Migration.** None needed for scores. An operator who sets `populated_check = false` will see `unverified` for every
  model; the operator guide's discovery section says what that means.

## D-094 External sign-in: owner roles are explained through the group mapping; LDAP and SAML verified on a throwaway instance
*0.17.0.*

* **Context.** An owner whose roles come from LDAP or SAML gets no role of its own. A finding that says "grant the index to
  the role" sends the operator to the wrong place. The 0.16.1 readiness reader did not record how the owner signed in.
* **Built.** `readiness/principal.py` reads `type` from the user record (`Splunk`, `LDAP`, `SAML`). For an external owner the
  index-access finding and the unavailable-index hint say that the grant belongs in the group mapping (Splunk's role map
  or the directory group), not in the role. Tests: `tests/unit/test_principal.py`
  (`test_auth_type_comes_from_the_user_record`, `test_external_roles_say_the_mapping_is_the_fix`).
* **Verified, 30 Nov 2026, Splunk Enterprise 10.6.2.5 standalone, a throwaway instance on non-default ports.**
  - LDAP: OpenLDAP 2.6.10 with three users and two groups. Splunk's LDAP strategy signs the three users in with type `LDAP`
    and the roles mapped from their groups (`splunk-admins` to `admin`; `splunk-analysts` to `ucm_viewer` and `user`).
  - SAML: Keycloak 26.1.0 as the identity provider. The browser-style sign-in ran end to end for the same three users.
    Splunk created them with type `SAML`, username `<name>@sun.lab` and the same role mapping.
  - Recorded reads: `ldap_reads.json` and `saml_reads.json` on the build VM (outside the repository).
  - Runbook, checklist, the problems found (the fixed role-map name `roleMap_SAML`, the unsigned request setting, the
    single active `authType`) and the limits are in `docs/AUTH_VERIFICATION.md`.
* **Not verified.** A search head cluster with either provider; signed requests, encrypted assertions, single logout;
  HTTPS; a second identity provider; the readiness reader against a live SAML owner.
* **Owner question.** Which identity provider and which sign-in method the production scheduled-search owner uses
  (`docs/AUTH_VERIFICATION.md` §6).

## D-095 KV Store array fields: element copies for catalogue filters, and an in-memory store that matches KV Store (issue N-15)
*0.17.1.*

* **Context.** Five live tests failed on the standalone Splunk Enterprise 10.6.2.5 instance (N-15 in
  `docs/ISSUES_PENDING.md`): `LiveKVStoreParityTest.test_operators_match_in_memory_semantics`, `LiveApiTest.test_facets_match_filters`,
  `LiveApiTest.test_offline_import_and_read_paths`, `LiveProviderNavigationTest.test_twin_links_both_ways_with_and_without_the_twin`,
  `LiveProviderNavigationTest.test_wave_story_and_data_source_facets_equal_filter_totals`. The 0.16.1 code (`7fda31c`) fails the same
  five with the same assertion text, so 0.17.0 did not cause them.
* **Cause (measured, 30 Nov 2026, 10.6.2.5 standalone, `enforceTypes` true and false alike).** KV Store compares an array of strings
  as a whole value: `{"tags": "x"}` and `{"tags": {"$in": ["x"]}}` do not match `["x","y"]`; `$regex`, `$gt` and `$ne` compare the
  whole value too. A dotted path into an array of objects matches element by element (`to.v` with `$in`, `$regex`, `$ne`, equality).
  `$elemMatch`, `$all`, `$size`, `$exists`, `$nin`, a list argument to `$in` and a dict used as an equality value return HTTP 400.
  The in-memory store used by the unit tests matched elements, so the unit suite passed while the live suite failed.
* **Decision.** Each array a filter uses (`domains`, `sourcetypes`, `mitre_ids`, `frameworks`, `quality_flags`, `analytic_stories`,
  `data_sources`) is stored a second time as `<field>_m` = `[{"v": value}, ...]` (`storage/elements.py`). The catalogue query
  (`catalog/query.py`), the framework coverage domain filter (`frameworks/coverage.py`) and the readiness quality-flag filter
  (`readiness/recommend.py`) query `<field>_m.v`. `SUMMARY_VERSION` becomes 8. Every writer of a catalogue summary, and both places
  that change `quality_flags` after the summary (`catalog/derived.py`), refresh the copy. The in-memory store implements the measured
  rules and refuses the forms above with HTTP 400, before it reads any document (`check_query`).
* **Migration.** `0007_catalog_element_copies` (appended, never reordered) adds the copies to every summary below version 8 from the
  arrays it already holds. It does not change `summary_version`, so the outdated-summary count stays until Reindex. Reindex is
  optional for the filters.
* **Tests.** `tests/unit/test_kv_semantics.py` holds the measured truth table (every row of the probe) and checks the in-memory store
  against it; the refusal rules; the element-copy helper; the migration with paging; the duplicate-flag refresh; and every array facet
  against a Python-side count over the stored documents. `LiveKVStoreParityTest` checks the same table against the live store and
  `LiveKVStoreParityTest.test_paging_and_boolean_operators` covers paging on a private `doc_type`.
* **Evidence.** Before (lab, 0.17.0 at `201ec8c`, worktree): full live run with GitHub, remote sync and conf write, 86 tests, 5 failed
  (the N-15 five), 3 skipped (run B); default run, 86 tests, 6 failed (the N-15 five, and
  `test_availability_filter_matches_readiness_counts`, which passed in three isolated repeats and is not attributed), 9 skipped (run A).
  Before, 0.16.1 (`7fda31c`): the five tests, all FAIL. After (0.17.1 build 32, the same lab): the five tests pass (`5 tests, OK`); full
  run B (GitHub, remote sync, conf write on): 87 tests, OK, 3 skipped (84 passed); full run A (GitHub off): 87 tests, OK, 9 skipped
  (78 passed). The 3 and 9 skips are the ESCU, Sigma and external-match tests, which need ESCU installed and are not on this lab. Migration 0007 was observed on the lab: 1250 summaries put back to version 7
  without copies, the worker recorded `0007_catalog_element_copies`, and the domain and MITRE filters returned the counts a Python
  scan of the stored arrays gives (3 and 6).
* **Not verified.** Splunk 10.2.9, a search head cluster, and any other Splunk version. The search head cluster used for 0.16.1 is
  no longer available. Run `LiveKVStoreParityTest` on any new instance before relying on the catalogue filters there.
* **Upgrade.** Install as usual. The worker adds the copies within a minute. Press Reindex once to clear the "Reindex needed" hint.

## D-096 The system token: every use in the code, replacing "audit and secrets only"
*0.17.1 (documentation; no change to code behaviour, capabilities or ACLs).*

* **Context.** D-011 says the system token is used for exactly two things: appending to `uc_audit` and reading the GitHub
  token. Later decisions added uses: dashboards (D-032), evidence and job collections (D-039, 0.7.2), saved searches
  (D-051), selections (D-062), scheduler roles (D-063), ES and ESCU reads (D-067) and the macro conflict check (D-092).
  The record store behind most handlers (`Context.records()`) runs on the system token. `restmap.conf` and an older
  comment in `api/app.py` still stated the narrow rule, and that comment cited D-028, which D-051 superseded. This record
  lists what the code does now.
* **Decision.** D-011 is amended. The system token is used for the purposes in the table below. Every route that writes
  with it first checks a capability in the handler. Everything else runs on the caller's session: the capability check,
  the configuration read (`configs/conf-ucm`), the catalogue and inventory reads (`Context.store`), every search
  (`SearchClient`), the platform probe, the synchronous reindex, and the macro create and remove writes.
* **Mechanism.** `bin/ucm_rest.py` passes splunkd's `system_authtoken` into `Context` on each request (`passSystemAuth =
  true` in `restmap.conf`). `Context.records()`, the audit store and the other system uses fall back to the caller's
  session when no system token is supplied (the unit tests use that path).
* **Uses.** Handler names are in `sunavigator/lib/splunk_ucm/api/routes_*.py`.

| Use | Access | Handlers and services | Code |
| --- | --- | --- | --- |
| Audit trail: every governed action is appended; the chain is read and verified | read, append | every handler that calls `ctx.audit`, including `get_audit` and `post_audit_verify` | `api/app.py` (`AuditService` on `KVStore(system)`), `audit.py` |
| Record store: sync state and jobs, reindex job, readiness, validation, discovery state, source mappings, selections, external matches, deployments and revisions, control-test fixtures, framework definitions, dashboards, macros | read, write | `post_sync`, `post_import`, `post_reindex` (background branch), `get_reindex`, `get_discovery`, `post_discovery`, `post_mappings`, `post_mappings_delete`, `get_readiness_summary`, `get_readiness_recommendations`, `get_readiness_usecase`, `post_readiness`, `post_readiness_assess`, `get_selections`, `post_selections`, `post_selections_delete`, `get_validation`, `post_validate`, `post_preview`, `get_external`, `post_external`, `get_frameworks`, `get_framework_catalogue`, `get_framework_matrix`, `get_framework_navigator`, `get_framework_technique`, `post_framework_import`, `post_framework_activate`, `get_deployments`, `get_deployment`, `get_deployment_diff`, `get_deployments_export`, `post_controltest_import`, `_deployment_action`, `get_dashboards`, `post_dashboard_preview`, `post_dashboard_create`, `post_dashboard_delete`, `get_macros`, `post_macro_preview`, `post_macro_create`, `post_macro_remove` (their record part), and the readiness, selection, validation, deployment and macro parts of `get_usecase` | `api/app.py` `Context.records()` and the services it builds |
| Saved searches: a deployed search is created, enabled, disabled or retired with the system token after the capability check; control-test events are sent to the raw receiver with it | write | `_deployment_action` | `deployment/savedsearch.py`, `deployment/controltest.py` (`splunk_runner`, ingest) |
| Views: generated dashboards are written and removed under the app's `data/ui/views` | write | `post_dashboard_create`, `post_dashboard_delete` | `dashboards/service.py` (`ViewClient`) |
| Scheduler principal: the roles and index access of the scheduled-search owner are read for findings and for the deployment checks | read | `get_readiness_summary`, readiness assessment, the default-index check in `_deployment_action`, `SchedulerAccess` | `readiness/principal.py`, `api/routes_deployment.py` |
| ES and ESCU presence and the saved-search state ESCU ships for a use case; other apps' saved searches are not written | read | `get_usecase` (hand-off), `get_platform` | `platform/security_content.py` (D-067) |
| Macro conflict check: all apps' macro definitions and private ones are read before a create | read | `get_macros`, `post_macro_preview`, `post_macro_create` | `macros/service.py` (`MacroClient` reader, D-092) |
| GitHub token: read from `storage/passwords` for the manifest of a remote provider | read | `get_manifest` | `api/routes_content.py` |

* **Not the system token.** The background worker runs with the modular-input session key, not the system token (D-011).
  The caller's session covers the handlers and reads not listed above: `get_catalog`, `get_catalog_facets`,
  `get_categories`, `get_providers`, `get_sync`, `get_inventory`, `get_inventory_coverage`, `get_environment_health`,
  `get_mappings`, `get_readiness`, `get_operations`, `get_framework_controls`, `get_framework_clause`,
  `get_framework_evidence`, the synchronous branch of `post_reindex`, the capability probe in `get_platform` (its ES and
  ESCU part is in the table above), and every search.
* **Consequences.** A handler that reaches a system-token store without a capability check is a defect. The
  capability and collection-ACL tests (`test_write_paths.py`, `test_collection_acl.py`) must cover each write above.
  Moving any of these uses back to the caller's session needs per-collection ACL changes first (D-039 explains why the
  admin-write collections moved).
* **Not changed.** No code, capability, ACL or stored data changed in this record. `restmap.conf`, `docs/SECURITY.md` and
  `docs/ARCHITECTURE.md` now describe the same uses.

## D-097 An installed data model with no events caps the use case below ready (supersedes the D-093 scoring statement)
*0.17.2 (owner decision, 30 Nov 2026).*

* **Context.** D-072 (0.9.5) made an installed CIM model with no events in the last 24 hours a partial requirement, and
  D-093 (0.17.0) kept that and left the scoring unchanged. A partial requirement has half credit and does not block
  ready. On the standalone lab UC-9.1.1 with its model installed and empty scored 92 and was `ready`, although its only
  data model held no events. The owner decided that such a use case must not be ready.
* **Decision.** While any `cim_model` requirement of a use case is stored with `populated: no`, its state is never
  `ready`. It is `partially_ready` at most, or lower when the score or the coverage says so. The D-093 statement that an
  empty model "lowers the requirement to partial" and "the scoring engine is unchanged" no longer describes the scoring;
  the status rule (partial, code `model_empty`) stays.
* **Mechanism (the least invasive change that guarantees the cap).** The requirement keeps status `partial` and half
  credit. `readiness/scoring.py` has one more condition: `empty_model_caps(results)` is true when an uncollapsed
  `cim_model` result has `populated == "no"`, and `score()` does not return `ready` when it is true. The score value is
  not changed by the cap. The other option, status `not_met`, was rejected: a critical model is a blocker, so the use
  case would become `blocked`, and `[deployment] block_enable_states` (default `blocked`) would then stop enabling it.
  That is a larger change than the owner asked for, and it would give the same state as a missing model, which the owner
  kept as it was. A member of an any-of group that is collapsed (another alternative is better) does not cap.
* **Unchanged.** A missing model stays `not_met` (`model_missing`), as before. `unverified` stays neutral: a check that
  did not run or did not finish gives `met` with a reason and no cap. With `[discovery] populated_check = false` every
  model is `unverified` (`check_disabled`), so no cap. `populated: yes` is `met`. No data evidence state changes
  (D-070).
* **Wording.** The result detail for `model_empty` says the model is installed but has no events in the last 24 hours,
  that the use case cannot be ready while it stays empty, and how to check: `| tstats count from datamodel=<model> where
  earliest=-24h` as a user who can read the indexes, the feeding add-ons' tags, the scheduled account's read access, and
  discovery again (the check is a snapshot). The recommendation reason, the use-case page help (the populated flag, the
  `model_empty` hint, the Data line) and the readiness glossary (`ready`, `partially_ready`, `partial`) say the same.
  The Data column of the catalogue says it is separate from readiness, except for an installed empty model.
* **Engine.** `ucm.readiness/7` (was `/6`). Stored assessments are stale after the upgrade (`engine_upgraded`) and the
  worker recomputes them once; the states of use cases with an empty model can drop from `ready` to `partially_ready`.
  No other stored value changes shape. Scores of use cases with an empty model are the same as before this record.
* **Not changed.** The populated check, the discovery data, the `populated` values, the requirement levels, the weights,
  the thresholds, the blocker rules and the deployment gates.
* **Regression corpus.** `tests/fixtures/readiness` has no data-model requirement, so its metrics do not move and
  `baseline.json` is unchanged. The corpus test passes with the same counts.
* **Tests.** `tests/unit/test_readiness.py` (`EmptyModelScoringTest`: the cap at partial for every level, size and
  confidence; critical empty is partial, not blocked; unverified neutral; missing unchanged; yes and switched-off ready;
  any-of exception; `test_uc_9_1_1_with_an_empty_model_is_partially_ready`), `tests/unit/test_populated.py` (wording),
  `tests/js/test_handoff.js` (populated flags text). Live: `LivePopulatedTest` asserts the UC-9.1.1 states (ready with
  the installed model, partially ready with the empty one).
* **Live evidence.** Full live suite on the standalone 10.6.2.5 instance, 30 Nov 2026, before and after the change
  (counts in CHANGELOG 0.17.2).

## D-098 A splunkd listing with bytes that are not UTF-8 is read, not rejected
*0.17.3 (bug fix, 3 Dec 2026).*

* **Context.** On a local macOS install of Splunk 10.6.2.5 every discovery job failed with "invalid JSON from splunkd".
  The job record named `/servicesNS/-/-/data/lookup-table-files`. splunkd copies each lookup file's CSV header into
  `fields_array` as it is on disk, and one CSV in another app (a sample-data generator) was saved in a single-byte
  encoding: byte `0xCA` between "Microsoft Exchange" and "Active Directory", at offset 278264 of an 806185-byte
  response. `SplunkdTransport.json()` decoded strictly as UTF-8; `UnicodeDecodeError` is a `ValueError`, so the
  listing was reported as invalid JSON, and because the knowledge-object listings are fatal to the job, nothing was
  discovered. The cluster validation (D-089) did not meet this, because no app there had such a file.
* **Decision.** splunkd response bodies are decoded as UTF-8 with invalid bytes replaced by U+FFFD
  (`storage/transport.py`, `splunkd_text`). A replacement is logged at WARNING with the request path and the offset of
  the first invalid byte. A body that still does not parse is reported as "invalid JSON from splunkd (METHOD path)",
  with the path and the first 200 bytes in the details, so the Data Inventory errors column names the request.
* **Scope.** `SplunkdTransport.json()` (every listing, search and KV Store call made through it) and the two
  `configs/conf-macros` reads that parse the body themselves (`SearchClient.macro_catalog`, `MacroClient`), which read
  other apps' macro definitions. Reads of SUNavigator's own objects (its saved searches, views, KV Store documents) and
  provider API bodies are unchanged.
* **Effect on data.** Only the replaced characters differ. Discovery stores names, apps, sharing and types from these
  listings, and the definition of CIM index macros, not CSV headers; a value with an invalid byte is stored with U+FFFD
  in its place.
* **Rejected.** Making each knowledge-object listing non-fatal on its own: that would hide a listing that cannot be
  read at all, and it does not fix the decoding, which also affects the macro reads.
* **Tests.** `tests/unit/test_splunkd_encoding.py`: the transport replaces the byte; `list_knowledge_objects` returns the
  lookup from a body with the byte; both macro reads parse such a body; valid UTF-8 is unchanged; the invalid JSON error
  names the method and path. The unfixed code fails with the message and path of the job record.
* **Live.** On 4 Dec 2026 the maintainer installed 0.17.3 on the local macOS 10.6.2.5 standalone instance that had failed
  every discovery job, and discovery completed (the same instance the failure was reproduced on).

## D-099 Use cases written in the app are content of provider `custom`, assessed and not deployed
*0.18.0 (feature, 4 Dec 2026).*

* **Context.** The maintainer asked for a way to bring the user's own detection content into the catalogue: paste or
  type a search, and let the app test its readiness like any other use case. Every other provider is a read-only copy of
  someone else's repository, so the app had no place for a record the user owns.
* **Decision.** A new provider id `custom`, with one fixed category ("My use cases"). The record is what the person
  typed: `id`, `title`, `spl`, optional `description`, `criticality`, `domains`, `tags`, and `requirement_overrides`.
  Saving builds a one-record `ucm-content-bundle` of provider `custom` and imports it through the same validation,
  normalization, storage and summary path as any provider (`BundleImportService`), so the catalogue, readiness,
  selections, backlog, coverage and the use case page need no special case. A bundle with provider `custom` can also be
  imported from a file; it is forced to `partial`, so it never withdraws the use cases it does not list.
* **Requirements.** The normalizer reads them from the search (`analyze`, `derive_requirements`), with one difference:
  an index named in a search the person wrote is **required** (for other providers an index in the SPL is an example and
  informational), unless it contains a wildcard. The person may change a level, ignore a requirement or add one the
  search cannot show (an add-on, a product). Those changes are stored as `requirement_overrides` (drop, level, add) and
  applied on top of what is read from the search every time the record is normalized, so an edited search gets its
  requirements read again and the person's changes stay. Added requirements have source `local`. Readiness adds its own
  checks (the search parses, the scheduled account may read the indexes) as for every provider.
* **Assessed only (until 0.22.5).** Through 0.22.4 a custom use case could not be deployed: `DeploymentService.save_draft`
  refused it (`custom_not_deployable`, 409), `GET usecase` returned no allowed deployment actions and a `blocked` note,
  and the page showed "Assessed only, not deployed from here". That was the safe default while N-17 was open. **D-113
  (0.22.5) lifts the refusal** and uses the same deploy workflow as provider content.
* **Who and how.** Preview, save, retire and the list need `ucm_manage_content`, on the server (routes `custom`,
  `custom/get`, `custom/preview`, `custom/save`, `custom/retire`; exposed in `web.conf`; `custom/` is a governed prefix,
  so a refused request is audited). Saving audits `content.custom.saved` (id, title, SPL SHA-256, override counts) and
  retiring audits `content.custom.retired`; the import also writes the usual `content.sync.*` rows. The search is
  never run by these routes: the preview uses static analysis, lint and the command policy (`classify`) only, and
  warns about side-effect commands. The readiness parse is the app's normal parse of the saved text.
* **Limits.** Title 200 characters, search 20,000, description 4,000, 20 tags of 50, 50 overrides of each kind. Ids are
  lower-case letters, digits, dots and hyphens (at most 64); without one the app derives a readable id plus six random
  characters. Retiring marks the record `withdrawn` and removes its readiness row; saving it again brings it back.
* **Not built.** CSV import (a JSON bundle works; CSV has no place for requirement changes), sharing a custom use case
  between instances, and any export other than the bundle format.
* **Rejected.** A separate store for custom content (a second path to keep consistent with the catalogue, readiness and
  coverage); running the search to prove it (that is the validation feature, which already exists per use case).
* **Tests.** `tests/unit/test_custom_content.py` (24 tests): request validation, preview, requirement overrides, save,
  edit, unchanged, retire and bring back, bundle import that never withdraws, the deployment refusal and the use case
  page, route capabilities, and the API round trip. `tests/js/test_admin.js` (the form, preview, overrides, save, edit,
  errors) and `tests/js/test_usecase.js`. **Not run on a live Splunk:** the lab was decommissioned before this release.

## D-100 Readiness can be filtered by provider and shows a per-provider breakdown
*0.18.0 (feature, 4 Dec 2026).*

* **Context.** With Fenre, ESCU, Sigma and now custom content in one catalogue, the Readiness page mixed them. The
  maintainer asked for a provider filter.
* **Decision.** Each readiness document carries `provider` (from the use case's provenance). `GET readiness` takes one
  or more `provider` parameters (lower-case id, validated); the page has a Provider drop-down that lists the providers
  with assessments and their counts, and a "By provider" table (shown when at least two providers have assessments)
  that splits the five states per provider; a row filters the list. `GET readiness/summary` returns `by_provider`
  (counts per provider and state, one count per pair; providers with no assessments are left out). The provider badge
  is shown next to each title. The address keeps the choice (`?provider=custom`).
* **Engine.** `ucm.readiness/8` (was `/7`). The field is new, so stored assessments are stale after the upgrade
  (`engine_upgraded`) and the worker recomputes them once, as in D-097. Scores and states do not change. `provider` is
  declared in `collections.conf` for `uc_readiness`. The summary tiles above the table are still totals over all
  providers; the filter changes the list only.
* **Tests.** `tests/unit/test_custom_content.py` (`ProviderFilterTest`: field on every assessment, filter, combination
  with state, bad values, breakdown sums, API) and `tests/js/test_readiness.js` (six tests). Not run on a live Splunk.

## D-101 A getting started guide on Home and Refresh buttons on the job pages
*0.19.0 (usability, 4 Dec 2026).*

* **Context.** The first tester asked for a guided first run (providers and themes, data discovery, readiness) and for a
  button that refreshes a page while an import or discovery is queued, instead of reloading the tab.
* **Decision.** Home already had six steps and a "next step" badge. The guide is a box above them that shows only while
  one of three facts is missing (catalogue has use cases, a discovery has completed, an assessment exists), names the
  first missing one, says what to do and links to the page. It adds no state: it uses the facts Home already reads. Home
  also reads `jobs` from `sync`, `discovery` and `readiness/summary`; while one is queued or running it says so and
  checks again every five seconds. `ucm.refreshBar` (a button and "Updated hh:mm:ss UTC") is on Home, Content
  Administration, Data Inventory and Readiness; the three pages already polled while a job was active, the button covers
  jobs queued from elsewhere and the first view after one was queued.
* **Not done.** Overview has no job state to refresh. No server change.
* **Tests.** `tests/js/test_home.js` (five), `test_admin.js`, `test_readiness.js` (one each). Not run on a live Splunk.

## D-102 App Administration: change `ucm.conf` settings from the app
*0.20.0 (feature, 4 Dec 2026).*

* **Context.** The first tester asked to override `ucm.conf` settings from the UI, for example `[deployment]
  allow_self_approval`, "if you are an admin user". The maintainer chose "make everything visual for admin users"
  over a short list of safe settings, and asked for a page under Administration next to Content Administration.
* **Decision.** A page, *App Administration* (`ucm_app_admin`), backed by `GET settings`, `POST settings/set` and `POST
  settings/reset`, all `ucm_admin` only. The registry (`appsettings/registry.py`) lists 86 settings in nine groups. Each has
  a kind, a range or choice list, and a tier. The shipped default is read from `default/ucm.conf`, not repeated in code.
  Not in the registry, and said so on the page: the GitHub token, `proxy_url`, `ca_bundle`, and every setting that
  decides where content comes from (owner, repo, ref, allowed refs, bases, hosts, asset, pack) plus per-provider
  timeout, retries and package size.
* **Two tiers.** Operational settings save with one click. The 18 governance settings (approval and four-eyes rules,
  `scheduled_owner`, all of `[actions]`, `extra_safe_commands`, `[audit] refusals`, `[retention] audit_days`) need a
  reason of 10 to 500 characters and the setting's id typed as confirmation; the server enforces both. A banner shows on
  App Administration, Deployments and the use case deployment card while `allow_self_approval` is on.
* **Write path.** `POST /servicesNS/nobody/sunavigator/configs/conf-ucm/<stanza>` with the caller's own session (the
  stanza is created with `name=` on a 404). Splunk's ACL on `[ucm]` (`admin`, `sc_admin`, `ucm_admin` may write)
  applies on top of the app's capability check, so this opens no access that `ucm_admin` did not have. The value is
  read back; a write that does not take effect (a file with higher precedence) is reported, not hidden.
* **Audit.** `settings.change_requested` is written before the write and checked to be stored (if not, nothing is
  written); `settings.changed` follows with outcome `success` or `failure`. Both carry setting, tier, old, new, reason and
  whether it was a reset. `expected` (the value the page showed) makes a second administrator's change a `409
  settings_changed` instead of a silent overwrite. Unchanged values write and audit nothing.
* **Ranges come from the code.** Every range and default is compared by a test with every `get_int`, `get_float`,
  `get_bool` and `get` call in the code (`CodeAgreementTest`), so the page accepts what the code uses as typed. Every key
  of `default/ucm.conf` must be in the registry or in the explicit list of keys kept out.
* **Limits.** (1) A change made in the file or directly through splunkd is not audited by this page. (2) "Source" is
  shown as *changed from default*, not as file versus page: splunkd's conf endpoint does not say which file a value
  came from. (3) Reset to default writes the default value, it does not delete the line. (4) Not run on a live Splunk (N-18).
* **Rejected.** A fixed list of "safe" settings only (the maintainer chose full coverage); a second approver for governance
  changes (one-person labs are the case that asked for this; the reason, the typed name and the audit row are the
  control); writing with the system token (it would let Splunk's ACL on the file be bypassed).
* **Tests.** `tests/unit/test_app_settings.py` (30): registry against the file and the code, validation per kind, change,
  reset, unchanged, stale page, Splunk refusal, override, audit store down, routes and capabilities.
  `tests/js/test_app_admin.js` (14). Not run on a live Splunk.

## D-103 The user guide inside the app
*0.21.0 (feature, 4 Dec 2026).*

* **Context.** Users had to leave Splunk for GitHub to read the user guide. The maintainer asked for a section under Home.
* **Decision.** A page *User guide* (`ucm_guide`), linked from the menu, from a Home section and from the
  getting-started box. It renders `docs/USER_GUIDE.md` and its screenshots from files shipped in the app.
* **How.** `tools/build_guide.py` writes `static/guide/text.js` (an AMD module returning the markdown, loaded the same way as
  `ucm_common.js`) and 87 PNGs (width at most 1200, 128 colours, skipped when the source hash is unchanged) with a
  `manifest.json` of source hashes. `ucm_guide.js` has its own small markdown reader (headings, paragraphs, lists, tables,
  code blocks and spans, emphasis, links, images); it builds DOM nodes and never uses `innerHTML`, so guide text cannot inject
  markup. Links: `#id` inside the guide, `http(s)` as new-tab links, other schemes dropped, relative document links go to
  the file on GitHub. Each `## ` heading is a chapter; the address follows the chapter (`?c=`).
* **Rejected.** Fetching the markdown from GitHub at run time (needs egress, breaks offline and cloud installs, shows a
  different version than the app); a REST route serving the file (a new route to govern for a static file); full-size
  PNGs (about 3 times bigger); a markdown library (a third-party file to inventory and keep current).
* **Cost.** About 6 MB more in the package. The text describes the version named in its own "how far this guide can be
  trusted" section, not necessarily the installed one; that wording is the guide's, unchanged.
* **Not done.** The operator guide is not in the app. No route, capability, setting or lookup is added.
* **Tests.** `tests/js/test_guide.js` renders every chapter of the real guide, checks packaged screenshots and that every
  internal link has a target; `tests/unit/test_guide_bundle.py` ties the packaged text and pictures to `docs/`. Not run
  on a live Splunk.

## D-104 User guide: no screenshots, links into the app
*0.21.1 (change to D-103, 4 Dec 2026).*

* **Context.** 0.21.0 shipped 87 screenshots (about 6 MB, 15 times the rest of the package). The maintainer asked for the
  guide without pictures, and for links to the areas of the app, to shrink the package and to help navigation.
* **Decision.** `tools/build_guide.py` leaves out every line that holds only a picture; the viewer never loads a picture
  (an inline one would show its description). Each chapter about a page or a task starts with an **Open in the app** bar
  (`APP_LINKS` in `ucm_guide.js`: guide anchor to app pages). The footer links to the guide with screenshots on GitHub.
* **Rejected.** Links written into `USER_GUIDE.md` itself (they would be dead on GitHub); linking every bold page name in
  the text (3 to 4 true hits in the whole guide, with false hits such as the Coverage column); keeping a few key
  screenshots (the same maintenance for little help).
* **Cost.** Sentences such as "Screens: 0.11.0 ..." and "(screenshot 97)" stay in the text and point to pictures that
  are only on GitHub. The package is again about 0.5 MB; a Pillow dependency of the build tool is gone.
* **Tests.** `tests/js/test_guide.js` (no picture is loaded; every mapped chapter exists; every linked page exists and is
  in the menu); `tests/unit/test_guide_bundle.py` (the packaged text is the guide minus picture lines, no picture file
  anywhere in the app). Not run on a live Splunk.

## D-105 Simplify the pages: tabs, folded small print, hide what a role cannot use
*0.22.0 (usability, 4 Dec 2026).*

* **Context.** A tester wrote that the app does everything and is hard to use: the use case page was one long scroll, pages
  were a stack of cards, caveats sat next to every figure, and every button showed for every user although the server
  refuses most of them. The maintainer asked to simplify without losing functionality, and chose three things: hide buttons a
  role cannot use, regroup the menu, and make the use case page the first one to simplify (issue #36).
* **Decision.**
  * **Tabs.** Use case page: Summary, Requirements and data (with the number still open), Search, Deploy, Details.
    Data Inventory: Discovery and health, Sources, Mappings, Detections already running. Content Administration: Content
    sources, Your own use cases, Catalogue summaries, Audit trail. Coverage: Techniques and gaps, Other frameworks, Control
    catalogues (and Run status when asked for). All panels are built once and the inactive ones are hidden, so searches,
    anchors and open dialogs keep working. The tab is in the address (`?tab=`; the first tab needs none) and old links
    (`#ucm-sec-*`, `?cat=`, `?clause=`) open the tab that holds the target.
  * **Small print behind a fold.** Legends, "how to read this page", "why this is not a guarantee" and similar text are in a
    closed "Why?" or "How to read" block next to the figure. Nothing was deleted.
  * **Next step.** The use case Summary names the one thing to do next (re-assess, run discovery, parse the search, plan the
    deployment) and links to its tab.
  * **Hide, do not disable.** A button the signed-in user's role cannot use is not drawn; a one-line note says which
    capability it needs. New read-only route `GET ucm/me` returns the user name and four booleans (manage content, run
    discovery, deploy, admin). If it cannot be read, nothing is hidden (fail open). **The server still enforces every
    capability on every request**; hiding is a courtesy, never the control. Nothing in a role was widened.
  * **Menu.** Home; Content (Catalogue, Overview, Backlog); Data (Inventory, Readiness); Deployments; Insights (Coverage,
    Domain dashboard, Generated dashboards); Administration (Content Administration, App Administration); Documentation.
    The page labels are unchanged.
  * **Small fixes found on the way.** The deployment panel said "No deployment action is available to you" while a draft
    could be saved; it now says "You can save a draft". Toolbar drop-downs on Coverage and Deployments were full width and
    stacked; they are inline.
* **Rejected.** A wizard or a second "simple mode" (two UIs to keep true); removing the checks and notes from the page (the
  tester's complaint was reading effort, not wrong content); disabling instead of hiding (a greyed button invites a ticket);
  deciding visibility in the browser from Splunk roles by name (roles are renamed, capabilities are the contract).
* **Cost.** Four helpers in `ucm_common.js` (`withMe`, `readOnlyNote`, `fold`, `tabs`) and about 300 lines of CSS. One more
  REST read per page that hides buttons (cached per page load).
* **Limits.** Not run on a live Splunk. The pictures in the guide are rendered from the real page scripts with made-up data
  (D-106).
* **Tests.** `tests/unit/test_me_route.py` (3), `tests/js/test_simplify.js` (11), the use case tests (tabs, deep links, gating,
  next step) and the Home tests.

## D-106 All current documents inside the app, and pictures rendered without Splunk
*0.22.0 (feature, 4 Dec 2026).*

* **Context.** After D-103/D-104 only the user guide was in the app; the operator guide, feature status and the rest stayed on
  GitHub, and the guide's pictures were from 0.11.0 on a live Splunk, no longer true after the tabs. The maintainer asked to
  update all documentation, put it in the app, and take new screenshots.
* **Decision (documents).** *Documentation* (`ucm_guide`, renamed from *User guide*) shows seven documents: user guide,
  operator guide, feature status, security, architecture, roadmap, changelog. `tools/build_guide.py` writes
  `static/guide/<id>.js` for each (picture-only lines left out, as D-104); `?doc=<id>&c=<chapter>` opens one; links between the
  documents stay inside the app; "On this page" lists the headings of a long chapter. Decision records, handover, pending
  issues, the historical plans and the investigations stay on GitHub: they are for the maintainer. DOCUMENTATION_STATUS says
  which document is in the app.
* **Decision (pictures).** `tools/render_screenshots.py` renders the real page scripts and the real `ucm.css` in headless
  Chromium against a stand-in backend (`tools/screenshots/mock_api.py`) with made-up data, and writes `docs/images/ui/`
  with a manifest. The deployment pictures come from the real `DeploymentService` run in memory by the unit tests' fakes, so
  the states, history and allowed actions are the app's own. What is not real: Splunk's menu and header, Splunk's CSS (a
  stand-in is used), the data, and anything that needs a running Splunk. Pictures of Splunk itself and of flows the stand-in
  cannot produce stay from 0.11.0 and the guide says so.
* **Rejected.** Starting Splunk on the cloud VM (port forwarding would hijack the maintainer's local ports); drawing a fake
  Splunk chrome (it would look like evidence of a run that did not happen); keeping the 0.11.0 pictures as if current.
* **Cost.** About 0.5 MB more in the package for six more documents; 5 MB of pictures in the repository only (the package
  still contains no picture). The harness needs Playwright and a jQuery 3 file, neither committed.
* **Tests.** `tests/unit/test_guide_bundle.py` (7: modules equal the documents, same document list as the viewer, links to
  files that exist, size limit, no picture in the app), `tests/js/test_guide.js` (all chapters of all seven documents render,
  every link resolves).

## D-107 Two KV Store array behaviours, and readiness rows of withdrawn use cases
*0.22.1 (fixes found by the first live run of 0.22.0, 7 Dec 2026).*

* **Context.** The maintainer ran 0.22.0 on a local Splunk Enterprise 10.6.2.5 (macOS arm64, KV Store on the PostgreSQL
  backend, `kvstore-p`). The live suite ran 82 tests: 15 failures, 1 error, 8 skipped. Three groups were product or
  record questions, the rest were lab setup or tests that assumed an empty lab.
* **Finding 1: the KV Store array behaviour is not one thing.** On 30 Nov 2026 a plain key compared an array of strings as a
  whole value (N-15, D-095). On the 7 Dec lab the same plain key matched any element (`{"tags": "x"}` found `["x","y"]`),
  and `$in`, `$regex`, `$gt` and `$ne` looked inside the array too; the same Splunk version, so the backend is the likely
  cause. Whole-array equality, dotted paths into arrays of objects, and the refused operators were unchanged; two forms that
  the first lab refused with 400 (a list inside `$in`, a dict as an equality value) were accepted. I do not know the backend
  of the 30 Nov lab, so the two are named by what they do (`whole_value`, `element_match`), not by product.
* **Decision.** The app is correct under both because the catalogue filters query the `<field>_m.v` copies. That is now
  tested, not assumed: `tests/kv_profiles.py` holds the second behaviour as an in-memory store, the catalogue filter tests
  run on it, and the whole unit suite passes with `UCM_TEST_KV=element_match` (only the tables of the first behaviour are
  skipped). `LiveKVStoreParityTest` detects which behaviour an instance shows and requires every probe to match that profile;
  an instance that matches neither fails. The live test was not loosened: it still fails on a third behaviour. The two
  forms the second lab accepted are recorded as accepted, with their result keys printed for the next record.
* **Finding 2: readiness summary larger than the catalogue.** `readiness/summary` said 2789 partially ready use cases and
  `catalog?availability=partially_ready` said 2762. A sync or import that withdrew a use case left its readiness row behind;
  the summary counted it, the catalogue (active only) did not. The same direction as the single failure recorded on 0.17.0
  (`5 != 6`, "not explained" in the handover). Cause confirmed in code and reproduced by a unit test that fails before the
  fix. Whether these 27 rows are the same on the lab is checked by the live test, which now names the orphan rows when it fails.
* **Decision.** `ContentRepository.mark_status` deletes the readiness rows of the use cases it withdraws. Migration
  `0008_readiness_orphans` removes the rows already left behind (withdrawn or missing catalogue row) once, on the first
  worker run after the upgrade. The assessment already removed them on its next run; nothing else changed.
* **Not product defects.** (a) Deploying is refused until `[deployment] scheduled_owner` names a user with the
  `ucm_scheduler` role (HTTP 400, correct); the three deploy tests need it on the lab. The Overview card and the Deploy tab
  already say so. (b) Two live tests assumed an empty lab: the twin probe took the first ESCU use case (which had a real
  Fenre twin) and the external-match probe wanted an ESCU search without macros (none of the first 40 had none). The twin probe now
  looks for an ESCU row without a twin; the external-match probe falls back to a one-record fixture with a plain search and
  removes it afterwards. Neither was run live here.
* **Rejected.** Changing the live parity table to the second behaviour only (it would fail on the first lab again);
  loosening the live assertions; filtering orphans at read time (a join on every summary call, and the stale row would still
  exist); defaulting `scheduled_owner` to `admin`.
* **Limits.** The new live-test code (profile detection, twin search, fixture fallback) and the migration are covered by unit
  tests only; run `LiveKVStoreParityTest`, `LiveApiTest.test_availability_filter_matches_readiness_counts`,
  `LiveProviderNavigationTest` and `LiveExternalMatchTest` on the lab. The 0.22.0 pages were not yet exercised in a browser
  on a live Splunk (steps 8b to 10 of the local test prompt did not run).
* **Tests.** `tests/unit/test_readiness_consistency.py` (5), `tests/unit/test_kv_semantics.py` (profile tests and the
  catalogue filters on the second behaviour), migration lists in `test_hardening.py` and `test_provider_navigation.py`.

## D-108 The 0.22.1 live run: two test defects, document versions, and what stays open
*0.22.2 (7 Dec 2026).*

* **Context.** The maintainer's local agent ran 0.22.1 on the same Splunk Enterprise 10.6.2.5 (macOS) with `scheduled_owner`
  set: 84 live tests, 2 failures, 7 skipped; discovery, ESCU sync, custom use case, two-person deploy, restart persistence
  and AppInspect (plain and cloud: 0 errors, 0 failures) passed. Nothing was pushed from the lab.
* **Twin probe (test defect).** `test_twin_links_both_ways_with_and_without_the_twin` expected the new twin pair in the first
  50 of 222 twin rows, and no twin after removal. On a populated lab neither holds. It now pages through all rows and compares
  the twin count before, during (plus two) and after. No assertion was removed.
* **Availability test.** Failed once: `ready` 1427 in the summary against 1423 in the catalogue. `0 readiness rows have no
  active catalogue row`, so it is not the D-107 mechanism, and every state matched when read again after the suite and after
  a full ESCU sync. The likely cause is the readiness worker writing between the summary read and the catalogue reads; I
  have not proved that. The test now accepts a comparison only when the summary was identical before and after the catalogue
  reads (retrying for two minutes), so a stable difference still fails.
* **Migration 0008 removed 0 rows on that lab.** The 27-row gap of 0.22.0 was gone before 0008 ran (the assessment removes
  orphans on its next run, and the lab had assessed in between). The code defect fixed in 0.22.1 is real and proven by a unit
  test, but this lab does not confirm it was the cause of those 27 rows. It is recorded as unconfirmed.
* **Documents.** The user guide, Security and Architecture said 0.22.0 inside the app. A unit test now requires every in-app
  document to name the current version in its opening lines.
* **KV profile.** The two forms the PostgreSQL-backed lab accepts have recorded keys, and the live test asserts them. The
  in-memory stores still refuse both forms, deliberately stricter.
* **Still open.** Catalogue facet click-through and the first-load time of the catalogue (20k rows, "Loading catalogue" still
  showing after 2.5 s) were not verified; HTTPS on port 8000 is not offered on that lab so the browser checks used HTTP; the
  changes of this release are tests and documents and were not run live.
* **Tests.** `test_release_consistency.py` (document versions), `test_kv_semantics.py` (renamed constant).

## D-109 CI reliability and unreadable release packages
*0.22.3 (7 Dec 2026).*

* **Context.** An independent review of 0.22.2 pointed at the red CI. Checking the runs showed the last green one was 29 Nov (0.15.0);
  every run since Sigma landed was red, and I had not looked: unit tests passed on my machines, which have PyYAML.
* **Cause.** The runner has no PyYAML. Blocking `import yaml` locally gives the CI result exactly: 1361 tests, 1 failure, 7 errors.
  `3 != 1` is a consequence: `release_base._provider` kept the parsed package only on success, so a package that downloaded but
  could not be read was downloaded again for each category (three in the test).
* **Decision.** (a) The unit job installs `pyyaml==6.0.2`, the version in Splunk 10.6's Python; the app code stays standard-library
  only. Skipping the Sigma tests without PyYAML was rejected: it would turn CI green and leave Sigma untested.
  (b) `fail-fast: false`, because the 3.9 job was cancelled by the 3.13 failure and has never been seen. (c) A read failure
  (`ValidationError` turned into `ProviderError`) is remembered on the provider instance and raised again; the asset is
  immutable, so reading it again cannot succeed. Integrity failures (size or digest) are not remembered, since a truncated
  download may succeed on retry. No cache across runs.
* **Not done.** N-16 (when taken up: skip when the cluster state is unknown, no setting), N-17, N-18 (needs the lab), and the migration
  0008 scan and delete pattern (no evidence of a problem).
* **Process.** After every push, read the CI result before reporting; a local pass is not a CI pass.
* **Tests.** `test_sigma_release.py`: unreadable package downloaded once; integrity failure retried. The first fails without the fix (`3 != 1`).

## D-110 Phase 0 closed; N-18 is a known limit; N-16 stays accepted
*0.22.4 (7 Dec 2026).*

* **Context.** Phase 0 (stabilisation) asked for a live rerun of 0.22.3 including App Administration writes (N-18) and
  decisions on N-16 and N-17. Prompt 2 ran on Splunk Enterprise 10.6.2.5 standalone, macOS, KV Store `element_match`,
  SUNavigator 0.22.3 at `e53cbc3`. The report is outside the repository (`su_navigator-work/reports/SUNavigator-0.22.3-live-recheck.md`).
* **Live recheck.** 1372 unit tests OK under Splunk's Python; Node tests of the browser code exit 0; 28 live tests OK,
  1 skipped (GitHub remote). Catalogue after load: 18233 use cases, Availability ready 1340 matching the summary,
  search `lockout` 8. App Administration as `admin`: operational write, governance write with reason and confirmation,
  colon stanza `[provider:fenre]`, next GET without reload. Viewer 403. Reset writes shipped defaults as explicit lines
  in `local/ucm.conf` (does not delete keys).
* **N-18.** Closed as a known limit, not a defect. (1) A user with only `ucm_admin` (no Splunk `admin`) may read the 86
  settings and is refused on write: HTTP 403 `conf_write_denied` ("Splunk did not allow this account to write
  local/ucm.conf"). The app already accepts `ucm_admin`; Splunk's conf ACL also has to allow the write. (2) A colon in
  the stanza name is accepted as `admin`. (3) A written value is on the next GET without a reload. (4) The worker
  picking up a changed interval was not shown in 90 s (the worker only logs when a job is not idle). No code change for
  this limit.
* **N-16.** Kept as the accepted fail-open leader gate. Not fixed. When cluster support becomes a goal the direction
  remains: confirmed standalone runs, confirmed captain runs, confirmed non-captain skips, unknown skips and retries;
  no setting.
* **Phase 0.** Closed. Remaining product work is adoption (D-111) and, later, governed deploy of custom use cases (D-112).
* **Tests.** None new for D-110 (documentation of a live check).

## D-111 Recommended next: eligibility from stored assessment (D1–D5)
*0.22.4 (7 Dec 2026).*

* **Context.** Adoption should follow what this environment already has, without a new collection or a new ranking
  formula. The maintainer agreed D1–D5 on Recommended next only; D6–D8 (a first-run path, a coverage view, and
  environment-aware ranking) wait until this slice is used.
* **Decision.** Eligibility is computed at read time from stored readiness, catalogue quality flags and data evidence.
  (D1) No new KV collection. (D2) Eligibility is not ranking: `eligibility.reasons` / `eligibility.notes` are separate
  from the existing ranking `reasons`; `ucm.recommend/2` and the weights are unchanged. (D3) Exclude data only when it
  was checked and is absent (`data_state` `none`, already the case); unknown or unverified data stays eligible with the
  note "Data evidence unknown." (D4) Exclude a use case whose stored gaps include a required product
  (`needs_product_not_installed`). (D5) A `provider_twin` stays eligible with a note; the existing `exclude_quality`
  option can leave twins out.
* **Surface.** Home → Recommended next. Each card shows the eligibility sentences and notes; the list (and the empty
  state) shows left-out counts, including "missing a required product". No new page.
* **Not in this slice.** Ranking that prefers use cases whose data was seen; a first-run or coverage view; deploying
  custom use cases (D-112).
* **Tests.** `tests/unit/test_recommend.py` `EnvironmentEligibilityTest`; `tests/js/test_home.js` for the card wording.

## D-112 Custom use cases may be deployed through the existing workflow (not built)
*0.22.4 (7 Dec 2026). Implemented in D-113 (0.22.5).*

* **Context.** N-17: 0.18.0 assesses a use case written in the app and refuses a deployment draft
  (`custom_not_deployable`). The maintainer chose to allow governed deploy of custom use cases.
* **Decision.** A custom use case may be deployed through the same draft / submit / approve / deploy-disabled / enable
  path as provider content. The extra strictness options (mandatory second person when `require_approval` is off, or
  `ucm_admin` only) were not chosen.
* **Not in this release.** The refusal in `deployment/service.py` (`save_draft`) and the `blocked` note on
  `GET usecase` stay. Lifting them needs a design of the tests (draft, four-eyes, disabled-first, scheduler owner,
  retire) and a later change. This record is the direction, not the implementation.

## D-113 Custom use cases use the same deploy workflow
*0.22.5 (7 Dec 2026).*

* **Context.** D-112 recorded the direction: a use case written in the app may be deployed through the existing draft /
  submit / approve / deploy-disabled / enable path. 0.22.4 left the refusal in the code.
* **Decision.** Lift the refusal. `DeploymentService.save_draft` no longer special-cases provider `custom`. `GET usecase`
  no longer clears `allowed_actions` or sets `blocked`. Preview and stored extras set `deployable` true. Four-eyes,
  disabled-first and scheduler owner are unchanged (D-112 option b). The use case page shows the same draft form as for
  provider content.
* **Tests.** `tests/unit/test_custom_content.py` `CustomDeploymentTest`: a draft returns 200 and `GET usecase` offers
  `draft`. Those assertions fail with the old refusal. Node: a custom use case shows Save draft. The generic
  `blocked` note on the use case page is kept for other reasons.
* **Not in this release.** A live deploy of a custom use case on the lab; extra strictness for custom content.

## D-114 Wording of five small defects
*0.22.6 (7 Dec 2026).*

* **Context.** GitHub issues #34, #35, #37, #38 and #39 are wording or layout. The capabilities, states and helpers they name already exist. No product decision.
* **Decision.** Ship them together as 0.22.6.
  * #34. A 403 or `missing capability` on Check provider is "You cannot check the provider.", not a reachability error.
  * #35. The audit-chain refusal names `ucm_manage_content or ucm_admin`.
  * #37. HTTP 401/403 on `kvstore/status` is unavailable, evidence "not readable by this role".
  * #38. The enable-blocked note is shown only when `readiness.state` is in `block_enable_states`.
  * #39. Delete on a local mapping uses `ucm.confirmAction` before `POST mappings/delete`.
* **Tests.** `tests/unit/test_hardening_0120.py` (audit message), `tests/unit/test_hardening.py` `KvstoreRoleTest`, Node tests in `test_admin.js`, `test_lifecycle.js`, `test_simplify.js`.
* **Not in this release.** #40 (fixture import control), #21/#22, #24, #31, #32, #15 Playwright.

## D-115 Fixture import on Content Administration; Node in CI; refusal-cap accepted
*0.22.7 (8 Dec 2026).*

* **Context.** GitHub #40, #15, #46 and #41. `POST ucm/controltest/import` already exists (`ucm_manage_content`). Node tests of the browser modules already exist and run when `node` is on PATH. D-080 already caps refusal-audit rows. #41 was reported on 10.4.3 and not reproduced on 10.2.9.
* **Decision.** Ship them together as 0.22.7.
  * #40. Content Administration, Content sources: **Import fixtures** next to Offline import. The page POSTs the file to `controltest/import`. Same capability as the REST import. Copy says a new import replaces that provider's fixtures.
  * #15. CI installs Node 20 (`actions/setup-node`) and runs `tests/js/test_*.js` before the unit suite. Playwright is not built. Splunk Web remains a hand check (known limit, no open issue).
  * #46. The D-080 cap is accepted. A flood is visible from the one `refused.rate_limited` marker for that hour; every REST call is still in `splunkd_access`. Documented in `docs/SECURITY.md`. Does not close #32.
  * #41. Closed as unreproduced. 0.12.2 on a single-host 10.2.9: discovery API 0.02 s at most. No 10.4 lab.
* **Tests.** Node tests of Import fixtures in `test_admin.js`; a reader does not get the button (`test_simplify.js`). CI runs the Node suites on both Python matrix jobs.
* **Not in this release.** Playwright, #21/#22, #24, #31, #32, #42, D6–D8.

## D-116 Fenre findings in-app; facet commas; KV bound; internal-index presence; scheduler-role hash; weak control-test verdict
*0.22.8 (8 Dec 2026).*

* **Context.** GitHub #20 (closed as not planned: findings stay in this repository), #26, #24, #19, #17, #22. The remaining open issues that need a product pick (#21) or a lab (#29, #31, #42) or a human review (#32) stay open.
* **Decision.** Ship them together as 0.22.8. Unit and Node tests; not a live run.
  * #20. `docs/FENRE_FINDINGS.md` is an eighth in-app document (Documentation: **Fenre findings**). The working list stays in `docs/upstream/`. Nothing is filed on Fenre.
  * #26. Facet values keep commas. The UI writes `%2C` inside a value; a plain comma remains the separator, so existing URLs are unchanged.
  * #24. Readiness, inventory and coverage counts carry `total_capped`. Joins and coverage scans page with skip/limit instead of stopping at 49 999. The Platform card shows `max_rows_per_query = N; catalogue = M`.
  * #19. An internal index that discovery listed is `met` (`present_not_scanned`) when `include_internal = false`. No new tstats over internals. A name that is not in the inventory stays unverified.
  * #17. The worker hashes the scheduler account's roles and index grants (not filter text) into `uc_sync_state`. A change queues a readiness job and the Overview card says "scheduler roles changed, re-assessing". A failed read leaves the last hash. The two-interval lab proof is not in this release.
  * #22. After a pass, the runner repeats the scoped search on an empty window (2000-01-01). Rows there make the verdict `weak`. Strong passes are unchanged. The six Fenre IDs were not re-run live.
* **Tests.** Unit tests of `%2C` split, `_facet_values`, paged joins, bounded readiness/inventory/coverage counts, `eval_index` presence, grants fingerprint, worker re-queue, empty-window `weak`. Node tests of encode/decode, the Platform bound line, the scheduler card.
* **Not in this release.** #21 (source= searches), #29, #31, #32, #42, Playwright, D6–D8, filing Fenre upstream.

## D-117 Adapted `source=` control tests; CIM field lists; extra L001 names
*0.22.9 (8 Dec 2026).*

* **Context.** GitHub #21 (Option B), #31 (CIM is installed on this lab), #29 (measure extra lint names here). #42 and #32 stay open.
* **Decision.** Ship them together as 0.22.9. Targeted live probes on Splunk Enterprise 10.6.2.5; not a full live suite.
  * #21 Option B. `scope_to_test_index` rewrites `source=` to the per-run marker. A pass after that rewrite is `adapted`, with the reason that the original source filter was not tested. `source!=` and `source IN` stay `not_runnable`. The use-case Search tab and Scope section show a standing note when the SPL has `source=`. Option A (a per-run index) is not built: the app does not create indexes.
  * Lab (Fenre `0e21f019`, 10.6.2.5, `tools/controltest_campaign.py`, results `docs/upstream/control_test_adapted_0.22.9.json`). Static scoping: all eight previously `not_runnable` `source=` IDs become scopable. Live: UC-1.2.4 still not runnable (lookup `windows_service_failure_policy.csv`); UC-1.2.29 still not runnable (regex F-06). The six that were refused only for `source=` ran: UC-2.6.28, 2.6.41, 2.6.43, 2.6.51, 2.6.54 failed (0 rows; four also show the Windows add-on sourcetype rewrite); UC-1.2.6 inconclusive (fixture events were not indexed). `| delete` of `source="ucm-ct-*"` was refused (the lab account has no `delete_by_keyword`).
  * #31. `GET /services/data/models` `eai:data` already holds `objects[].fields[]` and `objects[].calculations[].outputFields[]`. Discovery stores `fields` and `field_count`. CIM 8.8.0 Authentication on this lab: 10 objects, 41 unique names after including calculation outputs (`user`, `src`, `dest`, `action`, `app`, `src_user`, `result` plus 34 declared fields). `eval_cim_model` stays met and lists `missing_fields` from `Model.field` in the SPL as advisory. `acceleration` on the listing is a boolean; there is no `updated_on` / `last_complete`, so stale is skipped unless a stamp appears. Scoring is unchanged. `LivePopulatedTest` still skips when CIM is installed; `LiveCimFieldsTest` runs only with CIM.
  * #29. Fourteen further eval functions probed as `| search <call>` on two makeresults events: 0 rows. `where <call>` is rejected as not boolean except `exact` (invalid args). `where if(...)==1` and `where case(...)==1` return the matching row. Added to `SEARCH_TERM_FUNCTIONS`. Fenre `0e21f019`: L001 82 searches / 90 findings (was 80 / 88); `now` in UC-10.11.76 and UC-22.3.21. L002 56, L003 1, L004 3, L005 1, L006 2 unchanged. No new rule that Splunk rejects.
* **Tests.** Unit: source rewrite, `adapted` not `passed`, calculation `outputFields`, extra L001 names, eval `if()` is not L001. Node: adapted card and standing note. Live: `LiveCimFieldsTest`, `LiveAdaptedSourceTest`.
* **Not in this release.** #32, #42, Playwright, D6–D8, filing Fenre upstream, Option A.

## D-118 Scheduler reassessment retry; search-clause `source=` detection; #32 checklist
*0.22.10 (8 Dec 2026).*

* **Context.** An independent review of 0.22.9 (`eed47e0`) scored the beta 8.7/10 and asked for two code fixes, a #32 checklist that names the current paths, and a SECURITY.md heading that is not still titled 0.17.2. #42 and N-16 stay maintainer decisions. The human security review itself is not this release.
* **Decision.** Ship the two code findings as 0.22.10. Do not start 0.23.0 features.
  * P1. `uc_sync_state` `hash` is the last fingerprint a readiness job assessed successfully. `maybe_reschedule_on_principal_change` does not write the observed digest into `hash` when it queues a job; it only sets `reassessing`. On `JOB_SUCCEEDED`, `run_once` copies the current grants fingerprint into `hash` and clears `reassessing`. A failed job leaves both, so the next pass sees a mismatch and retries (unless a job is already queued or running). If grants revert so the observed digest equals `hash` while `reassessing` is still true, the flag is cleared and no job is queued.
  * `scheduler_roles` is added to `job_problem`'s allowed sources. 0.22.8 queued jobs with that source and the worker rejected them as `unknown job source` before `_run`. Combined with storing the new hash on enqueue, a failed or rejected job left Overview saying "re-assessing" with no retry.
  * P2. `has_source_eq_filter` requires a `_SOURCE_EQ` match inside `_Structure.spans` (search clauses). `index=ids | eval source=foo | stats count` is not adapted; a genuine `source=` filter still is.
  * #32. The GitHub issue body remains the 0.11.0 checklist. A current-code section is added (comment + `ISSUES_PENDING.md`): custom content becoming scheduled searches (D-113), fixture import (D-115), App Administration writes (D-102), Sigma's restricted YAML parser, current deploy/approval/override, system-token and REST capability enforcement. Assessment/POA&M/snapshots were retired in 0.14.0 (D-086). Unit tests and an AI review are not a substitute. The issue stays open.
  * SECURITY.md. "Current status (30 Nov 2026, 0.17.2)" is retitled as the 0.17.2 security-review baseline. A 0.22.10 current-status section states that #32 is still not done.
* **Tests.** Unit: grants change → queued → assessment fails → retry; grants revert after a failed job clears `reassessing`; `eval source=foo` is not `adapted`. Node tests unchanged. Not a live run.
* **Not in this release.** The human review itself, #42, N-16, focused live validation of 0.22.8, Playwright, D6–D8.

