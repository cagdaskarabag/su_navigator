# Remote ESCU synchronization: roadmap

> **Status note (30 Nov 2026).** Proposal of 29 Nov 2026, kept as written. The sentence "Nothing is built" describes that day only. The content-source drop-down and remote synchronization from Splunk's GitHub release package were built in 0.15.0 (D-087; see CHANGELOG 0.15.0 and D-087 for what shipped and what did not). Decisions D1 to D6 are recorded in section 9.

Status: proposal of 29 Nov 2026. Nothing is built. Decisions D1 to D6 were taken on 29 Nov 2026 (section 9). The same day the
maintainer put the build on hold to investigate Sigma first: [SIGMA_INVESTIGATION.md](SIGMA_INVESTIGATION.md).

## 1. The request and the short answer

Request: on Administration, Content administration, add a drop-down so the operator can choose the content source,
Fenre or `splunk/security_content`, and synchronize from the one chosen.

Short answer:

* **It makes sense, and most of it exists.** The app has had an ESCU provider since 0.7.3 (D-053): normalizer, validator,
  fixed categories, `escu:UC-<id>` keys, offline import. What it lacks is a **remote transport** and the **selector**.
  Today ESCU is imported only from a bundle that the operator builds by hand with `tools/ucm_cli.py build-escu-bundle`.
  D-053 already names the GitHub release asset as the documented source, because Splunkbase needs a login.
* **The licence is Apache-2.0, not MIT.** Fenre is MIT. `splunk/security_content` is Apache-2.0 (checked on 29 Nov 2026,
  section 3). Apache-2.0 is compatible with this app, which is also Apache-2.0. It has conditions MIT does not
  (notices, a statement of changes, no trademark grant). None of them blocks building the feature; one new legal
  question for counsel comes with it (section 3.3).
* **Best source: the release package, not the repository.** Each release publishes `DA-ESS-ContentUpdate-latest.tar.gz`
  (about 3 MB) with a SHA-256 digest. The app already reads exactly that file offline. Reusing it avoids a YAML parser,
  avoids fetching about 2,200 files and gives a natural version pin (the release tag).

## 2. What exists today (from the code)

| Piece | State |
|---|---|
| ESCU normalizer, schema, validator, categories | Built (`content/escu/normalizer.py`, `registry.py`) |
| ESCU package reader | Built, hardened in 0.12.0: reads in memory, size and member caps, refuses symlinks (`content/escu/package.py`) |
| Offline bundle provider | Built (`content/bundle.py`, `OfflineBundleProvider`); it implements the same `ContentProvider` interface as the remote Fenre provider |
| HTTP layer | Built: https only, host allowlist re-checked on every redirect, credentials dropped when a redirect leaves the host, per-call size cap (`content/http.py`) |
| Sync service, state, jobs | Provider-neutral already (`content/sync.py`, `SyncStateRepository.provider_state(provider)`) |
| Remote ESCU provider | **Missing.** `registry.remote_provider` raises "unsupported remote provider" for anything but `fenre` |
| Provider choice in the API and worker | **Hard-wired to Fenre** in about 15 places: `api/routes_content.py` (`get_sync`, `post_sync`, `get_manifest`, `_allowed_refs`), `api/app.py`, `content/worker.py` (scheduled sync reads `provider:fenre` only) |
| Provider choice in the UI | **Missing.** `ucm_content_admin.js` shows "Fenre provider" and an error text naming `[provider:fenre] allowed_refs` |
| Licence notice in the ESCU bundle | Built in 0.12.2 (`bundle_notices`) |

## 3. Licence

### 3.1 Verified on 29 Nov 2026

| Fact | Source | Result |
|---|---|---|
| `splunk/security_content` licence | `LICENSE` on `develop`, and the GitHub repository metadata | Apache License 2.0 (SPDX `Apache-2.0`) |
| Default branch, activity | GitHub API | `develop`; pushed on 29 Nov 2026; not archived |
| Releases | GitHub API | v6.11.1 (24 Nov 2026), v6.11.0, v6.10.0; each has one asset, `DA-ESS-ContentUpdate-latest.tar.gz`, 3,008,924 bytes for v6.11.1, with a `sha256` digest |
| Download path | HTTP redirect check | `github.com` answers with a redirect to a signed `release-assets.githubusercontent.com` URL that expires after about an hour |
| Splunkbase listing for the same package | Checked on 28 Nov 2026 (`LEGAL_COMPLIANCE_ANALYSIS.md` section 2) | Apache License Version 2.0 |

### 3.2 What changes compared with Fenre (MIT)

| Topic | MIT (Fenre) | Apache-2.0 (ESCU) | Effect here |
|---|---|---|---|
| Use, copy, modify, redistribute | Allowed | Allowed | None |
| Conditions on redistribution | Keep the notice | Give a copy of the licence, keep notices, carry a `NOTICE` file, mark changed files | Applies only if the project or a user redistributes ESCU content. A runtime download into the operator's own KV Store is not a redistribution by the project. The 0.12.2 notices block already covers built bundles |
| Patent grant | None | Yes, with a termination clause for patent suits | A benefit |
| Trademarks | Not mentioned | Section 6: no licence to the Splunk marks | Use the names descriptively; `NOTICE` already says SUNavigator is independent and not endorsed |
| Compatibility with this app (Apache-2.0) | Yes | Yes (same licence) | None |

