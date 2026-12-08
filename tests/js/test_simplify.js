"use strict";
var assert = require("assert");
var fakeDom = require("./fake_dom");
var runView = fakeDom.runView;

var READER = { user: "reader", capabilities: { ucm_manage_content: false, ucm_run_discovery: false, ucm_deploy: false, ucm_admin: false } };
function caps() {
    var granted = Array.prototype.slice.call(arguments);
    var c = {};
    ["ucm_manage_content", "ucm_run_discovery", "ucm_deploy", "ucm_admin"].forEach(function (k) { c[k] = granted.indexOf(k) >= 0; });
    return { user: "someone", capabilities: c };
}
var JQ = function () { var o = { on: function () { return o; }, off: function () { return o; }, val: function () { return ""; }, prop: function () { return false; } }; return o; };

function buttons(v) { return v.root.find(function (n) { return n.tagName === "BUTTON"; }).map(function (n) { return n.textContent; }); }
function tabs(v) { return v.root.find(function (n) { return n.getAttribute("role") === "tab"; }); }
function tabNames(v) { return tabs(v).map(function (t) { return t.textContent.replace(/\d+$/, ""); }); }
function shown(v) {
    return v.root.find(function (n) { return n.getAttribute("role") === "tabpanel"; })
        .map(function (p, i) { return p.getAttribute("hidden") === null ? i : -1; }).filter(function (i) { return i >= 0; });
}
function text(v) { return v.root.textContent; }

function inventory(me, search) {
    var routes = { discovery: { state: {}, jobs: [], settings: { earliest: "-7d", latest: "now" } }, "inventory/coverage": {}, "environment/health": { discovered: false },
        inventory: { items: [], total: 0, has_more: false },
        mappings: { items: [{ kind: "sourcetype", value: "a", canonical_value: "b", origin: "local", confidence: "high", catalogue_uses: 1 }] },
        external: { items: [{ _key: "e1", name: "Search", app: "search", state: "proposed", enabled: true, candidates: [{ content_key: "fenre:UC-1", content_id: "UC-1", title: "T", basis: "exact" }] }], counts: { proposed: 1 } } };
    if (me) { routes.me = me; }
    return runView("ucm_inventory.js", "ucm-inventory", routes, { jquery: JQ, search: search || "" });
}

function admin(me, search) {
    var routes = { providers: { providers: [{ id: "fenre", label: "Fenre use cases", license: "MIT", license_url: "https://opensource.org/license/mit", copyright: "c",
            source_url: "https://github.com/fenre/splunk-monitoring-use-cases", unit: "commit", ref_hint: "x" }], default: "fenre" },
        sync: { provider: "fenre", provider_info: {}, jobs: [], remote_sync_enabled: true, configured_ref: "main", allowed_refs: [], provider_state: {} },
        categories: { categories: [] }, platform: new Error("x"), audit: { events: [] }, "catalog/facets": new Error("x"), custom: { items: [] } };
    if (me) { routes.me = me; }
    return runView("ucm_content_admin.js", "ucm-admin", routes, { search: search || "" });
}

function readiness(me) {
    var summary = { by_state: { ready: 1, partially_ready: 0, not_ready: 0, blocked: 0, insufficient_evidence: 0 }, jobs: [], state: { last_success_at: "t", discovery_at: "d" },
        discovery_completed_at: "d", settings: { scoring: { ready_threshold: 80, partial_threshold: 50, min_coverage: 0.5 } }, top_blockers: [], top_gaps: [] };
    var routes = { readiness: { total: 0, offset: 0, count: 25, has_more: false, items: [] }, "readiness/summary": summary, catalog: { total: 5 } };
    if (me) { routes.me = me; }
    return runView("ucm_readiness.js", "ucm-readiness", routes, { jquery: JQ });
}

function dashboards(me) {
    var routes = { dashboards: { templates: [{ id: "domain_overview", title: "Domain overview", description: "d", params: [] }],
        dashboards: [{ name: "ucm_gen_x", label: "X", template: "domain_overview", params: {}, updated_at: "t", updated_by: "u" }] } };
    if (me) { routes.me = me; }
    return runView("ucm_dashboards.js", "ucm-dashboards", routes);
}

function coverage(search) {
    return runView("ucm_coverage.js", "ucm-coverage", {
        frameworks: { definitions: [{ framework_id: "mitre_attack_enterprise", name: "MITRE ATT&CK Enterprise", version: "18.1", active: true },
            { framework_id: "nist", name: "NIST", version: "1", active: true, kind: "controls" }], coverage: [], use_cases: 3 },
        "frameworks/matrix": { framework_id: "mitre_attack_enterprise", version: "18.1", name: "M", domain: "enterprise", attribution: "", levels: ["catalogue"],
            totals: { techniques: 0, covered: {}, grade_avg: 0 }, tactics: [], remapped: [], unresolved: [], gaps: { counts: {}, truncated: false, data_ready: [], content_no_data: [], no_content: [] } }
    }, { search: search || "" });
}

