"""One entry per picture. See tools/render_screenshots.py.

name: file name; view: dashboard view; query: address query string; role: who is signed in (mock_api.ROLES);
shows: caption for the manifest; guide: guide section the picture belongs to; clip: CSS selector to crop to.
"""

UC = "?id=fenre_UC-22.50.46"
LIVE = "?id=fenre_UC-9.1.1"


def click_text(text):
    def act(page):
        page.get_by_text(text, exact=True).first.click()
    return act


def press_button(label):
    def act(page):
        page.get_by_role("button", name=label, exact=True).first.click()
    return act


ACT_APPROVE = press_button("Approve")

SCENARIOS = [
    {"name": "deploy-draft-saved", "view": "ucm_usecase", "query": UC + "&tab=deploy", "role": "operator", "seed": {"deployment": "draft"}, "guide": "deployment-workflow",
     "shows": "Deploy tab, a draft saved by the operator: Submit for approval is offered."},
    {"name": "deploy-pending-submitter", "view": "ucm_usecase", "query": UC + "&tab=deploy", "role": "operator", "seed": {"deployment": "pending_approval"}, "guide": "deployment-workflow",
     "shows": "Deploy tab, pending approval, seen by the person who submitted it: Approve is listed as not available, with the reason."},
    {"name": "deploy-pending-approver", "view": "ucm_usecase", "query": UC + "&tab=deploy", "role": "operator2", "seed": {"deployment": "pending_approval"}, "guide": "deployment-workflow",
     "shows": "Deploy tab, pending approval, seen by a second operator: Approve and Reject are offered."},
    {"name": "deploy-approve-dialog", "view": "ucm_usecase", "query": UC + "&tab=deploy", "role": "operator2", "seed": {"deployment": "pending_approval"}, "guide": "deployment-workflow",
     "act": ACT_APPROVE, "shows": "The approve dialog (nothing is confirmed in the picture)."},
    {"name": "deploy-approved", "view": "ucm_usecase", "query": UC + "&tab=deploy", "role": "operator2", "seed": {"deployment": "approved"}, "guide": "deployment-workflow",
     "shows": "Deploy tab, approved: Deploy (disabled) is offered."},
    {"name": "deploy-deployed-disabled", "view": "ucm_usecase", "query": UC + "&tab=deploy", "role": "operator", "seed": {"deployment": "deployed"}, "guide": "deployment-workflow",
     "shows": "Deploy tab, deployed: the saved search exists and is disabled; Enable is offered."},
    {"name": "deploy-enabled", "view": "ucm_usecase", "query": UC + "&tab=deploy", "role": "operator", "seed": {"deployment": "enabled"}, "guide": "deployment-workflow",
     "shows": "Deploy tab, enabled: the saved search runs on its schedule."},
    {"name": "home", "view": "ucm_home", "role": "analyst", "guide": "page-home", "height": 1600,
     "shows": "Home: where things stand, the steps from content to monitoring, Recommended next and the Documentation links."},
    {"name": "home-recommendations", "view": "ucm_home", "role": "analyst", "guide": "page-home", "height": 1400,
     "clip": "#ucm-home-recommendations",
     "shows": "Home, Recommended next: eligibility sentences, notes, left-out counts and ranking reasons (0.22.4)."},
    {"name": "overview", "view": "ucm_overview", "role": "viewer", "guide": "page-overview",
     "shows": "Overview: the key figures, readiness by state, domains and the deployment pipeline."},
    {"name": "catalogue", "view": "ucm_catalogue", "role": "viewer", "guide": "page-catalogue",
     "shows": "Content Catalogue: filters and the use case table."},
    {"name": "usecase-summary", "view": "ucm_usecase", "query": UC, "role": "analyst", "guide": "page-use-case",
     "shows": "Use case page, Summary tab: title, badges, the four summary cards and the next step."},
    {"name": "usecase-requirements", "view": "ucm_usecase", "query": UC + "&tab=requirements", "role": "analyst", "guide": "page-use-case",
     "shows": "Use case page, Requirements and data tab."},
    {"name": "usecase-requirements-notready", "view": "ucm_usecase", "query": LIVE + "&tab=requirements", "role": "analyst", "guide": "page-readiness",
     "shows": "Requirements and data tab of a Not ready use case: the unmet requirements and the reason for each."},
    {"name": "usecase-search", "view": "ucm_usecase", "query": UC + "&tab=search", "role": "analyst", "guide": "page-use-case",
     "shows": "Use case page, Search tab: the SPL, Parse and Preview."},
    {"name": "usecase-deploy", "view": "ucm_usecase", "query": UC + "&tab=deploy", "role": "operator", "guide": "page-use-case",
     "shows": "Use case page, Deploy tab as an operator: the deployment panel and the draft form."},
    {"name": "usecase-deploy-viewer", "view": "ucm_usecase", "query": UC + "&tab=deploy", "role": "viewer", "guide": "roles-and-permissions",
     "shows": "Use case page, Deploy tab as a reader: no deployment action is offered, and the page says why."},
    {"name": "usecase-search-viewer", "view": "ucm_usecase", "query": UC + "&tab=search", "role": "viewer", "guide": "roles-and-permissions",
     "shows": "Use case page, Search tab as a reader: Parse and Preview are not offered."},
    {"name": "usecase-details", "view": "ucm_usecase", "query": UC + "&tab=details", "role": "analyst", "guide": "page-use-case",
     "shows": "Use case page, Details tab: description, scope, mappings and provenance."},
    {"name": "usecase-history", "view": "ucm_usecase", "query": LIVE + "&tab=deploy", "role": "operator", "guide": "deployment-workflow",
     "act": lambda page: page.get_by_text("History", exact=True).first.click(),
     "shows": "Use case page, Deploy tab of a use case with a deployment history."},
    {"name": "inventory-discovery", "view": "ucm_inventory", "role": "analyst", "guide": "page-data-inventory",
     "shows": "Data Inventory, Discovery and health tab."},
    {"name": "inventory-viewer", "view": "ucm_inventory", "role": "viewer", "guide": "roles-and-permissions",
     "shows": "Data Inventory as a reader: no Run discovery button, and the page says why."},
    {"name": "inventory-mappings", "view": "ucm_inventory", "query": "?tab=mappings", "role": "analyst", "guide": "page-data-inventory",
     "shows": "Data Inventory, Mappings tab: the local mapping form and the mappings list."},
    {"name": "inventory-detections", "view": "ucm_inventory", "query": "?tab=detections", "role": "analyst", "guide": "page-data-inventory",
     "shows": "Data Inventory, Detections already running tab: proposed matches to review."},
    {"name": "readiness", "view": "ucm_readiness", "role": "analyst", "guide": "page-readiness",
     "shows": "Readiness: key figures, states by content provider, the most common unmet requirements and the list."},
    {"name": "backlog", "view": "ucm_backlog", "role": "analyst", "guide": "page-backlog",
     "shows": "Backlog with selected and deferred use cases."},
    {"name": "deployments", "view": "ucm_deployments", "role": "operator", "guide": "page-deployments",
     "shows": "Deployments: pipeline counts and the deployments table."},
    {"name": "coverage-attack", "view": "ucm_coverage", "role": "assessor", "guide": "page-coverage",
     "shows": "Coverage, Techniques and gaps tab: the ATT&CK matrix coloured by coverage and the gap lists."},
    {"name": "coverage-frameworks", "view": "ucm_coverage", "query": "?tab=frameworks", "role": "assessor", "guide": "page-coverage",
     "shows": "Coverage, Other frameworks tab."},
    {"name": "coverage-catalogues", "view": "ucm_coverage", "query": "?tab=catalogues", "role": "assessor", "guide": "page-coverage",
     "shows": "Coverage, Control catalogues tab."},
    {"name": "dashboards", "view": "ucm_dashboards", "role": "operator", "guide": "page-dashboards",
     "shows": "Generated dashboards: the new dashboard form and the list."},
    {"name": "content-admin-sources", "view": "ucm_content_admin", "role": "content", "guide": "page-content-administration",
     "shows": "Content Administration, Content sources tab as a content manager."},
    {"name": "content-admin-custom", "view": "ucm_content_admin", "query": "?tab=custom", "role": "content", "guide": "page-content-administration",
     "height": 1800,
     "shows": "Content Administration, Your own use cases tab: the list and the write form (0.22.5)."},
    {"name": "usecase-deploy-custom", "view": "ucm_usecase", "query": "?id=custom_UC-mine-1&tab=deploy", "role": "operator", "guide": "task-write-my-own-use-case",
     "shows": "Use case page, Deploy tab of a use case written in the app: Save draft is offered (0.22.5)."},
    {"name": "content-admin-audit", "view": "ucm_content_admin", "query": "?tab=audit", "role": "admin", "guide": "page-content-administration",
     "shows": "Content Administration, Audit trail tab as an administrator."},
    {"name": "content-admin-viewer", "view": "ucm_content_admin", "role": "viewer", "guide": "roles-and-permissions",
     "shows": "Content Administration as a reader: the state is visible, the controls are not offered."},
    {"name": "app-admin", "view": "ucm_app_admin", "role": "admin", "guide": "page-app-administration",
     "shows": "App Administration: settings by group."},
    {"name": "documentation", "view": "ucm_guide", "role": "viewer", "guide": "page-documentation",
     "shows": "Documentation: the user guide, with the list of documents, the chapter list and search."},
    {"name": "documentation-chapter", "view": "ucm_guide", "query": "?c=page-use-case", "role": "viewer", "guide": "page-documentation",
     "shows": "Documentation: a chapter with its Open in the app bar and the On this page list."},
    {"name": "documentation-operator-guide", "view": "ucm_guide", "query": "?doc=operator-guide&c=2-requirements", "role": "viewer", "guide": "page-documentation",
     "shows": "Documentation: the operator guide, opened from the document list."},
]
