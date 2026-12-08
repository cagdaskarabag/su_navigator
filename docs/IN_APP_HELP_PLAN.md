# In-app help plan

Status: field help panels are plan only, not built. Since 0.21.0 and 0.22.0 the documents themselves are inside the app (Documentation page, D-103, D-106). The roadmap builds it only if beta feedback shows people get lost ([ROADMAP.md](ROADMAP.md)).

Source: the walkthrough in [USER_GUIDE.md](USER_GUIDE.md) (0.11.0 on Splunk Enterprise 10.4.3, taken 25 Nov 2026; 89 screenshots in `docs/images/user-guide/`, described in `docs/images/user-guide/manifest.json`). The screenshots show the 0.11.0 layout where the USER_GUIDE says so; the pages changed in later releases (for example the retired compliance pages, D-086) are not in them.

## Where help should sit

| Page | What a first-time user needs on the page | Guide section |
| --- | --- | --- |
| Home | The path: find use cases, check readiness, deploy | Ten-minute quick start, Home |
| Overview | What the cards mean; why "No scheduled owner is configured" blocks deployment | Overview |
| Content Catalogue | What a category and a record are; what the readiness chips mean; how filters combine | Content Catalogue |
| Use case page | Readiness verdicts and reasons; what Enable does and why it can be blocked; what Run search does (120 s limit) | Use case page, Task: handle a blocked enable |
| Data Inventory | What discovery reads and writes; what a local mapping is; Delete asks first (0.22.6, #39) | Data Inventory |
| Readiness, Backlog | How a verdict is built; what the backlog orders | Readiness, Backlog |
| Deployments | Disabled by default; retire and rollback; the scheduled owner | Deployments, Task: deploy as two people |
| Control tests | What a fixture is; import is **Import fixtures** on Content Administration (0.22.7, #40 closed) | Control tests |
| Coverage | MITRE coverage and its limits | Coverage |
| Dashboards | Create versus regenerate | Dashboards |
| Content Administration | Roles each action needs; provider check; reindex; audit verify; kvstore 401/403 is "not readable by this role" (0.22.6, #37); **Import fixtures** (0.22.7, #40) | Content Administration, Roles and permissions |

## Terms to explain on first use

Readiness (Ready, Partially ready, Blocked, Unknown), local mapping, source category, normalizer, provider, control test, fixture, scheduled owner, deployment revision, retire, rollback, audit chain.

## Form

One "How to use this page" panel per page, closed by default, remembered per user, with a link to the matching section of the guide on GitHub. No new dependencies, no new endpoints. Screenshots stay in the repository and are not bundled in the app package.

## Not in scope

Changing behaviour. The walkthrough defects #34, #35, #37, #38 and #39 closed in 0.22.6; #40 (fixture import) closed in 0.22.7. Help panels are still not built.
