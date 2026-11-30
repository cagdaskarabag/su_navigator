# Importing Sigma detections: investigation

> **Status note (30 Nov 2026).** Investigation of 29 Nov 2026, kept as written. Its sentence "Nothing is built and no app code changed" describes that day only. Sigma was built in 0.16.0 (D-088: in-app translator, release packs, attribution in the search; see CHANGELOG 0.16.0). The measurements below were taken on 29 Nov 2026 on release r2026-07-01 and on the `SigmaHQ/sigma` master branch; they were not measured again.

Status: investigation of 29 Nov 2026. **Nothing is built and no app code changed.** Every number below was measured that
day on Sigma release `r2026-07-01` and on the `SigmaHQ/sigma` `master` branch, unless it says otherwise. Scratch work
(downloads, a pySigma install) was done outside the repository.

## 1. Short answer

* **Feasible, and a good fit with what the app already does.** The hard part is not parsing or translating the rules; it
  is saying **where each rule's data lives in Splunk** (index, sourcetype, field names). The app already has the pieces
  that answer that for an environment: source mappings, readiness, the field profile and SPL variants.
* **The rules are simple.** All 3,302 rules in the "all rules" release are single-event matches: no aggregation, no
  timeframe, no correlation rule. Eleven field modifiers cover everything. 89% of the rules need only five of them.
* **The licence is not Apache-2.0 or MIT.** The rules are under the **Detection Rule License (DRL) 1.1**. It is permissive
  but has one duty that reaches into the product: **messages based on matches with a rule must retain the rule's author**.
  That affects deployed searches and their alerts, not only the catalogue (section 7).
* **YAML will not bloat the app.** Splunk's own Python already ships PyYAML 6.0.2 (verified on 10.2.9), so nothing is added
  to the package. If it were missing, a vendored copy would add 37 KB compressed to a 397 KB package (section 8).
* **Recommended source:** the release zips (about 3 MB, SHA-256 digest published by GitHub), the same pattern as ESCU.
  Sigma itself says to alert only from its release packages.
* **Do not bundle pySigma.** It is LGPL-2.1, pulls native extensions (`google-re2`, `jq`) and 31 MB in a scratch
  install. Write a small translator inside the app instead, and use pySigma only offline, as a reference to test against.

## 2. What Sigma publishes

| Item | Fact |
|---|---|
| Rules repository | `SigmaHQ/sigma`, default branch `master`, pushed 28 Nov 2026. GitHub shows its licence as "Other"; the README says DRL 1.1 |
| Specification | `SigmaHQ/sigma-specification`, public domain (stated in the repository `LICENSE`) |
| Releases | Tagged `r<date>`: `r2026-07-01` (published 9 Jul 2026), `r2026-04-01`, `r2026-01-01`, `r2025-12-01`. Roughly quarterly. **The latest release is five months behind `master`** |
| Release assets (`r2026-07-01`) | `sigma_all_rules.zip` 3,172,748 bytes; `sigma_core++.zip` 2,728,028; `sigma_core+.zip` 2,521,901; `sigma_core.zip` 1,399,726; `sigma_emerging_threats_addon.zip` 444,938. Each has a `sha256` digest in the GitHub API; I checked that the digest of the all-rules zip equals the file |
| Pack tiers (`Releases.md`) | Core: status testing or stable, level high or critical. Core+: adds medium. Core++: adds experimental. ET add-on: emerging-threat rules. All: medium and above, experimental and up, plus emerging threats. Sigma: "We do not recommend using any other types of rules to generate alerts except for those provided in these packages." |
| What the packs leave out | `low` and `informational` levels, and the `rules-threat-hunting` folder (rules "that should not be run for alerting") |
| `master` today | `rules` 3,164 files, `rules-emerging-threats` 474, `rules-threat-hunting` 141, `rules-compliance` 3, `rules-placeholder` 25, `deprecated` 173, `unsupported` 87; tarball 9.5 MB |
| Rules in the packs | All: 3,302. Core: 1,377 |

## 3. The rules, measured (all-rules pack, 3,302 rules)