### 3.3 The new legal question

`LEGAL_COMPLIANCE_ANALYSIS.md` section 1 says that in every mode "the ESCU detections come from a package the operator
already holds". Remote synchronization is a **new mode, F**: the app downloads Splunk's Apache-2.0 release on the
operator's click, keeps a normalised copy in the operator's own KV Store, and the project distributes nothing. It is
the same as mode B plus a download the operator triggers. Mode F should be added to the table and answered in writing
under L2b. Questions for counsel, added to Monday's list:

1. Is mode F acceptable under Apache-2.0 alone, with no other Splunk terms?
2. Does the grant on the GitHub release asset cover the same content as the Splunkbase listing? The archive contains
   `lookups/*.csv`; the app reads only three `default/*.conf` files and keeps nothing else.
3. Is the drop-down label "Splunk ESCU" acceptable as a descriptive name (L5)?

Still open from before (not new, work package P6): descriptions may quote third-party text (L2c).

### 3.4 Position

The licence is not a reason to wait with the code. It is a reason to **tag after counsel answers**; tagging is yours.
SSE is not involved (S5 stands): this reads only `splunk/security_content`.

## 4. Options for the source

| | A. Release package (recommended) | B. Repository (`detections/**/*.yml`) |
|---|---|---|
| What is fetched | One tarball, about 3 MB, plus one API call for the digest | About 2,200 detection files and more (data sources, macros, stories), or a repository archive; size not measured |
| Parser | Existing conf parser and package reader | Needs YAML. The app reads no YAML today (D-053). Options: vendor PyYAML (MIT) in `lib/`, or write a restricted parser; both add attack surface |
| Normalizer | Existing, tested | New mapping from the YAML detection format, or reuse of the enrichment code |
| Version pin | Release tag (`v6.11.1`), immutable | Branch or tag; `develop` moves daily |
| Integrity | SHA-256 digest from the GitHub API, checked before parsing | Git blob hashes from the tree API, as for Fenre |
| Rate limits | 2 API calls per sync | Hundreds to thousands of requests per sync |
| Fields | Those the package carries (D-053, D-062 list the gaps) | Also drilldowns, risk entities, attack data links, macro definitions, how-to-implement, known false positives |
| Fit with the wedge | Good | Adds content-depth, not wedge |

Recommendation: **A first.** B only if operators miss the richer fields. Operators who want them already have the
offline `--security-content <checkout>` option.

## 5. Proposed design (option A)

* **Provider id** `escu`, same id as the offline provider, so keys (`escu:UC-<detection id>`), categories and the
  "same detection in Fenre" link keep working. Remote and offline ESCU imports mix safely.
* **New class** `EscuReleaseProvider(ContentProvider)`, in `content/escu/release.py`:
  1. Resolve the release: `GET /repos/splunk/security_content/releases/latest`, or `/releases/tags/<pin>` for a pinned
     tag. Read the asset's `digest`, `size` and download URL.
  2. If the stored `source_ref` for that tag and digest is unchanged, report "no change" and download nothing.
  3. Download through the existing HTTP layer with a size cap, then **verify SHA-256 against the digest before any
     parsing.** If the API gives no digest, refuse (fail closed). The offline route stays available.
  4. Build the bundle in memory with the existing `package.build_bundle` (a small change so that it accepts bytes as
     well as a path), and hand it to `OfflineBundleProvider`. Validation, withdrawal, reindex and counts are then the
     existing paths.
  5. Manifest: `provider_version` = ESCU version from `content-version.conf`; `source_ref` = tag plus digest;
     `requested_ref` = what the operator asked for.
* **Configuration** `[provider:escu]` in `ucm.conf` and the spec: `enabled`, `remote_sync_enabled`, `owner`, `repo`,
  `api_base`, `download_base`, `allowed_hosts` (default `api.github.com`, `github.com`,
  `release-assets.githubusercontent.com`), `timeout`, `max_attempts`, `max_package_mb`, proxy and CA settings.
  The owner and repository come from configuration, never from the request. Version pin: a release tag matching
  `v<major>.<minor>.<patch>`.
* **Token**: the existing `github_token` secret is reused (raises the API limit from 60 per hour); it is dropped on the
  redirect to the signed URL, as the HTTP layer already does.
* **Scheduling**: the worker syncs every enabled remote provider on the existing `[sync] schedule_interval_hours`
  (default 0, off, as today). With step 2 a daily check is two API calls when nothing changed.
* **API**: `GET sync`, `POST sync` and `GET provider/manifest` take `provider=fenre|escu`; a new `GET providers` lists
  the enabled remote providers with label, licence, source URL and the version-pin hint, so the page builds the
  drop-down from the server and a later provider needs no page change. All routes keep the existing governance
  (`ucm_manage_content`, refusal audit, rate limits).
