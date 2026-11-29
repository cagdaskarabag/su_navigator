"use strict";
var assert = require("assert");
var runView = require("./fake_dom").runView;

function open(facets, verify) {
    return runView("ucm_content_admin.js", "ucm-admin", { sync: {}, categories: { categories: [] }, platform: new Error("x"),
        audit: { events: [] }, "catalog/facets": facets, "POST audit/verify": verify || new Error("not asked") });
}
function intact() {
    return { ok: true, rows: 10, chained: 8, legacy: 2, modified: [], modified_count: 0, missing_predecessor: [], missing_count: 0,
        restarts: [], restart_count: 0, branches: 1, head: "abc123", truncated: false };
}
function press(v, label) {
    v.root.find(function (n) { return n.tagName === "BUTTON" && n.textContent === label; })[0].dispatch("click");
}
function buttons(v) { return v.root.find(function (n) { return n.tagName === "BUTTON"; }).map(function (n) { return n.textContent; }); }

function sourceSelect(v) { return v.root.find(function (n) { return n.tagName === "SELECT"; })[0]; }
function choose(v, id) { var s = sourceSelect(v); s.value = id; s.dispatch("change"); }
function openSources(opts) {
    opts = opts || {};
    var providers = [
        { id: "fenre", label: "Fenre use cases", license: "MIT", license_url: "https://opensource.org/license/mit", copyright: "Copyright (c) Fenre",
            source_url: "https://github.com/fenre/splunk-monitoring-use-cases", unit: "commit", ref_hint: "Allowed branch or tag" },
        { id: "escu", label: "Splunk ESCU (security_content)", license: "Apache-2.0", license_url: "https://www.apache.org/licenses/LICENSE-2.0",
            copyright: "Copyright Splunk Inc.", source_url: "https://github.com/splunk/security_content", unit: "release",
            ref_hint: "Release tag such as v6.11.1 (default: the latest release)",
            release_note: "Downloads the DA-ESS-ContentUpdate release package from GitHub. The detections are Splunk's, under the Apache License 2.0. " +
                "SUNavigator is independent and not endorsed by Splunk." },
        { id: "sigma", label: "Sigma rules (SigmaHQ)", license: "Detection Rule License 1.1", license_url: "https://github.com/SigmaHQ/Detection-Rule-License",
            copyright: "Copyright the Sigma rule authors, named in each rule", source_url: "https://github.com/SigmaHQ/sigma", unit: "release",
            ref_hint: "Release tag such as r2026-07-01 (default: the latest release)",
            release_note: "Downloads the Sigma rule pack attached to a SigmaHQ/sigma release. The rules belong to their authors, under the Detection Rule License 1.1." }];
    var jobs = [{ job_id: "j1", provider: "escu", source: "manual", status: "succeeded", requested_at: "2026-11-29T10:00:00Z", requested_by: "alice",
        provider_version: "6.11.1", source_ref: "escu-release:v6.11.1:sha256:" + new Array(65).join("a"), totals: { added: 4 } }];
    return runView("ucm_content_admin.js", "ucm-admin", {
        providers: { providers: providers, default: "fenre" },
        sync: function (params) {
            var p = providers.filter(function (x) { return x.id === params.provider; })[0];
            return { provider: params.provider, provider_info: p, jobs: jobs, remote_sync_enabled: true, configured_ref: "main", allowed_refs: [],
                provider_state: params.provider === "escu" ? { last_good_ref: jobs[0].source_ref, last_good_version: "6.11.1" } : {} };
        },
        categories: { categories: [
            { category_id: "1", provider: "fenre", name: "Fenre one", selected: true, imported_count: 3 },
            { category_id: "1", provider: "escu", name: "Endpoint", imported_count: 0 }] },
        "provider/manifest": function (params) {
            if (opts.refused) { var refused = new Error("invalid ref"); refused.status = 400; return refused; }
            if (opts.manifestError) { return new Error("ref must be an ESCU release tag such as v6.11.1"); }
            return { provider: params.provider, provider_version: "6.11.1", source_ref: "escu-release:v6.11.1:sha256:" + new Array(65).join("a"),
                pin_ref: "v6.11.1", requested_ref: "latest", schema_version: "1.0", warnings: [],
                categories: [{ category_id: "1", name: "Endpoint", slug: "endpoint", description: "", upstream_count: null }] };
        },
        "POST sync": { job: { job_id: "j2" } },
        platform: new Error("x"), audit: { events: [] }, "catalog/facets": new Error("x") });
}