| Topic | Result |
|---|---|
| Parsing | 3,302 of 3,302 files parse; 4.0 s with pure-Python `yaml.SafeLoader` (5 MB) |
| Always present | `title`, `id` (UUID, all unique), `status`, `description`, `author`, `date`, `logsource`, `detection`, `level` |
| Mostly present | `tags` 3,301, `references` 3,295, `falsepositives` 3,280, `modified` 2,172, `related` 806 |
| Status | test 2,944, experimental 275, stable 83 |
| Level | high 1,716, medium 1,410, critical 176 |
| Product | windows 2,554 (77%), linux 183, azure 123, macos 52, aws 42, gcp 25, okta 20, m365 18, none 158 |
| ATT&CK | 378 distinct technique tags; 425 rules carry no technique tag |
| Rule kinds | 3,302 plain detections; no correlation rules, no `timeframe`, no condition list, no `| count` or other aggregation |
| Selections | maps 5,941; list of maps 862; keyword lists 97 |
| Field modifiers | `contains` 3,646, `endswith` 2,278, `all` 916, `startswith` 441, `windash` 98, `re` 79, `cidr` 31, `base64offset` 5, `fieldref` 2, `wide` 1 |
| Condition shapes | `1 of` and `all of` (including name patterns such as `sel_*`), `and`, `or`, `not`, parentheses |
| Easy rules | 2,934 (89%) use only `contains`, `startswith`, `endswith`, `all`, `windash` and plain values |
| Rules needing special handling | `re` 102, keyword strings 88, null values 76, `?` wildcard 62, escaped wildcard 54, `cidr` 21, `base64offset` 8, `fieldref` 2, `wide` 1, `base64` 1 |
| YAML anchors or aliases | None found (rough check) |
| Distinct field names | 368; top: `CommandLine`, `Image`, `OriginalFileName`, `TargetObject`, `TargetFilename`, `ParentImage`, `EventID` |

## 4. Translation to SPL

### 4.1 Reference benchmark (pySigma, offline)

I installed `pySigma` 2.1.2 with `pysigma-backend-splunk` 3.0.1 in a scratch virtualenv and converted every rule.

| Result | Detail |
|---|---|
| Coverage | **3,301 of 3,302** rules convert in 2.2 s. The one failure: "ORing FieldRef matching is not yet supported" |
| Output | A search **fragment**: for example ``(Image="*\\certutil.exe" OR OriginalFileName="CertUtil.exe") (CommandLine IN ("*urlcache *", ...))``. It has **no `index=` and no `sourcetype=`**, with or without the `splunk_windows` pipeline, for Sysmon-style categories |
| CIM pipeline | `splunk_cim_data_model` rewrites fields to `Processes.*` and `Registry.*` for supported categories, and refuses others (an AWS rule: "Rule type not yet supported") |
| Footprint | 31 MB of site-packages including native `google-re2` and `jq`; Python 3.11 or newer |
| Licence | pySigma, the Splunk backend and the pipelines are LGPL-2.1 |

### 4.2 Options

| Option | What it is | Verdict |
|---|---|---|
| A. In-app translator (recommended) | Pure Python, written from the public-domain specification; about 11 modifiers and a small condition grammar; table-driven log-source profiles | Fits the app (no new dependency, no native code, no LGPL); needs its own tests; validated offline against pySigma and Sigma's test data |
| B. Bundle pySigma | Ship the library inside the app | Rejected: LGPL-2.1 obligations inside an Apache-2.0 package, native extensions per platform, 31 MB, Python 3.11 floor |
| C. Offline tool using pySigma | Like `build-escu-bundle`: the operator installs pySigma, builds a bundle, imports it | Possible as a supplement; no remote sync; needs the operator to install Python packages |
| D. Catalogue only, no SPL | Import titles, ATT&CK tags, log sources and authors; no search | Cheap, but loses readiness and deployment, which are the app's value |

### 4.3 The hard part: the log source

