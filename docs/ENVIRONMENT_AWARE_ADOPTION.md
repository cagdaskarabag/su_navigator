# Environment-aware content adoption: design (draft)

**Status: draft for the maintainer's decision. Nothing here is built or agreed. No code changes come with this document.**
Written 7 Dec 2026 against SUNavigator 0.22.3. Every statement about the current app was checked in the code (file named);
where a statement comes from reading the code only, and not from running it, the text says so.

## 1. Origin, and what supports it

The idea came from a review of another local tool, a wizard that recommends use cases for a customer engagement (private
repository, licence unknown). It was reviewed as **ideas only**: no code, catalogue, map or wording is reused. The review
file says which parts were observed in that tool (its screens and its catalogue loader) and which were inferred (what a
finished build would do). That tool does not read a live Splunk; it filters content by equipment the operator ticks on a form.

**Demand: none recorded.** No GitHub issue or beta feedback asks for this. The only evidence is one lab session in which the
other tool's Fenre-only library was less useful than SUNavigator's catalogue. So this design is allowed to conclude that
less should be built than the roadmap sketches, and the first step below is small and can be dropped.

## 2. What the app already does

The roadmap's four capabilities are not starting from zero. Read this table before reading the proposal.

| Capability in the roadmap | What exists today | Where |
|---|---|---|
| Content states what it needs | Requirements per use case: `sourcetype`, `index`, `addon`, `product`, `cim_model`, `datamodel_acceleration`, `macro`, `lookup`, `version`, `field`, `permission`, `data_source`, `other`; each has a level (critical, required, recommended, informational), a source (provider field, derived from SPL, derived from text, local) and a confidence | `model/canonical.py`, `content/requirements.py` |
| Match content to this Splunk | Every requirement is evaluated against the discovery snapshot: `met`, `partial`, `not_met`, `unknown`, `unverified`, `not_applicable`; the result keeps the observed rows and the mapping used (`local`, `auto_exact`, `auto_heuristic`, with confidence) | `readiness/evaluators.py`, `discovery/mapping.py` |
| Is there data, not only a definition | `data_state` and `data_evidence` on each result (D-070); an installed data model with no events caps the use case below ready (D-072, D-097) | `readiness/evidence.py`, `readiness/scoring.py` |
| Needs Enterprise Security | `es_required` quality flag; a required `product` requirement evaluated against installed apps | `catalog/quality.py`, `evaluators.py` |
| Duplicate of another search | SPL hash, flags `duplicate_spl` and `provider_twin`, `spl_twins` on the use case page with the authority role of each side | `catalog/quality.py`, `catalog/derived.py` |
| Recommended next | Deterministic list with fixed eligibility gates (active, ready or partially ready, no blockers, not deployed, not rejected by you, data not "checked and absent") and a published formula `ucm.recommend/2` (readiness 40, criticality 25, new MITRE techniques 20, coverage 15). The response already carries an `excluded` count per reason. Excluding quality flags (for example `provider_twin`) is opt-in | `readiness/recommend.py`, D-060, D-066 |
| Selection and backlog | Per-user select, defer, bookmark, reject with notes and priority; the readiness summary lists top gaps and top blockers for the whole catalogue | `selection/service.py`, `readiness/query.py` |
| Prerequisite use cases | The Fenre list of prerequisite use cases becomes a *recommended* requirement of type `other` (`prerequisite=<id>`) that the readiness engine reports as **unverified** | `content/requirements.py`, `evaluators.py:eval_other` |

So there is already one matching engine (readiness) and one recommender. The roadmap rule "do not add a second one" is the
right rule, and it decides most of the design below.

## 3. What is actually missing

Checked in the code. Item 1 was also run: the scoring function with three met required requirements and one unmet required product returns `partially_ready`, score 75, no blockers, one gap of type `product`. That the recommender then lists it is from reading `recommend.py` (it excludes blockers, not gaps) and still needs a test.

1. **A missing required product does not exclude a recommendation.** In `scoring.py` only a *critical* unmet requirement is a
   blocker; an unmet *required* one is a gap. `recommend.py` excludes blockers, not gaps. A use case that needs Enterprise
   Security, on a Splunk without it, can therefore be partially ready and still be recommended. This is the real form of the
   roadmap's "eligibility before priority".
2. **Free-text data sources are never matched.** ESCU data source names are catalogue facet values; a requirement of type
   `data_source` is always `unverified` ("map it to a sourcetype"). A use case whose only data hint is a name stays
   unmatched, which is the honest answer today but leaves the largest group of content without an environment signal.
3. **No view across a selection.** Gaps are aggregated for the whole catalogue, not for the use cases a user put in the
   backlog, so "what do we still install or ingest for these twelve" cannot be answered.
4. **Prerequisites are listed, not evaluated.** Nothing says whether a prerequisite use case is deployed or ready.
5. **No hand-off document and no per-use-case next step.** The deployments list exports; the backlog does not.
6. **No facet by product or vendor.** The `products` and `equipment` fields are stored but not filterable.

Not missing, despite the roadmap's wording: data-seen checks, duplicate flags, deployed awareness, a stored result with
method and confidence per requirement. Those exist.

## 4. Proposed decisions

Each is a proposal. The maintainer marks it agreed or changes it.

**D1. No new matching engine and no new collection for the first step.** Eligibility is computed from stored fields at the
time the list is built: the readiness row (`state`, `blockers`, `gaps`, `data_state`, `unverified`) and the catalogue summary
(`quality_flags`, twins). It is not stored, so it cannot be stale after discovery (answers open question 1 of the
handover). A stored compatibility result is considered only if a new matching rule needs one (D5).

