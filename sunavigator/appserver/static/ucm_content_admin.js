/*
 * ucm_common.js is requested from the same static directory as ucm.css, which the dashboard
 * XML loads under /static/@<build>.<push>-<app build>/... and so carries the app build.
 * A relative module id ("../app/sunavigator/ucm_common") or splunk.util.make_url (which
 * always writes app build 0) would leave it cached for a year across upgrades.
 */
var ucmCommonUrl = (function () {
    var links = document.querySelectorAll('link[href*="/app/sunavigator/ucm.css"]');
    return links.length ? links[0].href.replace(/ucm\.css([?#].*)?$/, "ucm_common.js") : "../app/sunavigator/ucm_common";
}());

require(["jquery", ucmCommonUrl, "splunkjs/mvc/simplexml/ready!"], ucmViewMain);

function ucmViewMain($, ucm) {
    "use strict";
    var el = ucm.el;
    var root = document.getElementById("ucm-admin");
    var stateCard = el("div", { "class": "ucm-card" });
    var platformCard = el("div", { "class": "ucm-card" });
    var providerBox = el("div", {});
    var importBox = el("div", {});
    var fixtureBox = el("div", {});
    var jobsBox = el("div", {});
    var boundBox = el("div", {});
    var reindexBox = el("div", {});
    var auditBox = el("div", {});
    var refreshTimer = null;
    var me = { can: function () { return true; } };
    var bar = ucm.refreshBar(function () { refresh(); loadHint(); if (canAudit()) { renderAudit(); } });
    function canManage() { return me.can("ucm_manage_content"); }
    function canAudit() { return me.can("ucm_manage_content") || me.can("ucm_admin"); }
    var localCategories = {};
    var current = "fenre";
    var providers = [];
    var sourceInfoBox = el("div", {});
    var refInput = el("input", { type: "text", maxlength: "200", "aria-label": "Provider ref" });
    var FALLBACK_PROVIDERS = [{ id: "fenre", label: "Fenre use cases", license: "MIT", license_url: "https://opensource.org/license/mit",
        copyright: "Copyright (c) Fenre", source_url: "https://github.com/fenre/splunk-monitoring-use-cases", unit: "commit",
        ref_hint: "Allowed branch or tag, or a commit on one (default: configured ref)" }];

    function providerInfo(id) {
        var found = providers.filter(function (p) { return p.id === id; })[0];
        return found || FALLBACK_PROVIDERS[0];
    }

    /* "escu-release:v6.11.1:sha256:ab12..." is shown as the release; a commit or bundle hash is shortened. */
    function refLabel(ref) {
        var m = /^escu-release:(v\d+\.\d+\.\d+):sha256:/.exec(ref || "");
        if (m) { return "release " + m[1]; }
        m = /^escu-package:sha256:([0-9a-f]{12})/.exec(ref || "");
        if (m) { return "package " + m[1]; }
        return ucm.shortSha(ref);
    }

    function statusBadge(status) {
        var kinds = { succeeded: "ok", ok: "ok", unchanged: "ok", partial: "warn", queued: "info", running: "info",
            failed: "error", available: "ok", unavailable: "warn", unknown: "neutral" };
        return ucm.badge(status || "unknown", kinds[status] || "neutral");
    }

    function renderState(data) {
        var s = data.provider_state || {};
        var info = data.provider_info || providerInfo(current);
        var release = info.unit === "release";
        ucm.clear(stateCard).appendChild(el("div", {},
            el("h3", { text: info.label + " provider" }),
            el("dl", { "class": "ucm-kv" },
                el("dt", { text: "Configured ref" }), el("dd", { "class": "ucm-mono", text: data.configured_ref }),
                el("dt", { text: "Allowed refs" }), el("dd", { "class": "ucm-mono", text: (data.allowed_refs || []).join(", ") }),
                el("dt", { text: "Remote sync" }), el("dd", {}, statusBadge(data.remote_sync_enabled ? "available" : "unavailable")),
                el("dt", { text: "Last good version" }), el("dd", { text: s.last_good_version || "none" }),
                el("dt", { text: release ? "Last good release" : "Last good commit" }), el("dd", { "class": "ucm-mono", text: s.last_good_ref ? (release ? refLabel(s.last_good_ref) : s.last_good_ref) : "none" }),
                el("dt", { text: "Last good source" }), el("dd", { text: s.last_good_source || (s.last_good_ref ? "unknown" : "none") }),
                el("dt", { text: "Schema version" }), el("dd", { text: s.schema_version || "unknown" }),
                el("dt", { text: "Last success (UTC)" }), el("dd", { text: s.last_success_at || "never" }),
                el("dt", { text: "Last attempt" }), el("dd", {}, s.last_attempt_at ? s.last_attempt_at + " " : "never ",
                    s.last_attempt_status ? statusBadge(s.last_attempt_status) : null),
                el("dt", { text: "Selected categories" }), el("dd", { text: (s.selected_categories || []).join(", ") || "none" }))));
    }

    function renderJobs(jobs) {
        ucm.clear(jobsBox).appendChild(el("h3", { text: "Synchronization and import history" }));
        if (!jobs.length) { jobsBox.appendChild(ucm.stateBox("empty", "No jobs yet.")); return false; }
        var head = el("tr", {});
        ["Requested (UTC)", "Provider", "Source", "Status", "Requested by", "Version", "Source ref", "Added", "Updated", "Re-normalized",
            "Unchanged", "Withdrawn", "Invalid", "Errors"].forEach(function (h) { head.appendChild(el("th", { text: h })); });
        var body = el("tbody", {});
        var active = false;
        jobs.forEach(function (j) {
            var t = j.totals || {};
            if (j.status === "queued" || j.status === "running") { active = true; }
            var errors = ucm.jobErrors(j);
            body.appendChild(el("tr", {},
                el("td", { text: j.requested_at }), el("td", { text: j.provider || "" }), el("td", { text: j.source }), el("td", {}, statusBadge(j.status)),
                el("td", { text: j.requested_by }), el("td", { text: j.provider_version || "" }),
                el("td", { "class": "ucm-mono", text: refLabel(j.source_ref) }),
                el("td", { text: t.added === undefined ? "" : t.added }), el("td", { text: t.updated === undefined ? "" : t.updated }),
                el("td", { text: t.renormalized === undefined ? "" : t.renormalized }),
                el("td", { text: t.unchanged === undefined ? "" : t.unchanged }),
                el("td", { text: t.withdrawn === undefined ? "" : t.withdrawn }),
                el("td", { text: t.invalid === undefined ? "" : t.invalid }),
                el("td", { "class": j.status === "failed" ? "ucm-job-error" : "ucm-sub", text: errors.slice(0, 3).join("; ") })));
        });
        var failure = ucm.jobFailureBox(jobs);
        if (failure) { jobsBox.appendChild(failure); }
        jobsBox.appendChild(el("table", { "class": "ucm-table" }, el("thead", {}, head), body));
        return active;
    }

    function refresh() {
        clearTimeout(refreshTimer);
        $.when(ucm.get("sync", { provider: current }), ucm.get("categories")).done(function (sync, cats) {
            localCategories = {};
            (cats.categories || []).forEach(function (c) {
                if ((c.provider || "fenre") === current) { localCategories[c.category_id] = c; }
            });
            bar.touch();
            renderState(sync);
            var rows = (cats.categories || []).reduce(function (n, c) { return n + (c.imported_count || 0); }, 0);
            var bound = ucm.rowBoundNote(rows, sync.kv_row_limit);
            ucm.clear(boundBox);
            if (bound) { boundBox.appendChild(bound); }
            if (renderJobs(sync.jobs || [])) { refreshTimer = setTimeout(refresh, 5000); }
        }).fail(function (err) {
            bar.fail();
            ucm.clear(stateCard).appendChild(ucm.stateBox("error", "Synchronization state unavailable.", err.message));
        });
    }

    function renderManifest(manifest) {
        ucm.clear(providerBox);
        providerBox.appendChild(el("div", { "class": "ucm-sub",
            text: "Provider version " + manifest.provider_version + (providerInfo(current).unit === "release"
                ? " (" + refLabel(manifest.source_ref) + ", requested " + manifest.requested_ref + ")"
                : " at commit " + manifest.source_ref + " (ref " + manifest.requested_ref + ")") +
                ", schema " + manifest.schema_version + "." }));
        (manifest.warnings || []).forEach(function (w) { providerBox.appendChild(ucm.stateBox("info", "Provider warning", w)); });
        var body = el("tbody", {});
        var boxes = [];
        var rows = manifest.categories.map(function (c) {
            var local = localCategories[c.category_id] || {};
            var box = el("input", { type: "checkbox", value: c.category_id, "aria-label": c.name });
            if (local.selected) { box.checked = true; }
            boxes.push(box);
            return { c: c, local: local, box: box };
        });
        var bulk = ucm.selectAll(boxes, "categories");
        var head = el("tr", {}, el("th", {}, bulk.header), el("th", { text: "Category" }), el("th", { text: "Upstream use cases" }),
            el("th", { text: "Imported locally" }), el("th", { text: "Last sync" }));
        rows.forEach(function (row) {
            var c = row.c, local = row.local, box = row.box;
            body.appendChild(el("tr", {}, el("td", {}, box),
                el("td", {}, el("div", { text: c.category_id + ". " + c.name }), el("div", { "class": "ucm-sub", text: c.description || "" })),
                el("td", { text: c.upstream_count === null ? "unknown" : c.upstream_count }),
                el("td", { text: local.imported_count === undefined ? "0" : local.imported_count }),
                el("td", {}, local.last_sync_status ? statusBadge(local.last_sync_status) : "never")));
        });
        var force = el("input", { type: "checkbox", id: "ucm-force" });
        var allowSchema = el("input", { type: "checkbox", id: "ucm-allow-schema" });
        var message = el("div", {});
        var syncBtn = el("button", { "class": "btn btn-primary", type: "button", text: "Synchronize selected categories",
            onclick: function () {
                var selected = boxes.filter(function (b) { return b.checked; }).map(function (b) { return b.value; });
                if (!selected.length) { ucm.clear(message).appendChild(ucm.stateBox("error", "Select at least one category.")); return; }
                syncBtn.disabled = true;
                ucm.post("sync", { provider: current, categories: selected, ref: manifest.pin_ref || manifest.source_ref,
                    force: force.checked, allow_schema_change: allowSchema.checked }).done(function (res) {
                    ucm.clear(message).appendChild(ucm.stateBox("info", "Synchronization queued.",
                        "Job " + res.job.job_id + " pinned to " + (providerInfo(current).unit === "release" ? refLabel(manifest.source_ref)
                            : "commit " + ucm.shortSha(manifest.source_ref)) +
                        ". The background worker starts it within about a minute."));
                    refresh();
                }).fail(function (err) {
                    ucm.clear(message).appendChild(ucm.stateBox("error", "Synchronization was not queued.", err.message));
                }).always(function () { syncBtn.disabled = false; });
            } });
        providerBox.appendChild(el("div", { "class": "ucm-actions" }, bulk.selectAllButton, bulk.deselectAllButton, bulk.count,
            el("span", { "class": "ucm-sub", text: "Selecting categories does not re-download records; that is the separate option below." })));
        providerBox.appendChild(el("table", { "class": "ucm-table" }, el("thead", {}, head), body));
        providerBox.appendChild(el("div", { "class": "ucm-actions" }, syncBtn,
            el("label", {}, force, " Re-download all records"),
            el("label", {}, allowSchema, " Accept a provider schema major-version change")));
        providerBox.appendChild(message);
    }

    function renderSourceInfo() {
        var info = providerInfo(current);
        var rows = [el("dt", { text: "Source" }), el("dd", {}, el("a", { href: info.source_url, target: "_blank", rel: "noopener noreferrer", text: info.source_url })),
            el("dt", { text: "Licence" }), el("dd", {}, el("a", { href: info.license_url, target: "_blank", rel: "noopener noreferrer", text: info.license }),
                " \u00b7 " + info.copyright)];
        ucm.clear(sourceInfoBox).appendChild(el("dl", { "class": "ucm-kv" }, rows));
        if (info.release_note) {
            sourceInfoBox.appendChild(el("div", { "class": "ucm-sub", text: info.release_note }));
        }
        refInput.setAttribute("placeholder", info.ref_hint || "");
        refInput.value = "";
    }

    function selectProvider(id) {
        current = id;
        clearTimeout(refreshTimer);
        ucm.clear(providerBox);
        renderSourceInfo();
        refresh();
    }

    function providerSection() {
        var select = el("select", { "aria-label": "Content source", id: "ucm-source",
            onchange: function () { selectProvider(select.value); } });
        providers.forEach(function (p) { select.appendChild(el("option", { value: p.id, text: p.label + " (" + p.license + ")" })); });
        select.value = current;
        var loadBtn = el("button", { "class": "btn", type: "button", text: "Check provider for categories",
            onclick: function () {
                loadBtn.disabled = true;
                ucm.clear(providerBox).appendChild(el("div", { "class": "ucm-loading", text: "Contacting provider\u2026" }));
                var params = { provider: current };
                if (refInput.value.trim()) { params.ref = refInput.value.trim(); }
                ucm.get("provider/manifest", params)
                    .done(renderManifest)
                    .fail(function (err) {
                        var box;
                        if (err.status === 400) {
                            box = ucm.stateBox("error", "The ref was refused.", err.message + (current === "fenre"
                                ? ". Allowed refs are set by [provider:fenre] allowed_refs in ucm.conf."
                                : ". Version pin: " + (providerInfo(current).ref_hint || "a release tag; leave it empty for the latest release") + "."));
                        } else if (err.status === 403 || /missing capability/.test(err.message || "")) {
                            box = ucm.stateBox("error", "You cannot check the provider.",
                                err.message || "This needs the ucm_manage_content capability.");
                        } else {
                            box = ucm.stateBox("error", "The provider could not be reached.",
                                err.message + " Previously imported content remains available. Use offline import if this stack has no outbound access.");
                        }
                        ucm.clear(providerBox).appendChild(box);
                    }).always(function () { loadBtn.disabled = false; });
            } });
        renderSourceInfo();
        return el("div", { "class": "ucm-section" }, el("h3", { text: "Remote synchronization" }),
            el("div", { "class": "ucm-actions" }, el("div", { "class": "ucm-field" }, el("label", { "for": "ucm-source", text: "Content source" }), select)),
            sourceInfoBox,
            el("div", { "class": "ucm-actions" }, el("div", { "class": "ucm-field" }, el("label", { text: "Version pin (optional)" }), refInput), loadBtn),
            providerBox);
    }

    function importSection() {
        var file = el("input", { type: "file", accept: ".json,application/json", "aria-label": "Bundle file" });
        var btn = el("button", { "class": "btn btn-primary", type: "button", text: "Import bundle",
            onclick: function () {
                if (!file.files || !file.files.length) { ucm.clear(importBox).appendChild(ucm.stateBox("error", "Choose a bundle file first.")); return; }
                var reader = new FileReader();
                btn.disabled = true;
                ucm.clear(importBox).appendChild(el("div", { "class": "ucm-loading", text: "Validating and importing…" }));
                reader.onload = function () {
                    ucm.postRaw("import", reader.result).done(function (res) {
                        var t = res.job.totals || {};
                        ucm.clear(importBox).appendChild(ucm.stateBox(res.job.status === "succeeded" ? "info" : "error",
                            "Import " + res.job.status + ".",
                            "Added " + (t.added || 0) + ", updated " + (t.updated || 0) + ", unchanged " + (t.unchanged || 0) +
                            ", invalid " + (t.invalid || 0) + "."));
                        refresh();
                    }).fail(function (err) {
                        ucm.clear(importBox).appendChild(ucm.stateBox("error", "Import rejected.", err.message));
                    }).always(function () { btn.disabled = false; });
                };
                reader.onerror = function () { btn.disabled = false; ucm.clear(importBox).appendChild(ucm.stateBox("error", "The file could not be read.")); };
                reader.readAsText(file.files[0]);
            } });
        return el("div", { "class": "ucm-section" }, el("h3", { text: "Offline import" }),
            el("div", { "class": "ucm-sub", text: "Import a ucm-content-bundle file built with tools/ucm_cli.py build-bundle. " +
                "Every record is verified against its git blob hash, validated and normalized exactly like a remote sync." }),
            el("div", { "class": "ucm-actions" }, file, btn), importBox);
    }

    function fixtureSection() {
        var file = el("input", { type: "file", accept: ".json,application/json", "aria-label": "Fixture file" });
        var btn = el("button", { "class": "btn", type: "button", text: "Import fixtures",
            onclick: function () {
                if (!file.files || !file.files.length) {
                    ucm.clear(fixtureBox).appendChild(ucm.stateBox("error", "Choose a fixture file first."));
                    return;
                }
                var reader = new FileReader();
                btn.disabled = true;
                ucm.clear(fixtureBox).appendChild(el("div", { "class": "ucm-loading", text: "Importing fixtures…" }));
                reader.onload = function () {
                    var bundle;
                    try { bundle = JSON.parse(reader.result); }
                    catch (err) {
                        ucm.clear(fixtureBox).appendChild(ucm.stateBox("error", "The file is not valid JSON.", err.message));
                        btn.disabled = false;
                        return;
                    }
                    ucm.post("controltest/import", bundle).done(function (res) {
                        ucm.clear(fixtureBox).appendChild(ucm.stateBox("info", "Fixtures imported.",
                            (res.count || 0) + " fixture" + (res.count === 1 ? "" : "s") +
                            " for " + (res.provider || "the provider") +
                            ". Importing again replaces that provider's fixtures."));
                    }).fail(function (err) {
                        ucm.clear(fixtureBox).appendChild(ucm.stateBox("error", "Fixture import rejected.", err.message));
                    }).always(function () { btn.disabled = false; });
                };
                reader.onerror = function () {
                    btn.disabled = false;
                    ucm.clear(fixtureBox).appendChild(ucm.stateBox("error", "The file could not be read."));
                };
                reader.readAsText(file.files[0]);
            } });
        return el("div", { "class": "ucm-section" }, el("h3", { text: "Control-test fixtures" }),
            el("div", { "class": "ucm-sub", text: "Import a file built with tools/ucm_cli.py build-control-fixtures. " +
                "Needs the ucm_manage_content capability, the same as the REST import. A new import replaces that provider's fixtures. Run a control test from a deployed use case." }),
            el("div", { "class": "ucm-actions" }, file, btn), fixtureBox);
    }

    var REQUIREMENT_TYPES = ["sourcetype", "index", "addon", "product", "cim_model", "datamodel_acceleration", "field", "macro",
        "lookup", "data_source", "event_condition", "freshness", "version", "other"];
    var LEVELS = ["critical", "required", "recommended", "informational"];

    /* Use cases written in the app (D-099, D-113): assessed and deployed through the same workflow as other content. */
    function customSection() {
        var listBox = el("div", {});
        var previewBox = el("div", {});
        var message = el("div", {});
        var editing = { id: "" };
        var overrides = { drop: [], level: {}, add: [] };
        var title = el("input", { type: "text", maxlength: "200", "aria-label": "Title", id: "ucm-custom-title", "class": "ucm-input" });
        var spl = el("textarea", { rows: "6", "aria-label": "Search", id: "ucm-custom-spl", "class": "ucm-input ucm-mono", spellcheck: "false" });
        var description = el("textarea", { rows: "2", "aria-label": "Description", id: "ucm-custom-description", "class": "ucm-input" });
        var tags = el("input", { type: "text", "aria-label": "Tags", id: "ucm-custom-tags", "class": "ucm-input", placeholder: "comma separated" });
        var criticality = el("select", { "aria-label": "Criticality", id: "ucm-custom-criticality" },
            ucm.CRITICALITY.filter(function (c) { return c !== "unknown"; }).map(function (c) { return el("option", { value: c, text: c }); }));
        criticality.value = "medium";
        var domain = el("select", { "aria-label": "Domain", id: "ucm-custom-domain" },
            [el("option", { value: "", text: "other" })].concat(ucm.DOMAINS.filter(function (d) { return d !== "other"; })
                .map(function (d) { return el("option", { value: d, text: d }); })));
        var formTitle = el("h4", { text: "Write a use case" });
        var saveBtn = el("button", { "class": "btn btn-primary", type: "button", text: "Save use case" });
        var previewBtn = el("button", { "class": "btn", type: "button", text: "Check the search" });
        var clearBtn = el("button", { "class": "btn", type: "button", text: "New" });

        function payload() {
            var body = { title: title.value, spl: spl.value, description: description.value, criticality: criticality.value,
                tags: tags.value, requirement_overrides: overrides };
            if (domain.value) { body.domains = [domain.value]; }
            if (editing.id) { body.id = editing.id; }
            return body;
        }

        function reset() {
            editing.id = "";
            overrides = { drop: [], level: {}, add: [] };
            title.value = ""; spl.value = ""; description.value = ""; tags.value = "";
            criticality.value = "medium"; domain.value = "";
            saveBtn.textContent = "Save use case";
            formTitle.textContent = "Write a use case";
            ucm.clear(previewBox); ucm.clear(message);
        }

        function setLevel(req, value) {
            var base = req.level;
            overrides.drop = overrides.drop.filter(function (x) { return x !== req.req_id; });
            delete overrides.level[req.req_id];
            if (value === "ignore") { overrides.drop.push(req.req_id); } else if (value !== base) { overrides.level[req.req_id] = value; }
            preview();
        }

        function requirementTable(res) {
            var effective = {};
            (res.requirements || []).forEach(function (r) { effective[r.req_id] = r; });
            var rows = (res.derived || []).map(function (r) {
                var now = effective[r.req_id];
                var sel = el("select", { "aria-label": "Level of " + r.req_id }, LEVELS.concat(["ignore"]).map(function (l) {
                    return el("option", { value: l, text: l === "ignore" ? "ignore (do not check)" : l });
                }));
                sel.value = now ? now.level : "ignore";
                sel.addEventListener("change", function () { setLevel(r, sel.value); });
                return el("tr", {}, el("td", { text: r.type }), el("td", { "class": "ucm-mono", text: r.value }),
                    el("td", {}, sel), el("td", { "class": "ucm-sub", text: now && now.notes ? now.notes : r.notes || "read from the search" }));
            });
            overrides.add.forEach(function (a, i) {
                rows.push(el("tr", {}, el("td", { text: a.type }), el("td", { "class": "ucm-mono", text: a.value }),
                    el("td", { text: a.level }), el("td", {}, el("span", { "class": "ucm-sub", text: "added by you " }),
                        el("a", { href: "#", text: "remove", onclick: function (e) { e.preventDefault(); overrides.add.splice(i, 1); preview(); } }))));
            });
            var typeSel = el("select", { "aria-label": "New requirement type" }, REQUIREMENT_TYPES.map(function (t) { return el("option", { value: t, text: t }); }));
            typeSel.value = REQUIREMENT_TYPES[0];
            var valueIn = el("input", { type: "text", maxlength: "200", "aria-label": "New requirement value", placeholder: "e.g. Splunk_TA_windows" });
            var levelSel = el("select", { "aria-label": "New requirement level" }, LEVELS.map(function (l) { return el("option", { value: l, text: l }); }));
            levelSel.value = "required";
            var addBtn = el("button", { "class": "btn", type: "button", text: "Add requirement", onclick: function () {
                if (!valueIn.value.trim()) { return; }
                overrides.add.push({ type: typeSel.value, value: valueIn.value.trim(), level: levelSel.value });
                preview();
            } });
            return el("div", {},
                rows.length ? el("table", { "class": "ucm-table" }, el("thead", {}, el("tr", {}, el("th", { text: "Type" }), el("th", { text: "Value" }),
                    el("th", { text: "Level" }), el("th", { text: "Where it came from" }))), el("tbody", {}, rows)) : null,
                el("div", { "class": "ucm-actions" }, typeSel, valueIn, levelSel, addBtn));
        }

        function renderPreview(res) {
            ucm.clear(previewBox).appendChild(el("div", {},
                el("h4", { text: "What the app read from your search" }),
                el("div", { "class": "ucm-sub", text: "Commands: " + ((res.analysis.commands || []).join(", ") || "none") +
                    ". Indexes: " + ((res.analysis.indexes || []).join(", ") || "none") + ". Sourcetypes: " +
                    ((res.analysis.sourcetypes || []).join(", ") || "none") + "." }),
                (res.warnings || []).map(function (w) { return ucm.stateBox("warn", "Check this", w); }),
                (res.lint || []).slice(0, 5).map(function (l) { return ucm.stateBox("info", "Lint " + (l.rule || ""), l.message || ""); }),
                el("div", { "class": "ucm-sub", text: "Readiness checks each requirement against this environment, and also that Splunk accepts the search. " +
                    "Change a level, ignore one, or add what the search cannot show (an add-on, a product)." }),
                requirementTable(res)));
        }

        function preview() {
            if (!title.value.trim() || !spl.value.trim()) {
                ucm.clear(previewBox).appendChild(ucm.stateBox("error", "A title and a search are needed first."));
                return;
            }
            ucm.post("custom/preview", payload()).done(renderPreview).fail(function (err) {
                ucm.clear(previewBox).appendChild(ucm.stateBox("error", "The search could not be checked.", err.message));
            });
        }

        function loadList() {
            ucm.get("custom").done(function (res) {
                var items = res.items || [];
                if (!items.length) {
                    ucm.clear(listBox).appendChild(ucm.stateBox("empty", "No use cases of your own yet.", "Write one below, or import a bundle with provider \"custom\" above."));
                    return;
                }
                var body = el("tbody", {}, items.map(function (it) {
                    var r = it.readiness;
                    return el("tr", {},
                        el("td", {}, el("a", { href: "ucm_usecase?id=" + encodeURIComponent(it.content_id), text: it.title }),
                            el("div", { "class": "ucm-sub ucm-mono", text: it.content_id })),
                        el("td", {}, ucm.criticalityBadge(it.criticality)),
                        el("td", {}, it.provider_status === "active" ? (r ? ucm.readinessBadge(r.state) : ucm.badge("not assessed", "neutral")) : ucm.badge("retired", "neutral")),
                        el("td", { text: r && r.score !== null && r.score !== undefined ? String(r.score) : "" }),
                        el("td", {}, it.provider_status === "active" ? [el("button", { "class": "btn", type: "button", text: "Edit", onclick: function () { edit(it.content_id); } }), " ",
                            el("button", { "class": "btn", type: "button", text: "Retire", onclick: function () { retire(it); } })] : null));
                }));
                ucm.clear(listBox).appendChild(el("table", { "class": "ucm-table" }, el("thead", {}, el("tr", {},
                    el("th", { text: "Use case" }), el("th", { text: "Criticality" }), el("th", { text: "Readiness" }),
                    el("th", { text: "Score" }), el("th", { text: "" }))), body));
            }).fail(function (err) {
                ucm.clear(listBox).appendChild(ucm.stateBox("error", "Your use cases could not be listed.", err.message));
            });
        }

        function edit(contentId) {
            ucm.get("custom/get", { id: contentId }).done(function (rec) {
                reset();
                editing.id = rec.id;
                title.value = rec.title; spl.value = rec.spl; description.value = rec.description || "";
                tags.value = (rec.tags || []).join(", ");
                criticality.value = rec.criticality || "medium";
                domain.value = (rec.domains || [])[0] === "other" ? "" : (rec.domains || [])[0] || "";
                overrides = { drop: (rec.requirement_overrides.drop || []).slice(), level: Object.assign({}, rec.requirement_overrides.level),
                    add: (rec.requirement_overrides.add || []).slice() };
                saveBtn.textContent = "Save changes";
                formTitle.textContent = "Edit use case";
                preview();
                title.focus();
            }).fail(function (err) { ucm.clear(message).appendChild(ucm.stateBox("error", "Could not open the use case.", err.message)); });
        }

        function retire(it) {
            ucm.confirmAction("Retire this use case?", "\"" + it.title + "\" leaves the catalogue and its readiness result is removed. " +
                "The record is kept; saving it again brings it back.", "Retire", function () {
                    ucm.post("custom/retire", { id: it.content_id }).done(function () {
                        if (editing.id && it.content_id === "custom:UC-" + editing.id) { reset(); }
                        loadList();
                    }).fail(function (err) { ucm.clear(message).appendChild(ucm.stateBox("error", "Not retired.", err.message)); });
                }, true);
        }

        previewBtn.addEventListener("click", preview);
        clearBtn.addEventListener("click", reset);
        saveBtn.addEventListener("click", function () {
            ucm.clear(message);
            saveBtn.disabled = true;
            ucm.post("custom/save", payload()).done(function (res) {
                var a = res.assessment;
                var verdict = !a ? "" : a.state ? " Readiness: " + a.state.replace(/_/g, " ") + (a.score !== null && a.score !== undefined ? " (score " + a.score + ")" : "") + "."
                    : " Not assessed yet: " + (a.message || "run discovery first") + ".";
                ucm.clear(message).appendChild(ucm.stateBox("info", "Use case " + res.outcome + ".", res.outcome === "unchanged"
                    ? "Nothing differs from the saved version." : "It is in the catalogue as " + res.content_id + "." + verdict));
                editing.id = res.id;
                saveBtn.textContent = "Save changes";
                formTitle.textContent = "Edit use case";
                loadList();
            }).fail(function (err) {
                ucm.clear(message).appendChild(ucm.stateBox("error", "The use case was not saved.", err.message));
            }).always(function () { saveBtn.disabled = false; });
        });
        loadList();
        return el("div", { "class": "ucm-section" }, el("h3", { text: "Your own use cases" }),
            el("div", { "class": "ucm-sub", text: "Paste or type a search. SUNavigator reads the data it needs, lists it in the catalogue as provider Custom, " +
                "and checks it on the Readiness page like any other use case. Deploy it from the use case page through the same draft, approve and enable steps as other content. " +
                "Importing a bundle with provider \"custom\" above works too and never retires the use cases it does not list." }),
            listBox,
            formTitle,
            el("div", { "class": "ucm-actions" },
                el("div", { "class": "ucm-field" }, el("label", { "for": "ucm-custom-title", text: "Title" }), title),
                el("div", { "class": "ucm-field" }, el("label", { "for": "ucm-custom-criticality", text: "Criticality" }), criticality),
                el("div", { "class": "ucm-field" }, el("label", { "for": "ucm-custom-domain", text: "Domain" }), domain)),
            el("div", { "class": "ucm-field" }, el("label", { "for": "ucm-custom-spl", text: "Search (SPL)" }), spl),
            el("div", { "class": "ucm-field" }, el("label", { "for": "ucm-custom-description", text: "Description (optional)" }), description),
            el("div", { "class": "ucm-field" }, el("label", { "for": "ucm-custom-tags", text: "Tags (optional)" }), tags),
            el("div", { "class": "ucm-actions" }, previewBtn, saveBtn, clearBtn), message, previewBox);
    }

    function appPhrase(app, name) {
        if (!app) { return name + " unknown"; }
        if (app.state === "installed") { return name + " " + (app.version || "(version unknown)"); }
        if (app.state === "disabled") { return name + " " + (app.version || "") + " (disabled)"; }
        if (app.state === "not_installed") { return name + ": not installed"; }
        return name + ": unverified" + (app.reason ? " (" + app.reason + ")" : "");
    }

    function securityRow(sc) {
        if (!sc) { return []; }
        return [[el("dt", { text: "security content apps" }), el("dd", {},
            appPhrase(sc.es, "Enterprise Security"), "; ", appPhrase(sc.escu, "ESCU"), " ",
            el("span", { "class": "ucm-sub", text: sc.note || "" }))]];
    }

    function renderPlatform() {
        ucm.get("platform").done(function (p) {
            ucm.clear(platformCard).appendChild(el("div", {}, el("h3", { text: "Platform" }),
                el("div", { "class": "ucm-sub", text: p.platform + " " + p.version + (p.shc_member ? ", search head cluster member" : "") }),
                el("dl", { "class": "ucm-kv" }, p.capabilities.map(function (c) {
                    var roleDenied = c.evidence === "not readable by this role";
                    return [el("dt", { text: c.name.replace(/_/g, " ") }), el("dd", {},
                        roleDenied ? ucm.badge("not readable by this role", "neutral") : statusBadge(c.status),
                        roleDenied ? null : el("span", { "class": "ucm-sub", text: " " + (c.evidence || "") }))];
                }).concat(securityRow(p.security_content)).concat(p.kv_row_limit ? [[
                    el("dt", { text: "KV Store row bound" }),
                    el("dd", { "class": "ucm-mono", text: "max_rows_per_query = " + p.kv_row_limit +
                        "; catalogue = " + p.catalogue_size + (p.catalogue_capped ? " or more" : "") })
                ]] : []))));
        }).fail(function (err) {
            ucm.clear(platformCard).appendChild(ucm.stateBox("error", "Platform capabilities unavailable.", err.message));
        });
    }

    function reindexSection() {
        var message = el("div", {});
        function pollReindex(initial) {
            ucm.get("catalog/reindex").done(function (res) {
                var job = res && res.job;
                if (job && (job.status === "queued" || job.status === "running")) {
                    ucm.clear(message).appendChild(el("div", { "class": "ucm-loading", text: job.status === "queued"
                        ? "Reindex queued. The background worker starts it within about a minute." : "Reindexing…" }));
                    setTimeout(function () { pollReindex(false); }, 5000);
                    button.disabled = true;
                    return;
                }
                if (initial) { return; }
                button.disabled = false;
                if (job && job.status === "succeeded") {
                    var r = job.result || {};
                    ucm.clear(message).appendChild(ucm.stateBox("info", "Reindex finished.", "Re-derived " + (r.reindexed || 0) +
                        " summaries, skipped " + (r.skipped || 0) + "."));
                    loadHint();
                } else if (job && job.status === "failed") {
                    ucm.clear(message).appendChild(ucm.stateBox("error", "Reindex failed.", job.error || "unknown error"));
                } else {
                    ucm.clear(message);
                }
            }).fail(function (err) {
                if (initial) { return; }
                button.disabled = false;
                ucm.clear(message).appendChild(ucm.stateBox("error", "Reindex status unavailable.", err.message));
            });
        }
        var button = el("button", { "class": "btn", type: "button", text: "Reindex catalogue summaries", onclick: function () {
            ucm.confirmAction("Reindex the catalogue?",
                "Every summary is re-derived from the stored records, without any download. It runs in the background worker and takes about 5 seconds per 1,000 use cases. " +
                "Selections, readiness and deployments are not changed.", "Reindex", function () {
                    button.disabled = true;
                    ucm.clear(message).appendChild(el("div", { "class": "ucm-loading", text: "Reindex queued…" }));
                    ucm.post("catalog/reindex", {}, { background: "1" }).done(function () {
                        pollReindex(false);
                    }).fail(function (err) {
                        ucm.clear(message).appendChild(ucm.stateBox("error", "Reindex could not start.", err.message));
                        button.disabled = false;
                    });
                });
        } });
        pollReindex(true);
        return el("div", { "class": "ucm-section" }, el("h3", { text: "Catalogue summaries" }), reindexBox,
            ucm.fold("About reindexing", el("div", { "class": "ucm-sub", text: "Reindex re-derives the searchable summaries and the catalogue facets from the stored records. " +
                "Run it after an upgrade that adds filters. It needs the ucm_content_manager role." })),
            el("div", { "class": "ucm-actions" }, button), message);
    }

    function loadHint() {
        ucm.get("catalog/facets").done(function (f) {
            ucm.clear(reindexBox);
            var summary = f && f.summary;
            var note = ucm.reindexHint(summary, f && f.active);
            reindexBox.appendChild(note || el("div", { "class": "ucm-sub", text: summary
                ? "All active catalogue summaries are current (version " + summary.version + ")." : "" }));
        }).fail(function () { ucm.clear(reindexBox); });
    }

    function verifyResult(r) {
        var problems = r.modified_count + r.missing_count + r.restart_count;
        var lines = [r.chained + " of " + r.rows + " rows are chained" + (r.legacy ? " (" + r.legacy + " older rows from before the chain are not checked)" : "") + ".",
            "Head " + (r.head || "none") + ". Record it outside Splunk to also detect removal of the newest rows."];
        if (r.branches) { lines.push(r.branches + " rows were written at the same moment as another; that is normal and not a failure." +
            ((r.branch_rows || []).length ? " Rows that share a predecessor: " + r.branch_rows.map(function (m) { return m.action + " at " + m.time; }).join("; ") + "." : "")); }
        if (r.truncated) { lines.push("Only the first " + r.rows + " rows were checked."); }
        if (!problems) { return ucm.stateBox("info", "The audit chain is intact.", lines.join(" ")); }
        var found = [];
        if (r.modified_count) { found.push(r.modified_count + " row(s) were changed after they were written: " + r.modified.map(function (m) { return m.action + " at " + m.time; }).join("; ")); }
        if (r.missing_count) { found.push(r.missing_count + " row(s) follow a row that no longer exists: " + r.missing_predecessor.map(function (m) { return m.action + " at " + m.time; }).join("; ")); }
        if (r.restart_count) { found.push("the chain restarted " + r.restart_count + " time(s), for example after the previous row could not be read: " + r.restarts.map(function (m) { return m.time; }).join("; ")); }
        return ucm.stateBox("warn", "The audit chain has problems.", found.join(". ") + ". " + lines.join(" "));
    }

    function auditIntegrity() {
        var out = el("div", {});
        return el("div", { "class": "ucm-actions" }, el("button", { "class": "btn", type: "button", text: "Verify audit chain", onclick: function () {
            ucm.post("audit/verify", {}).done(function (r) { ucm.clear(out).appendChild(verifyResult(r)); })
                .fail(function (err) {
                    ucm.clear(out).appendChild(ucm.stateBox("error",
                        /missing capability/.test(err.message || "") ? "You cannot verify the audit chain." : "Could not verify the audit chain.",
                        err.message));
                });
        } }), ucm.fold("How verification works", el("span", { "class": "ucm-sub", text: "Each audit row carries a hash of itself and of the row before it. Verification finds an edited row or one removed from the middle." })), out);
    }

    function renderAudit() {
        ucm.get("audit", { limit: 15, prefix: "content." }).done(function (data) {
            var body = el("tbody", {});
            data.events.forEach(function (e) {
                body.appendChild(el("tr", {}, el("td", { text: e.time_iso }), el("td", { text: e.actor }),
                    el("td", { text: e.action }), el("td", { "class": "ucm-mono", text: e.object_id }), el("td", {}, e.outcome === "refused" ? ucm.badge("refused", "warn") : statusBadge(e.outcome))));
            });
            ucm.clear(auditBox).appendChild(el("div", { "class": "ucm-section" }, el("h3", { text: "Content audit trail" }),
                data.events.length ? el("table", { "class": "ucm-table" }, el("thead", {}, el("tr", {},
                    el("th", { text: "Time (UTC)" }), el("th", { text: "Actor" }), el("th", { text: "Action" }),
                    el("th", { text: "Object" }), el("th", { text: "Outcome" }))), body) : ucm.stateBox("empty", "No audit events yet."), auditIntegrity()));
            ucm.get("audit", { limit: 15, prefix: "refused." }).done(function (refused) {
                if (!refused.events.length) { return; }
                var rows = el("tbody", {});
                refused.events.forEach(function (e) {
                    var d = e.details || {};
                    rows.appendChild(el("tr", {}, el("td", { text: e.time_iso }), el("td", { text: e.actor }),
                        el("td", { text: e.action.replace(/^refused\./, "") }), el("td", { "class": "ucm-mono", text: e.object_id }),
                        el("td", { text: d.code || (d.scope ? "rate limited (" + d.scope + ")" : "") }),
                        el("td", { "class": "ucm-sub", text: d.message || "" })));
                });
                auditBox.appendChild(el("div", { "class": "ucm-section" }, el("h3", { text: "Refused requests" }),
                    el("div", { "class": "ucm-sub", text: "Governance requests that were refused. Repeats are written once per window and each user has an hourly limit ([audit] in ucm.conf)." }),
                    el("table", { "class": "ucm-table" }, el("thead", {}, el("tr", {}, ["Time (UTC)", "User", "Route", "Object", "Code", "Message"].map(function (t) { return el("th", { text: t }); }))), rows)));
            });
        }).fail(function () { ucm.clear(auditBox); });
    }

    function build(list) {
        providers = list && list.length ? list : FALLBACK_PROVIDERS;
        if (!providers.some(function (p) { return p.id === current; })) { current = providers[0].id; }
        ucm.clear(root);
        var sources = [el("div", { "class": "ucm-cards" }, stateCard, platformCard), boundBox];
        if (canManage()) {
            sources.push(providerSection(), importSection(), fixtureSection());
        } else {
            sources.push(ucm.readOnlyNote("Synchronising, importing, re-indexing and writing your own use cases need the ucm_manage_content capability. You can read the state of the catalogue here."));
        }
        sources.push(jobsBox);
        var list2 = [{ id: "sources", label: "Content sources", node: sources }];
        if (canManage()) {
            list2.push({ id: "custom", label: "Your own use cases", node: customSection() });
            list2.push({ id: "summaries", label: "Catalogue summaries", node: reindexSection() });
        }
        if (canAudit()) { list2.push({ id: "audit", label: "Audit trail", node: auditBox }); }
        root.appendChild(bar.node);
        root.appendChild(ucm.tabs({ param: "tab", tabs: list2 }).node);
        refresh();
        loadHint();
        renderPlatform();
        if (canAudit()) { renderAudit(); }
    }

    ucm.withMe(function (who) {
        me = who;
        ucm.get("providers").done(function (res) { build(res && res.providers); }).fail(function () { build(null); });
    });
}