A Sigma rule says `logsource: {product: windows, category: process_creation}`. Splunk needs a sourcetype and field names.
Sigma's own getting-started guide solves this with **pipelines**: a condition on the log source adds `index=`/`source=`
and renames fields. The app would hold the same thing as a table of **profiles**.

| Measure | Result |
|---|---|
| Distinct log sources (product, category, service) | 128; 49 are used by one rule |
| Coverage by the most common | top 5 cover 60%, top 10 73%, top 20 84%, top 40 93%, top 80 99% |
| Biggest single source | Windows process creation: 1,297 rules (39%); 558 of the 1,377 Core rules |
| Sysmon-style categories | 2,039 Windows rules need Sysmon or an equivalent source |
| Windows process creation on plain Security 4688 | 642 of 1,297 (49%) use only fields such as `Image`, `CommandLine`, `ParentImage`; 559 use `OriginalFileName`, which Sysmon provides and 4688 does not; 44 use `Hashes`; 28 `IntegrityLevel` |

Consequences:

* Profiles for about 20 log sources cover 84% of the rules. Rules for log sources without a profile still import and show
  "no data profile", as unmapped records do today.
* One log source can have several valid profiles (Sysmon, Security 4688, CIM data model). The model already allows it:
  `UseCase.spl` plus `spl_variants` (`model`, `spl`, `sourcetypes`, `cim_spl`), and the use-case page already lists
  variants. The primary profile would be the most common one; others are variants.
* The app already lets an operator map a rule's sourcetype to their own (`uc_source_mappings`), so a profile only needs a
  sensible default.
* Field availability is then checked by readiness. The field profile (0.9.x) says which fields a sourcetype really has, so
  "this rule needs `OriginalFileName`; your `WinEventLog:Security` events do not carry it" becomes a readiness result.
  Sigma's own tooling does not give that.
* To verify on the lab before relying on it: the exact sourcetypes and field names of the Splunk Add-on for Sysmon and for
  Windows (`Splunk_TA_windows`), and whether 4688 events carry the command line in the default audit policy.

## 5. Fit with the app (tested)

I took the pySigma fragments, put `index=* sourcetype="XmlWinEventLog:Microsoft-Windows-Sysmon/Operational" EventCode=1 `
in front, and ran the app's own code over all 3,301:

| Check | Result |
|---|---|
| `spl.analysis.analyze` | 3,301 analysed; a sourcetype is extracted from every one, so requirements and readiness derive as for any other provider |
| `spl.lint` | 0 findings |
| `spl.policy.classify` | Nothing flagged on any of them (no side-effect, unknown, indirect, nested or hidden hit). Commands used: `search` (3,198 rules), `regex`, `eval`, `rex`, `where`; all read-only |
| Length | average 485 characters; 54 over 2,000; 5 over 10,000; the longest is 245,767, over the 64 KB record limit (`max_spl_chars`), so **one rule would be refused** by validation |
| Speed | 0.7 s for all of them |

Mapping of a Sigma rule to the canonical use case:

| Sigma | Use case field |
|---|---|
| `id` (UUID) | `content_id = sigma:UC-<id>`, same UUID pattern as ESCU |
| `title`, `description` | `title`, `description` |
| `level` | `criticality` (medium to medium, high to high, critical to critical) |
| `status` | review status and a quality flag (experimental is flagged; Core packs hold only testing and stable) |
| `tags` `attack.tNNNN` | ATT&CK framework mappings (378 techniques); other tags kept as tags |
| `logsource` | data source text, requirement and profile |
| translated rule | `spl` (primary profile) and `spl_variants` |
| `falsepositives`, `references` | known false positives, references |
| `author`, `date`, `modified` | provenance and attribution (section 7) |
| `related` (806 rules) | kept as provider extras; later a "same detection" link |
| Folder (`windows`, `linux`, `macos`, `cloud`, `network`, `web`, `identity`, `application`, emerging threats) | categories; fixed ids so keys stay stable |

Existing machinery reused as is: validation, withdrawal of rules that disappear, reindex, readiness, mappings, governed
deployment with second-person approval, SPL lint, control tests.

## 6. Validation assets

