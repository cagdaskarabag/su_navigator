/*
 * App Administration (D-102): the settings of ucm.conf, changed from the app by users with ucm_admin.
 * ucm_common.js is requested from the same static directory as ucm.css (see ucm_content_admin.js for why).
 */
var ucmCommonUrl = (function () {
    var links = document.querySelectorAll('link[href*="/app/sunavigator/ucm.css"]');
    return links.length ? links[0].href.replace(/ucm\.css([?#].*)?$/, "ucm_common.js") : "../app/sunavigator/ucm_common";
}());

require(["jquery", ucmCommonUrl, "splunkjs/mvc/simplexml/ready!"], ucmViewMain);

function ucmViewMain($, ucm) {
    "use strict";
    var el = ucm.el;
    var root = document.getElementById("ucm-app-admin");
    var data = null;
    var notice = null;
    var rows = [];
    var filter = { q: "", changed: false };
    var bar = ucm.refreshBar(function () { load(); });

    function same(setting, a, b) {
        var x = String(a === null || a === undefined ? "" : a).replace(/^\s+|\s+$/g, "");
        var y = String(b === null || b === undefined ? "" : b).replace(/^\s+|\s+$/g, "");
        if (setting.kind === "bool") { return x.toLowerCase() === y.toLowerCase(); }
        return x === y;
    }

    function showValue(setting, value) {
        if (value === "" || value === null || value === undefined) { return "(empty)"; }
        return String(value) + (setting.unit ? " " + setting.unit : "");
    }

    function rangeText(setting) {
        if (setting.min === undefined) { return ""; }
        return "Allowed: " + setting.min + " to " + setting.max + (setting.unit ? " " + setting.unit : "") + ".";
    }

    function control(setting) {
        var node;
        if (setting.kind === "bool" || setting.kind === "choice") {
            node = el("select", { "class": "ucm-setting-input", "aria-label": setting.label });
            (setting.kind === "bool" ? ["true", "false"] : setting.choices).forEach(function (c) {
                node.appendChild(el("option", { value: c, text: c }));
            });
            node.value = setting.kind === "bool" ? String(setting.value).toLowerCase() : setting.value;
        } else {
            node = el("input", { "class": "ucm-setting-input", type: "text", maxlength: "200", "aria-label": setting.label });
            node.value = setting.value;
        }
        return node;
    }

    function failure(box, err) {
        ucm.clear(box).appendChild(ucm.stateBox("error", "Not changed", err && err.message ? err.message : "The request failed."));
    }

    function send(setting, reset, value, reason, confirm, box) {
        var payload = { id: setting.id, expected: setting.value };
        if (!reset) { payload.value = value; }
        if (reason) { payload.reason = reason; }
        if (confirm) { payload.confirm = confirm; }
        ucm.post(reset ? "settings/reset" : "settings/set", payload).done(function (out) {
            notice = out.changed
                ? ucm.stateBox("ok", "Saved", setting.label + ": " + showValue(setting, out.setting.value) + ". " +
                    "Pages use it now; background jobs use it on their next run (within a minute).")
                : ucm.stateBox("info", "Nothing to change", setting.label + " already has that value.");
            load();
        }).fail(function (err) { failure(box, err); });
    }

    /* A governance change is applied only after a reason and the setting's name have been typed. */
    function confirmForm(setting, reset, value, box) {
        var reason = el("textarea", { "class": "ucm-modal-input", maxlength: "500", rows: "3", "aria-label": "Reason for the change" });
        var typed = el("input", { "class": "ucm-setting-input", type: "text", "aria-label": "Type the setting name to confirm", autocomplete: "off" });
        var apply = el("button", { "class": "btn btn-danger", type: "button", text: "Apply change" });
        var minimum = data.min_reason || 10;

        function ready() {
            var ok = reason.value.replace(/^\s+|\s+$/g, "").length >= minimum && typed.value === setting.confirm_with;
            apply.disabled = !ok;
        }
        reason.addEventListener("input", ready);
        typed.addEventListener("input", ready);
        apply.disabled = true;
        apply.addEventListener("click", function () {
            apply.disabled = true;
            send(setting, reset, value, reason.value, typed.value, box);
        });
        var cancel = el("button", { "class": "btn", type: "button", text: "Cancel", onclick: function () { ucm.clear(box); } });
        ucm.clear(box).appendChild(el("div", { "class": "ucm-state ucm-state-warn ucm-confirm" },
            el("strong", { text: "This is a governance setting" }),
            el("div", { text: setting.label + ": " + showValue(setting, setting.value) + " to " +
                showValue(setting, reset ? setting.default : value) + ". The change, who made it and why are written to the audit trail." }),
            el("label", { "class": "ucm-modal-label" }, el("span", { text: "Why? (at least " + minimum + " characters)" }), reason),
            el("label", { "class": "ucm-modal-label" }, el("span", { text: "Type " + setting.confirm_with + " to confirm" }), typed),
            el("div", { "class": "ucm-actions" }, apply, cancel)));
        reason.focus();
    }

    function act(setting, reset, value, box) {
        if (setting.tier === "governance") { confirmForm(setting, reset, value, box); } else { send(setting, reset, value, "", "", box); }
    }

    function settingRow(setting) {
        var input = control(setting);
        var box = el("div", {});
        var save = el("button", { "class": "btn btn-primary", type: "button", text: "Save" });
        var resetBtn = el("button", { "class": "btn", type: "button", text: "Reset to default",
            title: "Writes the shipped default (" + showValue(setting, setting["default"]) + ") to local/ucm.conf" });

        function dirty() { save.disabled = same(setting, input.value, setting.value); }
        input.addEventListener("input", dirty);
        input.addEventListener("change", dirty);
        save.addEventListener("click", function () { act(setting, false, input.value, box); });
        resetBtn.addEventListener("click", function () { act(setting, true, null, box); });
        dirty();

        var tr = el("tr", { "class": "ucm-setting" },
            el("td", {}, el("strong", { text: setting.label }), " ",
                setting.tier === "governance" ? ucm.badge("governance", "warn") : null, " ",
                setting.changed ? ucm.badge("changed from default", "info") : null,
                el("div", { "class": "ucm-sub" }, el("code", { text: setting.id })),
                setting.help ? el("div", { "class": "ucm-sub", text: setting.help }) : null,
                rangeText(setting) ? el("div", { "class": "ucm-sub", text: rangeText(setting) }) : null,
                setting.problem ? ucm.stateBox("warn", "The value in the file is not valid", setting.problem) : null),
            el("td", {}, input, box),
            el("td", { "class": "ucm-sub", text: showValue(setting, setting["default"]) }),
            el("td", {}, el("div", { "class": "ucm-actions" }, save, setting.changed ? resetBtn : null)));
        rows.push({ node: tr, text: (setting.label + " " + setting.id + " " + setting.help).toLowerCase(), changed: setting.changed });
        return tr;
    }

    function applyFilter() {
        rows.forEach(function (r) {
            var show = (!filter.q || r.text.indexOf(filter.q) >= 0) && (!filter.changed || r.changed);
            if (show) { r.node.removeAttribute("hidden"); } else { r.node.setAttribute("hidden", "hidden"); }
        });
    }

    function toolbar() {
        var q = el("input", { type: "text", "class": "ucm-setting-input", placeholder: "Find a setting", "aria-label": "Find a setting" });
        var changed = el("input", { type: "checkbox", id: "ucm-set-changed" });
        q.addEventListener("input", function () { filter.q = q.value.toLowerCase(); applyFilter(); });
        changed.addEventListener("change", function () { filter.changed = changed.checked; applyFilter(); });
        return el("div", { "class": "ucm-actions" }, q,
            el("label", {}, changed, " Changed from default only"));
    }

    function groupCard(group) {
        var list = data.settings.filter(function (s) { return s.group === group.id; });
        if (!list.length) { return null; }
        return el("div", { "class": "ucm-card" },
            el("h3", { text: group.title }),
            el("div", { "class": "ucm-sub", text: group.description }),
            el("table", { "class": "ucm-table" },
                el("thead", {}, el("tr", {}, el("th", { text: "Setting" }), el("th", { text: "Value" }),
                    el("th", { text: "Shipped default" }), el("th", { text: "" }))),
                el("tbody", {}, list.map(settingRow))));
    }

    function recentCard() {
        var items = data.recent || [];
        return el("div", { "class": "ucm-card" },
            el("h3", { text: "Recent changes" }),
            items.length ? el("table", { "class": "ucm-table" },
                el("thead", {}, el("tr", {}, ["When (UTC)", "Who", "Setting", "Result", "Change", "Why"].map(function (h) { return el("th", { text: h }); }))),
                el("tbody", {}, items.map(function (r) {
                    var d = r.details || {};
                    return el("tr", {},
                        el("td", { text: r.time || "" }), el("td", { text: r.actor || "" }), el("td", {}, el("code", { text: r.setting || "" })),
                        el("td", {}, ucm.badge(r.outcome || "", r.outcome === "success" ? "ok" : "error")),
                        el("td", { text: (d.old === undefined ? "" : d.old) + " to " + (d.new === undefined ? "" : d.new) }),
                        el("td", { text: d.reason || "" }));
                })))
                : el("div", { "class": "ucm-sub", text: "Nothing has been changed from this page yet." }),
            el("div", { "class": "ucm-sub", text: "Every change is also in the hash-chained audit trail on Content Administration." }));
    }

    function excludedCard() {
        return el("div", { "class": "ucm-card" },
            el("h3", { text: "Not changed here" }),
            el("div", { "class": "ucm-sub", text: "These stay in local/ucm.conf, or in Splunk's credential store, on purpose." }),
            el("ul", {}, (data.excluded || []).map(function (x) {
                return el("li", {}, el("strong", { text: x.what }), " ", el("span", { "class": "ucm-sub", text: x.why }));
            })));
    }

    function render() {
        rows = [];
        var parts = [bar.node];
        if (notice) { parts.push(notice); }
        if (data.self_approval) {
            parts.push(ucm.stateBox("warn", "Self-approval is on",
                "People can approve the deployments they drafted, so the second-person rule does not apply. " +
                "Turn it off under Approvals and four-eyes when it is no longer needed."));
        }
        parts.push(ucm.stateBox("info", "How changes are applied",
            "A change is written to local/ucm.conf with your own Splunk session, so Splunk must allow you to write it as well. " +
            "Pages use a new value at once; background jobs use it on their next run (within a minute). " +
            "Reset to default writes the shipped value to local/ucm.conf, so the file keeps an explicit line."));
        parts.push(toolbar());
        data.groups.forEach(function (g) { var c = groupCard(g); if (c) { parts.push(c); } });
        parts.push(recentCard());
        parts.push(excludedCard());
        var holder = el("div", {});
        parts.forEach(function (p) { holder.appendChild(p); });
        ucm.clear(root).appendChild(holder);
        applyFilter();
    }

    function load() {
        ucm.get("settings").done(function (out) {
            data = out;
            render();
            bar.touch();
            notice = null;
        }).fail(function (err) {
            bar.fail();
            ucm.clear(root).appendChild(el("div", {}, bar.node, err && err.status === 403
                ? ucm.stateBox("warn", "App Administration needs the ucm_admin capability",
                    "Ask a Splunk administrator to give your role ucm_admin. You can still read the settings in the operator guide.")
                : ucm.stateBox("error", "Could not load the settings.", err && err.message)));
        });
    }

    load();
}
