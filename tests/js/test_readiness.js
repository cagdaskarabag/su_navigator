"use strict";
var assert = require("assert");
var fakeDom = require("./fake_dom");
var runView = fakeDom.runView;
var ucm = fakeDom.loadAmd("ucm_common.js");

var SUMMARY = {
    by_state: { ready: 1, partially_ready: 1, not_ready: 0, blocked: 0, insufficient_evidence: 0 },
    jobs: [], state: { last_success_at: "2026-11-24T12:12:32Z", discovery_at: "d1" }, discovery_completed_at: "d1",
    settings: { scoring: { ready_threshold: 80, partial_threshold: 50, min_coverage: 0.5 } }, top_blockers: [], top_gaps: []
};
function item(id, counts, unverified) {
    return { content_id: id, title: "T " + id, criticality: "high", state: "ready", score: 90, coverage: 0.9,
        blockers: [], gaps: [], counts: counts, unverified: unverified };
}
var PAGE = { total: 2, offset: 0, count: 25, has_more: false, items: [
    item("fenre:UC-1", { met: 5, partial: 1, not_met: 0, unknown: 2, unverified: 3, not_applicable: 0 }, 3),
    item("fenre:UC-2", { met: 2, partial: 0, not_met: 1, unknown: 0, unverified: 0, not_applicable: 1 }, 0)] };

function open(page, summary, search) {
    return runView("ucm_readiness.js", "ucm-readiness", { readiness: page, "readiness/summary": summary || SUMMARY, catalog: { total: 268 } },
        { search: search, jquery: function () { var o = { on: function () { return o; }, val: function () { return ""; } }; return o; } });
}
var BY_PROVIDER = { fenre: { total: 10, ready: 4, partially_ready: 3, not_ready: 2, blocked: 1, insufficient_evidence: 0 },
    custom: { total: 2, ready: 1, partially_ready: 0, not_ready: 1, blocked: 0, insufficient_evidence: 0 } };
function withProviders() { return Object.assign({}, SUMMARY, { by_provider: BY_PROVIDER }); }
function options(v, id) {
    var sel = v.root.find(function (n) { return n.tagName === "SELECT" && n.getAttribute("id") === id; })[0];
    return sel ? sel.find(function (n) { return n.tagName === "OPTION"; }).map(function (o) { return o.textContent; }) : null;
}

var tests = {
    "the provider filter lists the providers that have assessments, with their counts": function () {
        var v = open(PAGE, withProviders());
        assert.deepStrictEqual(options(v, "rd-provider"), ["All", "Custom (2)", "Fenre (10)"]);
    },
    "the by-provider table splits the five states and shows percentages": function () {
        var v = open(PAGE, withProviders());
        var rows = v.root.find(function (n) { return n.tagName === "TR"; }).map(function (r) { return r.textContent; });
        assert.ok(rows.some(function (r) { return /^Fenre104 \(40%\)3 \(30%\)2 \(20%\)1 \(10%\)0 \(0%\)$/.test(r); }), rows.join("\n"));
        assert.ok(rows.some(function (r) { return /^Custom21 \(50%\)0 \(0%\)1 \(50%\)/.test(r); }));
    },
    "with one provider only the table is not shown but the filter still is": function () {
        var summary = Object.assign({}, SUMMARY, { by_provider: { fenre: BY_PROVIDER.fenre } });
        var v = open(PAGE, summary);
        assert.ok(!/By provider/.test(v.root.textContent));
        assert.deepStrictEqual(options(v, "rd-provider"), ["All", "Fenre (10)"]);
    },
    "an older server reply without by_provider still renders": function () {
        var v = open(PAGE);
        assert.ok(!/By provider/.test(v.root.textContent));
        assert.deepStrictEqual(options(v, "rd-provider"), ["All"]);
    },
    "a provider in the address is sent to the server and kept in the filter": function () {
        var v = open(PAGE, withProviders(), "?provider=custom");
        var call = v.calls.filter(function (c) { return c.path === "readiness"; })[0];
        assert.strictEqual(call.params.provider, "custom");
        var sel = v.root.find(function (n) { return n.getAttribute("id") === "rd-provider"; })[0];
        var chosen = sel.find(function (n) { return n.tagName === "OPTION" && n.getAttribute("selected"); })[0];
        assert.strictEqual(chosen.getAttribute("value"), "custom");
    },
    "the Refresh button asks for the summary again": function () {
        var v = open(PAGE, withProviders());
        assert.ok(/Updated \d\d:\d\d:\d\d UTC/.test(v.root.textContent));
        var before = v.calls.filter(function (c) { return c.path === "readiness/summary"; }).length;
        v.root.find(function (n) { return n.tagName === "BUTTON" && n.textContent === "Refresh"; })[0].dispatch("click");
        assert.strictEqual(v.calls.filter(function (c) { return c.path === "readiness/summary"; }).length, before + 1);
    },
    "each row names its provider": function () {
        var page = JSON.parse(JSON.stringify(PAGE));
        page.items[0].provider = "custom";
        var v = open(page, withProviders());
        assert.ok(/Custom/.test(v.root.find(function (n) { return n.tagName === "TD"; })[0].textContent));
    },
    "result summary uses the stored counts in the status badge words": function () {
        assert.strictEqual(ucm.resultSummary({ met: 5, partial: 1, not_met: 0, unknown: 2, unverified: 3, not_applicable: 0 }, 3),
            "5 met, 1 partial, 0 not met, 2 unknown, 3 not verified");
        assert.strictEqual(ucm.resultSummary({ met: 1, not_applicable: 2 }, 4), "1 met, 0 partial, 0 not met, 0 unknown, 4 not verified, 2 n/a");
        assert.strictEqual(ucm.resultSummary(undefined, 0), "0 met, 0 partial, 0 not met, 0 unknown, 0 not verified");
    },
    "result badges show only non-zero counts and explain each status": function () {
        var box = ucm.resultBadges({ met: 5, partial: 1, not_met: 0, unknown: 2, unverified: 3, not_applicable: 0 }, 3);
        assert.deepStrictEqual(box.childNodes.map(function (b) { return b.textContent; }), ["5 met", "1 partial", "2 unknown", "3 not verified"]);
        box.childNodes.forEach(function (b) { assert.ok(b.getAttribute("title").length > 20); });
        assert.strictEqual(ucm.resultBadges({}, 0).textContent, "–");
    },
    "an old row without counts falls back to the stored unverified number": function () {
        assert.strictEqual(ucm.resultBadges(undefined, 4).textContent, "4 not verified");
    },
    "readiness table lists the per-status counts of each row": function () {
        var v = open(PAGE);
        var rows = v.root.find(function (n) { return n.tagName === "TR"; });
        var text = rows.map(function (r) { return r.textContent; }).join("\n");
        assert.ok(/5 met1 partial2 unknown3 not verified/.test(text), text);
        assert.ok(/2 met1 not met1 n\/a/.test(text), text);
        var heads = v.root.find(function (n) { return n.tagName === "TH"; }).map(function (n) { return n.textContent; });
        assert.ok(heads.indexOf("Requirement results") >= 0 && heads.indexOf("Not verified") < 0, heads.join("|"));
    }
};

var failed = 0;
Object.keys(tests).forEach(function (name) {
    try { tests[name](); console.log("ok   " + name); } catch (e) { failed++; console.log("FAIL " + name + ": " + (e.stack || e.message)); }
});
process.exit(failed ? 1 : 0);