var tests = {
    "Data Inventory is four tabs and the first one holds discovery": function () {
        var v = inventory(caps("ucm_run_discovery"));
        assert.deepStrictEqual(tabNames(v), ["Discovery and health", "Sources", "Mappings", "Detections already running"]);
        assert.deepStrictEqual(shown(v), [0]);
        tabs(v)[2].dispatch("click");
        assert.deepStrictEqual(shown(v), [2]);
        assert.ok(/tab=mappings/.test(v.urls[v.urls.length - 1]));
    },
    "Delete on a local mapping asks before posting": function () {
        var v = inventory(caps("ucm_run_discovery"));
        tabs(v)[2].dispatch("click");
        var asked = null;
        v.ucm.confirmAction = function (title, message, label, cb) { asked = { title: title, message: message, label: label, cb: cb }; };
        v.root.find(function (n) { return n.tagName === "BUTTON" && n.textContent === "Delete"; })[0].dispatch("click");
        assert.ok(asked && asked.title === "Delete this local mapping?" && asked.label === "Delete");
        assert.ok(/\"a\" → b will be removed/.test(asked.message), asked.message);
        assert.strictEqual(v.calls.filter(function (c) { return c.method === "POST"; }).length, 0);
        asked.cb();
        var post = v.calls.filter(function (c) { return c.method === "POST" && c.path === "mappings/delete"; })[0];
        assert.deepStrictEqual(post.params, { kind: "sourcetype", value: "a" });
    },
    "Data Inventory leaves out discovery, mapping and decision buttons for a reader and says why": function () {
        var reader = inventory(READER);
        var labels = buttons(reader);
        ["Run discovery", "Save local mapping", "Delete", "Accept", "Reject"].forEach(function (l) { assert.strictEqual(labels.indexOf(l), -1, l); });
        assert.ok(/Running discovery needs the ucm_run_discovery capability/.test(text(reader)));
        assert.ok(/Saving or deleting a mapping needs the ucm_run_discovery capability/.test(text(reader)));
        var analyst = buttons(inventory(caps("ucm_run_discovery")));
        ["Run discovery", "Save local mapping", "Delete", "Accept", "Reject"].forEach(function (l) { assert.ok(analyst.indexOf(l) >= 0, l + " for an analyst"); });
        var unknown = buttons(inventory(null));
        assert.ok(unknown.indexOf("Run discovery") >= 0, "when who is asking cannot be read nothing is hidden");
    },
    "Readiness leaves out Re-assess all for a reader and folds the legends": function () {
        var reader = readiness(READER);
        assert.strictEqual(buttons(reader).indexOf("Re-assess all"), -1);
        assert.ok(/Re-assessing needs the ucm_run_discovery capability/.test(text(reader)));
        assert.ok(buttons(readiness(caps("ucm_run_discovery"))).indexOf("Re-assess all") >= 0);
        var details = reader.root.find(function (n) { return n.tagName === "DETAILS" && /ucm-why/.test(n.getAttribute("class") || ""); });
        assert.ok(details.some(function (d) { return /How to read this page/.test(d.textContent); }));
    },
    "Content Administration is tabs for a content manager": function () {
        var v = admin(caps("ucm_manage_content"));
        assert.deepStrictEqual(tabNames(v), ["Content sources", "Your own use cases", "Catalogue summaries", "Audit trail"]);
        assert.deepStrictEqual(shown(v), [0]);
        assert.ok(buttons(v).indexOf("Check provider for categories") >= 0);
        assert.ok(buttons(v).indexOf("Import fixtures") >= 0);
        assert.ok(buttons(v).indexOf("Import bundle") >= 0);
        tabs(v)[3].dispatch("click");
        assert.deepStrictEqual(shown(v), [3]);
    },
    "Content Administration shows a reader the state only, with no write controls and no audit trail": function () {
        var v = admin(READER);
        assert.deepStrictEqual(tabNames(v), ["Content sources"]);
        var labels = buttons(v);
        ["Check provider for categories", "Import fixtures", "Import bundle", "Reindex catalogue summaries", "Verify audit chain", "Save use case", "Check the search"].forEach(function (l) { assert.strictEqual(labels.indexOf(l), -1, l); });
        assert.ok(/need the ucm_manage_content capability/.test(text(v)));
        assert.strictEqual(v.calls.filter(function (c) { return c.path === "audit"; }).length, 0, "a reader never asks for the audit trail");
    },
    "an administrator without the content capability still sees the audit trail": function () {
        var v = admin(caps("ucm_admin"));
        assert.deepStrictEqual(tabNames(v), ["Content sources", "Audit trail"]);
    },
    "Generated dashboards leaves out create, regenerate and delete for someone without ucm_deploy": function () {
        var reader = buttons(dashboards(READER));
        ["Create or regenerate", "Regenerate", "Delete"].forEach(function (l) { assert.strictEqual(reader.indexOf(l), -1, l); });
        assert.ok(reader.indexOf("Preview") >= 0, "preview stays: it needs no capability");
        var deployer = buttons(dashboards(caps("ucm_deploy")));
        ["Create or regenerate", "Regenerate", "Delete"].forEach(function (l) { assert.ok(deployer.indexOf(l) >= 0, l); });
    },
    "the deployment panel does not claim that nothing is available when a draft can be saved": function () {
        var fs = require("fs");
        var path = require("path");
        function open(actions) {
            var uc = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "fixtures", "ui", "usecase_fenre_plain.json"), "utf8"));
            uc.deployment.allowed_actions = actions;
            return runView("ucm_usecase.js", "ucm-usecase", { usecase: uc, me: caps("ucm_deploy"),
                "RAW services/authentication/current-context": { entry: [{ content: { capabilities: ["search"] } }] } },
                { search: "?id=" + encodeURIComponent(uc.content_id) + "&tab=deploy", amd: { "splunkjs/mvc/searchmanager": function () {} } }).root.textContent;
        }
        assert.ok(/You can save a draft/.test(open(["draft"])) && !/No deployment action is available/.test(open(["draft"])));
        assert.ok(/No deployment action is available to you right now/.test(open([])));
        assert.ok(/Available to you now: Submit for approval/.test(open(["draft", "submit"])));
    },
    "Coverage is tabs; a deep link to a clause or a catalogue opens the tab that holds it": function () {
        var v = coverage("");
        assert.deepStrictEqual(tabNames(v), ["Techniques and gaps", "Other frameworks", "Control catalogues"]);
        assert.deepStrictEqual(shown(v), [0]);
        assert.deepStrictEqual(shown(coverage("?cat=nist")), [2]);
        assert.deepStrictEqual(shown(coverage("?clause=AC-1&framework=nist")), [1]);
        assert.deepStrictEqual(shown(coverage("?tab=catalogues")), [2]);
        assert.deepStrictEqual(tabNames(coverage("?operational=1")).slice(-1), ["Run status"]);
    },
    "the tab helper keeps the other address parameters and the first tab needs none": function () {
        var ucm = fakeDom.loadAmd("ucm_common.js");
        global.window = { location: { search: "?id=abc&tab=two", pathname: "/v" }, history: { replaceState: function (a, b, url) { global.window.lastUrl = url; } } };
        var set = ucm.tabs({ tabs: [{ id: "one", label: "One", node: null }, { id: "two", label: "Two", node: null, count: 3 }] });
        assert.deepStrictEqual(set.current(), "two");
        set.select("one");
        assert.strictEqual(global.window.lastUrl, "/v?id=abc");
        set.select("two");
        assert.ok(/id=abc/.test(global.window.lastUrl) && /tab=two/.test(global.window.lastUrl));
        set.select("nope");
        assert.strictEqual(set.current(), "one", "an unknown tab falls back to the first");
    },
    "who is asking is read once, and an unreadable answer shows everything": function () {
        var ucm = fakeDom.loadAmd("ucm_common.js");
        var calls = 0;
        ucm.get = function () {
            calls++;
            return { done: function (f) { f({ user: "u", capabilities: { ucm_admin: true, ucm_deploy: false } }); return this; }, fail: function () { return this; } };
        };
        var seen = [];
        ucm.withMe(function (me) { seen.push(me); });
        ucm.withMe(function (me) { seen.push(me); });
        assert.strictEqual(calls, 1);
        assert.ok(seen[0].can("ucm_admin") && !seen[0].can("ucm_deploy") && seen[0].user === "u");
        var broken = fakeDom.loadAmd("ucm_common.js");
        broken.get = function () { return { done: function () { return this; }, fail: function (f) { f({ status: 500, message: "x" }); return this; } }; };
        broken.withMe(function (me) { assert.ok(me.can("ucm_deploy") && !me.known); });
    }
};

var failed = 0;
Object.keys(tests).forEach(function (name) {
    try { tests[name](); console.log("ok   " + name); } catch (e) { failed++; console.log("FAIL " + name + ": " + (e.stack || e.message)); }
});
process.exit(failed ? 1 : 0);