* **UI**: a "Content source" drop-down above "Remote synchronization" (Fenre, Splunk ESCU; Fenre stays the default).
  The title, the pin placeholder and help, the error text and the category list follow the choice. A small box shows
  the source, licence (Apache-2.0 or MIT) and copyright holder with a link to the licence. Offline import is
  unchanged and still detects the provider from the bundle.

Not changed: Fenre sync, the offline bundle tool, readiness, deployment, dashboards (S2), the retired compliance
module (D-086).

## 6. Work packages

No calendar estimates. Order matters: each package leaves the tests green.

| # | Package | Components | Done when |
|---|---|---|---|
| P0 | Decisions | Section 8 | You have answered D1 to D6 |
| P1 | Provider-neutral plumbing | `api/routes_content.py`, `api/app.py`, `content/worker.py`, `registry.remote_provider`, `config.py`, `ucm.conf.spec`, `[provider:escu]` | Fenre behaves exactly as before (existing tests unchanged); a fake second provider can be synced in a unit test; scheduled sync loops over providers |
| P2 | `EscuReleaseProvider` | `content/escu/release.py`, `package.build_bundle` accepts bytes | Mocked-HTTP tests pass: latest and pinned tag; digest mismatch, missing digest and oversize refused; redirect to an unlisted host refused; token not forwarded; unchanged release downloads nothing; truncated or hostile archive refused; sync result equals an offline import of the same package (using `tests/fixtures/escu`) |
| P3 | API and UI drop-down | `GET providers`, `ucm_content_admin.js`, JS tests | The drop-down lists the enabled providers; the choice changes labels, help and categories; nothing is posted when the page opens; Fenre flow unchanged |
| P4 | Notices and attribution | `THIRD_PARTY_NOTICES.md`, `NOTICE`, `SECURITY.md` (outbound hosts), the provider box, a check of what exports carry | The licence and copyright are shown where ESCU content is shown or exported; the outbound host list is current |
| P5 | Docs and records | Operator guide section 5.2a and "What changed", user guide, feature status, architecture, README, decision D-087, `LEGAL_COMPLIANCE_ANALYSIS.md` (mode F, L2b) | Release-consistency tests pass; "no remote sync" for ESCU is gone from the docs |
| P6 | Third-party text spot check (L2c) | A script that lists the fields the app copies and flags quoted text | A short report; no change to the app |
| P7 | Verification | Unit, JS, live suite with `UCM_LIVE_REMOTE=1` against the real v6.11.1 release (about 2,200 records; 2,214 on 6.11.1 in D-053; second run unchanged), lab with ESCU absent and present, AppInspect | All green; evidence in the release notes |
| P8 | Optional: richer fields from the repository (option B) | YAML reading, new mapping | Only after feedback; separate decision |

## 7. Risks

| Risk | Handling |
|---|---|
| GitHub changes the asset name, the digest field or the redirect host | Fail closed with a clear error; `allowed_hosts` and the asset name pattern are configuration; offline import still works |
| No digest on an older release | Refused; the operator pins a newer tag or uses the offline route |
| Unauthenticated API limit (60 per hour) | Two calls per sync; optional token; the existing rate-limit handling reports the reset time |
| The catalogue doubles in size with two providers | Already supported (provider facet, "same detection in another provider"); reindex runs in the background since 0.12.2 |
| ESCU content is written for Enterprise Security | Existing hand-off and parallel-copy warning (D-067) apply; ESCU searches deploy as plain scheduled searches |
| Hostile or malformed archive | Existing in-memory reader with caps and symlink refusal, plus the digest check before parsing |
| Legal: mode F not yet reviewed | Tag after counsel answers (section 3.3) |

## 8. Decisions needed from you

| # | Question | Recommendation |
|---|---|---|
| D1 | Take option A (release package) as the first step? | Yes |
| D2 | Build now and tag after counsel's answer, or wait for counsel before building? | Build now, tag after |
| D3 | Option B (richer fields from the repository) later? | Not now; decide after feedback |
| D4 | Include scheduled ESCU sync in the same release? | Yes, default off as today |
| D5 | If the API gives no digest: refuse, or allow with a warning? | Refuse |
| D6 | Drop-down limited to Fenre and ESCU? | Yes; the server-built list lets a later provider be added without a page change |

## 9. Decisions taken (29 Nov 2026)

| # | Decision |
|---|---|
| D1 | Option A (release package) first: yes |
| D2 | Build now, tag after counsel's answer |
| D3 | Richer fields from the repository (option B): "now". **On hold**: the maintainer asked to investigate Sigma before building. The Sigma investigation recommends building the shared plumbing and option A first, then the shared YAML reader with Sigma, then these fields (SIGMA_INVESTIGATION.md section 9). Not yet decided |
| D4 | Scheduled ESCU sync in the same release: yes, default off |
| D5 | No digest from the API: refuse |
| D6 | Drop-down limited to a server-built list: yes (it would then list Fenre, ESCU and, if built, Sigma) |

YAML reading (needed for D3) does not add to the package: Splunk's Python ships PyYAML (SIGMA_INVESTIGATION.md section 8).