var tests = {
    "an old summary shows the Reindex hint next to the Reindex button": function () {
        var v = open({ active: 10, summary: { version: 6, outdated: 4 } });
        assert.ok(/Reindex needed/.test(v.root.textContent) && /4 of 10/.test(v.root.textContent));
        assert.ok(buttons(v).indexOf("Reindex catalogue summaries") >= 0);
    },
    "records from an older provider normalizer say a re-import is needed, and Reindex is not offered for them alone": function () {
        var v = open({ active: 10, summary: { version: 7, outdated: 0, normalizer_outdated: 6 } });
        var t = v.root.textContent;
        assert.ok(/earlier release/.test(t) && /6 records were written by an earlier version/.test(t) && /import the ESCU bundle again/.test(t), t);
        assert.ok(!/Reindex needed/.test(t));
    },
    "old summaries and old records are explained together": function () {
        var v = open({ active: 10, summary: { version: 7, outdated: 4, normalizer_outdated: 1 } });
        var t = v.root.textContent;
        assert.ok(/Reindex needed/.test(t) && /1 record was written by an earlier version/.test(t), t);
    },
    "a current summary says so and offers no warning": function () {
        var v = open({ active: 10, summary: { version: 6, outdated: 0 } });
        assert.ok(!/Reindex needed/.test(v.root.textContent));
        assert.ok(/summaries are current \(version 6\)/.test(v.root.textContent));
    },
    "a failing facets request leaves the page working": function () {
        var v = open(new Error("down"));
        assert.ok(!/Reindex needed/.test(v.root.textContent));
        assert.ok(buttons(v).indexOf("Reindex catalogue summaries") >= 0);
    },
    "refused requests are listed with their code and the limits are explained": function () {
        var event = { time_iso: "2026-11-25T10:00:00Z", actor: "mallory", action: "refused.deployment.approve", object_id: "fenre:UC-1",
            outcome: "refused", details: { code: "permission_denied", message: "missing capability ucm_deploy" } };
        var v = runView("ucm_content_admin.js", "ucm-admin", { sync: {}, categories: { categories: [] }, platform: new Error("x"),
            audit: { events: [event] }, "catalog/facets": new Error("x"), "POST audit/verify": new Error("x") });
        var t = v.root.textContent;
        assert.ok(/Refused requests/.test(t) && /mallory/.test(t) && /deployment\.approve/.test(t) && /permission_denied/.test(t), t);
        assert.ok(/once per window/.test(t));
    },
    "no refused requests, no extra section": function () {
        assert.ok(!/Refused requests/.test(open({ active: 1, summary: { version: 6, outdated: 0 } }).root.textContent));
    },
    "verifying an intact chain says so, with the head and the rows it could not check": function () {
        var v = open({ active: 1, summary: { version: 6, outdated: 0 } }, intact());
        press(v, "Verify audit chain");
        var t = v.root.textContent;
        assert.ok(/The audit chain is intact/.test(t) && /8 of 10 rows are chained/.test(t) && /2 older rows from before the chain/.test(t), t);
        assert.ok(/Head abc123/.test(t) && /same moment as another/.test(t), t);
    },
    "rows that share a predecessor are listed": function () {
        var r = intact();
        r.branches = 1; r.branch_rows = [{ key: "a", time: "2026-11-25T10:00:00Z", action: "deployment.draft" }, { key: "b", time: "2026-11-25T10:00:01Z", action: "deployment.verified" }];
        var v = open({ active: 1, summary: { version: 6, outdated: 0 } }, r);
        press(v, "Verify audit chain");
        var t = v.root.textContent;
        assert.ok(/share a predecessor: deployment.draft at 2026-11-25T10:00:00Z; deployment.verified at 2026-11-25T10:00:01Z/.test(t), t);
    },
    "a modified row and a missing predecessor are named": function () {
        var r = intact();
        r.ok = false; r.modified_count = 1; r.modified = [{ key: "k", time: "2026-11-25T10:00:00Z", action: "deployment.approve" }];
        r.missing_count = 1; r.missing_predecessor = [{ key: "j", time: "2026-11-25T11:00:00Z", action: "deployment.deploy" }];
        var v = open({ active: 1, summary: { version: 6, outdated: 0 } }, r);
        press(v, "Verify audit chain");
        var t = v.root.textContent;
        assert.ok(/The audit chain has problems/.test(t) && /changed after they were written: deployment.approve at 2026-11-25T10:00:00Z/.test(t), t);
        assert.ok(/follow a row that no longer exists: deployment.deploy/.test(t), t);
    },
    "a failed verification request is shown, not hidden": function () {
        var v = open({ active: 1, summary: { version: 6, outdated: 0 } });
        press(v, "Verify audit chain");
        assert.ok(/Could not verify the audit chain/.test(v.root.textContent));
    },
    "the content source drop-down is built from the server list and names each licence": function () {
        var v = openSources();
        var select = sourceSelect(v);
        assert.deepStrictEqual(select.find(function (n) { return n.tagName === "OPTION"; }).map(function (n) { return n.textContent; }),
            ["Fenre use cases (MIT)", "Splunk ESCU (security_content) (Apache-2.0)", "Sigma rules (SigmaHQ) (Detection Rule License 1.1)"]);
        assert.ok(/Copyright \(c\) Fenre/.test(v.root.textContent) && !/Apache License 2\.0/.test(v.root.textContent));
        assert.strictEqual(v.calls.filter(function (c) { return c.method === "POST"; }).length, 0);
    },
    "choosing ESCU shows its licence, release wording and own state and categories": function () {
        var v = openSources();
        choose(v, "escu");
        var t = v.root.textContent;
        assert.ok(/Apache License 2\.0/.test(t) && /Copyright Splunk Inc\./.test(t) && /not endorsed by Splunk/.test(t), t);
        assert.ok(/Splunk ESCU \(security_content\) provider/.test(t) && /Last good release/.test(t) && /release v6\.11\.1/.test(t), t);
        var sync = v.calls.filter(function (c) { return c.path === "sync"; }).pop();
        assert.strictEqual(sync.params.provider, "escu");
        var placeholder = v.root.find(function (n) { return n.getAttribute("aria-label") === "Provider ref"; })[0].getAttribute("placeholder");
        assert.ok(/Release tag/.test(placeholder), placeholder);
    },
    "ESCU manifest and sync carry the provider and the release tag, and other providers' categories are not ticked": function () {
        var v = openSources();
        choose(v, "escu");
        press(v, "Check provider for categories");
        var manifest = v.calls.filter(function (c) { return c.path === "provider/manifest"; })[0];
        assert.deepStrictEqual(manifest.params, { provider: "escu" });
        var boxes = v.root.find(function (n) { return n.tagName === "INPUT" && n.getAttribute("type") === "checkbox" && n.getAttribute("aria-label") === "Endpoint"; });
        assert.strictEqual(boxes.length, 1);
        assert.strictEqual(boxes[0].checked, false, "a Fenre category with the same id must not tick the ESCU one");
        boxes[0].checked = true;
        press(v, "Synchronize selected categories");
        var post = v.calls.filter(function (c) { return c.method === "POST" && c.path === "sync"; })[0];
        assert.deepStrictEqual(post.params, { provider: "escu", categories: ["1"], ref: "v6.11.1", force: false, allow_schema_change: false });
    },
    "a pinned ESCU tag is sent with the manifest request, and a refusal explains release tags": function () {
        var v = openSources({ manifestError: true });
        choose(v, "escu");
        v.root.find(function (n) { return n.getAttribute("aria-label") === "Provider ref"; })[0].value = "main";
        press(v, "Check provider for categories");
        assert.strictEqual(v.calls.filter(function (c) { return c.path === "provider/manifest"; })[0].params.ref, "main");
        assert.ok(/release tag such as v6\.11\.1/.test(v.root.textContent), v.root.textContent);
        assert.ok(!/\[provider:fenre\]/.test(v.root.textContent));
    },
    "choosing Sigma shows the Sigma licence and wording, never ESCU's (D-089)": function () {
        var v = openSources();
        choose(v, "sigma");
        var t = v.root.textContent;
        assert.ok(/Detection Rule License 1\.1/.test(t) && /SigmaHQ\/sigma release/.test(t), t);
        assert.ok(!/DA-ESS-ContentUpdate/.test(t) && !/Splunk's/.test(t) && !/Apache License 2\.0/.test(t), t);
    },
    "a refused Sigma pin explains Sigma release tags": function () {
        var v = openSources({ refused: true });
        choose(v, "sigma");
        press(v, "Check provider for categories");
        var t = v.root.textContent;
        assert.ok(/The ref was refused/.test(t) && /Version pin: Release tag such as r2026-07-01/.test(t), t);
        assert.ok(!/v6\.11\.1 \(default/.test(t) && !/Splunk ESCU version pin/.test(t), t);
    },
    "history names the provider and shows an ESCU release rather than a cut-off hash": function () {
        var v = openSources();
        var t = v.root.textContent;
        assert.ok(/escu/.test(t) && /release v6\.11\.1/.test(t) && !/escu-release:v6/.test(t), t);
    },
    "without a providers answer the page offers Fenre only": function () {
        var v = open({ active: 1, summary: { version: 6, outdated: 0 } });
        assert.deepStrictEqual(sourceSelect(v).find(function (n) { return n.tagName === "OPTION"; }).map(function (n) { return n.textContent; }),
            ["Fenre use cases (MIT)"]);
    },
    "nothing is posted when the page opens": function () {
        assert.strictEqual(open({ active: 1, summary: { version: 6, outdated: 1 } }).calls.filter(function (c) { return c.method === "POST"; }).length, 0);
    }
};

var failed = 0;
Object.keys(tests).forEach(function (name) {
    try { tests[name](); console.log("ok   " + name); } catch (e) { failed++; console.log("FAIL " + name + ": " + (e.stack || e.message)); }
});
process.exit(failed ? 1 : 0);
