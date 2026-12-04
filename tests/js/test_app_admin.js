"use strict";
var assert = require("assert");
var runView = require("./fake_dom").runView;

function setting(over) {
    return Object.assign({ id: "readiness.stale_hours", stanza: "readiness", key: "stale_hours", kind: "int", label: "Assessment is stale after",
        help: "", group: "readiness", tier: "operational", value: "24", default: "24", changed: false, problem: "", unit: "hours",
        min: 1, max: 2160 }, over || {});
}
var SELF = setting({ id: "deployment.allow_self_approval", stanza: "deployment", key: "allow_self_approval", kind: "bool",
    label: "Allow self-approval", help: "The person who drafted a deployment may approve it.", group: "approvals", tier: "governance",
    value: "false", default: "false", unit: "", confirm_with: "deployment.allow_self_approval" });
delete SELF.min; delete SELF.max;

function payload(over) {
    return Object.assign({
        groups: [{ id: "approvals", title: "Approvals and four-eyes", description: "Who approves." },
            { id: "readiness", title: "Readiness", description: "Stale and thresholds." }],
        settings: [SELF, setting()], excluded: [{ what: "GitHub token", why: "It is stored in the credential store." }],
        self_approval: false, recent: [], min_reason: 10 }, over || {});
}

function open(data, routes) {
    var r = Object.assign({ settings: data || payload() }, routes || {});
    return runView("ucm_app_admin.js", "ucm-app-admin", r);
}
function text(v) { return v.root.textContent; }
function all(v, tag) { return v.root.find(function (n) { return n.tagName === tag; }); }
function button(v, label) {
    var b = v.root.find(function (n) { return n.tagName === "BUTTON" && n.textContent === label; });
    assert.strictEqual(b.length >= 1, true, "button " + label);
    return b[0];
}
function input(v, label) {
    var f = v.root.find(function (n) { return n.getAttribute("aria-label") === label; });
    assert.strictEqual(f.length >= 1, true, "field " + label);
    return f[0];
}
function type(node, value) { node.value = value; node.dispatch("input"); node.dispatch("change"); }
function posts(v) { return v.calls.filter(function (c) { return c.method === "POST"; }); }