`master` carries `regression_data/` (38 MB): 474 rules with a recorded event in JSON and EVTX form and an expected
`match_count`. That is a ready test set. On the lab, the app's control-test machinery could ingest those events into a test
index and check that each translated search matches the expected number of events. This is how the translator would be
proven, rule by rule, rather than argued. Sigma's own runner and conversion pipelines for these tests are in the same folder. The licence of the test data is not stated separately from the repository's licence statement (section 7), so it is not copied into this repository.

## 7. Licence: Detection Rule License 1.1

Checked on 29 Nov 2026 against the text in `SigmaHQ/Detection-Rule-License` and the repository `LICENSE`. This is not legal
advice; counsel decides.

| Topic | DRL 1.1 | Effect on the app |
|---|---|---|
| Grant | Use, copy, modify, merge, publish, distribute, sublicense and sell | Importing, translating and storing rules is allowed |
| If you **share** the rules (also modified) | Retain the author(s) (the `author` field), a link to the rule set or the rule, and an indication that they are under DRL with its text or link | Applies to anything the project or a user redistributes: bundles, exports, a published package. The app would show author, rule link and licence on every Sigma record, and write them into any export or bundle |
| If you **use** the rules on data | "messages based on matches with the Rules must retain" the author | Reaches the **alert**. A deployed search built from a Sigma rule should carry the author in its output rows and in its description, for example a final `eval` adding author, rule id and link. The SPL then differs from the translator's raw output, and the approver sees it |
| Author field | Present in all 3,302 rules; often several names and handles | Keep the string exactly as given; "in any reasonable manner requested by the Rule author" |
| Specification | Public domain | The translator can be written from it without licence terms |
| pySigma and backends | LGPL-2.1 | Not distributed by the app (option A); optional offline use only |
| Names | "Sigma", "SigmaHQ" | Descriptive use; add to the trademark notice; counsel (L5) |
| Repository content | The repository `LICENSE` states DRL for the rules and public domain for the specification and logo; it says nothing separate about `regression_data` | No Sigma content in this repository (mode D in `LEGAL_COMPLIANCE_ANALYSIS.md`), as for ESCU; fixtures written for SUNavigator. Test data licence is a counsel question |

Questions for counsel, added to Monday's list:

1. Does a final `eval` plus the saved-search description satisfy "messages based on matches ... must retain" the author,
   or must the alert action carry it as well?
2. Does downloading a Sigma release at the operator's click and storing a normalised copy (mode F, as for ESCU) need
   anything beyond the DRL?
3. Which wording shows the DRL notice in the UI and in exports?
4. What licence covers `regression_data` (events and pipelines) if it is used for testing on the lab only?

## 8. The YAML question

| Question | Answer |
|---|---|
| Does YAML reading bloat the app? | **No.** Splunk 10.2.9's Python ships PyYAML 6.0.2 (544 KB on its disk, not in our package). Verified: `import yaml` works in `/opt/splunk/bin/python3.13`. It runs in pure-Python mode (no libyaml) |
| If a Splunk version lacks it | Vendor the pure-Python sources: 37,157 bytes gzipped, against a package of 396,953 bytes (about +9%). Not verified on versions other than 10.2.9 |
| Speed | Sigma, 3,302 rules (5 MB): 4.0 s. ESCU repository YAML, 2,742 files (11 MB): 6.4 s. Both fine in the background worker |
| Safety | Use `SafeLoader` only, refuse anchors and aliases (none occur), keep dates as strings, cap file size, depth and count. One shared module would serve Sigma and the ESCU repository enrichment |
| Does Sigma need it? | Yes: every rule is YAML. So the "no YAML in the app" rule from D-053 ends with this step |

## 9. Proposed approach (not started)

1. **Source.** A Sigma release provider like the ESCU one: resolve the release, check the published SHA-256 before
   reading, refuse if absent (D5), read the zip in memory with member and size caps. Pin by tag (`r2026-07-01`). Pack
   chosen in configuration: Core by default, then Core+, Core++, All, ET add-on. `master` and the hunting folder are not
   offered by default.
