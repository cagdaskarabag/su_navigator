# SUNavigator user guide

This guide is for a security or monitoring engineer who knows Splunk and has not used SUNavigator before. It describes **SUNavigator 0.22.9 (build 49)**; most pictures were rendered from 0.22.0; Home (including Recommended next) was re-rendered from 0.22.4; Your own use cases and a custom Deploy tab were rendered from 0.22.5. Wording of five small defects (#34, #35, #37, #38, #39) is 0.22.6. Fixture import on Content Administration is 0.22.7. Fenre findings in Documentation, facet commas, the KV bound, internal-index presence, scheduler-role hash and a weak control-test verdict are 0.22.8. Adapted `source=` control tests, CIM field lists and extra L001 lint names are 0.22.9. Read the next section before relying on any screen or claim: the guide says which evidence supports which statement and where each picture comes from.

Feedback is welcome: use the [SUNavigator feedback form](https://github.com/cagdaskarabag/su_navigator/issues/new?template=feedback.yml). What works, what does not and what is planned is in [FEATURE_STATUS.md](FEATURE_STATUS.md). Installation is in [OPERATOR_GUIDE.md](OPERATOR_GUIDE.md).

Contents

1. [What SUNavigator is and what it is not](#what-sunavigator-is)
2. [How far this guide can be trusted](#verification-scope)
3. [Ten-minute quick start](#quick-start)
4. [Ideas you need first (glossary)](#glossary), and [Finding your way around](#finding-your-way) (menu, tabs, what each role sees)
5. One chapter per page: [Home](#page-home), [Overview](#page-overview), [Content Catalogue](#page-catalogue), [use case page](#page-use-case), [Data Inventory](#page-data-inventory), [Readiness](#page-readiness), [Backlog](#page-backlog), [Deployments](#page-deployments), [Control tests](#page-control-tests), [Coverage](#page-coverage), [Dashboards](#page-dashboards), [Content Administration](#page-content-administration), [App Administration](#page-app-administration), [Documentation](#page-documentation), [Sigma rules](#sigma-rules)
6. Task chapters: [find use cases that fit my data](#task-find-use-cases-for-my-data), [understand why a use case is not ready](#task-understand-why-a-use-case-is-not-ready), [add a missing macro](#task-add-a-missing-macro), [run a Sigma sync](#task-run-a-sigma-sync), [deploy as a team of one](#task-deploy-as-a-team-of-one), [deploy as two people](#task-deploy-as-two-people), [handle a blocked enable](#task-handle-a-blocked-enable), [tune a noisy search](#task-tune-a-noisy-search), [prove a search works with a control test](#task-control-test), [see my MITRE coverage](#task-see-mitre-coverage), [give a colleague read-only access](#task-give-read-only-access), [verify the audit trail](#task-verify-the-audit-trail), [move a catalogue into an air-gapped Splunk](#task-air-gapped)
7. [Roles and permissions](#roles-and-permissions)
8. [Settings an administrator may change](#settings)
9. [Search head cluster](#search-head-cluster)
10. [Troubleshooting](#troubleshooting)
11. [Limits and what the app does not do](#limits)
12. [Appendix: sample data generator and demo walkthrough](#appendix-demo-walkthrough)

---

## What SUNavigator is
<a id="what-sunavigator-is"></a>

SUNavigator is a Splunk app that helps you decide which monitoring use cases to run and then deploys them safely.

- It imports use cases from three content sources: the Fenre catalogue, Splunk's Enterprise Security Content Update (ESCU) and Sigma rules. Content is stored in the app's own KV Store.
- It looks at your Splunk (indexes, sourcetypes, add-ons, data models, macros) and tells you which use cases your data can support.
- It writes the ones you choose as saved searches. They are created disabled, and by default a second person must approve them before deployment.
- It shows which MITRE ATT&CK techniques, regulations and control catalogues the deployed use cases cover.
- It is not a SIEM content pack, not a certification tool and not proof that a search returns results. Readiness is evidence, not a guarantee. See [limits](#limits).

Who does what. The app uses six Splunk roles. Each role grants one or two app capabilities.

| Role | What it is for |
|---|---|
| `ucm_viewer` | Read the catalogue, inventory, readiness, deployments and coverage |
| `ucm_analyst` | Viewer, plus run discovery, validate SPL, assess readiness, start a draft |
| `ucm_content_manager` | Analyst, plus synchronize, import and reindex content, and verify the audit chain |
| `ucm_deployment_operator` | Analyst, plus submit, approve, deploy, enable, roll back and retire deployments |
| `ucm_scheduler` | The account that owns and runs the deployed saved searches. Nobody signs in as this role |
| `ucm_admin` | All of the above, and creating or removing search macros |

---

## How far this guide can be trusted
<a id="verification-scope"></a>

The guide mixes evidence from several runs. The table says what each one covers. A statement with no marker below is taken from the code or from the release record, and the table tells you which run checked it.

| Evidence | Version and Splunk | Date | What it supports |
|---|---|---|---|
| Unit suite (`cd tests && python3 -m unittest discover -s unit -t .`) | 0.17.1, no Splunk | 30 Nov 2026 | Code paths and wording. Prints `OK` |
| Live suite, run A (GitHub off) | 0.17.1 on Splunk Enterprise 10.6.2.5, standalone lab | 30 Nov 2026 | 87 tests: 78 passed, 9 skipped, 0 failed |
| Live suite, run B (GitHub, remote sync and conf writes on) | 0.17.1 on Splunk Enterprise 10.6.2.5, standalone lab | 30 Nov 2026 | 87 tests: 84 passed, 3 skipped, 0 failed |
| Live suite before and after the empty-model cap (GitHub, remote sync and conf writes on) | 0.17.1 export, then 0.17.2 on Splunk Enterprise 10.6.2.5, standalone lab | 30 Nov 2026 | 87 tests each: OK, 3 skipped (ESCU not installed on the lab), 0 failed |
| Unit suite | 0.17.2, no Splunk | 30 Nov 2026 | 1286 tests, OK |
| Live suite and manual checks | 0.22.1 on Splunk Enterprise 10.6.2.5, standalone macOS lab (PostgreSQL KV backend) | 7 Dec 2026 | 84 tests, 2 failed (test defects, fixed in 0.22.2), 7 skipped; discovery, ESCU sync, custom use case, two-person deploy and restart persistence passed by REST. Pages: opened with Playwright over HTTP, no `undefined` text; the catalogue was still loading at the first screenshot, so its filters were not checked in the browser |
| Unit suite, Node tests and targeted live probes | 0.22.9, Splunk Enterprise 10.6.2.5 | 8 Dec 2026 | Adapted `source=` control tests, CIM Authentication field list, extra L001 names; not a full live suite |
| Unit suite and Node tests | 0.22.8, no Splunk | 8 Dec 2026 | Facet `%2C` encoding, KV bound on readiness/inventory/coverage, internal-index presence, scheduler-role hash, weak control-test verdict; Fenre findings as an eighth in-app document |
| Unit suite and Node tests | 0.22.7, no Splunk | 8 Dec 2026 | Node tests of Import fixtures on Content Administration (happy path, missing file, invalid JSON, 403) and that a reader does not get the button; CI runs the Node suites |
| Unit suite and Node tests | 0.22.6, no Splunk | 7 Dec 2026 | Unit tests of the audit-chain refusal and kvstore 401/403/500 split; Node tests of Check provider 403, the enable-blocked note, mapping delete confirmation and the kvstore badge |
| Unit suite and Node tests | 0.22.5, no Splunk | 7 Dec 2026 | 1378 unit tests, OK; the Node tests of the browser code (tabs, role-based hiding, Home recommendations, custom Save draft, Documentation viewer) all exit 0 |
| Live custom deploy | 0.22.5 on Splunk Enterprise 10.6.2.5, standalone macOS lab | 7 Dec 2026 | `POST custom/save` then `POST deployment/draft` returned 200; `GET usecase` offered `draft`; `GET ucm/me` returned the four capability booleans; the custom record was retired |
| Unit suite and Node tests | 0.22.4, no Splunk | 7 Dec 2026 | 1378 unit tests, OK; the Node tests of the browser code (tabs, role-based hiding, Home recommendations, Documentation viewer) all exit 0 |
| Live recheck (Prompt 2) | 0.22.3 on Splunk Enterprise 10.6.2.5, standalone macOS lab | 7 Dec 2026 | 28 live tests OK, 1 skipped (GitHub); catalogue 18233, ready 1340, lockout 8 after the table loaded; App Administration writes as admin; `ucm_admin`-only write refused |
| Unit suite and Node tests | 0.22.3, no Splunk | 7 Dec 2026 | 1372 unit tests, OK; the Node tests of the browser code (tabs, role-based hiding, Documentation viewer) all exit 0 |
| Unit suite and Node tests (earlier) | 0.22.0, no Splunk | 4 Dec 2026 | 1356 unit tests, OK; the Node tests of the browser code (tabs, role-based hiding, Documentation viewer) all exit 0 |
| Rendered pictures (`docs/images/ui/`) | 0.22.0 for most pages; Home and Recommended next re-rendered 7 Dec 2026 from 0.22.4; Your own use cases and a custom Deploy tab from 0.22.5. Real page scripts and `ucm.css` in headless Chromium, stand-in Splunk chrome, mock backend with made-up data. Deployment states come from the real deployment service in memory | 7 Dec 2026 | The layout, wording, tabs and which buttons a role gets, as the code draws them. **Not a session on a live Splunk:** no Splunk chrome, no real data, no real search |
| Five screenshots from the lab (Sigma source, Add macro preview, empty-model chip, control catalogues, control family) | 0.17.1 on Splunk Enterprise 10.6.2.5, standalone lab, headless Chromium | 30 Nov 2026 | Exactly what those images show. The lab holds test data |
| Search head cluster validation | 0.16.1 on Splunk Enterprise 10.6.2.5: three search heads, a deployer, three indexer peers, ES 8.8.0 | 29 Nov 2026 | The cluster items in [the cluster section](#search-head-cluster). That lab is decommissioned |
| Walkthrough screenshots that are still used (Overview, the control test, drift, revisions, rollback, withdraw, retire, history, the access gap and override flow, Splunk's own Settings and Triggered Alerts pages, and the audit chain) | 0.11.0 on Splunk Enterprise 10.4.3, macOS | 25 Nov 2026 | Layout and wording of 0.11.0, before the tabs. Each chapter that uses one says so. The pictures that showed the pages as they were in 0.11.0 were replaced by rendered ones in 0.22.0 |

What has changed since 0.11.0 is listed in [the changes table](#changes-since-0110). Where a chapter's screenshot predates a change, the chapter says so.

**How the rendered pictures are made.** `python3 tools/render_screenshots.py` opens each page in headless Chromium with the app's own script and style sheet. Splunk's menu, header and base style are replaced by a plain stand-in, and the answers come from `tools/screenshots/mock_api.py`: a small made-up lab (a Windows, a Linux and a network feed). The use case records are from the test fixtures. The deployment pictures run the real deployment service in memory, so the states, the history and the list of allowed actions are the app's. A picture therefore shows what the page says and offers for that state and role, and never what a real Splunk would answer. `docs/images/ui/manifest.json` lists every picture with the page and the role it was drawn for.

Not verified anywhere in this guide: Splunk Cloud, Enterprise Security output (not built), a search head cluster on 0.17.x (the cluster was validated on 0.16.1 only; see the matrix in [FEATURE_STATUS.md](FEATURE_STATUS.md#validation-matrix)), Splunk 10.2.9 for the 0.17.x changes, LDAP and SAML on a cluster, and the email and webhook alert actions.

<a id="changes-since-0110"></a>

**Changes since 0.11.0 that this guide covers**

| Version | What a user sees | Where |
|---|---|---|
| 0.11.1 | **Run search** is enabled again after a search returns no rows. The POA&M banner no longer says the threshold is met while the system security plan is missing | Use case page, Limits |
| 0.12.1 | A search that writes is not parsed. Subsearches that write are refused before Splunk sees them | Use case page |
| 0.13.0, 0.14.0 | The assessment, CMMC score, POA&M and evidence-snapshot pages are retired (D-086). Existing records are kept; `tools/compliance_export.py` exports them | Coverage, Retired pages |
| 0.15.0 | Content source drop-down, and remote synchronization of ESCU from its GitHub release | Content Administration |
| 0.16.0 | Sigma is a third content source | Content Administration, [Sigma rules](#sigma-rules) |
| 0.16.1 | Discovery lists indexes that exist only on indexer peers. Deployment health ignores a captain's delegation lines. Sigma Windows searches use the add-on's sourcetype and source. The Sigma source panel shows its own description | Data Inventory, Content Administration |
| 0.17.0 | **Add macro** for a missing macro, by users with `ucm_admin`. The SPL guard expands macros before parsing. An installed data model with no events is partial. External sign-in owners are explained through their group mapping | Use case page, Readiness, [Sign-in](#task-handle-a-blocked-enable) |
| 0.17.1 | Catalogue filters on array fields (domain, MITRE id, sourcetype, regulation, quality flag, analytic story, data source) work on Splunk KV Store. An upgrade adds a stored copy of those fields to existing catalogues on the first worker run (migration `0007_catalog_element_copies`). Reindex is optional | Content Catalogue, Content Administration |
| 0.17.2 | An installed data model with no events (*populated: no*) keeps its use case below ready: the state is partially ready at most, and the score is not capped. Missing, unverified and populated models are as before (D-097) | Use case page, Readiness, Recommended next |
| 0.18.0 | Provider filter and a by-provider table on Readiness (D-100). **Your own use cases** in Content Administration (D-099) | Readiness, Content Administration, [write my own use case](#task-write-my-own-use-case) |
| 0.19.0 | Getting started box on Home, Refresh buttons (D-101) | Home, Data Inventory, Readiness, Content Administration |
| 0.20.0 | **App Administration** page for the settings (D-102) | [App Administration](#page-app-administration) |
| 0.21.0, 0.21.1 | The guide inside the app, without screenshots, with links to the pages (D-103, D-104) | [Documentation](#page-documentation) |
| 0.22.0 | **Simpler pages (D-105):** tabs on the use case page, Data Inventory, Content Administration and Coverage; small print behind a fold; buttons your role cannot use are left out; the menu is regrouped. **Documentation** shows seven documents (D-106). New pictures | Every page, [Finding your way around](#finding-your-way) |
| 0.22.4 | Recommended next says why a use case is eligible, shows notes (twin, data unknown) and left-out counts, and leaves out an unmet required product (D-111) | [Home](#page-home) |
| 0.22.5 | A use case you wrote is deployed from the use case page through the same draft, approve and enable steps as other content (D-113) | [Content Administration](#page-content-administration), [write my own use case](#task-write-my-own-use-case) |

---

## Ten-minute quick start
<a id="quick-start"></a>

Start here when the app is installed and content is loaded. In the walkthrough the catalogue held 401 Fenre use cases, version 8.28.0 (categories 1 and 9). Your numbers will differ.

1. Open Splunk, then Apps, then **SUNavigator**.

2. **Home** shows where things stand and the six steps from content to monitoring. On a new install it starts with a **Getting started** box that names the step to do now (choose content, discover your data, check readiness) and has a button to the page for it; the box goes away when the three are done. While an import or discovery is queued or running, press **Refresh** (Home, Administration, Data Inventory and Readiness have it) to see the current state without reloading the tab. If the Catalogue box shows 0 use cases, go to **Administration** and synchronize or import content first ([chapter](#page-content-administration)).

   ![Home with the state boxes and the six steps (rendered)](images/ui/home.png)

3. Open **Data Inventory** and click **Run discovery**. This reads which indexes and sourcetypes have data. It takes a few seconds to minutes ([chapter](#page-data-inventory)).
4. Open **Readiness**. If a stored result is missing, use **Re-assess all**. Each use case gets a state and a score ([chapter](#page-readiness)).
5. Open **Content Catalogue**, filter by Availability or search for what you want to monitor, and open a use case ([chapter](#page-catalogue)).
6. On the use case page, read the **Requirements and data** tab, then open the **Deploy** tab. Choose **Select**, fill in the schedule, and click **Save draft**, then **Submit for approval** ([task](#task-deploy-as-two-people)).
7. A second person with the deployment role opens the same use case, clicks **Approve**, then **Deploy (disabled)**.
8. Either person clicks **Enable**. The saved search now runs on its schedule. Look at it in **Settings > Searches, reports, and alerts**, and at **Triggered Alerts** when it fires.

If you work alone, see [deploy as a team of one](#task-deploy-as-a-team-of-one).

Picture: rendered from the 0.22.0 page script with made-up data. The numbers in your Splunk will differ.

---

## Ideas you need first
<a id="glossary"></a>

| Term | Meaning | Where you see it |
|---|---|---|
| Use case | One monitoring idea with its search (SPL), requirements, mappings and guidance | Catalogue, use case page |
| Provider | The source of use cases: `Fenre`, `ESCU` or `Sigma`. Content is stored locally after a sync or import | Catalogue column, Administration |
| Sigma rule | A detection written in the open Sigma format (YAML) by its authors. SUNavigator translates its detection to SPL for a known log source | Catalogue, use case page, [Sigma rules](#sigma-rules) |
| Log-source profile | The mapping from a Sigma log source (for example Windows Security or Sysmon) to a sourcetype, an event filter and field names. Defaults for the stock add-ons | Sigma rules |
| Translated search | The SPL that SUNavigator built from a Sigma rule, with the author, licence and link to the rule appended | Use case page, SPL and search |
| Requirement | Something a use case needs: an add-on, an index, a sourcetype, a data model, a macro, a field, a lookup, a permission, a valid search | Use case page, Requirements |
| Missing macro | A search macro that a use case calls and that the instance does not define | Use case page, Missing macros |
| Readiness state | `ready`, `partially ready`, `not ready`, `blocked`, `insufficient evidence`. A judgement from the checks that could be made | Readiness, use case page |
| Score | 0 to 100. Requirements are weighted by level and confidence; not verified requirements are left out | Readiness |
| Data seen | Whether the events, populated data models and fields the use case reads were observed. It does not change state or score, except that an installed data model with no events keeps the use case below ready (0.17.2, D-097) | Readiness, Overview |
| Populated | Whether a data model has events in the discovery window: `yes`, `no` (installed, no events) or `unverified` (not checked) | Use case page, Inventory |
| Availability | Catalogue filter that groups use cases by how ready they are against your data | Catalogue |
| Four-eyes | Submitter and approver must be different people (`allow_self_approval = false`) | Use case page |
| Disabled-first | Deploy and rollback write the saved search disabled; enabling is a separate audited step | Use case page, Deployments |
| Override | An audited reason that lets you enable despite a gate (for example the scheduler account cannot read an index). Expires after 14 days by default | Enable dialog |
| Access gap | The scheduler account cannot search an index the use case reads, so a scheduled run would return nothing and still report success | Use case page, Overview |
| Drift | The saved search in Splunk no longer matches what the app deployed | Deployments, use case page |
| Outcome | Your judgement after deployment: `Needs tuning` or `Waiting on data` | Use case page, Deployments |
| Coverage: mapped, covered, gap | Mapped: a use case is linked to a technique or control. Covered: that use case is also data ready, deployed or enabled. Gap: nothing mapped or nothing deployed | Coverage |
| Control catalogue | A list of controls (NIST CSF, SP 800-53, SP 800-171, CMMC Level 2) | Coverage |

---

## Finding your way around
<a id="finding-your-way"></a>

**The menu (0.22.0).** The pages are grouped by what you are doing.

| Menu | Pages | Use it to |
|---|---|---|
| **Home** | Home | See where things stand and what to do next |
| **Content** | Content Catalogue, Overview, Backlog | Find use cases, see the totals, keep your shortlist |
| **Data** | Data Inventory, Readiness | See what data you have and which use cases it supports |
| **Deployments** | Deployments | Follow what was deployed, what waits for approval, what drifted |
| **Insights** | Coverage, Domain dashboard, Generated dashboards | See MITRE and regulation coverage and the dashboards the app writes |
| **Administration** | Content Administration, App Administration | Load content, change settings |
| **Documentation** | Documentation | Read the guides inside Splunk |

The page names did not change. A new install opens Home; its first box says which step is next.

**Tabs.** A page with many sections shows one at a time in tabs: the use case page (Summary, Requirements and data, Search, Deploy, Details), Data Inventory, Content Administration and Coverage. Nothing was removed. The tab is in the address (`?tab=`), so you can bookmark or send a link to a tab. The small number on **Requirements and data** is how many requirements are still open.

**Small print.** Explanations that you need once, such as what a status means or why a result is not a guarantee, are in a closed block (**Why?**, **How to read this page**) next to the figure.

**Buttons you cannot use are not shown.** The page asks the server who you are and leaves out what your role cannot do, with a one-line note naming the capability, for example *Running discovery needs the ucm_run_discovery capability.* This is a courtesy. The server refuses an unauthorised request whatever the page shows. If the page cannot read who you are, it shows everything. See [Roles and permissions](#roles-and-permissions).

**Links.** `ucm_usecase?id=<id>&tab=<tab>`, `ucm_inventory?tab=mappings`, `ucm_coverage?tab=catalogues`, `ucm_content_admin?tab=audit` and `ucm_guide?doc=<document>&c=<chapter>` open a place directly.

![Home: where things stand, the six steps, Recommended next and the documentation links (rendered, 0.22.4)](images/ui/home.png)

Picture: rendered from the 0.22.4 page script with made-up data. The in-app copy of this guide does not include pictures.

---

## Home
<a id="page-home"></a>

**What it answers.** What is the state of content, discovery and readiness, and what should I do next?

**How to read it.**

- *Where things stand*: Catalogue (use case count, last sync, content version), Last discovery (index and sourcetype pairs found), Readiness (counts per state). These come from the app's stored state, not from a live search. Hover a state to see its rule.
- *From content to monitoring*: six steps (Get content, Discover, Assess, Choose, Validate and deploy, Monitor) each with the page that does it. The highlighted step is the first one without a result.
- *Recommended next*: up to 10 use cases. The draft score is 40% readiness score + 25% criticality + 20% new MITRE coverage + 15% requirement coverage. The text says the weights are a starting point, not measured. Ready use cases come before partially ready ones. Each card says why it is eligible (assessed ready, or partially ready with no unmet critical requirement) and any notes (twin, data unknown). **Why this use case** is the ranking breakdown. Left-out counts (including a missing required product) are on the list. The checkbox "Leave out AI-reviewed and unreviewed use cases" narrows the list. Nothing is selected or deployed for you.

- *Getting started* (a new install) and *Documentation* (0.22.0): the second lists the user guide with its main chapters and the other documents (operator guide, feature status, security, changelog). They open inside the app (menu entry **Documentation**), see [the Documentation page](#page-documentation).

**Common mistakes.** Treating the recommended list as an instruction. It ranks stored results; it does not know your priorities.

![Recommended next: eligibility sentences, notes and left-out counts (rendered, 0.22.4)](images/ui/home-recommendations.png)

Picture: rendered from the 0.22.4 page script with made-up data. Same session as the Home picture above.

---

## Overview
<a id="page-overview"></a>

**What it answers.** How much of the catalogue can I run, and is the scheduler account set up properly?

**Key figures** (each has a one-line rule under it):

- *Assessed*: use cases with a stored readiness result divided by active use cases.
- *Ready*: ready divided by assessed. Not verified requirements are left out.
- *Ready or partially ready*, *Not ready, blocked or insufficient evidence*.
- *Data seen*: assessed use cases whose data evidence is seen. Readiness says the content can run; data seen says its data was observed.
- *Deployed*: deployments in the deployed state; "enabled" is how many of those have an enabled saved search at the last check.

**Scheduler account card.** Shows whether a scheduled owner is configured (here `sunguide_scheduler`), the roles it holds, whether it can search internal indexes (`_internal`, `_audit`), and the default indexes. The card warns that a deployed search reading `_internal` or `_audit` would run as this account, return no events and still report success, unless the role has `_*` (or the index name) in `srchIndexesAllowed`. `*` does not include internal indexes.

Below are charts: use cases by domain, by criticality, readiness by state, ready use cases by domain, and a Validation and deployment section.

![Overview, key figures (rendered)](images/ui/overview.png)

![Overview with the scheduler account card and the charts, as Splunk drew them in 0.11.0](images/user-guide/04-overview.png)

**Common mistakes.** Reading "Ready 8%" as a poor result. It reflects how many use cases match the data in this Splunk, not how good the catalogue is.

Pictures: the first is rendered from 0.22.0 (made-up data); the key figures and the note are the page's own, but the scheduler card and the charts are Splunk panels that the renderer does not draw, so the second picture is 0.11.0 on Splunk Enterprise 10.4.3.

---

## Content Catalogue
<a id="page-catalogue"></a>

**What it answers.** Which use cases exist, and which fit my needs?

**Layout.** A summary line (for example "401 active use cases. Fenre 8.28.0: 401, imported ...") then filters, then a table. Filtering and paging run on the server, one page at a time (100 use cases a page). Counts next to each filter value are for the whole catalogue, not for the other filters you chose.

**Filters.** Text SEARCH, SOURCETYPE (EXACT), MITRE ATT&CK ID, SORT (ID, Criticality, Title, Recently imported), Only my bookmarks, and facets: Provider, Domain, Category, Maturity wave, Data maturity, Criticality, Difficulty, Availability, Review status, Quality flag, Hide quality flag, Regulation, Analytic story, Data source. Facets allow several values at once. **Copy link to this view** copies a link to the current view. *Not verified on this Splunk:* that the link restores every filter.

Which facets apply to which provider: the maturity wave is Fenre only, the analytic story is ESCU only, and the data source is ESCU's data sources or a Sigma rule's log source (for example `windows / process_creation`). A Sigma rule has no analytic story and no maturity wave. Domain, MITRE, sourcetype, regulation and quality flag apply to all three.

**After an upgrade to 0.17.1.** The first worker run adds the stored copies that the array filters read. If the Catalogue still shows *Reindex needed to enable the wave, data maturity, analytic story and data source filters*, run **Reindex catalogue summaries** ([Content Administration](#page-content-administration)). The filters on domain, MITRE id, sourcetype, regulation and quality flag read the same copies. Measured on Splunk Enterprise 10.6.2.5 standalone only (30 Nov 2026, live tests `LiveApiTest` and `LiveProviderNavigationTest`).

![Catalogue with its filters and the first use cases (rendered)](images/ui/catalogue.png)

**Table columns.** ID, Use case (with a short description), Domains, Category, Criticality, Difficulty, Sourcetypes (from SPL), MITRE, Review and quality (badges such as `draft`, `unreviewed`, `AI reviewer`, and `untranslated` for a Sigma rule that could not be translated), Your selection (**Bookmark** and **Select**).

**Bookmark and Select.** Bookmark marks a use case for you only and does not appear in the Backlog. Select puts it in your Backlog. Both are stored per user and are not changed by a content sync.

**Common mistakes.** Treating review badges as a verdict on readiness. They describe the provider's review of the content, not your environment.

Picture: rendered from the 0.22.0 page script with made-up data. The filter behaviour described above was checked on 0.17.1 as stated.

---

## Use case page
<a id="page-use-case"></a>

**What it answers.** What does this use case do, can I run it here, and how do I deploy it?

**Top and tabs (0.22.0, D-105).** Above the tabs: title, provider, id (`fenre:UC-1.1.8`, `sigma:UC-<rule id>`), criticality, difficulty, domains, review badges, the path (provider > category > subcategory) and the catalogue version. The rest is in five tabs. The tab you are on is in the address (`...ucm_usecase?id=fenre_UC-1.1.8&tab=deploy`), so a link opens the same tab; the first tab needs no `tab=`. Older links with `#ucm-sec-...` open the tab that holds the target.

| Tab | What is in it |
|---|---|
| **Summary** | The four cards (Requirements, Readiness, Deployment, Your selection), then **the next step**: one sentence naming what to do now (re-assess, run discovery, parse the search, plan the deployment) with a link to its tab. Below: description, business value, scope and testing, known false positives, detections already running elsewhere |
| **Requirements and data** | Readiness state and score, **Re-assess now**, the requirements in groups (Not Met, Not Verified, Met, N/A), the Missing macros box, guidance and dependencies. The number on the tab is how many requirements are still open (blockers and gaps) |
| **Search** | The SPL, **SPL validation** (Parse and sample fields, Bounded preview), **Run this search**, and the implementation notes |
| **Deploy** | Your selection and the deployment: draft form, approvals, deploy, enable, history. Opens with the plan panel expanded |
| **Details** | Framework mappings, references, provenance (provider, commit, hashes), other provider fields |

![Use case page, Summary tab (rendered, made-up data)](images/ui/usecase-summary.png)

**Requirements and readiness (Requirements and data tab).** Shows the readiness state and score, a **Re-assess now** button and a **Data** line. Requirements are grouped (Not Met, Not Verified, Met, N/A) with Type, Requirement, Level, Source, Confidence, Status and Evidence. Each unmet requirement has a **What to check** hint. Requirements come from the provider record or are derived from its SPL; derived ones have lower confidence and weight. The sentence "Readiness is inventory and validation evidence, not a guarantee that the search returns results" is behind **Why this is not a guarantee**, and the status legend and "Where requirements come from" are folded (0.22.0).

![Requirements and data tab of a Ready use case (rendered)](images/ui/usecase-requirements.png)

**Missing macros (0.17.0).** A requirement that is a search macro the instance does not define appears in the **Missing macros** box with **Add macro**. Only a user with the `ucm_admin` role can add or remove a macro. Other users do not get the buttons (0.22.0: they are left out, with a note naming the capability) and see the **How to create this macro** steps under each requirement. The box explains what SUNavigator will and will not do: it never overwrites a macro that exists in any app, and it removes only macros it created and nobody changed since. The box is on the **Requirements and data** tab. The Readiness page has no Add macro control; open the use case from the list.

[Add macro](#task-add-a-missing-macro) works in three steps: fill in the definition (and argument names if the macro has arguments), **Preview macro**, then tick the review box and **Create macro**. The preview shows exactly what is written: the `macros.conf` stanza, the target app (always SUNavigator's own app), the sharing (all apps, or SUNavigator only; all apps is the default), the owner and the read and write permissions. It also lists every macro with the same name in any app (one such macro refuses the request), other argument counts, the SPL checks and the refused commands. **Create macro** is enabled only after a preview and sends the preview's digest with the request, so a change between preview and confirmation refuses it. Each creation and removal is in the audit trail (`macro.created`, `macro.removed`). **Remove macro** and **Confirm removal** remove only a macro SUNavigator created, and only while its definition is still the one it wrote.

An administrator can switch creation off with `[macros] create_enabled = false` in `local/ucm.conf`. Then the buttons are disabled and the macro must be created in Splunk.

![Missing macros: Add macro opened and previewed, with nothing created (0.17.1, live lab, before the tabs)](images/user-guide/97-usecase-add-macro-preview.png)

The screenshot above was taken on 0.17.1 on the lab. The preview was not confirmed, so nothing was written. The live suite checks create, conflict, remove and refusal through the API on Splunk Enterprise 10.6.2.5 standalone (30 Nov 2026). The browser flow to **Create macro** was not walked through for this guide.

**SPL and search (Search tab).** The primary search (and a CIM search when available), with a **Copy** button. For a Sigma rule, the search is the translated search: it ends with an `eval` that carries the rule's title, id, author, licence (`DRL 1.1`) and a link to the rule, so every row says where the rule came from. Further searches for other add-ons that carry the same events are shown as **Variant** entries.

**Provider fields.** Other values the provider supplied, including a Sigma rule's author, licence, link to the rule and translation status, are in **Other provider fields** at the bottom.

**Parse and sample fields.** (A user without `ucm_run_discovery` does not get this button, or **Bounded preview**, and the card says so.) Asks Splunk to parse the SPL and samples the fields over a short window. A bounded preview forces a short time window and a result cap. Searches with delete, outputlookup, collect, script or similar commands are refused, and so are searches with map, savedsearch, rest or commands outside the app's read-only list. Field requirements show "Field has not been sampled. Run validation on this use case." until you run it.

**The SPL guard (0.17.0).** Before a search is parsed, SUNavigator expands every macro you can read, in every app, recursively, and checks the expanded text for write commands and for subsearch commands that are not read-only. This closes the gap where a write was hidden inside a macro.

- If the guard refuses the search, the validation card says **not sent to Splunk's parser**, followed by the reasons and the commands it found. Nothing is sent to Splunk for that search.
- If a macro cannot be expanded with certainty, the search is refused the same way with *the macros cannot be expanded with certainty*. The limits are ten levels of nested macros, 400 expansions and 400,000 characters of expanded text. Beyond them the guard refuses rather than guesses.
- A computed macro (one that evaluates code) is expanded only when its definition is one plain string, which is what Splunk's `comment(1)` is. Any other computed macro is refused.
- A macro hidden by an `eval` that builds a command at search time is not analysed. The guard does not catch that case.
- The guard was run on a standalone 10.6.2.5 instance (30 Nov 2026). It was not run on a search head cluster in this release.

**Run this search.** If the search returns no rows, the status line says so and the button is enabled again (fixed in 0.11.1, issue #43). An interactive search that runs in your browser, as your own Splunk user, through Splunk's search API. The panel warns that it runs outside SUNavigator's guard rails: the bounded-preview rules do not apply, the app cannot audit it and Splunk records it under your account. Nothing runs until you click **Run search**. Choose a time range (Last 15 minutes up to Last 7 days); it is ignored if the SPL sets its own `earliest` or `latest`. The search stops after 120 seconds or when you leave the page, and only the first 100 rows are shown. Results are shown on the page only.

The panel refuses to run a search, with the reason given on the page, when:

- the search contains side-effect commands, including inside a map search: *Not offered: the search contains side-effect commands (...)*;
- the search runs SPL or reaches data the text does not show (for example `savedsearch` or `loadjob`): *Not offered: the search runs SPL or reaches data that this text does not show*;
- the search uses macros and has not been parsed by Splunk, so the macros could hide a command: *Not offered yet: the search uses macros ... Use "Parse and sample fields"*;
- the search uses commands that are not on the read-only list: *Not offered: the search uses commands that are not on the read-only list (...)*.

The same checks apply to a Sigma use case's translated search as to any other SPL. *Not verified on this Splunk*: the refusal messages on a Sigma use case.


![Search tab: the SPL, validation and the Run this search panel (rendered)](images/ui/usecase-search.png)

**Plan deployment (Deploy tab).** The selection and deployment controls ([task](#task-deploy-as-two-people)). A line under the toggle says what you can do now: *Available to you now: Approve, Reject.* or, when you can only save a draft, *You can save a draft. The other actions are not available to you now; the panel says why.* The card still lists *Actions not available to you right now* with the reason for each. A user without a role that may draft or deploy sees the state and the reason, and no form.

![Deploy tab with the draft form, as an operator (rendered)](images/ui/usecase-deploy.png)

**Who sees which buttons (0.22.0).** The page asks the server who you are (`GET ucm/me`) and leaves out the buttons your role cannot use: **Re-assess now** and **Parse and sample fields** need `ucm_run_discovery`, the deployment actions need `ucm_deploy`, **Add macro** needs `ucm_admin`. A short note says which capability is missing. Selecting, bookmarking and deferring are open to everyone. The server checks the capability on every request whatever the page shows; if the page cannot read who you are, it shows every button.

![Deploy tab as a reader: no form, and the reason (rendered)](images/ui/usecase-deploy-viewer.png)

**Details tab.** Framework mappings (MITRE ATT&CK, regulations), references, provenance and the other fields the provider supplied.

![Details tab (rendered)](images/ui/usecase-details.png)

**Common mistakes.**

- Clicking **Run search** to "test" a deployment. It runs as you, not as the scheduler account, so it can succeed while the scheduled run returns nothing (see [access gap](#task-handle-a-blocked-enable)).
- Reading Data seen as readiness. They are separate.
- Adding a macro with a definition you have not checked. A macro that is empty or wrong makes its requirement read as met while the search returns nothing.

Pictures: rendered from the 0.22.0 page script with made-up data (see [how far this guide can be trusted](#verification-scope)). The Missing macros picture is from the 0.17.1 lab. The SPL guard is described from the 0.17.0 release record and the unit tests.

---

## Data Inventory
<a id="page-data-inventory"></a>

**What it answers.** What data does this Splunk actually have?

**Tabs (0.22.0).** *Discovery and health* (last run, coverage of the catalogue, environment health), *Sources* (sourcetypes, indexes, data models and add-ons with data age and filters), *Mappings* (automatic and local) and *Detections already running* (searches that were not deployed by this app). The address `?tab=mappings` opens one. A user without `ucm_run_discovery` sees the data and no **Run discovery** button, with a note.

**Discovery.** Shows the last success and last attempt time, the window (default `-7d` to now) and whether internal indexes are included (default no). **Run discovery** runs a constructed `tstats` over the indexes the management API lists. Imported SPL is never searched. Internal indexes are listed without counts unless "Include internal indexes" is ticked; readiness then shows requirements on internal indexes as not verified, never as present or missing. A history table shows each run with Pairs, Indexes, Missing and Errors.

Discovery runs under the app's system session. Splunk role restrictions of the person who clicks the button do not limit what is listed: I tested with a user limited to three indexes and the inventory still listed all of them. Do not treat the inventory as a per-user view.

![Inventory, Discovery and health tab (rendered)](images/ui/inventory-discovery.png)

**Tables.** Per kind (sourcetype, index, datamodel, addon) the page shows how many catalogue values are present (for example "15 of 207 catalogue values present"), the first missing ones, and data age. Further sections: Environment health, CIM add-on, Data model summaries, CIM index macros, Indexes without data, Stopped before the window (sources whose newest event is older than the window), Future time stamps, and Sourcetypes no use case names.

**Populated.** For each data model that is installed, discovery records whether it has events in the last 24 hours:

- `yes`: events in the window. The model is met.
- `no`: installed, with no events in the window. Readiness marks the requirement partial, and the use case cannot be ready while the model stays empty (see [Readiness](#page-readiness); 0.17.2, D-097).
- `unverified`: the check did not run or did not finish (it is switched off with `[discovery] populated_check = false`, the cap on checked models or the time limit was reached, or the data predates the check). It is not a finding.

"Populated" says whether the model holds events; "data seen" is the readiness-level result of those observations.

**Source mappings.** Discovery maps names it finds to canonical catalogue names automatically (origin `auto_exact`, confidence `medium`). Auto matches are not readiness evidence. You can add a **local mapping** (kind, discovered value, canonical value, note). Local mappings are never overwritten by discovery and show origin `local`, confidence `high`. In the walkthrough I mapped the index `sun_demo` to the canonical name `wineventlog`, then deleted it. **Delete** acts at once, without a confirmation dialog.

![Mappings tab with automatic and local mappings (rendered)](images/ui/inventory-mappings.png)

**Detections already running.** Saved searches in this Splunk that were not deployed by SUNavigator and that look like a catalogue use case, so that the use case page can say "already running elsewhere".

![Detections already running tab (rendered)](images/ui/inventory-detections.png)

**As a reader.** Everything is there to look at; the buttons are not.

![Inventory as a reader: no Run discovery, a note instead (rendered)](images/ui/inventory-viewer.png)

**Common mistakes.**

- Pushing synthetic Windows events with the source `WinEventLog:Security`. Stock Splunk props rename the sourcetype to `WinEventLog`, so use cases that ask for `WinEventLog:Security` do not find it. Use a different source name (the generator uses `demo:winsec`).
- Expecting a new index to appear in readiness before running discovery and then **Re-assess all**.

Picture: rendered from the 0.22.0 page script with made-up data (see [how far this guide can be trusted](#verification-scope)). The behaviour of discovery was checked on 0.11.0 on Splunk Enterprise 10.4.3; the populated values are described from 0.17.0 (D-093) and the 0.17.2 cap (D-097).

---

## Readiness
<a id="page-readiness"></a>

**What it answers.** For each use case, can it run on this data, and how sure are we?

**How to read this page (0.22.0).** The explanation of states and the note that a state is a judgement, not a guarantee, are in a closed block at the top. **Re-assess all** is left out for a user without `ucm_run_discovery`; assessment also runs by itself after each discovery.

**Key figures** repeat the Overview figures. **State cards** show counts for Ready, Partially ready, Not ready, Blocked and Insufficient evidence. The *Assessment* box shows the last assessment time, the discovery it was based on, and thresholds (here `ready ≥ 90, partial ≥ 50, min coverage 50%`). **Re-assess all** recomputes every use case from the latest discovery.

**Provider filter and "By provider" (0.18.0, D-100).** The *Provider* drop-down limits the list to one source (Fenre, ESCU, Sigma or Custom) and shows how many assessed use cases each has. When at least two providers have assessments, a *By provider* table splits the five states per provider with percentages; clicking a provider name filters the list below it, and clicking it again clears the filter. The cards and key figures above stay totals over everything. The provider is also kept in the address (`?provider=custom`), so a filtered view can be bookmarked. Right after the upgrade to 0.18.0 the list can be empty for a provider until the worker has recomputed the assessments once (a minute or two on a large catalogue); *Re-assess all* does it at once. Not run on a live Splunk.

**States.**

- *Ready*: no blockers, score at or above the ready threshold and enough coverage.
- *Partially ready*: score at or above the partial threshold.
- *Not ready*: below that.
- *Blocked*: an unmet critical requirement.
- *Insufficient evidence*: not enough checks could be made.
- In the walkthrough Blocked was 0, so I have no Blocked screenshot. *Not verified on this Splunk*: the look of a Blocked use case card.

**Requirement statuses.** `met`, `partial`, `not met`, `unknown`, `not verified`, `n/a`. Not verified means the check could not be made yet (for example a field not sampled, or an internal index when discovery skips internal indexes). It is not the same as missing and it is left out of the score.

**Installed but empty data model (0.17.0, D-072 and D-093; cap from 0.17.2, D-097).** A data model that is installed but holds no events is a **partial** requirement with the reason *model_empty*. Since 0.17.2 the use case cannot be **ready** while that model stays empty: its state is *partially ready* at most, whatever the score. The use case page and its readiness card say so, and the requirement row shows a **populated: no** chip:

![Requirement row for an installed data model with no events: partial, populated: no](images/user-guide/98-readiness-empty-model-chip.png)

The screenshot was taken on 0.17.1 on the lab. The lab has no Splunk CIM add-on, so the model was a temporary empty model named `Authentication`, created for the screenshot and removed afterwards. In that run the stored state of that use case was `ready` at score 92, because the rest of its requirements were met and the model's partial status lowers the score without blocking it. Since 0.17.2 the same use case is `partially ready`; the score is not capped (D-097). The same model with events scores higher. The live test `LivePopulatedTest.test_populated_yes_no_unverified_and_an_empty_model_scores_lower` checks that on 10.6.2.5 standalone (30 Nov 2026).

- **Installed and populated** (`yes`): met, the text says it was installed and populated in the last 24 hours at discovery.
- **Installed and empty** (`no`): partial, with half credit. An empty model is what searches on it read as nothing, so it lowers the score. The use case cannot be **ready** while the model is empty (0.17.2, D-097), so its state is *partially ready* at most. It is still better than a model that is not installed at all, which is *not met*.
- **Unverified**: neutral. The requirement is met as before, and the text says that population was not verified, with the reason. It does not change the score.

**Stored results.** A new discovery records the new populated value for each model. A readiness result that was stored earlier keeps its old status and score until the use case is assessed again: use **Re-assess now** on the use case, or **Re-assess all** on the Readiness page.

**Most common unmet requirements** lists required requirements that were checked and not met, with the number of use cases affected (for example an add-on that 40 use cases need). It is a quick way to see which add-on or sourcetype would unlock the most content.

**List.** Filters: search, state, data (seen, partial, none, unverified, not applicable), domain, criticality, sort. Each row opens the use case.

![Readiness page (rendered)](images/ui/readiness.png)

**Readiness cards.** The card on a use case (**Requirements and data** tab) shows state, score, coverage, the evidence list and when it was evaluated.

![Readiness card of a Ready use case (rendered)](images/ui/usecase-requirements.png)

![Readiness card and requirements of a Not ready use case (rendered)](images/ui/usecase-requirements-notready.png)

**What changes the score.** A new discovery followed by a re-assessment, installing an add-on, ingesting data into a data model, parsing the SPL (which lifts not verified field requirements), adding a local mapping, and installing a macro (which the next assessment sees). **What never changes it:** selecting, bookmarking, deploying or enabling a use case; the review badges; and Data seen, which is reported separately.

**Sign-in of the scheduled owner.** Readiness reads the scheduled owner's roles from its user record. When that owner signs in through LDAP or SAML, the roles come from a group mapping, and the index-access finding says so: the grant belongs in the group mapping, not in the role. See [the sign-in task](#task-handle-a-blocked-enable).

**Common mistakes.** Treating Ready as proof. The page itself says a state is a judgement from the checks that could be made, not a guarantee that data is present.

Picture: rendered from the 0.22.0 page script with made-up data (see [how far this guide can be trusted](#verification-scope)). The empty-model chip above is from 0.17.1.

---

## Backlog
<a id="page-backlog"></a>

**What it answers.** What have I selected or deferred?

Lists the use cases you selected or deferred. Bookmarks are not listed. Selection is per user and is never overwritten by a content sync. The empty state says "Your backlog is empty. Open a use case from the catalogue and choose Select or Defer." The selection panel on a use case page offers **Select**, **Bookmark**, **Defer**, **Reject** and **Clear**.

![Backlog with selected and deferred use cases (rendered)](images/ui/backlog.png)

Picture: rendered from the 0.22.0 page script with made-up data (see [how far this guide can be trusted](#verification-scope)).

---

## Deployments
<a id="page-deployments"></a>

**What it answers.** Which use cases did this app deploy as saved searches, in what state, and has anything drifted?

**Pipeline counts.** Draft, Pending approval, Approved, Deployed (disabled), Enabled. **Needs attention:** Needs tuning, Waiting on data, Override expired, Failed, Drift or missing. Then a table with Use case, Workflow state, Saved search status, Runs (24 h), Revision (`latest 2, deployed 1`), Updated (UTC) with the actor, and Last error. Filters: workflow state (`draft`, `pending approval`, `approved`, `rejected`, `deployed`, `failed`, `retired`) and saved-search status (`enabled`, `disabled`, `missing`, `unmanaged`, `absent`). **Export deployed revisions** downloads the revisions.

![Deployments page with pipeline counts and the table (rendered)](images/ui/deployments.png)

**One deployment through its states.** The same use case in each state, as the deployment service of 0.22.0 produces it: [draft saved](images/ui/deploy-draft-saved.png), [pending approval](images/ui/deploy-pending-submitter.png), [approved](images/ui/deploy-approved.png), [deployed, disabled](images/ui/deploy-deployed-disabled.png) and [enabled](images/ui/deploy-enabled.png), and the [history](images/ui/usecase-history.png). The pictures are in [the task](#task-deploy-as-two-people).

**Workflow states.** draft, pending approval, approved, deployed, retired (also rejected and failed). A deployment is created disabled. The saved search status is separate: `disabled` or `enabled` after deployment, `absent` before deployment or after retirement.

**Drift.** I changed the cron schedule of the saved search in Splunk as an admin. After **Verify now** the card showed "Drift detected" with `cron_schedule expected */5 * * * *, observed */10 * * * *` and a drift badge on the plan. The background worker also checks drift (`verify_interval_minutes`, default 60).

![Drift detected on a deployed use case](images/user-guide/50-drift-detected.png)

**New revision and rollback.** **Start a new revision** edits the search or schedule. Deploying a new revision writes it disabled again. **Roll back** returns to an earlier revision and also writes disabled. Both are audited.

![Start a new revision](images/user-guide/51-new-revision-form.png)

![Revision 2 deployed](images/user-guide/52-deployed-revision-2.png)

![The roll back dialog](images/user-guide/53-rollback-dialog.png)

![After rollback](images/user-guide/54-rolled-back.png)

**Withdraw an approval.** Allowed for an approved revision that is not yet deployed. In my run the deployment went back to `pending approval` and the Approve action was offered again.

![Withdraw approval dialog](images/user-guide/62-withdraw-approval-dialog.png)

![After withdrawing the approval the deployment is pending approval again](images/user-guide/63-approval-withdrawn.png)

**Retire.** After retiring, the saved search status is `absent` and the history stays.

![The retire dialog](images/user-guide/64-retire-dialog.png)

![A retired deployment](images/user-guide/65-retired.png)

![Deployment history with actor and time](images/user-guide/66-deployment-history.png)

**Common mistakes.** Editing the saved search in Splunk instead of creating a revision. The next verify reports drift. Expecting **Enable** to happen on deploy: it never does.

Pictures: the table and the states are rendered from 0.22.0 (made-up data). The drift, revision, rollback, withdraw, retire and history screens are 0.11.0 on Splunk Enterprise 10.4.3, before the tabs; the wording on those buttons has not changed.

---

## Control tests
<a id="page-control-tests"></a>

**What it answers.** Does the deployed search fire on a known-bad sample?

A control test replays a fixture (sample events for one use case) into the index `ucm_controltest`, runs the deployed search over the fixture's time window, and compares the result with what the fixture expects. The card shows `passed` or `failed` with the reasons, the revision tested, the test index, the search window and who ran it.

Fixtures come from the Fenre sample files. Build one file with `python3 tools/ucm_cli.py build-control-fixtures --samples <fenre>/samples --output fixtures.json`. On Content Administration, Content sources: choose that file and **Import fixtures** (0.22.7, needs `ucm_manage_content`). Importing again replaces that provider's fixtures. The same POST is `POST /services/ucm/controltest/import`. The walkthrough on 0.11.0 had no button and used the REST path; that is closed.

![Control test result on the use case page](images/user-guide/47-control-test-result.png)

![Control test details card](images/user-guide/48-control-test-card.png)

In the walkthrough the control test for UC-1.1.8 returned `failed`: "positive run returned 0 rows, expected at least 5; field src: no value matched regex `^(10|172|192)\.`". The tested search window came from the fixture timestamps (April 2026), and the fixture hosts are synthetic. Treat a failed test as a question about the search or the fixture, not as proof the deployment is wrong. I report it as a finding.

Screens: 0.11.0 on Splunk Enterprise 10.4.3. The control test card is on the **Deploy** tab of the use case page since 0.22.0.

---

## Coverage
<a id="page-coverage"></a>

**What it answers.** Which techniques, regulations and controls do my use cases cover, and what is missing?

**Tabs (0.22.0).** *Techniques and gaps* (the ATT&CK matrix, the technique list and the mappings that need review), *Other frameworks* (regulations), *Control catalogues* and, when the run status switch is on, *Run status*. The address `?tab=catalogues` opens one; the page opens on the tab that fits the filter in the address.

**Top.** Choose a framework (MITRE ATT&CK Enterprise or ICS) and a domain. Counters: In catalogue, Data ready, Deployed, Enabled. A switch adds run status. **Graded coverage** colours each technique by how far the use cases mapped to it have progressed. **Export ATT&CK Navigator layer** downloads a layer file.

MITRE mappings come from the catalogue. A Sigma rule contributes the ATT&CK technique and sub-technique tags in its `tags` list.

![Coverage, Techniques and gaps tab (rendered)](images/ui/coverage-attack.png)

**Mapped, covered, gap.** *Mapped* means a use case is linked to the technique or control in the catalogue data. It says nothing about your data. *Covered* adds data ready, deployed or enabled. A *gap* is a technique or control with no mapped use case, or with mapped use cases that are not deployed. **Mappings that need review** lists mappings the app is unsure about.

**Other frameworks and regulations.** A table of regulations with how many use cases map to each.

![Other frameworks tab (rendered)](images/ui/coverage-frameworks.png)

**Control catalogues.** NIST Cybersecurity Framework, SP 800-53, SP 800-171 and CMMC 2.0 Level 2, each with an active version. Counters: Controls, With a mapped use case, Without any mapped use case, Data ready or better, Deployed or better and Enabled. **No mapped use case** filters the unmapped controls. Open a control family to see its controls with the best level of any use case mapped to each control.

The control catalogues show no assessment, score or plan of action. Those pages were retired in 0.14.0 (see below).

![Control catalogues tab (rendered)](images/ui/coverage-catalogues.png)

![One control family opened on 0.17.1](images/user-guide/100-coverage-control-family.png)

**What the app does not do.** It does not certify anything and it does not score a control against a standard. See [limits](#limits).

**Common mistakes.** Reading "covered" as "assessed". Coverage comes from deployed content. Only a person can say a control is met.

**Retired pages.** The assessment, CMMC score, plan of action (POA&M) and evidence snapshot pages were retired in 0.14.0 (D-086). The control catalogues, the mapping of use cases to controls and the ATT&CK matrix stay on **Coverage**. Records made earlier are kept; an administrator exports them as JSON with `tools/compliance_export.py` (operator guide, "What changed", 0.14.0). The screenshots of the retired pages are removed from this guide.

Picture: rendered from the 0.22.0 page script with made-up data (see [how far this guide can be trusted](#verification-scope)). The control family picture is from 0.17.1.

---

## Dashboards
<a id="page-dashboards"></a>

**What it answers.** Can I get a dashboard for a domain or for the searches deployed by the app?

**Domain dashboard** (`ucm_domain`): choose a domain (here Security) to see Active use cases, Data ready, Enabled searches, Readiness by state, Use cases by criticality, a "Ready but not deployed" table and the Deployments table. It reads the app's KV Store lookups.

![Domain dashboard for Security](images/user-guide/82-domain-dashboard.png)

**Generated dashboards** (`Dashboards` page). Choose a template (*Domain overview* or *Deployed searches*) and for the first, a domain. **Preview** shows the Simple XML that would be written. **Create or regenerate** writes the dashboard into the app, marked as generated. The list shows the name, view id (for example `ucm_gen_domain_overview_security`), template and who updated it last, with **Regenerate** and **Delete**. Creating or removing needs the deployment capability; without it the page offers **Preview** only, with a note (0.22.0). Delete asks "Delete dashboard? The generated view ... is deleted."

![The Generated dashboards page (rendered)](images/ui/dashboards.png)

![The generated Security overview dashboard, as Splunk shows it (0.11.0)](images/user-guide/85-generated-dashboard.png)

I created, regenerated and deleted both. The app's `local/data/ui/views` folder was empty afterwards.

Pictures: the page is rendered from 0.22.0 (made-up data); the two dashboards drawn by Splunk itself are 0.11.0 on Splunk Enterprise 10.4.3.

---

## Content Administration
<a id="page-content-administration"></a>

**What it answers.** Is the content current, and how do I update it?

**Tabs (0.22.0).** *Content sources* (the provider and platform cards, remote synchronisation, offline import, history), *Your own use cases*, *Catalogue summaries* (reindex) and, for `ucm_admin`, *Audit trail*. The address `?tab=audit` opens one. A user without `ucm_manage_content` sees the state of the catalogue and a note, and none of the buttons that change it; the tabs for writing and reindexing are not shown.

![Content Administration, Content sources tab (rendered)](images/ui/content-admin-sources.png)

![Audit trail tab, with Verify audit chain and the refused requests (rendered)](images/ui/content-admin-audit.png)

![Content Administration as a reader (rendered)](images/ui/content-admin-viewer.png)

**Provider card.** Titled with the chosen content source. Configured ref, Allowed refs, Remote sync (available), Last good version, commit and source, Schema version, Last success and last attempt, Selected categories. **Platform card.** Splunk version and capability checks: kvstore, remote content sync, offline import, manage content, run discovery, index/app/datamodel listing, adhoc search and a security content apps line. For a user without the right capability a row shows `unavailable` with the capability name.

**Catalogue summaries.** Says whether all summaries are current (version 8 since 0.17.1). **Reindex catalogue summaries** re-derives the searchable summaries and facets from stored records, without any download. The dialog says it takes about 5 seconds per 1,000 use cases and that selections, readiness and deployments are not changed. It needs the `ucm_content_manager` role. After 0.17.1 it is optional (see the [Content Catalogue](#page-catalogue) for the filters).

![Reindex confirmation (0.11.0)](images/user-guide/92-admin-reindex-confirm.png)

**Remote synchronization.** **Content source** chooses one of three sources. Each option shows its licence in brackets:

- **Fenre use cases (MIT)**: branch, tag or commit as version pin.
- **Splunk ESCU (security_content) (Apache-2.0)**: a release tag such as `v6.11.1`; empty means the latest release.
- **Sigma rules (SigmaHQ) (Detection Rule License 1.1)**: a Sigma release tag such as `r2026-07-01`; empty means the latest release. See [Sigma rules](#sigma-rules).

A box under the drop-down shows the source, licence and copyright holder, and the release note for the source. The card, categories and history follow the choice. A version pin field (optional) takes the form each source needs. **Check provider for categories** lists the upstream categories with Upstream use cases, Imported locally and Last sync. Tick categories and press **Synchronize selected categories**; the job is queued and the background worker starts it within about a minute. Selecting categories does not re-download records by itself.

The Sigma source is selected in the first picture above (the drop-down's option text can be cut short in a narrow window; the full text is the one in the list).

**Your own use cases (0.18.0, D-099; deploy from 0.22.5, D-113).** The *Your own use cases* tab lists the use cases you wrote and has a form to write one: **Title**, **Criticality**, **Domain**, the **Search (SPL)**, an optional description and tags. See [the task](#task-write-my-own-use-case). It needs the `ucm_manage_content` capability. A custom use case is assessed on the Readiness page, listed in the catalogue as provider *Custom*, and deployed from the use case page through the same draft, approve and enable steps as other content.

![Your own use cases tab: the list and the write form (rendered, 0.22.5)](images/ui/content-admin-custom.png)

**Offline import.** **Import bundle** takes a `ucm-content-bundle` built with `tools/ucm_cli.py build-bundle`. Every record is verified against its git blob hash, validated and normalized like a remote sync. See [the air-gapped task](#task-air-gapped).

**Control-test fixtures (0.22.7).** **Import fixtures** takes a `ucm-control-fixtures/1` file built with `tools/ucm_cli.py build-control-fixtures`. Needs `ucm_manage_content`. Importing again replaces that provider's fixtures. Then run a control test from a deployed use case. See [Control tests](#page-control-tests).

**History.** The *Synchronization and import history* table shows each job with Source, Status, Requested by, Version, Commit, Added, Updated, Re-normalized, Unchanged, Withdrawn, Invalid and Errors.

**Content audit trail** and **Verify audit chain** ([task](#task-verify-the-audit-trail)). **Refused requests** lists governance requests that were refused.

The Platform card also shows a line about Splunk Enterprise Security and ESCU presence. It is a read-only check. Enterprise Security 8.8.0 and ESCU 6.11.1 were checked on the search head cluster on 29 Nov 2026 ([cluster section](#search-head-cluster)); on a single instance, behaviour with Enterprise Security installed is unvalidated.

**Common mistakes.** Running a remote sync on a Splunk that cannot reach GitHub. See [troubleshooting](#troubleshooting).

Picture: Content sources and the reader view are rendered from the 0.22.0 page script with made-up data (see [how far this guide can be trusted](#verification-scope)). Your own use cases is from 0.22.5. The reindex confirmation is from 0.11.0.

---

## App Administration
<a id="page-app-administration"></a>

**Administration → App Administration** is where an administrator (`ucm_admin`) changes how SUNavigator behaves, without editing a file. Anyone else sees a message that the page needs `ucm_admin`.

- Settings are in groups: approvals and four-eyes, alert actions, search safety and audit, deployment defaults, content and imports, data discovery, readiness, validation, retention and jobs. Use the search box to find one, and **Changed from default only** to see what has been touched.
- Each row shows the value now, the shipped default and the allowed range. Change the value and press **Save**. **Reset to default** writes the shipped value back.
- Settings marked **governance** decide who may approve a deployment or what can leave Splunk. **Save** opens a box: say why (at least 10 characters) and type the setting's name, for example `deployment.allow_self_approval`. **Apply change** stays disabled until both are right. The change, who made it and why are written to the audit trail and listed under **Recent changes**.
- A change is used at once by the pages and by the background jobs on their next run (within a minute). No restart.
- If someone else changed the same setting after you opened the page, the save is refused; press **Refresh** and try again.
- While **Allow self-approval** is on, a yellow banner says so on this page, on Deployments and on a use case's deployment card.
- Not here, on purpose: the GitHub token, proxy and CA bundle, and where content comes from. They stay in `local/ucm.conf`.
![App Administration with the settings and the search box (rendered)](images/ui/app-admin.png)

- A user with only `ucm_admin` (no Splunk `admin`) can open the page and cannot save: `conf_write_denied`. An administrator whose Splunk account may write `local/ucm.conf` can save; the next read shows the value without a reload. Known limit (N-18).

## Documentation
<a id="page-documentation"></a>

**What it answers.** Where do I read how this works, without leaving Splunk?

**Documentation** (menu entry, `ucm_guide`; it was *User guide* in 0.21.x) shows the documents of the repository inside the app, without screenshots. They are the files in `docs/` as they were when the app was built, so they need neither GitHub nor a network connection. 0.22.0 shows seven: the **User guide**, the **Operator guide**, **Feature status**, **Security**, **Architecture**, **Roadmap** and the **Changelog**. 0.22.8 adds **Fenre findings** (F-01 to F-11, corrections, lint counts; nothing has been filed on Fenre).

- A **contents list** on the left, a **search box** over the chapter titles, and **Previous** and **Next** buttons.
- **Open in the app** links at the top of a chapter go to the pages it is about, for example the use case chapter links to the Content Catalogue.
- The address `ucm_guide?doc=operator-guide&c=<chapter>` opens a chapter directly; without `doc` the user guide opens. A link to a chapter of another document inside a document works too.
- Home lists the main chapters and the other documents (the **Documentation** section).
- **Images are not in the app.** A line says where the pictures are (the guide on GitHub), and nothing in the app needs them. This keeps the package small.
- It is the text of the release you have installed, not of the latest one on GitHub.

![Documentation: contents and the first chapter (rendered)](images/ui/documentation.png)

![A chapter with its Open in the app links (rendered)](images/ui/documentation-chapter.png)

![The operator guide in the same viewer (rendered)](images/ui/documentation-operator-guide.png)

The text is generated from the documents by `tools/build_guide.py` into `appserver/static/guide/`; a test fails when a generated file is out of date, and the package is built from the repository. An administrator who writes to `docs/` and does not rebuild sees the old text.

Picture: rendered from the 0.22.0 page script with made-up data.

---

## Sigma rules
<a id="sigma-rules"></a>

**What Sigma is.** Sigma is an open, vendor-neutral format for detection rules, written as YAML by its authors and published at [SigmaHQ/sigma](https://github.com/SigmaHQ/sigma). A rule names its log source (for example Windows process creation), a detection (the selections and the condition) and metadata: title, id, author, level and references. Sigma does not say how to search for the events in a particular SIEM. SUNavigator adds that step for Splunk.

**What SUNavigator does with a Sigma rule.**

- It reads a release pack that SigmaHQ attaches to a release. The pack is checked against the SHA-256 digest GitHub publishes before it is read. SigmaHQ advises alerting only from release packs, so the `master` branch is not offered.
- It translates the rule's detection to an SPL search in the app, for the log source's profile. The translation is deterministic: the same rule and release give the same search.
- It keeps the rule's author, id, licence and a link to the rule in the record, and appends an `eval` to each translated search, so every alert row carries the rule's title, id, author, licence (`DRL 1.1`) and link.
- It does not run the rule, and it does not change the saved-search description for Sigma.

**Packs.** The pack is set in `local/ucm.conf` under `[provider:sigma]`, key `pack`. The default is `core`. An administrator who wants another pack changes the key and reloads the configuration (see [settings](#settings)).

| Pack | Contents (as SUNavigator names them) |
|---|---|
| `core` (default) | Rules with status testing or stable and level high or critical |
| `core+` | Core, plus level medium |
| `core++` | Core+, plus status experimental |
| `all` | All rules of the release |
| `emerging_threats` | The emerging threats add-on |

**Which rules are translated.** The translator works from the public Sigma specification. What it cannot translate faithfully it refuses rather than guesses. The rule is still listed, with a reason and the flag `untranslated`, and it has no search:

- time windows (`timeframe`), aggregations and other pipe expressions (`aggregation`);
- correlation rules and other rule types the translator does not handle (`unsupported_rule_type`);
- the `expand` modifier and other unknown modifiers (`unknown_modifier`), and `wide` without `base64` (`unsupported_modifier`);
- a regular expression that does not compile, a bad CIDR, conflicting modifiers, and a field name or value that cannot be written safely;
- a translated search that would be longer than 60,000 characters, or a rule that expands past 4,000 conditions (`too_long`, `too_large`).

A rule whose log source has no profile is not refused. It is listed with the status `no_profile` and the message "No data profile for the log source ... yet; the rule is listed without a search".

**Log-source profiles.** A profile says where a log source lives in Splunk: the sourcetype, an event filter and the field names of the stock add-on. There are 27 profiles in 0.17.1: Sysmon (process creation, image load, network connection, process access, pipe, remote thread, file events, registry, DNS, driver load and more), Windows Security (including event 4688), PowerShell (4103 and 4104), Windows System, Application, Sysmon and Defender, Task Scheduler, AWS CloudTrail and Okta. The stock add-ons are Splunk Add-on for Sysmon, Splunk Add-on for Microsoft Windows (XML rendering), Splunk Add-on for Amazon Web Services and Splunk Add-on for Okta Identity Cloud. The profiles are defaults, not a statement about your environment: the operator's source mappings and the field profile show the difference. If a rule matches several profiles, the first is the primary search and the others become variants when their fields are present.

**Which rules have no profile (measured).** In the regression run recorded in [DECISIONS.md, D-088](DECISIONS.md) (Sigma's own test cases, Sigma `master` at `ddf1d4f`, run outside the repository), 450 cases for 447 rules gave 442 passes, 0 failures, 0 errors and **8 skipped because the log source has no profile**. The log sources named there are AppX deployment, BITS client, Windows Firewall, WMI activity and Mimikatz-named logs. The rules are still listed in the app, without a search.

**Attribution.** Every translated search, and each variant, ends with `| eval sigma_rule=..., sigma_rule_id=..., sigma_author=..., sigma_license="DRL 1.1", sigma_link=...`, with the strings escaped. An author longer than 1,000 characters makes the rule untranslated rather than unattributed. The import notices name the licence. Whether this satisfies the Detection Rule License 1.1 is open question 8 for counsel ([LEGAL_COMPLIANCE_ANALYSIS.md](LEGAL_COMPLIANCE_ANALYSIS.md), section 6). This guide does not give legal advice.

**Flags.** A Sigma rule can carry `experimental_upstream` (status experimental), `deprecated_upstream` (status deprecated or unsupported), `unbounded_index` (the search reads all indexes) and `untranslated`.

**Sigma and ESCU.** Sigma and ESCU are separate providers with separate keys (`sigma:UC-<rule id>`). Identical SPL from the two providers still links as a twin.

**Sigma and the Splunk add-ons.** On the Windows add-ons, every channel is indexed under the sourcetype `XmlWinEventLog` with the channel in `source`. The Sigma Windows profiles select by that `source`, as ESCU's macros do. Version 0.16.0 selected a per-channel sourcetype, which the stock add-ons do not create; 0.16.1 fixed that (D-089).

**Verification.** Unit tests use hand-written rules (`tests/unit/test_sigma_translate.py`, `test_sigma_package.py`, `test_sigma_release.py`). The live suite has `LiveRemoteSigmaTest`. The source drop-down for Sigma was taken on 0.17.1 on the standalone lab (screenshot above). A Sigma sync from GitHub has not been measured on a search head cluster.

---

## Task: find use cases that fit my data
<a id="task-find-use-cases-for-my-data"></a>

1. **Data Inventory > Run discovery.** Wait for success.
2. **Readiness > Re-assess all.**
3. **Content Catalogue:** use the *Availability* filter and the *Data maturity* filter, or sort by Criticality. Add a domain or MITRE ID to narrow.
4. Open a result and read **Requirements and readiness**. The unmet requirement hints say what to install or map.
5. For a shortlist, open **Home** and read *Recommended next*.

## Task: write my own use case
<a id="task-write-my-own-use-case"></a>

You need `ucm_manage_content` (content manager or admin). Data Inventory discovery should have run, otherwise the use case is saved but not assessed yet.

1. **Administration > Content Administration**, section **Your own use cases**.
2. Fill in **Title**, **Criticality**, **Domain** and the **Search (SPL)**. Description and tags are optional.
3. Press **Check the search**. Nothing is run and nothing is saved. You see the commands, indexes and sourcetypes the app read, warnings (no index, `index=*`, commands that write data), SPL lint findings, and one row per requirement it derived. An index you name in your own search is a *required* requirement here; for other providers it is only an example.
4. Adjust the requirements if you want: change a **Level**, choose **ignore (do not check)** for one that does not matter, or add one the search cannot show (an add-on, a product, a lookup) with **Add requirement**. Each change checks the search again. Your changes are kept when you edit the search later; the requirements read from the search are read again.
5. Press **Save use case**. The message names the use case id (`custom:UC-...`) and, when discovery exists, its readiness state and score. Without discovery it says "Not assessed yet: run environment discovery". Pressing the button again with nothing changed says "unchanged".
6. Open the use case from the list, or from **Readiness** with the Provider filter set to Custom. **Edit** loads it back into the form; **Retire** removes it from the catalogue and the Readiness page (it can be saved again).
7. On the use case page, open the **Deploy** tab. Save a draft, submit it, have a second person approve it, deploy it disabled, then enable it — the same steps as for Fenre, ESCU or Sigma ([task](#task-deploy-as-two-people)). You need `ucm_run_discovery` or `ucm_deploy` to draft, and `ucm_deploy` for the later steps.

![Deploy tab of a use case written in the app: Save draft is offered (rendered, 0.22.5)](images/ui/usecase-deploy-custom.png)

You can also import many at once as a bundle with provider `custom` (same format as the other bundles; it never retires the use cases it does not list).

**Common mistakes.** Expecting **Check the search** to run the search; it reads it. Use the use case page's validation for that. Writing `index=*`: the preview warns about it and the app cannot read an index name from it, so add the index you need as a requirement.

## Task: understand why a use case is not ready
<a id="task-understand-why-a-use-case-is-not-ready"></a>

1. Open the use case and read the Requirements and readiness section.
2. Open the **Not Met** group. Each row names the requirement, level (required, recommended, informational), source (provider structured or derived SPL), confidence and evidence. Example: "No installed app matches this add-on by name, label or Splunk id." with the hint "Install this add-on from Splunkbase, or map the requirement to the add-on you use."
3. Open **Partially ready** requirements. A data model that is installed but empty is one of them, shown with the **populated: no** chip. Check that the sources feeding that model send data and that their add-ons tag events for it.
4. Open **Not Verified**. These cost nothing in the score; click **Parse and sample fields** to check fields.
5. If a requirement is a macro the instance lacks, use [Add macro](#task-add-a-missing-macro), or create it in Splunk.
6. If you use a different add-on, add a **local mapping** in the Inventory and **Re-assess now**.

![Requirements and readiness with grouped requirement results](images/user-guide/10-usecase-requirements.png)

## Task: add a missing macro
<a id="task-add-a-missing-macro"></a>

Needs `ucm_admin`, and `[macros] create_enabled` must be true (the default).

1. Open the use case. Under **Missing macros**, click **Add macro** beside the macro.
2. Fill in the definition: the SPL the macro stands for, for example `index=wineventlog sourcetype=XmlWinEventLog`. If the provider gave a reference definition, it is filled in; replace any index or sourcetype with the ones your data uses. Fill in argument names if the macro has arguments.
3. Choose the sharing. The box starts at **All apps** (global, the default). **All apps** puts the macro in every app, and readiness reads it as met. **SUNavigator only** keeps it in SUNavigator's app, and readiness reads it as partial, because a search in another app cannot see it. Choose **SUNavigator only** unless other apps must use the same macro. Preview shows the choice before anything is written.
4. Click **Preview macro**. Read the stanza, the target app, the owner, the permissions, any existing macro with the same name (which refuses the request) and the SPL checks.
5. Tick the review box, then click **Create macro**. Nothing is written before this step.
6. Run discovery again so readiness sees the macro.

To remove a macro that SUNavigator created: **Remove macro**, then **Confirm removal**. It is refused when the definition or the arguments have changed since creation. A macro that another app defines is never touched.

![The Add macro preview on the use case page, with nothing created](images/user-guide/97-usecase-add-macro-preview.png)

Screen: 0.17.1, preview only (screenshot 97).

## Task: run a Sigma sync
<a id="task-run-a-sigma-sync"></a>

Needs `ucm_content_manager`. The sync reaches `api.github.com`, `github.com` and `release-assets.githubusercontent.com` from the Splunk instance that runs the background worker. Without that access use [the offline import](#task-air-gapped).

1. Open **Administration**. Under **Remote synchronization**, choose **Sigma rules (SigmaHQ)** in **Content source**. The box shows the Detection Rule License 1.1 and the release note.
2. Optionally enter a version pin: a Sigma release tag such as `r2026-07-01`. Leave it empty for the latest release. Any other value is refused: *ref must be a Sigma release tag such as r2026-07-01*.
3. Click **Check provider for categories**. The page lists the categories of the release pack with their upstream counts and what is already imported. The pack is the one set in `[provider:sigma] pack` (default `core`).
4. Tick the categories to import and click **Synchronize selected categories**. The job is queued and appears in the history.
5. When the job succeeds, read the counts: Added, Updated, Unchanged and Invalid. A rule that cannot be translated is not invalid; it is added with the `untranslated` flag or as `no_profile`.
6. Open a Sigma use case and read its SPL and **Other provider fields**.

Changing the pack later: set `pack` under `[provider:sigma]` in `local/ucm.conf` and reload, then run the sync again. Rules that are no longer in the pack are withdrawn by a sync that covers their category.

## Task: deploy as a team of one
<a id="task-deploy-as-a-team-of-one"></a>

By default a second person must approve (`require_approval = true`, `allow_self_approval = false`). With one person you have three choices; the refusal was verified on 0.11.0 and the changed settings were not.

- Use two accounts with the `ucm_deployment_operator` role (what the walkthrough did).
- Turn on **Allow self-approval** in **Administration → App Administration** ([chapter](#page-app-administration)); it asks for a reason and shows a banner while it is on. Or set `allow_self_approval = true` in `local/ucm.conf`. *Not verified on this Splunk.*
- Set `require_approval = false`. *Not verified on this Splunk.*

## Task: deploy as two people
<a id="task-deploy-as-two-people"></a>

Roles: operator A (`sunguide_operator`) and operator B (`sunguide_operator2`), both `ucm_deployment_operator`. The scheduled owner (`sunguide_scheduler`, role `ucm_scheduler`) is configured in `local/ucm.conf` as `[deployment] scheduled_owner`. See [the access gap task](#task-handle-a-blocked-enable) for why the scheduler account matters.

1. **A:** open the use case, go to the **Deploy** tab, and click **Select**.

   ![Deploy tab with the empty draft form (rendered)](images/ui/usecase-deploy.png)

2. **A:** fill in cron (for example `*/5 * * * *`), earliest and latest (`-15m@m`, `@m`), schedule window, alert actions and severity. Click **Save draft**. The saved draft shows the parser result and the plan: "Revision 1: primary SPL, cron ..., alert, severity high, results > 0. Parsed by Splunk."

   ![Draft saved (rendered)](images/ui/deploy-draft-saved.png)

3. **A:** click **Submit for approval**. The state becomes `pending approval`.

   ![Pending approval, as the submitter (rendered)](images/ui/deploy-pending-submitter.png)

4. **A** cannot approve. The *Actions not available to you right now* list says: "Needs the ucm_deploy capability and a person other than the one who submitted it (self-approval is off)."

   The picture above shows it: the actions list names the reason.

5. **B:** open the same use case.

   ![A second operator sees the pending deployment and can approve (rendered)](images/ui/deploy-pending-approver.png)

6. **B:** click **Approve**, give a reason in the dialog and confirm.

   ![The approve dialog (rendered)](images/ui/deploy-approve-dialog.png)

   ![Approved (rendered)](images/ui/deploy-approved.png)

7. Click **Deploy (disabled)**. The saved search `SUN - 1.1.8 - SSH Brute-Force Detection` appears, owned by `sunguide_scheduler`, disabled.

   ![Deployed, disabled (rendered)](images/ui/deploy-deployed-disabled.png)

8. In Splunk, **Settings > Searches, reports, and alerts**, set Owner to *All* to see it. The page only lists your own searches by default.

   ![The disabled saved search in Splunk Settings](images/user-guide/40-splunk-settings-searches.png)

9. Click **Enable**.

   ![The enable dialog (0.11.0)](images/user-guide/41-enable-dialog.png)

   ![Enabled, with the history (rendered)](images/ui/deploy-enabled.png)

10. Push matching events (the generator's `burst` mode sends 30 failed SSH logins). When the search fires, it appears in **Activity > Triggered Alerts** and the app shows run status.

    ![Triggered Alerts](images/user-guide/43-triggered-alerts.png)

    ![Triggered Alerts list entry](images/user-guide/45-triggered-alerts-list.png)

Alert actions: email and webhook were not exercised because the walkthrough Splunk had no SMTP server or webhook target. *Not verified on this Splunk.* The default alert mode was used.

Pictures: the ones marked *rendered* are from 0.22.0 with made-up data and the real deployment service run in memory (the state names and allowed actions are the app's; the saved search is a stand-in, not one in Splunk). The Splunk Settings, enable dialog and Triggered Alerts pictures are 0.11.0 on Splunk Enterprise 10.4.3.

---

## Task: handle a blocked enable
<a id="task-handle-a-blocked-enable"></a>

Two things can stop an enable: readiness `blocked` (setting `block_enable_states`, default `blocked`) and an *access gap*, where the scheduler account cannot read an index the search uses. The use case page says "Enabling is blocked while readiness is …" only when that use case's readiness state is in `block_enable_states` (0.22.6, #38).

In the walkthrough I produced an access gap on purpose: I gave `sunguide_scheduler` an extra role that disallows the index `os`, then restored it. I did not reproduce a *blocked readiness* gate because no use case was blocked there. *Not verified on this Splunk:* the blocked-readiness gate itself.

1. When submitting, the app warns: "The scheduler account cannot see this search's data. `sunguide_scheduler` cannot search `os` (os: disallowed by 'os'; roles: ...). Grant the index to the role or the search will run blind. You can submit it, but the approver will be told, and enabling will need an override reason. Consider fixing the account's index access first." Choose **Submit anyway** or fix the role.

   ![Access gap warning on submit](images/user-guide/55-access-gap-dialog.png)

2. The approver sees the same note.

   ![Approval with an access gap](images/user-guide/56-approve-with-access-gap.png)

3. **Enable** opens *Override the enable gate*. Enter a reason of at least 10 characters. The override is audited and expires after 14 days; you are reminded then.

   ![Override the enable gate](images/user-guide/57-enable-override-dialog.png)

4. With `override_second_person = true` (the default), the override becomes an enable request that a second person must confirm within 24 hours.

   ![Enable request pending](images/user-guide/58-enable-request-pending.png)

   ![The second person sees the request](images/user-guide/59-enable-confirm-by-second-person.png)

   ![Confirm dialog](images/user-guide/60-enable-confirm-dialog.png)

5. After confirmation the search is enabled with the override recorded.

   ![Enabled with an override](images/user-guide/61-enabled-with-override.png)

The better fix is to grant the index to the scheduler role. A role limited to `os` that the app does not know about still returns "success" with no events.

**If the scheduled owner signs in through LDAP or SAML (0.17.0, D-094).** The owner then has no role of its own: its roles come from a group mapping (Splunk's role map or the directory group). The index-access finding says so, and the fix is in the mapping, not in the role. Checked on 30 Nov 2026 on a standalone 10.6.2.5 lab with OpenLDAP 2.6.10 and Keycloak 26.1.0 as the identity provider; the runbook, the checks and what is not verified (search head clusters, signed requests, HTTPS, other identity providers) are in [AUTH_VERIFICATION.md](AUTH_VERIFICATION.md). The reader was not run against a live SAML owner.

## Task: tune a noisy search
<a id="task-tune-a-noisy-search"></a>

1. Open the deployed use case. In *Outcome after deployment* choose **Needs tuning** (it runs but results nobody can act on) or **Waiting on data** (deployed but the data it needs is not there).
2. Enter a note of at least 5 characters and click **Save outcome**. The Deployments page counts it under *Needs attention*.
3. Change the threshold through **Start a new revision**, then approve and deploy again.

![Recording the outcome Needs tuning](images/user-guide/49-outcome-needs-tuning.png)

Without a note the app says: "an outcome needs a note saying why (at least 5 characters)".

![Saving an outcome without a note is refused](images/user-guide/95-error-outcome-needs-note.png)

## Task: prove a search works with a control test
<a id="task-control-test"></a>

1. A content manager imports fixtures ([Control tests](#page-control-tests)).
2. Open the deployed use case and click **Run control test**.
3. Read the result card: it lists each expectation that did not hold.

![Control test result](images/user-guide/47-control-test-result.png)

## Task: see what MITRE techniques I cover
<a id="task-see-mitre-coverage"></a>

1. Open **Coverage**, pick **MITRE ATT&CK Enterprise**.
2. Use the domain selector and the counters to compare *In catalogue*, *Data ready*, *Deployed* and *Enabled*.
3. Use **Coverage gaps** for techniques without any mapped use case, and **Mappings that need review**.
4. **Export ATT&CK Navigator layer** writes a file you can open in the MITRE Navigator. *Not verified on this Splunk:* opening the file in Navigator.

![MITRE matrix](images/user-guide/69-coverage-mitre-matrix.png)

![Coverage gaps](images/user-guide/70-coverage-gaps.png)

## Task: give a colleague read-only access
<a id="task-give-read-only-access"></a>

1. In Splunk, **Settings > Users > New user**. Assign the role `ucm_viewer` only.
2. They sign in and open SUNavigator.
3. The menu is the same as everyone's. Since 0.22.0 the pages leave out the buttons that role cannot use and say which capability is missing; the server refuses the action anyway (see [roles](#roles-and-permissions)).

   ![Use case, Deploy tab, as a reader (rendered)](images/ui/usecase-deploy-viewer.png)

   ![Data Inventory as a reader (rendered)](images/ui/inventory-viewer.png)

Note that `ucm_viewer` inherits the Splunk `user` role, so it can run searches in Splunk itself.

## Task: verify the audit trail
<a id="task-verify-the-audit-trail"></a>

1. **Administration** as a content manager or admin. Scroll to *Content audit trail*.
2. Click **Verify audit chain**. The message in the walkthrough was "The audit chain is intact. 76 of 76 rows are chained. Head ... Record it outside Splunk to also detect removal of the newest rows." Each row carries a hash of itself and of the row before it, so editing a row or removing one from the middle is detected. Removing the newest rows is not detected unless you recorded the head hash.
3. *Refused requests* lists governance requests that were refused, with user, route, object, code and message. Repeats are written once per window (`[audit] refusal_window_seconds = 300`) and each user has an hourly limit.

![Audit trail, chain verification and refused requests](images/user-guide/93-admin-audit-chain-verified.png)

## Task: move a catalogue into an air-gapped Splunk
<a id="task-air-gapped"></a>

On a connected machine run `python3 tools/ucm_cli.py build-bundle ...` to produce a `ucm-content-bundle` file. On the air-gapped Splunk, **Administration > Import bundle**, choose the file. Maximum size is `[import] max_bundle_mb` (default 50). *Not verified on this Splunk:* a successful import of a real bundle. The walkthrough verified only the refusals: a 51 MB body returned `bundle exceeds size limit` and a non-JSON body returned `bundle is not valid UTF-8 JSON`.

---

## Roles and permissions
<a id="roles-and-permissions"></a>

The 0.11.0 walkthrough signed in as one user per role, read each page, and called seven API routes from each session. The routes test a capability without changing data: they return 403 when the capability is missing and 400 (missing id or body) when it is present. The table is the 0.11.0 result, with the macro rule added in 0.17.0.

| Ability | viewer | analyst | content manager | operator | scheduler | admin |
|---|---|---|---|---|---|---|
| See every page and the catalogue | yes | yes | yes | yes | yes | yes |
| Bookmark, select, defer | yes | yes | yes | yes | yes | yes |
| Run discovery, validate SPL, preview, start a draft | no | yes | yes | yes | no | yes |
| Fetch the provider manifest, sync, import, reindex | no | no | yes | no | no | yes |
| Enable, approve, deploy (`ucm_deploy`) | no | no | no | yes | no | yes |
| Verify the audit chain | no | no | yes | no | no | yes |
| Add or remove a macro (0.17.0) | no | no | no | no | no | yes |

Notes from the walkthrough:

- The menu is identical for all roles: Home, Content, Data, Deployments, Insights, Administration and Documentation. A viewer sees no limited menu.
- **Buttons (0.22.0, D-105).** Until 0.21.1 the pages showed every button to every role, and a viewer who clicked **Check provider for categories** got the page text "The provider could not be reached." (#34), with a 403 `missing capability ucm_manage_content` underneath. Since 0.22.0 the page asks `GET ucm/me` and leaves out the buttons the role cannot use, with a one-line note. Since 0.22.6 a 403 on that button is "You cannot check the provider." This is a courtesy and not a control: the server still checks the capability on every request, and a direct call still gets the 403. `GET ucm/me` was checked live on 10.6.2.5 (0.22.5). If `GET ucm/me` fails, every button is shown, as before.
- Refusal message format: `missing capability ucm_manage_content`; for drafts `missing capability ucm_deploy or ucm_run_discovery`; for the audit chain `missing capability ucm_manage_content or ucm_admin` (0.22.6, #35).
- The analyst can start a draft but cannot enable, approve or deploy.
- `ucm_scheduler` has only Splunk search and schedule capabilities and no app capabilities.
- The Dashboards page offered **Preview** and **Create or regenerate** to every role until 0.21.1. Creating needs the deployment capability; since 0.22.0 other roles get **Preview** only. Creating dashboards was done as an operator only; the refusal for other roles is *Not verified on this Splunk*.
- The macro routes (preview, create, remove) require `ucm_admin` or `admin`. The system session reads every user's macros for the conflict check; the caller's own session makes the Splunk write.

![A viewer clicks Check provider: the page says the provider could not be reached](images/user-guide/94-viewer-refused-check-provider.png)

---

## Settings an administrator may change
<a id="settings"></a>

Most settings can be changed in **App Administration** ([chapter](#page-app-administration)); the page writes `local/ucm.conf` for you. Settings live in `local/ucm.conf` in the app (never edit `default`). The full list is in `README/ucm.conf.spec`. After changing `local/ucm.conf`, reload with `POST /services/configs/conf-ucm/_reload` or restart Splunk.

| Setting | Default | What it does | Seen |
|---|---|---|---|
| `[deployment] scheduled_owner` | empty | The account that owns deployed saved searches. Without it Overview says "No scheduled owner is configured" | Set to `sunguide_scheduler`. After editing the file by hand the app kept the old answer until the `_reload` endpoint; no restart was needed (0.11.0) |
| `[deployment] allow_self_approval` | false | Lets the submitter approve | Default behaviour seen (refused). Changing it: not verified |
| `[deployment] override_second_person` | true | An override needs a second person | Default behaviour seen |
| `[deployment] override_days` | 14 | Override lifetime | Dialog says 14 days |
| `[deployment] block_enable_states` | blocked | Readiness states that block enabling | Not changed; not verified |
| `[discovery] populated_check` | true | Checks whether installed data models have events. `false` makes every model `unverified` | `LivePopulatedTest` covers yes, no and unverified on 10.6.2.5 (30 Nov 2026). Its switched-off case writes a local setting and runs only with `UCM_LIVE_CONF_WRITE=1` |
| `[discovery] populated_max_models`, `populated_timeout_seconds` | 30, 30 | Cap and time limit of the populated check | Defaults |
| `[macros] create_enabled` | true | Lets a `ucm_admin` add a missing macro from SUNavigator. `false` disables the buttons and the route | Refusal tested in unit tests (`tests/unit/test_macros.py`); not in the live suite |
| `[provider:sigma] pack` | core | The Sigma release pack to read: `core`, `core+`, `core++`, `all` or `emerging_threats` | Default; other packs not measured on the lab |
| `[provider:sigma] remote_sync_enabled` | true | Allows a Sigma sync from the Administration page | Default |
| `[audit] refusals`, `refusal_window_seconds` | true, 300 | Writes refused requests to the audit trail | Seen in the Refused requests table (0.11.0) |
| `[interactive_search] enabled` | true | Offers **Run search** on use case pages | Seen enabled; disabling not verified |
| `[import] max_bundle_mb` | 50 | Largest offline bundle | The limit message quoted the 52428800 bytes |
| `[controltest] index` | `ucm_controltest` | Index for control test fixtures | Seen (0.11.0) |

---

## Search head cluster
<a id="search-head-cluster"></a>

This section records what was validated on a search head cluster and when. It does not describe a cluster you have now.

**What was validated (29 Nov 2026, SUNavigator 0.16.1, Splunk Enterprise 10.6.2.5).** The lab had three search head cluster members with a deployer, a three-peer indexer cluster (replication factor 3, search factor 2), Enterprise Security 8.8.0, ESCU 6.11.1 and the Windows, Sysmon, AWS and Okta add-ons. That lab ran on AWS and has been decommissioned. The validation found and fixed five defects (D-089):

- discovery lists indexes that exist only on the peers;
- deployment health ignores the captain's delegation lines;
- Sigma Windows searches use the add-on's sourcetype and source;
- the Sigma source panel shows its own description;
- a control test message names a missing test index on the search heads.

Also checked: KV data written through one member read back identically on the others; a sync queued through one member ran once, on the captain; after `splunk transfer shcluster-captain` the new captain ran the worker and no job ran twice; a rolling restart completed and the app came back on every member; a scheduled run ran on one member as `ucm_scheduler` with status `success`; the Content source drop-down on a non-captain member; and the Enterprise Security 8.8 content-management link for ESCU use cases.

**Install.** The package goes on the deployer under `etc/shcluster/apps/sunavigator` (no `local/` folder) and is pushed with `splunk apply shcluster-bundle`. A push that adds a `conf_replication_include` for `ucm.conf` does not activate it until a restart, and the operator guide says to restart after the first install (§3.7). After a restart the KV Store took about eight minutes to report `ready`; the app showed it as unavailable and recovered without action.

**Not validated on a cluster:**

- Add macro. Macro replication and the ACL on the other members were not checked (D-092).
- The SPL guard. It was not run on a cluster in 0.17.0 (D-091).
- 0.17.1 array-field filters. The element measurements were made on a standalone instance (D-095).
- The populated check and the empty-model finding (D-093, cap D-097).
- LDAP and SAML sign-in. Role mapping and the authentication settings were set on one standalone instance; whether an IdP certificate replicates to the other members was not tested (D-094).

---

## Troubleshooting
<a id="troubleshooting"></a>

| Symptom | Cause | Fix | Exact message |
|---|---|---|---|
| Overview says no scheduled owner after you set it | The app cached the old config | `POST /services/configs/conf-ucm/_reload` or restart | "No scheduled owner is configured" |
| A viewer clicks **Check provider for categories** and sees a permission error | The request was refused for lack of permission | Use a content manager account | Page: "You cannot check the provider." API: `missing capability ucm_manage_content` |
| Sync with a bad ref | The ref is not in `allowed_refs` (Fenre, ESCU) | Use an allowed ref or add it to `allowed_refs` | `ref is not in allowed_refs` |
| Sigma sync with a bad pin | The pin is not a Sigma release tag | Use a tag such as `r2026-07-01`, or leave it empty | "ref must be a Sigma release tag such as r2026-07-01" |
| Sigma sync with an unknown pack | `[provider:sigma] pack` is not one of the five packs | Correct the key and reload | "unknown Sigma pack" |
| Sync cannot reach GitHub | No outbound access to the three GitHub hosts from the worker | Allow the hosts, or use the offline bundle | "The provider could not be reached." Previously imported content remains available |
| A Sigma rule shows `untranslated` | A refused construct (timeframe, aggregation, correlation, `expand`, bad regex, and others) | Read the translation reason on the use case page; do not expect a search | The reason code, for example `timeframe` |
| A Sigma rule has no search | Its log source has no profile | Use a rule for a supported log source, or write the search yourself | "No data profile for the log source ... yet; the rule is listed without a search." |
| Sync with a ref containing odd characters | Refs may use letters, digits and `. _ / -` only | Correct the ref | `invalid ref` |
| Import is too large | Larger than `max_bundle_mb` | Raise the limit or split the bundle | `bundle exceeds size limit` (limit_bytes 52428800) |
| Import is not a bundle | The file is not valid UTF-8 JSON | Build it with `build-bundle` | `bundle is not valid UTF-8 JSON` |
| Parse refused by the guard | The expanded search would write, send or run an unlisted command, or macros cannot be expanded | Remove the command, or check the macro that hides it | "not sent to Splunk's parser: ..." with the commands listed. Nothing was sent |
| Add macro refused: switched off | `[macros] create_enabled = false` | Create the macro in Splunk, or enable creation | "creating macros is switched off ([macros] create_enabled in ucm.conf)" |
| Add macro refused: conflict | A macro of that name exists in another app | Use the existing macro. SUNavigator never overwrites a macro | "Existing: <name> in <app>" in the preview |
| Save outcome refused | Note shorter than 5 characters | Write a reason | "an outcome needs a note saying why (at least 5 characters)" |
| Approve refused | You submitted it | Ask another operator | "Needs the ucm_deploy capability and a person other than the one who submitted it (self-approval is off)." |
| Enable refused because the scheduler cannot read the index | Access gap | Grant the index to the scheduler role, or enter an override | "The scheduler account cannot see this search's data" |
| Deployed search runs but never fires | Scheduler account has no access, or the data is missing | Check Overview's scheduler card and the Inventory | Run status shows no events |
| Requirement shows *populated: no* | The model is installed and has no events in the last 24 hours | Check the feeding sources and the add-ons' tags | "Data model definition is installed but holds no events" |
| Requirement shows *populated: unverified* | The check did not run or did not finish | Run discovery again; check `[discovery]` limits | "populated: unverified" with its reason |
| Catalogue says *Reindex needed* after an upgrade | Summaries from before version 8 | Let the first worker run finish; if the box stays, run **Reindex catalogue summaries** | "Reindex needed to enable the wave, data maturity, analytic story and data source filters" |
| Synthetic Windows events not found by use cases | Splunk renamed the sourcetype `WinEventLog:Security` to `WinEventLog` | Use another source name for test data | - |
| KV Store not ready | The app cannot read its collections; after a restart it can take minutes | Check `splunk show kvstore-status` as an admin. *Not verified on this Splunk:* the exact message of an outage | "KV Store is initializing" (HTTP 503) for a short time after a restart |
| Platform card shows kvstore as not readable by this role | The caller cannot read `kvstore/status` (401/403) | Check as an admin | "not readable by this role" |
| Search with a side-effect command | Use case SPL has `outputlookup`, `collect`, `delete` etc. | The preview and the run panel refuse | *Not verified on this Splunk*: no shipped use case in the imported categories triggers it |

---

## Limits
<a id="limits"></a>

Known small defects are filed as issues. The status of each is in [ISSUES_PENDING.md](ISSUES_PENDING.md). Fenre findings are in Documentation since 0.22.8 (#20). Adapted `source=` control tests, CIM field lists and extra L001 lint names are 0.22.9 (#21, #31, #29 closed). Fixture import is on Content Administration since 0.22.7 (#40 closed). #34, #35, #37, #38 and #39 closed in 0.22.6. Buttons a role cannot use are left out since 0.22.0 (#36, closed). #43 and #45 were fixed in 0.11.1. The full feature list is in [FEATURE_STATUS.md](FEATURE_STATUS.md) and the roadmap in [ROADMAP.md](ROADMAP.md).

- No Enterprise Security output mode. The Platform card says behaviour with ES installed is unvalidated. ES 8.8.0 was checked on the decommissioned cluster only (29 Nov 2026).
- Not validated on Splunk Cloud. Not validated on a search head cluster for 0.17.x (see [the cluster section](#search-head-cluster)).
- Splunk 10.2.9 and other Splunk versions were not measured for the 0.17.1 array-field filters.
- Not a CMMC status tool and not a certification tool. The assessment, CMMC score, POA&M and snapshot features were retired in 0.14.0.
- Searches are advice, not proof. Readiness says what could be checked. A deployed search can run and return nothing.
- Inventory is not per user: discovery runs under the app's system session.
- Sigma translation is a translation, not a review. Translated searches depend on the stock add-on field names of the profile; the regression run in D-088 skipped 8 cases for lack of a profile. Whether the attribution satisfies the Detection Rule License is open for counsel.
- Tagging of CIM data models is not checked. Field names from the live definition are listed from 0.22.9 (#31 closed); names the SPL uses that the model does not define are shown and stay met.
- Add macro is limited to a missing macro that a use case requires; it creates a macro only in SUNavigator's own app. It was not run on a search head cluster.
- Email and webhook alert actions, SP 800-171 Rev. 3 objective results, a Blocked use case, a real bundle import and a KV Store outage were not verified.
- The walkthrough ran once, for categories 1 and 9. Other categories were not imported for the walkthrough.

---

## Appendix: sample data generator and demo walkthrough
<a id="appendix-demo-walkthrough"></a>

**Written for 0.11.0 and not re-run on 0.17.1.** The steps reproduce the 0.11.0 screenshots on a test Splunk, not a production one. The generator and the users are unchanged; the screens may differ in 0.17.1.

1. Install the app and load content (categories 1 and 9).
2. Create indexes `os`, `sun_demo` and `ucm_controltest`.
3. Create users `sunguide_viewer`, `sunguide_analyst`, `sunguide_content`, `sunguide_operator`, `sunguide_operator2`, `sunguide_scheduler`, `sunguide_admin` with the roles in the [roles table](#what-sunavigator-is). Give each a random password and keep the passwords out of git.
4. Set `[deployment] scheduled_owner = sunguide_scheduler` in `local/ucm.conf`, then reload.
5. Generate data with [`docs/user-guide-assets/sun_demo_generator.py`](user-guide-assets/sun_demo_generator.py): `base` writes linux_secure, cpu, vmstat, a stale df source, Windows security events (source `demo:winsec`), auditd and syslog; `burst` sends 30 failed SSH logins from the documentation address 203.0.113.50.
6. Run discovery and re-assess all.
7. Follow the deploy task with UC-1.1.8 (SSH brute force) and UC-1.1.9 (denied sudo).

Cleanup on the test Splunk, when you are done:

- Delete the users `sunguide_*` and the temporary roles you created (Settings, Users and Settings, Roles).
- Disable and delete the saved searches named `SUN - ...` that the walkthrough deployed (retire them in the app first).
- Delete the indexes `sun_demo` and `ucm_controltest`, and the index `os` if you created it only for this walkthrough. Deleting an index deletes its data.
- Remove the line `scheduled_owner` from `local/ucm.conf` and reload.

Screens and steps: 0.11.0 on Splunk Enterprise 10.4.3.