var tests = {
    "lists the groups with each setting's value, default and tier": function () {
        var v = open();
        var t = text(v);
        assert.ok(/Approvals and four-eyes/.test(t) && /Readiness/.test(t) && /Allow self-approval/.test(t), t);
        assert.ok(/deployment\.allow_self_approval/.test(t) && /Shipped default/.test(t) && /governance/.test(t));
        assert.ok(/Allowed: 1 to 2160 hours/.test(t));
        assert.ok(/Not changed here/.test(t) && /GitHub token/.test(t));
        assert.strictEqual(posts(v).length, 0, "nothing is posted on load");
    },
    "a viewer without ucm_admin sees why, not a table": function () {
        var e = new Error("missing capability ucm_admin (permission_denied)");
        e.status = 403;
        var v = open(e);
        assert.ok(/needs the ucm_admin capability/.test(text(v)));
        assert.strictEqual(all(v, "TABLE").length, 0);
    },
    "Save is disabled until the value differs": function () {
        var v = open();
        var save = v.root.find(function (n) { return n.tagName === "BUTTON" && n.textContent === "Save"; });
        assert.ok(save.every(function (b) { return b.disabled; }));
        var field = input(v, "Assessment is stale after");
        type(field, "48");
        assert.strictEqual(v.root.find(function (n) { return n.tagName === "BUTTON" && n.textContent === "Save"; })[1].disabled, false);
        type(field, "24");
        assert.strictEqual(v.root.find(function (n) { return n.tagName === "BUTTON" && n.textContent === "Save"; })[1].disabled, true);
    },
    "an operational setting is saved straight away with the value the page was showing": function () {
        var v = open(payload(), { "POST settings/set": { changed: true, setting: setting({ value: "48", changed: true }) } });
        type(input(v, "Assessment is stale after"), "48");
        v.root.find(function (n) { return n.tagName === "BUTTON" && n.textContent === "Save"; })[1].dispatch("click");
        var sent = posts(v);
        assert.strictEqual(sent.length, 1);
        assert.deepStrictEqual(sent[0].params, { id: "readiness.stale_hours", expected: "24", value: "48" });
        assert.ok(v.calls.filter(function (c) { return c.path === "settings"; }).length >= 2, "the page reads the settings again");
    },
    "the server's refusal is shown next to the setting": function () {
        var v = open(payload(), { "POST settings/set": new Error("Assessment is stale after: must be between 1 and 2160 (validation_error)") });
        type(input(v, "Assessment is stale after"), "0");
        v.root.find(function (n) { return n.tagName === "BUTTON" && n.textContent === "Save"; })[1].dispatch("click");
        assert.ok(/must be between 1 and 2160/.test(text(v)) && /Not changed/.test(text(v)));
    },
    "a governance setting is not sent until a reason and its name are typed": function () {
        var v = open(payload(), { "POST settings/set": { changed: true, setting: Object.assign({}, SELF, { value: "true", changed: true }) } });
        var select = input(v, "Allow self-approval");
        select.value = "true";
        select.dispatch("change");
        v.root.find(function (n) { return n.tagName === "BUTTON" && n.textContent === "Save"; })[0].dispatch("click");
        assert.strictEqual(posts(v).length, 0, "the first click only opens the confirmation");
        assert.ok(/This is a governance setting/.test(text(v)) && /false to true/.test(text(v)));
        var apply = button(v, "Apply change");
        assert.strictEqual(apply.disabled, true);
        type(input(v, "Reason for the change"), "short");
        type(input(v, "Type the setting name to confirm"), "deployment.allow_self_approval");
        assert.strictEqual(button(v, "Apply change").disabled, true, "a reason of 5 characters is not enough");
        type(input(v, "Reason for the change"), "lab with one admin, no second person");
        type(input(v, "Type the setting name to confirm"), "deployment.allow_self");
        assert.strictEqual(button(v, "Apply change").disabled, true, "a partial name is not enough");
        type(input(v, "Type the setting name to confirm"), "deployment.allow_self_approval");
        assert.strictEqual(button(v, "Apply change").disabled, false);
        button(v, "Apply change").dispatch("click");
        assert.deepStrictEqual(posts(v)[0].params, { id: "deployment.allow_self_approval", expected: "false", value: "true",
            reason: "lab with one admin, no second person", confirm: "deployment.allow_self_approval" });
    },
    "cancel closes the confirmation and sends nothing": function () {
        var v = open();
        var select = input(v, "Allow self-approval");
        select.value = "true";
        select.dispatch("change");
        v.root.find(function (n) { return n.tagName === "BUTTON" && n.textContent === "Save"; })[0].dispatch("click");
        button(v, "Cancel").dispatch("click");
        assert.ok(!/This is a governance setting/.test(text(v)));
        assert.strictEqual(posts(v).length, 0);
    },
    "Reset to default appears only for a changed setting and posts a reset": function () {
        var changed = setting({ value: "48", changed: true });
        var v = open(payload({ settings: [SELF, changed] }), { "POST settings/reset": { changed: true, setting: setting() } });
        assert.strictEqual(v.root.find(function (n) { return n.tagName === "BUTTON" && n.textContent === "Reset to default"; }).length, 1);
        button(v, "Reset to default").dispatch("click");
        assert.deepStrictEqual(posts(v)[0].params, { id: "readiness.stale_hours", expected: "48" });
        assert.strictEqual(posts(v)[0].path, "settings/reset");
        assert.strictEqual(open().root.find(function (n) { return n.tagName === "BUTTON" && n.textContent === "Reset to default"; }).length, 0);
    },
    "resetting a governance setting also asks for a reason": function () {
        var on = Object.assign({}, SELF, { value: "true", changed: true });
        var v = open(payload({ settings: [on, setting()], self_approval: true }));
        button(v, "Reset to default").dispatch("click");
        assert.strictEqual(posts(v).length, 0);
        assert.ok(/true to false/.test(text(v)));
    },
    "the banner is shown while self-approval is on and not otherwise": function () {
        assert.ok(/Self-approval is on/.test(text(open(payload({ self_approval: true })))));
        assert.ok(!/Self-approval is on/.test(text(open())));
    },
    "the search box hides settings that do not match": function () {
        var v = open();
        var rows = v.root.find(function (n) { return n.tagName === "TR" && /ucm-setting/.test(n.getAttribute("class") || ""); });
        assert.strictEqual(rows.length, 2);
        type(input(v, "Find a setting"), "stale");
        assert.strictEqual(rows[0].getAttribute("hidden"), "hidden");
        assert.strictEqual(rows[1].getAttribute("hidden"), null);
        type(input(v, "Find a setting"), "");
        assert.strictEqual(rows[0].getAttribute("hidden"), null);
    },
    "a value in the file that the app cannot use is flagged": function () {
        var v = open(payload({ settings: [SELF, setting({ value: "0", problem: "must be between 1 and 2160" })] }));
        assert.ok(/The value in the file is not valid/.test(text(v)));
    },
    "recent changes show who, what and why": function () {
        var v = open(payload({ recent: [{ time: "2026-12-04T10:00:00Z", actor: "alice", setting: "deployment.allow_self_approval",
            outcome: "success", details: { old: "false", new: "true", reason: "lab with one admin" } }] }));
        var t = text(v);
        assert.ok(/alice/.test(t) && /false to true/.test(t) && /lab with one admin/.test(t));
    },
    "the Refresh button reads the settings again": function () {
        var v = open();
        var before = v.calls.filter(function (c) { return c.path === "settings"; }).length;
        button(v, "Refresh").dispatch("click");
        assert.strictEqual(v.calls.filter(function (c) { return c.path === "settings"; }).length, before + 1);
    }
};

var failed = 0;
Object.keys(tests).forEach(function (name) {
    try { tests[name](); console.log("ok   " + name); } catch (e) { failed += 1; console.log("FAIL " + name + "\n     " + (e && e.stack || e)); }
});
process.exit(failed ? 1 : 0);