2. **Shared plumbing.** The provider-neutral work already planned for ESCU (remove the 15 hard-wired `fenre` places,
   server-built drop-down: Fenre, ESCU, Sigma) is the same for Sigma.
3. **YAML reader.** `content/yamlsafe.py`, restricted loader, used by Sigma and later by ESCU enrichment.
4. **Translator.** `content/sigma/translate.py`: conditions, selections, the eleven modifiers, wildcards and escaping,
   null, keywords, `re` and `cidr` through `where`/`regex`. Pure and deterministic.
5. **Profiles.** `content/sigma/profiles.py`: a table of log source to default sourcetype, event filter and field renames;
   about 20 entries first (Windows process creation on Sysmon and on 4688, registry, file, image load, PowerShell
   script block, Security and System logs; Linux and macOS process creation; AWS CloudTrail; Azure audit and sign-in;
   Okta; web server and proxy). Unprofiled rules import without SPL and say so.
6. **Normalizer.** `SigmaNormalizer` modelled on `EscuNormalizer`; categories by domain.
7. **Attribution.** Author, link and DRL notice in the record, the page, exports and bundles; the deployment description
   and a trailing `eval` for deployed searches.
8. **Verification.** Unit tests on hand-written rules; differential test against pySigma output (offline, not in CI);
   lab run of the 474 regression events; the live suite; AppInspect.
9. **Docs and records.** Operator guide, `LEGAL_COMPLIANCE_ANALYSIS.md` (mode F, DRL), `THIRD_PARTY_NOTICES.md`, `NOTICE`,
   `SECURITY.md` (outbound hosts), decision record.

Suggested order: step 2 and ESCU option A first (no YAML needed), then steps 3 to 8 for Sigma, then the ESCU repository
enrichment on top of the shared YAML reader. This delays the ESCU richer fields (your D3) until after Sigma; it is a
recommendation, not a decision.

## 10. Risks

| Risk | Handling |
|---|---|
| A translated search is wrong (silently misses or over-matches) | Differential tests against pySigma, the 474 regression events on the lab, and the existing control-test runner; unprofiled or unsupported constructs are refused, never guessed |
| Environment differences (sourcetype and field names) | Profiles are defaults; operator mappings and the field profile show the gap; rules with no profile are labelled |
| The DRL alert-author duty | Built into the deployed SPL and description; counsel question 1 |
| Alert volume: 3,302 rules, most at test status | Core by default; second-person approval stays; Sigma's own advice is to tune |
| Releases lag `master` by months | Show the release date; later option to pin a commit |
| `?` wildcards, `re`, `cidr`, null and keyword rules (about 11%) | Done after the easy 89%; each construct has its own tests |
| Naming and trademark | Descriptive use, `NOTICE`, L5 |
| Scope creep (the review's main point) | Sigma adds a content source, not a module; the wedge (detection readiness and governed deployment) is unchanged |

## 11. What I did not verify

* The semantic correctness of any translation: I only ran pySigma's output through the app's analyser, lint and policy, and
  checked that they parse. No Sigma search was run on Splunk.
* Sysmon and Windows add-on sourcetype and field names, and 4688 defaults (listed in 4.3).
* PyYAML on Splunk versions other than 10.2.9.
* Whether a Sigma pipeline for Splunk exists for each of the 128 log sources; I looked at three.
* Legal conclusions: only the licence text and the obligations it states.

## 12. Decisions for you

| # | Question | Recommendation |
|---|---|---|
| S1 | Go ahead with option A (in-app translator, release packs as source)? | Yes |
| S2 | Default pack | Core (1,377 rules); Core+, Core++, All and ET selectable |
| S3 | First profile set | The about 20 log sources in step 5 (84% of the rules) |
| S4 | Attribution in deployed searches (trailing `eval` and description) | Yes, subject to counsel question 1 |
| S5 | Hunting, low and informational rules | Not offered at first |
| S6 | Order | Shared plumbing and ESCU option A, then Sigma, then ESCU richer fields |
| S7 | Add the Sigma questions to Monday's counsel list | Yes |