**D2. Eligibility and ranking stay separate.** Eligibility is a fixed vocabulary of reasons; the ranking formula
`ucm.recommend/2` is unchanged. Each item and each exclusion says which reason applies, using the existing `excluded` map.

**D3. "No data found" excludes only when checked and absent.** This is today's rule (`data_state == none`). Unknown or
unverified data stays eligible and carries a visible note. The catalogue always lists the row (answers question 2).

**D4. A missing required product excludes by default.** New exclusion reason `needs_product_not_installed` when a required
`product` requirement is `not_met`. The row stays in the catalogue and in the excluded count. This is a behaviour change to
Recommended next, so it is the maintainer's call, not an implementation detail.

**D5. Duplicates are a signal, not a gate, in the first step.** `provider_twin` (exact SPL hash) is shown as a note on a
recommendation and remains opt-in to exclude. No new overlap type; "related detection" and "independent implementation" are
not modelled until there is a rule that can tell them apart from stored fields (answers question 3).

**D6. Free-text data sources: use the mapping table that exists.** A later step evaluates a `data_source` requirement through
the source mappings an administrator already maintains (`local`, high confidence) and the exact auto mappings. The app does
**not** ship its own table of vendor or equipment names to sourcetypes: an incomplete shipped table would turn "unknown"
into false answers (answers question 5). The result keeps method, source and confidence as every other requirement does.

**D7. Gap package for a selection is a pure view.** Group the stored gaps and unverified items of the user's backlog by
requirement type, with the use cases behind each line. The remediation class is a fixed table from requirement type and code:
`addon` to install the add-on, `product` to install or license it, `sourcetype` or `index` to onboard the data,
`cim_model` to populate or accelerate the model, `macro` or `lookup` to define it, `other:prerequisite` to deal with the
prerequisite use case. The add-on shopping list is the `addon` rows of this view, not another engine. It plans; deploying
stays on Deployments.

**D8. Prerequisites are soft.** The provider field has no hard or soft marker, only a list, and it already becomes a
*recommended* requirement. So: evaluate it (met if that use case is deployed, otherwise unknown, never `not_met`), show it,
and never refuse a deploy because of it. The waiver machinery in the roadmap is not needed until content with a real hard
prerequisite exists; do not build it first (answers question 4).

## 5. The first slice (the one that proves or kills the idea)

Only D1 to D5, with no new page and no schema change:

1. In `recommend.py`, add `needs_product_not_installed` as an exclusion reason (D4) and an `eligibility` object on each item:
   `reasons` (why it is eligible, from the stored state) and `notes` (twin, data unknown, unverified count). Formula
   unchanged.
2. Show the reasons and the excluded counts on the existing Recommended next card, in the words the API returns.
3. Tests: a use case with an unmet required product is excluded and counted; one with unknown data stays eligible with a
   note; a twin stays eligible with a note and is excluded with `exclude_quality=provider_twin`; the formula output for the
   unchanged cases is byte-identical to before.

*Acceptance:* for any item on the list the card can say why it is on it, why it is where it is (the score parts it already
shows), and what is excluded and why. If beta users do not use Recommended next, stop here and do not build D6 to D8.

## 6. Later steps, each only if the previous one is used

- **Step 2: D6** (free-text data sources through mappings). Needs a live check of how many ESCU use cases it moves out of
  "unverified" on a real instance before any UI.
- **Step 3: D7 and D8** (selection gap package, prerequisite evaluation). Tests per remediation class; the package for an
  empty backlog and for a backlog with unknown discovery must say so.
- **Step 4: scope-pack export** (CSV and Markdown, no PDF, no SPL by default). Each file carries the app version, export
  time, discovery completion time, readiness assessment time and the provider pin from the sync state, plus the known
  limitations text. Deterministic: the same stored state gives the same file apart from the export time.
- **Step 5: next-step line** on the use case page, chosen from a fixed table of (state, top gap type, duplicate, deployed).
  No generated prose.
- **Deferred without demand:** vendor and product facet (needs element copies of `products`, a migration and the N-15
  test table), context promotion badges, volume, and OT or safety flags. The review asked for them as ideas; nothing in the
  repository shows a need yet.

## 7. What this design refuses

- A second catalogue, taxonomy, matching engine or recommender.
- A hard "incompatible": absent evidence from incomplete discovery is `unknown`, not `no`.
- Treating an installed add-on as data flowing, or a Splunkbase id as proof the add-on fits.
- Generated text or SPL.
- A shipped vendor-to-sourcetype table.
- Blocking deploy on a prerequisite.
- Starting step 2 or later before step 1 has been used and the Phase 0 live checks are done.

## 8. Decisions needed from the maintainer

| # | Question | Proposal | Agreed or changed |
|---|---|---|---|
| D1 | Compute eligibility at read time, store nothing | Yes | |
| D3 | Exclude only "checked and absent" data | Yes (today's rule) | |
| D4 | Exclude by default when a required product is missing | Yes, as a visible exclusion reason | |
| D5 | Twins are a note, exclusion stays opt-in | Yes | |
| D6 | Use existing mappings, ship no table | Yes | |
| D8 | Prerequisites soft, no waiver machinery yet | Yes | |
| Scope | Build the first slice, or wait for beta feedback on Recommended next first | Wait if nobody uses the list | |

When this is agreed, the decision goes into `DECISIONS.md` as D-110 and the first slice becomes one release with its tests.
