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
    var root = document.getElementById("ucm-usecase");
    var id = ucm.queryParams().id || "";
    var provider = {};
    var me = { can: function () { return true; } };

    function section(title) {
        var body = Array.prototype.slice.call(arguments, 1);
        return el("div", { "class": "ucm-section" }, el("h3", { text: title }), body);
    }

    function anchored(id, node) { node.setAttribute("id", id); return node; }

    function text(value, empty) {
        return value ? el("div", { "class": "ucm-pre", text: value })
            : el("div", { "class": "ucm-sub", text: empty || "Not provided by the content provider." });
    }

    function kv(pairs) {
        var dl = el("dl", { "class": "ucm-kv" });
        pairs.forEach(function (p) {
            if (p[1] === undefined || p[1] === null || p[1] === "") { return; }
            dl.appendChild(el("dt", { text: p[0] }));
            dl.appendChild(el("dd", {}, p[1] instanceof Node ? p[1] : String(p[1])));
        });
        return dl;
    }

    function spl(title, query) {
        if (!query) { return null; }
        var pre = el("pre", { "class": "ucm-spl", text: query });
        var copy = el("button", { "class": "btn", type: "button", text: "Copy", onclick: function () {
            if (navigator.clipboard) { navigator.clipboard.writeText(query); }
        } });
        return el("div", {}, el("div", { "class": "ucm-actions" }, el("strong", { text: title }), copy), pre);
    }

    function evidenceText(res) {
        var parts = [res.detail || ""];
        if (res.collapsed) {
            parts.unshift("Alternative sourcetype; the group is judged by its best member.");
        }
        if (res.via_mapping) {
            parts.push("Via " + res.via_mapping.origin + " mapping from " + res.via_mapping.value + ".");
        }
        return parts.join(" ");
    }

    function anyOf(r, res) {
        var group = (res && res.any_of) || (r.attributes && r.attributes.any_of);
        return group && group.length ? el("div", { "class": "ucm-sub", text: "any of: " + group.join(", ") }) : null;
    }

    var LEVEL_ORDER = ["critical", "required", "recommended"];
    var STATUS_ORDER = ["not_met", "unknown", "partial", "unverified", "met", "not_applicable"];
    var LEVEL_HELP = "How much the requirement matters. Critical: if checked and not met, the use case is blocked. " +
        "Required: if not met, the use case cannot be ready. Recommended: lowers the score only. Weights in the score are 3, 2 and 1.";
    var SOURCE_HELP = "Where the requirement came from: stated by the content provider, or derived from the SPL.";
    var CONFIDENCE_HELP = "How sure the app is that the requirement is real. Requirements derived from SPL are hypotheses with lower confidence and weight.";

    var POPULATED_KIND = { yes: "ok", no: "warn", unverified: "neutral" };
    var POPULATED_HELP = "Discovery ran one bounded search over the last 24 hours to see whether this data model holds " +
        "events. A model with no events makes the requirement partial, so the use case cannot be ready (D-097): check data ingestion " +
        "(are the sources sending data, do their add-ons tag events to this model, can the account read the indexes). " +
        "Unverified means the check did not run or did not finish (the reason is shown); it does not change the score.";

    function populatedChip(res) {
        if (!res || !res.populated) { return null; }
        var b = ucm.badge("populated: " + res.populated, POPULATED_KIND[res.populated] || "neutral");
        b.setAttribute("title", POPULATED_HELP);
        return b;
    }

    function populatedLine(rd) {
        var seen = {};
        var parts = [];
        ((rd && rd.results) || []).forEach(function (r) {
            if (r.type === "cim_model" && r.populated && !seen[r.value]) { seen[r.value] = true; parts.push(r.value + ": " + r.populated); }
        });
        return parts.length ? el("div", { "class": "ucm-sub", text: "Data model populated flags (a model with no events means the use case cannot be ready; check data ingestion. Unverified does not change the score): " + parts.join("; ") + "." }) : null;
    }

    var MACRO_STATUS_HELP = "Create a missing macro with Add macro under Missing macros (needs ucm_admin), or in Splunk; open How to create " +
        "this macro under the requirement for the steps. SUNavigator never changes a macro it did not create.";

    /* Help only: the provider names a macro but gives no definition, so the app cannot know what it should hold. */
    function macroHelp(r, res) {
        if (r.type !== "macro" || !res || res.status === "met") { return null; }
        var name = r.value;
        var arity = /\((\d+)\)\s*$/.exec(name || "");
        var reference = (provider.macroDefinitions || {})[String(name || "").replace(/\(\d+\)\s*$/, "")];
        var steps = [
            "In Splunk Web open Settings, then Advanced search, then Search macros, and choose New Search Macro.",
            "Destination app: the app whose searches use the macro. SUNavigator deploys searches into its own app, so create it there or share it with all apps (last step).",
            "Name: exactly " + name + (arity ? " (the number in brackets is the argument count, and the Arguments field lists that many names)" : "") + ".",
            reference
                ? "Definition: the provider's reference definition is shown below. It is a starting point; replace any index or sourcetype with the ones your data uses."
                : "Definition: the SPL fragment the macro stands for, for example an index and sourcetype constraint such as index=wineventlog. " +
                    "The content provider does not supply it, so take it from the content's own documentation or your data owner.",
            "Save, then in the macro's Permissions choose All apps if a search in another app uses it. App-only sharing shows here as partial.",
            "Run discovery again in Data Inventory so the requirement is re-checked."
        ];
        return el("details", { "class": "ucm-details" },
            el("summary", { text: "How to create this macro" }),
            el("ol", { "class": "ucm-sub" }, steps.map(function (s) { return el("li", { text: s }); })),
            reference ? el("pre", { "class": "ucm-pre ucm-mono", text: reference }) : null,
            el("div", { "class": "ucm-sub", text: "A macro with an empty or wrong definition would make this requirement read as met while the " +
                "search returns nothing, so check the definition against a test search before relying on it." }));
    }

    var MACRO_NAME = /^([A-Za-z0-9_][A-Za-z0-9_\-]{0,99})(?:\((\d{1,2})\))?$/;
    var macroFlash = "";

    /* Macro requirements of this use case that readiness does not count as met, one per name. */
    function missingMacros(uc) {
        var seen = {};
        return requirementRows(uc.requirements || [], uc.readiness).rows.filter(function (x) {
            if (x.r.type !== "macro" || (x.res && x.res.status === "met") || seen[x.r.value] || !MACRO_NAME.test(x.r.value || "")) { return false; }
            seen[x.r.value] = true;
            return true;
        }).map(function (x) { return { name: x.r.value, status: x.res ? x.res.status : null }; });
    }

    /* Add a missing macro (D-092): fill in, preview the exact stanza, target app and permissions, then confirm. */
    function macroForm(name, ucId, done) {
        var m = MACRO_NAME.exec(name);
        var arity = m[2] ? parseInt(m[2], 10) : 0;
        var reference = (provider.macroDefinitions || {})[m[1]];
        var argInputs = [];
        for (var i = 0; i < arity; i++) {
            var a = el("input", { "class": "ucm-input ucm-mono", type: "text", "aria-label": "Argument " + (i + 1) + " name" });
            a.placeholder = "argument " + (i + 1);
            argInputs.push(a);
        }
        var definition = el("textarea", { "class": "ucm-input ucm-mono", rows: "4", "aria-label": "Macro definition" });
        definition.value = reference || "";
        definition.placeholder = "for example index=wineventlog sourcetype=XmlWinEventLog";
        var sharing = el("select", { "aria-label": "Macro sharing" },
            el("option", { value: "global", text: "All apps (readiness reads it as met)" }),
            el("option", { value: "app", text: "SUNavigator only (readiness reads it as partial)" }));
        sharing.value = "global";
        var preview = el("div", {});
        var previewBtn = el("button", { "class": "btn", type: "button", text: "Preview macro" });
        var current = null;

        function body() {
            return { name: name, args: argInputs.map(function (x) { return x.value.trim(); }), definition: definition.value,
                sharing: sharing.value, use_case: ucId };
        }
        function invalidate() { current = null; ucm.clear(preview); }
        argInputs.concat([definition, sharing]).forEach(function (x) {
            x.addEventListener("input", invalidate);
            x.addEventListener("change", invalidate);
        });

        function showPreview(p) {
            current = p;
            ucm.clear(preview);
            var reviewed = el("input", { type: "checkbox", "aria-label": "I have reviewed the stanza, the target app and the permissions" });
            var create = el("button", { "class": "btn btn-primary", type: "button", text: "Create macro" });
            create.disabled = true;
            reviewed.addEventListener("change", function () { create.disabled = !(reviewed.checked && p.ok); });
            create.addEventListener("click", function () {
                if (create.disabled || current !== p) { return; }
                create.disabled = true;
                ucm.post("macros/create", Object.assign(body(), { confirm: p.confirm })).done(function (out) {
                    done("Created " + out.macro.stanza + " in " + out.macro.app + ". " + out.next);
                }).fail(function (err) { create.disabled = false; ucm.notify(err.message); });
            });
            preview.appendChild(el("div", {},
                p.ok ? ucm.stateBox("info", "Review before creating.", "This is exactly what SUNavigator writes. Nothing is written until you confirm.")
                    : ucm.stateBox("error", "This macro cannot be created.", p.problems.join(" ")),
                kv([["Target app", p.app], ["Sharing", p.sharing === "global" ? "global (all apps)" : "app (SUNavigator only)"],
                    ["Owner", p.owner], ["Read", p.perms.read.join(", ")], ["Write", p.perms.write.join(", ")]]),
                el("div", { "class": "ucm-sub", text: "macros.conf in " + p.app + "/local:" }),
                el("pre", { "class": "ucm-pre ucm-mono", text: p.conf }),
                el("div", { "class": "ucm-sub", text: "Permissions (local.meta):" }),
                el("pre", { "class": "ucm-pre ucm-mono", text: p.meta }),
                p.conflicts.length ? el("ul", { "class": "ucm-sub" }, p.conflicts.map(function (c) {
                    return el("li", { text: "Existing: " + c.name + " in " + c.app + " (" + c.sharing + (c.owner ? ", owner " + c.owner : "") + ")" });
                })) : null,
                p.warnings.length ? el("ul", { "class": "ucm-sub" }, p.warnings.map(function (w) { return el("li", { text: "Warning: " + w }); })) : null,
                p.lint.length ? el("ul", { "class": "ucm-sub" }, p.lint.map(function (f) { return el("li", { text: "SPL check: " + f.message }); })) : null,
                p.ok ? el("label", { "class": "ucm-sub" }, reviewed, " I have reviewed the stanza, the target app and the permissions.") : null,
                p.ok ? create : null));
        }

        previewBtn.addEventListener("click", function () {
            invalidate();
            previewBtn.disabled = true;
            ucm.post("macros/preview", body()).done(function (p) { previewBtn.disabled = false; showPreview(p); })
                .fail(function (err) { previewBtn.disabled = false; ucm.clear(preview).appendChild(ucm.stateBox("error", "Preview failed.", err.message)); });
        });

        return el("div", { "class": "ucm-card" },
            el("div", {}, el("strong", { text: "Add macro " }), el("span", { "class": "ucm-mono", text: name })),
            el("div", { "class": "ucm-sub", text: reference
                ? "The definition starts from the provider's reference; replace any index or sourcetype with the ones your data uses."
                : "The provider gives no definition. Enter the SPL fragment the macro stands for, from the content's documentation or your data owner." }),
            argInputs.length ? el("div", { "class": "ucm-field" }, el("label", { text: "Argument names" }), argInputs) : null,
            el("div", { "class": "ucm-field" }, el("label", { text: "Definition" }), definition),
            el("div", { "class": "ucm-field" }, el("label", { text: "Sharing" }), sharing),
            previewBtn, preview);
    }

    function macroBox(uc) {
        var state = uc.macro_creation || {};
        var created = state.created || [];
        var names = {};
        (uc.requirements || []).concat((uc.readiness && uc.readiness.results) || []).forEach(function (r) {
            if (r.type === "macro") { names[r.value] = true; }
        });
        var ours = created.filter(function (n) { return names[n]; });
        var missing = missingMacros(uc).filter(function (x) { return ours.indexOf(x.name) < 0; });
        if (!missing.length && !ours.length) { return null; }
        var holder = el("div", {});
        var message = el("div", { "class": "ucm-sub", role: "status", text: macroFlash });
        macroFlash = "";
        function finished(text) { macroFlash = text; load(); }
        var note = !state.enabled ? "Creating macros from SUNavigator is switched off by an administrator ([macros] create_enabled). Create them in Splunk; see How to create this macro under each requirement."
            : (!state.can_create ? "Creating a macro here needs the ucm_admin capability. Otherwise create it in Splunk; see How to create this macro under each requirement." : "");
        missing.forEach(function (x) {
            var open = el("button", { "class": "btn", type: "button", text: "Add macro" });
            var slot = el("div", {});
            open.disabled = !state.can_create;
            open.addEventListener("click", function () {
                if (open.disabled) { return; }
                open.disabled = true;
                slot.appendChild(macroForm(x.name, uc.content_id, finished));
            });
            holder.appendChild(el("div", { "class": "ucm-toolbar" }, el("span", { "class": "ucm-mono", text: x.name }),
                x.status ? ucm.statusBadge(x.status) : ucm.badge("not assessed", "neutral"), open));
            holder.appendChild(slot);
        });
        ours.forEach(function (n) {
            var remove = el("button", { "class": "btn", type: "button", text: "Remove macro" });
            var sure = el("button", { "class": "btn btn-danger", type: "button", text: "Confirm removal" });
            sure.hidden = true;
            remove.disabled = !state.admin;
            remove.addEventListener("click", function () { if (!remove.disabled) { sure.hidden = false; } });
            sure.addEventListener("click", function () {
                if (sure.hidden) { return; }
                sure.disabled = true;
                ucm.post("macros/remove", { name: n }).done(function () { finished("Removed " + n + ". Run discovery so readiness sees the change."); })
                    .fail(function (err) { sure.disabled = false; ucm.notify(err.message); });
            });
            holder.appendChild(el("div", { "class": "ucm-toolbar" }, el("span", { "class": "ucm-mono", text: n }),
                ucm.badge("created by SUNavigator", "info"), remove, sure));
        });
        return el("div", { "class": "ucm-card", id: "ucm-macros" },
            el("strong", { text: "Missing macros" }),
            el("div", { "class": "ucm-sub", text: "SUNavigator can create a missing macro in its own app after you review the exact stanza and permissions. " +
                "It never overwrites a macro that exists in any app, and removes only macros it created and nobody changed since. Readiness updates after the next discovery." }),
            note ? el("div", { "class": "ucm-sub", text: note }) : null,
            holder, message);
    }

    var HINTS = {
        sourcetype: {
            not_found: "No index returned this sourcetype in the discovery window. Check that the source is sending and its add-on is installed, then run discovery again.",
            no_longer_seen: "It was seen before but not in the last discovery. Check that the source is still sending.",
            stale: "Events exist but are old. Check the forwarder, the input and any time stamp problem.",
            sourcetype_not_seen: "The sourcetype was not seen, so nothing more can be checked. Check the data source first."
        },
        index: {
            not_found: "The index is not defined on this instance. Create it, or map this requirement to the index your data uses.",
            index_unavailable: "The scheduled account cannot read this index. Give its role access to it; for a role from LDAP or SAML, change the group mapping instead.",
            index_empty: "The index exists but holds no events in the discovery window. Check ingestion into it."
        },
        cim_model: {
            model_missing: "The data model is not installed. Install the Splunk Common Information Model add-on.",
            model_empty: "The model is installed but has no events in the last 24 hours, so the use case cannot be ready. Check that the add-ons which feed it send data and tag events for this model, and that the scheduled account can read its indexes. Then run discovery again.",
            not_accelerated: "The model is not accelerated. Enable acceleration in the model's settings if the search needs it."
        },
        field: {
            sampled_absent: "The field was not found in sampled events. Check the add-on's field extractions and the sourcetype.",
            not_sampled: "Run validation on this use case to sample the field."
        },
        event_condition: {
            event_not_seen: "None of this event type was seen. Normal for a rare event; otherwise check the add-on's input settings."
        },
        macro: { app_scoped: "The macro is shared only inside its app. Share it with all apps so the scheduled search can read it." },
        addon: { not_installed: "Install this add-on from Splunkbase, or map the requirement to the add-on you use.",
            version_below_minimum: "Upgrade the add-on to the version the content needs." },
        "*": {
            not_found: "Not found by discovery. Check the name, then run discovery again.",
            not_checked: "Not checked yet. Run discovery.",
            not_parsed: "Not parsed yet. Run validation on this use case.",
            parse_error: "Splunk could not parse the search. Fix the SPL or the missing macro or lookup it names.",
            internal_not_scanned: "Internal indexes are not scanned by default. Include them in discovery if you need this checked."
        }
    };
    var SEARCH_NAME = /^[A-Za-z0-9_][A-Za-z0-9_.:\-\/*]{0,199}$/;
    var SEARCH_INDEX = /^[A-Za-z0-9_*][A-Za-z0-9_\-*]{0,99}$/;
    var SEARCH_FIELD = /^[A-Za-z_][\w.\-]{0,99}$/;
    var SEARCH_VALUE = /^[A-Za-z0-9_.:\-\/ ]{1,100}$/;

    /* A bounded search the viewer can run to look at the data behind a requirement. Built from checked pieces only. */
    function requirementSearch(r, res) {
        var v = r.value || "";
        var seen = (res && res.observed && res.observed[0]) || {};
        var attrs = r.attributes || {};
        if (r.type === "sourcetype" && SEARCH_NAME.test(v)) {
            return { label: "Open in Search: which indexes hold it", spl: '| tstats count where index=* sourcetype="' + v + '" by index, sourcetype' };
        }
        if (r.type === "index" && SEARCH_INDEX.test(v)) {
            return { label: "Open in Search: what the index holds", spl: '| tstats count where index="' + v + '" by sourcetype' };
        }
        if (r.type === "cim_model" && SEARCH_NAME.test(v)) {
            return { label: "Open in Search: events in the model", spl: "| tstats summariesonly=false count from datamodel=" + v + " by sourcetype" };
        }
        if (r.type === "lookup" && SEARCH_NAME.test(v)) {
            return { label: "Open in Search: look at the lookup", spl: "| inputlookup " + v + " | head 20" };
        }
        if (r.type === "macro" && /^[A-Za-z0-9_]+(\(\d+\))?$/.test(v)) {
            return { label: "Open in Search: where the macro is defined",
                spl: '| rest splunk_server=local /servicesNS/-/-/configs/conf-macros count=0 | search title="' + v +
                    '" | table title definition eai:acl.app eai:acl.sharing' };
        }
        if (r.type === "event_condition" && SEARCH_NAME.test(attrs.sourcetype || "") && SEARCH_FIELD.test(attrs.field || "") &&
                SEARCH_VALUE.test(attrs.value || "") && SEARCH_INDEX.test(seen.index || "")) {
            return { label: "Open in Search: events of this type",
                spl: '| search index=' + seen.index + ' sourcetype="' + attrs.sourcetype + '" "' + attrs.value + '" ' + attrs.field + '="' +
                    attrs.value + '" earliest=-30d | head 20' };
        }
        if (r.type === "field" && SEARCH_FIELD.test(v) && SEARCH_NAME.test(seen.sourcetype || "") && SEARCH_INDEX.test(seen.index || "")) {
            return { label: "Open in Search: sample values of the field",
                spl: "| search index=" + seen.index + ' sourcetype="' + seen.sourcetype + '" ' + v + "=* earliest=-24h | head 20 | table _time " + v };
        }
        return null;
    }

    function searchLink(found) {
        var base = appViewUrl("search", "search");
        if (!found || !base) { return null; }
        var guard = ucm.searchGuard(found.spl, null, "", false);
        if (!guard.ok) { return null; }
        return el("a", { href: base + "?q=" + encodeURIComponent(found.spl) + "&earliest=-24h&latest=now", target: "_blank",
            rel: "noopener noreferrer", text: found.label, title: "Opens Search in a new tab with a bounded search. SUNavigator does not run it; you do, with your own permissions." });
    }

    function resolutionHelp(r, res) {
        if (!res || ["not_met", "partial", "unverified", "unknown"].indexOf(res.status) < 0) { return null; }
        var hint = ((HINTS[r.type] || {})[res.code]) || HINTS["*"][res.code] || "";
        var link = searchLink(requirementSearch(r, res));
        if (!hint && !link) { return null; }
        return el("div", { "class": "ucm-sub ucm-resolution" },
            hint ? el("div", { text: "What to check: " + hint }) : null, link ? el("div", {}, link) : null);
    }

    function requirementRow(r, res) {
        var evidence = res ? evidenceText(res) : (r.notes || "");
        return el("tr", {},
            el("td", { text: r.type }),
            el("td", { "class": "ucm-mono" }, r.value, anyOf(r, res)),
            el("td", {}, ucm.badge(r.level, r.level === "critical" ? "critical" : (r.level === "required" ? "high" : "neutral"))),
            el("td", { text: r.source.replace("_", " ") }),
            el("td", { text: r.confidence }),
            el("td", { "title": r.type === "macro" ? MACRO_STATUS_HELP : null },
                res ? ucm.statusBadge(res.status) : ucm.badge("not assessed", "neutral")),
            el("td", { "class": "ucm-sub" }, evidence, populatedChip(res), resolutionHelp(r, res), macroHelp(r, res),
                res && res.observed && res.observed.length
                    ? el("details", { "class": "ucm-details" }, el("summary", { text: "Observed (" + res.observed.length + ")" }),
                        el("pre", { "class": "ucm-pre ucm-mono", text: res.observed.map(function (o) {
                            return Object.keys(o).filter(function (k) { return o[k] !== null && o[k] !== undefined && o[k] !== ""; })
                                .map(function (k) { return k + "=" + o[k]; }).join("  ");
                        }).join("\n") }))
                    : null));
    }

    function requirementsHead() {
        var head = el("tr", {});
        head.appendChild(el("th", { text: "Type" }));
        head.appendChild(el("th", { text: "Requirement" }));
        head.appendChild(ucm.helpHeader("Level", LEVEL_HELP));
        head.appendChild(ucm.helpHeader("Source", SOURCE_HELP));
        head.appendChild(ucm.helpHeader("Confidence", CONFIDENCE_HELP));
        head.appendChild(ucm.helpHeader("Status", "Result of checking this requirement against the inventory. Hover a status for its meaning."));
        head.appendChild(el("th", { text: "Evidence" }));
        return el("thead", {}, head);
    }

    /* Order rows so the ones that need attention come first; ties keep the provider's order. */
    function sortRequirements(rows, by) {
        var primary = by === "level" ? LEVEL_ORDER : STATUS_ORDER;
        var secondary = by === "level" ? STATUS_ORDER : LEVEL_ORDER;
        function rank(list, v) { var i = list.indexOf(v); return i < 0 ? list.length : i; }
        function key(row, which) {
            return which === "level" ? row.r.level : (row.res ? row.res.status : "unassessed");
        }
        return rows.map(function (row, i) { row.i = i; return row; }).sort(function (x, y) {
            return rank(primary, key(x, by)) - rank(primary, key(y, by)) ||
                rank(secondary, key(x, by === "level" ? "status" : "level")) - rank(secondary, key(y, by === "level" ? "status" : "level")) ||
                x.i - y.i;
        });
    }

    function groupLabel(by, value) {
        if (by === "level") { return value; }
        return value === "unassessed" ? "not assessed" : ({ not_met: "not met", not_applicable: "n/a", unverified: "not verified" }[value] || value);
    }

    /*
     * Rows for the table: each requirement with its result, plus results that have no requirement of their
     * own (the SPL validity check). Readiness counts cover both, so the table must too.
     */
    function requirementRows(reqs, readiness) {
        var byId = {};
        var results = (readiness && readiness.results) || [];
        results.forEach(function (r) { byId[r.req_id] = r; });
        var known = {};
        var rows = reqs.map(function (r) { known[r.req_id] = true; return { r: r, res: byId[r.req_id] }; });
        var extra = results.filter(function (res) { return !known[res.req_id]; }).map(function (res) {
            return { r: { req_id: res.req_id, type: res.type, value: res.value, level: res.level, source: res.source || "derived_spl",
                confidence: res.confidence || "", notes: "" }, res: res, extra: true };
        });
        return { rows: rows.concat(extra), extra: extra.length };
    }

    function requirementsTable(reqs, readiness) {
        var built = requirementRows(reqs, readiness);
        var rows = built.rows;
        if (!rows.length) { return text("", "No requirements could be derived from this record."); }
        var by = readiness ? "status" : "level";
        var holder = el("div", {});
        var grouping = el("select", { "aria-label": "Group requirements by", onchange: function () { draw(grouping.value); } },
            el("option", { value: "status", text: "status" }), el("option", { value: "level", text: "level" }),
            el("option", { value: "none", text: "no grouping" }));
        grouping.value = by;

        function draw(mode) {
            ucm.clear(holder);
            if (mode === "none") {
                holder.appendChild(el("table", { "class": "ucm-table" }, requirementsHead(),
                    el("tbody", {}, rows.map(function (row) { return requirementRow(row.r, row.res); }))));
                return;
            }
            var sorted = sortRequirements(rows.slice(), mode);
            var groups = [];
            sorted.forEach(function (row) {
                var k = mode === "level" ? row.r.level : (row.res ? row.res.status : "unassessed");
                if (!groups.length || groups[groups.length - 1].key !== k) { groups.push({ key: k, rows: [] }); }
                groups[groups.length - 1].rows.push(row);
            });
            groups.forEach(function (g) {
                holder.appendChild(el("h4", { "class": "ucm-group", text: groupLabel(mode, g.key) + " (" + g.rows.length + ")" }));
                holder.appendChild(el("table", { "class": "ucm-table" }, requirementsHead(),
                    el("tbody", {}, g.rows.map(function (row) { return requirementRow(row.r, row.res); }))));
            });
        }
        draw(by);
        return el("div", {}, el("div", { "class": "ucm-actions" }, el("label", { text: "Group by " }, grouping),
            el("span", { "class": "ucm-sub", text: reqs.length + " requirements" + (built.extra
                ? " and " + built.extra + " additional check" + (built.extra > 1 ? "s" : "") + " (for example whether the SPL has been parsed)" : "") })), holder);
    }

    function readinessBox(uc) {
        var rd = uc.readiness;
        var assessBtn = me.can("ucm_run_discovery") ? el("button", { "class": "btn", type: "button", text: rd ? "Re-assess now" : "Assess now",
            onclick: function () {
                this.disabled = true;
                ucm.post("readiness/assess", { id: uc.content_id }).done(function () { load(); })
                    .fail(function (err) { ucm.notify(err.message); });
            } }) : null;
        if (!rd) {
            return el("div", {}, ucm.stateBox("info", "Readiness: not assessed",
                "This use case has not been evaluated against this deployment yet. Assessment runs automatically after " +
                "environment discovery."),
                assessBtn ? el("div", { "class": "ucm-actions" }, assessBtn) : null);
        }
        var counts = rd.counts || {};
        var box = el("div", { "class": "ucm-card" },
            el("div", { "class": "ucm-readiness-head" },
                el("strong", { text: "Readiness" }), ucm.readinessBadge(rd.state),
                el("span", { "class": "ucm-big", text: rd.score === null || rd.score === undefined ? "–" : rd.score + " / 100" }),
                el("span", { "class": "ucm-sub", text: "coverage " + Math.round((rd.coverage || 0) * 100) + "%" }),
                rd.stale ? ucm.badge("stale: " + rd.stale_reasons.join(", "), "warn") : null,
                assessBtn),
            el("div", { "class": "ucm-sub", text: ucm.resultSummary(counts, rd.unverified) +
                ". Evaluated " + rd.evaluated_at + " UTC against discovery " +
                (rd.discovery_at || "–") + "." }),
            rd.data_evidence ? el("div", { "class": "ucm-readiness-head" },
                el("strong", { text: "Data" }), ucm.dataBadge(rd.data_state),
                el("span", { "class": "ucm-sub", text: rd.data_evidence.seen + " seen, " +
                    (rd.data_evidence.missing_count + rd.data_evidence.stale_count) + " missing or stale, " +
                    rd.data_evidence.unverified + " not verified" +
                    ((rd.data_evidence.missing || []).length ? ": " + rd.data_evidence.missing.slice(0, 3).map(function (m) {
                        return m.type + " " + m.value; }).join(", ") : "") + ". Shown apart from the readiness state; an installed data model with no events is the exception (D-097)." })) : null,
            rd.blockers && rd.blockers.length ? el("div", {}, el("strong", { text: "Blocked by critical requirement: " }),
                rd.blockers.map(function (b) { return ucm.badge(b.type + ": " + b.value, "critical"); })) : null,
            rd.gaps && rd.gaps.length ? el("div", {}, el("strong", { text: "Unmet required: " }),
                rd.gaps.map(function (g) { return ucm.badge(g.type + ": " + g.value, "high"); })) : null,
            populatedLine(rd),
            ucm.fold("Why this is not a guarantee", el("div", { "class": "ucm-sub", text: "Readiness is inventory and validation evidence, not a guarantee that the search returns results." })));
        return box;
    }

    function setIntent(uc, intent) {
        ucm.post("selections", { id: uc.content_id, intent: intent }).done(load).fail(function (err) {
            ucm.notify(err.message);
        });
    }

    function selectionBox(uc) {
        var sel = uc.selection;
        return el("div", { "class": "ucm-card" },
            el("div", { "class": "ucm-readiness-head" },
                el("strong", { text: "Selection" }),
                sel ? ucm.badge(sel.intent, sel.intent === "select" ? "ok" : "info") : ucm.badge("not selected", "neutral")),
            el("div", { "class": "ucm-actions" },
                el("button", { "class": "btn btn-primary", type: "button", text: "Select", onclick: function () { setIntent(uc, "select"); } }),
                el("button", { "class": "btn", type: "button", text: "Bookmark", onclick: function () { setIntent(uc, "bookmark"); } }),
                el("button", { "class": "btn", type: "button", text: "Defer", onclick: function () { setIntent(uc, "defer"); } }),
                el("button", { "class": "btn", type: "button", text: "Reject", onclick: function () { setIntent(uc, "reject"); } }),
                sel ? el("button", { "class": "btn", type: "button", text: "Clear", onclick: function () {
                    ucm.post("selections/delete", { id: uc.content_id }).done(load);
                } }) : null),
            el("div", { "class": "ucm-sub", text: "Your selection is stored per user and is not changed by content sync." }));
    }

    function validationBox(uc) {
        var v = uc.validation;
        var parseLine = v
            ? (v.parse_ok ? "Parsed: " + (v.commands || []).join(", ") : ("Parse failed: " + (v.parse_error || "")))
            : "Not parsed yet.";
        if (v && v.side_effects && v.side_effects.length) {
            parseLine += " Side-effect commands (preview refused): " + v.side_effects.join(", ");
        }
        if (v && v.review_commands && v.review_commands.length) {
            parseLine += " Commands needing review (preview refused, approval needs acknowledgment): " + v.review_commands.join(", ");
        }
        var previewLine = (v && v.preview)
            ? ("Last preview: " + v.preview.event_count + " events (" + v.preview.earliest + " → " + v.preview.latest +
                "). Event payloads are not stored.")
            : "No preview run.";
        return el("div", { "class": "ucm-card" },
            el("div", { "class": "ucm-readiness-head" }, el("strong", { text: "SPL validation" }),
                v ? (v.parse_ok ? ucm.badge("parsed", "ok") : ucm.badge("parse failed", "error")) : ucm.badge("not validated", "neutral")),
            el("div", { "class": "ucm-sub", text: parseLine }),
            v && v.lint === undefined ? el("div", { "class": "ucm-sub", text: "SPL lint has not run for this validation; run Parse and sample fields again to check." }) : null,
            v ? ucm.lintBox(v.lint) : null,
            el("div", { "class": "ucm-sub", text: previewLine }),
            !me.can("ucm_run_discovery") ? ucm.readOnlyNote("Parsing and previewing need the ucm_run_discovery capability.") : el("div", { "class": "ucm-actions" },
                el("button", { "class": "btn btn-primary", type: "button", text: "Parse and sample fields",
                    onclick: function () {
                        this.disabled = true;
                        ucm.post("validate", { id: uc.content_id, sample: true }).done(load)
                            .fail(function (err) { ucm.notify(err.message); });
                    } }),
                el("button", { "class": "btn", type: "button", text: "Bounded preview",
                    onclick: function () {
                        this.disabled = true;
                        ucm.post("preview", { id: uc.content_id }).done(load)
                            .fail(function (err) { ucm.notify(err.message); });
                    } })),
            ucm.fold("What the preview does and refuses", el("div", { "class": "ucm-sub", text: "Preview forces a short time window and a result cap. Searches with delete, outputlookup, collect, script or similar commands are refused, and so are searches with map, savedsearch, rest or commands outside SUN's read-only list. Field sampling uses a constructed fieldsummary, not the imported pipeline." })));
    }

    /* One sentence per notification, shown to the approver and in the acknowledgment dialog. */
    function actionLines(actions) {
        var lines = [];
        if (actions && actions.email) {
            lines.push("An email to " + actions.email.to.join(", ") +
                (actions.email.subject ? ", subject \"" + actions.email.subject + "\"" : "") +
                (actions.email.message ? ", message \"" + actions.email.message + "\"" : "") +
                (actions.email.include_link ? ", with a link to the results" : "") + ". Results are never attached.");
        }
        if (actions && actions.webhook) { lines.push("A webhook call to " + actions.webhook.url + "."); }
        return lines;
    }

    function actionsBox(latest) {
        var lines = actionLines(latest.actions);
        if (!lines.length) { return null; }
        var box = ucm.stateBox("warn", "Notifications on this revision",
            "Sent when the alert fires and the search is enabled. " + (latest.actions_acknowledged_by
                ? "Acknowledged by " + latest.actions_acknowledged_by + "." : "Not yet acknowledged by an approver."));
        box.appendChild(el("ul", { "class": "ucm-sub" }, lines.map(function (l) { return el("li", { text: l }); })));
        return box;
    }

    function notificationFields(cur, policy) {
        var acts = cur.actions || {};
        var emailPolicy = (policy.email_domains || []).length > 0;
        var hookPolicy = (policy.webhook_hosts || []).length > 0;
        function box(checked, disabled) {
            var c = el("input", { type: "checkbox" });
            c.checked = !!checked;
            c.disabled = !!disabled;
            return c;
        }
        function text(value) { var i = el("input", { "class": "ucm-input", type: "text" }); i.value = value || ""; return i; }
        var emailOn = box(acts.email, !emailPolicy);
        var emailTo = text(acts.email ? acts.email.to.join(", ") : "");
        emailTo.placeholder = "soc@" + ((policy.email_domains || [])[0] || "example.com");
        var emailSubject = text(acts.email ? acts.email.subject : "");
        emailSubject.placeholder = "optional, e.g. Alert: $name$";
        var emailMessage = text(acts.email ? acts.email.message : "");
        emailMessage.placeholder = "optional";
        var hookOn = box(acts.webhook, !hookPolicy);
        var hookUrl = text(acts.webhook ? acts.webhook.url : "");
        hookUrl.placeholder = "https://" + ((policy.webhook_hosts || [])[0] || "hooks.example.com") + "/...";
        var hint = [];
        if (!policy.enabled) { hint.push("Alert actions are turned off by an administrator."); }
        else {
            hint.push(emailPolicy ? "Email allowed to: " + policy.email_domains.join(", ") + "." : "Email is off: an administrator has not listed permitted mail domains.");
            hint.push(hookPolicy ? "Webhooks allowed to: " + policy.webhook_hosts.join(", ") + "." : "Webhooks are off: an administrator has not listed permitted hosts.");
        }
        var node = el("div", {},
            el("div", {}, el("label", {}, emailOn, " Send an email")), kv([["To (comma separated)", emailTo], ["Subject", emailSubject], ["Message", emailMessage]]),
            el("div", {}, el("label", {}, hookOn, " Call a webhook")), kv([["URL", hookUrl]]),
            el("div", { "class": "ucm-sub", text: hint.join(" ") + " Needs Type = Alert and a 'Suppress repeats for' period. " +
                "The approver sees every recipient and must acknowledge them; results are never attached." }));
        return {
            node: policy.enabled === false ? el("div", { "class": "ucm-sub", text: hint.join(" ") }) : node,
            collect: function () {
                var out = {};
                if (policy.enabled === false) { return out; }
                if (emailOn.checked) { out.email = { to: emailTo.value, subject: emailSubject.value, message: emailMessage.value, include_link: true }; }
                if (hookOn.checked) { out.webhook = { url: hookUrl.value }; }
                return out;
            }
        };
    }

    var ACTION_LABELS = { submit: "Submit for approval", approve: "Approve", reject: "Reject", deploy: "Deploy (disabled)",
        enable: "Enable", disable: "Disable", rollback: "Roll back", retire: "Retire", verify: "Verify now",
        controltest: "Run control test", withdraw: "Withdraw approval", cancel_enable: "Cancel enable request", outcome: "Set outcome" };

    function actionLabel(action, view) {
        var dep = view && view.deployment;
        var settings = (view && view.settings) || {};
        if (action === "enable" && settings.enable_second_person) {
            return dep && dep.enable_request_active ? "Confirm enable (asked by " + dep.enable_request.by + ")" : "Request enable";
        }
        return ACTION_LABELS[action] || action;
    }

    function runAction(uc, dep, action) {
        var body = { id: uc.content_id };
        var settings = dep.settings || {};
        var label = actionLabel(action, dep);
        var revs = (dep.deployment && dep.deployment.revisions) || [];
        var review = (revs[revs.length - 1] || {}).review_commands || [];
        var decides = action === "approve" || (action === "submit" && settings.require_approval === false);
        var needsAck = review.length && decides;
        var latestActions = (revs[revs.length - 1] || {}).actions || {};
        var needsActionsAck = decides && (latestActions.email || latestActions.webhook);

        function send() {
            ucm.post("deployment/" + action, body).done(load).fail(function (err) { ucm.notify(err.message); });
        }
        function acknowledgeActions() {
            if (!needsActionsAck) { send(); return; }
            ucm.confirmAction("Notifications need review",
                "When this alert fires it will send: " + actionLines(latestActions).join(" ") +
                " Confirm these destinations are correct and permitted. Your acknowledgment is recorded in the audit trail.",
                "I reviewed them", function () {
                    body.acknowledge_actions = true;
                    send();
                });
        }
        function acknowledgeThenSend() {
            if (!needsAck) { acknowledgeActions(); return; }
            ucm.confirmAction("Commands need review",
                "This search runs commands SUN cannot verify as read-only: " + review.join(", ") +
                ". They can run other searches or reach data the SPL does not show. Confirm you reviewed them. " +
                "Your acknowledgment is recorded in the audit trail.", "I reviewed them", function () {
                    body.acknowledge_commands = true;
                    acknowledgeActions();
                });
        }

        if (action === "enable") {
            var rd = uc.readiness ? uc.readiness.state : "not_assessed";
            var access = dep.scheduler_access || {};
            var readinessBlocked = (settings.block_enable_states || []).indexOf(rd) >= 0;
            if (readinessBlocked || access.status === "not_met") {
                var why = (readinessBlocked ? "Readiness is " + rd + ". " : "") +
                    (access.status === "not_met" ? access.detail + " " : "") + "The override reason is audited.";
                if (settings.override_days) { why += " The override expires after " + settings.override_days + " days; you are reminded then" +
                    (settings.override_expiry_action === "disable" ? " and the search is disabled." : "."); }
                ucm.askText("Override the enable gate", why,
                    { label: "Override reason", minLength: 10, maxLength: 500, multiline: true }, label,
                    function (reason) { body.override_reason = reason; acknowledgeThenSend(); });
                return;
            }
        } else if (action === "withdraw") {
            ucm.askText("Withdraw the approval?", "The revision goes back to waiting for approval and cannot be deployed until it is approved again. " +
                "The reason is audited.", { label: "Reason", minLength: 5, maxLength: 500, multiline: true }, label,
                function (note) { body.note = note; send(); });
            return;
        } else if (action === "cancel_enable") {
            ucm.askText(label, "Optional note for the audit trail.", { label: "Note", maxLength: 500, multiline: true },
                label, function (note) { body.note = note; send(); });
            return;
        } else if (action === "retire") {
            ucm.confirmAction("Retire this deployment?", "The saved search is deleted from Splunk.", "Retire",
                acknowledgeThenSend, true);
            return;
        } else if (action === "approve" && (dep.scheduler_access || {}).status === "not_met") {
            ucm.askText("Approve a revision that cannot see its data?",
                dep.scheduler_access.detail + " If you approve it, enabling will still need an audited override. " +
                "Say why you approve it anyway; the reason is kept on the revision and in the audit trail.",
                { label: "Reason", minLength: 10, maxLength: 500, multiline: true }, label,
                function (reason) { body.note = reason; body.access_reason = reason; acknowledgeThenSend(); });
            return;
        } else if (action === "submit" && (dep.scheduler_access || {}).status === "not_met") {
            ucm.confirmAction("The scheduler account cannot see this search's data",
                dep.scheduler_access.detail + " You can submit it, but the approver will be told, and enabling will need an " +
                "override reason. Consider fixing the account's index access first.", "Submit anyway", acknowledgeThenSend);
            return;
        } else if (action === "approve" || action === "reject" || action === "rollback") {
            ucm.askText(label, "Optional note for the audit trail.", { label: "Note", maxLength: 500, multiline: true },
                label, function (note) { body.note = note; acknowledgeThenSend(); });
            return;
        }
        acknowledgeThenSend();
    }

    var CONTROL_TEST_TEXT = {
        passed: "The deployed search returned rows for the fixture's positive events and none for its negative events.",
        weak: "The search also returns rows with no matching events (empty time buckets or defaulted values).",
        failed: "The deployed search did not behave as the fixture expects.",
        content_error: "The search failed with an error while it ran on the test data. The error belongs to the search or the " +
            "data, not to access or time, so fix the content or the fixture and run the test again.",
        inconclusive: "The test could not finish, so the search is neither confirmed nor refuted.",
        adapted: "The search ran after rewriting its source= filter to the test marker. That is not a test of the original source filter.",
        not_runnable: "The search cannot be scoped to the test index, so it was not run against any index.",
        no_fixture: "No control fixture is imported for this use case."
    };
    var CONTROL_TEST_KIND = { passed: "info", adapted: "warn", weak: "warn", failed: "error", content_error: "error" };

    function windowBound(value) {
        var n = /^\d+$/.test(String(value)) ? parseInt(value, 10) : NaN;
        return isNaN(n) ? String(value) : new Date(n * 1000).toISOString().replace(/\.\d+Z$/, "Z");
    }

    function windowText(w) {
        if (!w || !w.earliest) { return ""; }
        return "Search window " + windowBound(w.earliest) + " to " + windowBound(w.latest) +
            (w.derived ? ", derived from the fixture timestamps." : ", the default (the fixture timestamps could not be read).");
    }

    function fieldAssertions(run) {
        var fields = (run && run.fields) || [];
        if (!fields.length) { return null; }
        return el("ul", { "class": "ucm-control-fields" }, fields.map(function (f) {
            return el("li", {}, ucm.badge(f.pass ? "passed" : "failed", f.pass ? "ok" : "error"), " field ",
                el("span", { "class": "ucm-mono", text: f.name }),
                f.pass ? "" : ": " + (f.failures || []).join("; "));
        }));
    }

    function controlTestBox(ct) {
        var parts = [CONTROL_TEST_TEXT[ct.status] || ct.status];
        if (ct.adapted && ct.status !== "adapted") {
            parts.push("The source= filter was rewritten to the test marker, so this is not a test of the original source filter.");
        }
        if (ct.reason) { parts.push(ct.reason + "."); }
        var run = ct.positive || {};
        var win = windowText(run.window);
        if (win) { parts.push(win); }
        if (run.max_count !== undefined && run.rows !== undefined) {
            parts.push("Positive run: " + run.rows + " rows, expected " + run.min_count + " to " + run.max_count + ".");
        }
        if (ct.test_index) { parts.push("Test index " + ct.test_index + "."); }
        parts.push("Revision " + ct.revision + ", run " + (ct.ran_at || "") + " UTC by " + (ct.ran_by || "") + ".");
        var box = ucm.stateBox(CONTROL_TEST_KIND[ct.status] || "warn", "Control test: " + ct.status.replace(/_/g, " "), parts.join(" "));
        var list = fieldAssertions(run);
        if (list) { box.appendChild(list); }
        return box;
    }

    function draftForm(uc, dep, current) {
        var defaults = (dep.settings && dep.settings.defaults) || {};
        var cur = current || {};
        var source = el("select", { "class": "ucm-input" },
            el("option", { value: "primary", text: "Primary SPL" }),
            uc.cim_spl ? el("option", { value: "cim", text: "CIM SPL" }) : null,
            el("option", { value: "custom", text: "Custom (edited copy)" }));
        source.value = cur.spl_source || "primary";
        var custom = el("textarea", { "class": "ucm-input ucm-mono", rows: "6" });
        custom.value = cur.spl_source === "custom" ? cur.spl : (uc.spl || "");
        var customWrap = el("div", { style: source.value === "custom" ? "" : "display:none" }, custom);
        source.addEventListener("change", function () { customWrap.style.display = source.value === "custom" ? "" : "none"; });
        function input(value) { var i = el("input", { "class": "ucm-input", type: "text" }); i.value = value; return i; }
        var cron = input(cur.cron || defaults.cron || "*/15 * * * *");
        var earliest = input(cur.earliest || defaults.earliest || "-20m@m");
        var latest = input(cur.latest || defaults.latest || "-5m@m");
        var windowIn = input(cur.schedule_window || defaults.schedule_window || "auto");
        var suppressPeriod = input(cur.suppress_period || "");
        suppressPeriod.placeholder = "off, or e.g. 1h";
        var suppressFields = input(cur.suppress_fields || "");
        suppressFields.placeholder = "all results, or e.g. user,src";
        var mode = el("select", { "class": "ucm-input" }, el("option", { value: "track", text: "Alert (Triggered Alerts only)" }),
            el("option", { value: "none", text: "Scheduled report" }));
        mode.value = cur.alert_mode || defaults.alert_mode || "track";
        var severity = el("select", { "class": "ucm-input" }, ["info", "low", "medium", "high", "critical"].map(function (s) {
            return el("option", { value: s, text: s });
        }));
        severity.value = cur.severity || (uc.criticality === "critical" ? "critical" : (uc.criticality === "high" ? "high" : "medium"));
        var threshold = input(String(cur.threshold === undefined ? 0 : cur.threshold));
        var notes = input("");
        var notify = notificationFields(cur, (dep.settings && dep.settings.actions) || {});
        var save = el("button", { "class": "btn btn-primary", type: "button", text: "Save draft", onclick: function () {
            this.disabled = true;
            ucm.post("deployment/draft", { id: uc.content_id, spl_source: source.value, custom_spl: custom.value,
                cron: cron.value, earliest: earliest.value, latest: latest.value, alert_mode: mode.value,
                schedule_window: windowIn.value, suppress_period: suppressPeriod.value, suppress_fields: suppressFields.value,
                severity: severity.value, threshold: threshold.value, notes: notes.value, actions: notify.collect() })
                .done(load).fail(function (err) { save.disabled = false; ucm.notify(err.message); });
        } });
        return el("div", { "class": "ucm-form" }, kv([
            ["Search", source], ["Custom SPL", customWrap], ["Schedule (cron)", cron], ["Earliest", earliest],
            ["Latest", latest], ["Schedule window (auto or minutes)", windowIn], ["Type", mode], ["Severity", severity],
            ["Trigger when results >", threshold], ["Suppress repeats for", suppressPeriod], ["Suppress by fields", suppressFields],
            ["Notes", notes]]),
            el("div", {}, el("strong", { text: "Notifications" })), notify.node,
            el("div", { "class": "ucm-actions" }, save),
            el("div", { "class": "ucm-sub", text: "The draft is parsed by Splunk. Searches with side-effect commands cannot be submitted. Only email and webhook notifications can be configured; script actions are not available. The default range ends 5 minutes ago so late events are still counted; suppression applies to alerts only." }));
    }

    var LIVE_KIND = { enabled: "ok", disabled: "info", missing: "error", unmanaged: "error", absent: "neutral" };
    var STATE_KIND = { draft: "neutral", pending_approval: "warn", approved: "info", rejected: "high",
        deployed: "ok", failed: "error", retired: "neutral" };
    var OUTCOME_LABEL = { needs_tuning: "Needs tuning", waiting_on_data: "Waiting on data" };

    function overrideBox(dep) {
        var o = dep.override_status;
        if (!o) { return null; }
        var text = "Enabled by " + o.by + " with the reason: " + o.reason + (o.blocked_by.length ? " (the gate said: " + o.blocked_by.join("; ") + ")" : "") + ".";
        if (o.expired) {
            return ucm.stateBox("error", "The override expired at " + o.expires_at + " UTC", text + " The reason may no longer hold. Disable the search, fix what the gate asked for, or accept the risk again by disabling and enabling it.");
        }
        return ucm.stateBox("warn", "Enabled with an override" + (o.expires_at ? " until " + o.expires_at + " UTC" : " (no expiry)"), text);
    }

    function outcomeBox(uc, view, dep) {
        var allowed = (view.allowed_actions || []).indexOf("outcome") >= 0;
        var current = dep.outcome;
        if (!allowed && !current) { return null; }
        var box = el("div", { "class": "ucm-section", id: "ucm-outcome" }, el("h4", { text: "Outcome after deployment" }));
        if (current) {
            box.appendChild(el("div", {}, ucm.badge(OUTCOME_LABEL[current.value] || current.value, current.value === "needs_tuning" ? "warn" : "info"),
                el("span", { "class": "ucm-sub", text: " " + current.note + " (" + current.set_by + ", " + current.set_at + " UTC)" })));
        } else {
            box.appendChild(el("div", { "class": "ucm-sub", text: "No outcome recorded." }));
        }
        if (!allowed) { return box; }
        var choice = el("select", { id: "ucm-outcome-value", "class": "ucm-input" },
            el("option", { value: "needs_tuning", text: OUTCOME_LABEL.needs_tuning }),
            el("option", { value: "waiting_on_data", text: OUTCOME_LABEL.waiting_on_data }),
            el("option", { value: "none", text: "Clear the outcome" }));
        var note = el("input", { type: "text", id: "ucm-outcome-note", "class": "ucm-input", maxlength: 500, placeholder: "Why (at least 5 characters)" });
        box.appendChild(el("div", { "class": "ucm-toolbar" }, choice, note,
            el("button", { "class": "btn", type: "button", id: "ucm-outcome-save", text: "Save outcome", onclick: function () {
                ucm.post("deployment/outcome", { id: uc.content_id, outcome: choice.value, note: note.value }).done(load)
                    .fail(function (err) { ucm.notify(err.message); });
            } })));
        box.appendChild(el("div", { "class": "ucm-sub", text: "Needs tuning: it runs but produces results nobody can act on. Waiting on data: it is deployed and the data it needs is not there yet. Both show on the Deployments page." }));
        return box;
    }

    function diffView(d) {
        if (!d.available) {
            return ucm.stateBox("info", "Cannot compare these revisions", d.reason + " " + (d.revisions || []).map(function (r) {
                return "Revision " + r.rev + (r.spl_hash ? " has hash " + String(r.spl_hash).substring(0, 12) : " is unknown") + (r.approved_by ? ", approved by " + r.approved_by : "") + ".";
            }).join(" "));
        }
        var out = el("div", {}, el("div", { "class": "ucm-sub", text: "Revision " + d.from.rev + " (" + (d.from.created_by || "") + ") to revision " + d.to.rev + " (" + (d.to.created_by || "") + ")." }));
        if (d.fields.length) {
            out.appendChild(el("table", { "class": "ucm-table" }, el("thead", {}, el("tr", {}, ["Setting", "Before", "After"].map(function (h) { return el("th", { text: h }); }))),
                el("tbody", {}, d.fields.map(function (f) {
                    return el("tr", {}, el("td", { text: f.field }), el("td", { "class": "ucm-mono", text: typeof f.from === "object" ? JSON.stringify(f.from) : String(f.from) }),
                        el("td", { "class": "ucm-mono", text: typeof f.to === "object" ? JSON.stringify(f.to) : String(f.to) }));
                }))));
        } else {
            out.appendChild(el("div", { "class": "ucm-sub", text: "No setting changed." }));
        }
        out.appendChild(el("div", { "class": "ucm-sub", text: d.spl.changed ? "SPL: " + d.spl.added + " line(s) added, " + d.spl.removed + " removed." : "The SPL is identical." }));
        if (d.spl.lines.length) {
            out.appendChild(el("pre", { "class": "ucm-spl ucm-diff", text: d.spl.lines.join("\n") }));
            if (d.spl.truncated) { out.appendChild(el("div", { "class": "ucm-sub", text: "The diff is cut at 400 lines." })); }
        }
        return out;
    }

    function revisionCompare(uc, dep) {
        var revs = dep.revisions || [];
        var trimmed = dep.revision_log || [];
        if (revs.length < 2 && !trimmed.length) { return null; }
        var numbers = revs.map(function (r) { return r.rev; });
        var opts = function (selected) {
            return numbers.map(function (n) { return el("option", { value: String(n), text: "Revision " + n, selected: n === selected ? "selected" : null }); });
        };
        var from = el("select", { id: "ucm-diff-from", "class": "ucm-input" }, opts(numbers.length > 1 ? numbers[numbers.length - 2] : numbers[0]));
        var to = el("select", { id: "ucm-diff-to", "class": "ucm-input" }, opts(numbers[numbers.length - 1]));
        var result = el("div", { id: "ucm-diff-result" });
        var box = el("details", { "class": "ucm-details" }, el("summary", { text: "Compare revisions" }));
        box.appendChild(el("div", { "class": "ucm-toolbar" }, from, to, el("button", { "class": "btn", type: "button", id: "ucm-diff-go", text: "Compare", onclick: function () {
            ucm.get("deployment/diff", { id: uc.content_id, from: from.value, to: to.value }).done(function (d) { ucm.clear(result).appendChild(diffView(d)); })
                .fail(function (err) { ucm.clear(result).appendChild(ucm.stateBox("error", "Could not compare.", err.message)); });
        } })));
        box.appendChild(result);
        if (trimmed.length) {
            box.appendChild(el("div", { "class": "ucm-sub", text: trimmed.length + " older revision(s) were trimmed after max_revisions. Their records remain: " +
                trimmed.slice(-8).map(function (t) { return t.rev + " (hash " + String(t.spl_hash || "").substring(0, 8) + (t.approved_by ? ", approved by " + t.approved_by : "") + ")"; }).join("; ") + "." }));
        }
        return box;
    }

    function deploymentBox(uc) {
        var view = uc.deployment || { deployment: null, allowed_actions: [] };
        var dep = view.deployment;
        var allowed = view.allowed_actions || [];
        var head = el("div", { "class": "ucm-readiness-head" }, el("strong", { text: "Deployment" }),
            dep ? ucm.badge(dep.state.replace("_", " "), STATE_KIND[dep.state] || "neutral") : ucm.badge("not deployed", "neutral"),
            dep ? ucm.badge("saved search: " + ((dep.live && dep.live.status) || "absent"), LIVE_KIND[(dep.live && dep.live.status) || "absent"]) : null,
            dep && dep.content_changed ? ucm.badge("provider content changed since this revision", "warn") : null,
            dep ? ucm.accessBadge(view.scheduler_access) : null);
        var card = el("div", { "class": "ucm-card" }, head, parallelWarning(uc));
        if (view.settings && view.settings.allow_self_approval) { card.appendChild(ucm.selfApprovalBox()); }
        if (!dep) {
            if (view.blocked) {
                card.appendChild(ucm.stateBox("info", "Assessed only, not deployed from here", view.blocked));
                return card;
            }
            if (allowed.indexOf("draft") < 0) {
                card.appendChild(el("div", { "class": "ucm-sub", text: "Not deployed. Preparing a deployment needs the ucm_run_discovery or ucm_deploy capability." }));
                card.appendChild(unavailableActions(view));
                return card;
            }
            card.appendChild(draftForm(uc, view, null));
            card.appendChild(unavailableActions(view));
            return card;
        }
        var revs = dep.revisions || [];
        var latest = revs[revs.length - 1] || {};
        card.appendChild(el("div", { "class": "ucm-sub" }, el("span", { "class": "ucm-mono", text: dep.saved_search.name }),
            " in app " + dep.saved_search.app + (dep.live && dep.live.owner ? ", owner " + dep.live.owner : "") +
            ". Latest revision " + dep.revision + (dep.deployed_revision ? ", deployed revision " + dep.deployed_revision : ", nothing deployed") + "."));
        card.appendChild(el("div", { "class": "ucm-sub", text: "Revision " + latest.rev + ": " + latest.spl_source + " SPL, cron " +
            latest.cron + ", " + latest.earliest + " → " + latest.latest +
            (latest.schedule_window ? ", schedule window " + latest.schedule_window : "") + ", " +
            (latest.alert_mode === "track" ? "alert, severity " + latest.severity + ", results > " + latest.threshold +
                (latest.suppress_period ? ", suppressed for " + latest.suppress_period +
                    (latest.suppress_fields ? " by " + latest.suppress_fields : "") : "") : "scheduled report") + ". " +
            (latest.parse_ok ? "Parsed by Splunk." : "Parse failed: " + (latest.parse_error || "")) +
            (latest.side_effects && latest.side_effects.length ? " Side effects: " + latest.side_effects.join(", ") + "." : "") +
            (latest.review_commands && latest.review_commands.length ? " Needs review: " + latest.review_commands.join(", ") +
                (latest.acknowledged_by ? " (acknowledged by " + latest.acknowledged_by + ")" : "") + "." : "") +
            (latest.submitted_by ? " Submitted by " + latest.submitted_by + "." : "") +
            (latest.approved_by ? " Approved by " + latest.approved_by + "." : "") }));
        var notified = actionsBox(latest);
        if (notified) { card.appendChild(notified); }
        var recorded = recordedParallel(latest);
        if (recorded) { card.appendChild(recorded); }
        if (latest.spl_time_bounds) {
            card.appendChild(ucm.stateBox("warn", "Time range set inside the SPL",
                "The search sets earliest/latest itself, which overrides the schedule's " + latest.earliest + " → " +
                latest.latest + " range. Remove it from the SPL unless the override is intended."));
        }
        var lintNote = ucm.lintBox(latest.lint, "Advisory: submitting is not blocked, and these do not change approval. " +
            "Dismiss hides a finding until the page is reloaded.");
        if (lintNote) { card.appendChild(lintNote); }
        var schedule = latest.schedule_advisories || [];
        if (schedule.length) {
            card.appendChild(ucm.stateBox(schedule.some(function (f) { return f.severity === "warning"; }) ? "warn" : "info",
                "Schedule advice (does not block)", schedule.map(function (f) { return f.code + ": " + f.message; }).join(" ")));
        }
        var accessNote = ucm.accessBox(view.scheduler_access);
        if (accessNote) { card.appendChild(accessNote); }
        if (dep.last_error) { card.appendChild(ucm.stateBox("error", "Last error", dep.last_error)); }
        var overrideNote = overrideBox(dep);
        if (overrideNote) { card.appendChild(overrideNote); }
        if (dep.enable_request_active && dep.enable_request) {
            card.appendChild(ucm.stateBox("info", "Waiting for a second person to confirm enabling",
                dep.enable_request.by + " asked to enable this search at " + dep.enable_request.at + " UTC (revision " + dep.enable_request.revision +
                "). The request ends at " + dep.enable_request.expires_at + " UTC. A different person with ucm_deploy confirms it with " + "Confirm enable."));
        }
        if (dep.control_test) { card.appendChild(controlTestBox(dep.control_test)); }
        var drift = (dep.live && dep.live.drift) || [];
        if (drift.length) {
            card.appendChild(ucm.stateBox("warn", "Drift detected (" + (dep.live.verified_at || "") + " UTC)",
                drift.map(function (d) { return d.field + (d.detail ? ": " + d.detail : (" expected " + d.expected + ", observed " + d.observed)); }).join("; ")));
        }
        card.appendChild(el("div", { "class": "ucm-actions" }, allowed.filter(function (a) { return a !== "draft" && a !== "outcome"; }).map(function (a) {
            return el("button", { "class": "btn" + (a === "deploy" || a === "approve" || a === "submit" ? " btn-primary" : ""),
                type: "button", text: actionLabel(a, view), onclick: function () { runAction(uc, view, a); } });
        })));
        var outcome = outcomeBox(uc, view, dep);
        if (outcome) { card.appendChild(outcome); }
        card.appendChild(unavailableActions(view));
        if (allowed.indexOf("draft") >= 0) {
            card.appendChild(el("details", { "class": "ucm-details" }, el("summary", { text: dep.state === "draft" ? "Edit draft" : "Start a new revision" }),
                draftForm(uc, view, latest)));
        }
        var spl = latest.spl ? el("details", { "class": "ucm-details" }, el("summary", { text: "Revision " + latest.rev + " SPL" }),
            el("pre", { "class": "ucm-spl", text: latest.spl })) : null;
        var compare = revisionCompare(uc, dep);
        if (compare) { card.appendChild(compare); }
        var hist = el("tbody", {});
        (dep.history || []).slice(-10).reverse().forEach(function (h) {
            hist.appendChild(el("tr", {}, el("td", { text: h.at }), el("td", { text: h.actor }), el("td", { text: h.action }),
                el("td", { text: (h.from || "–") + " → " + h.to }), el("td", { text: h.revision === null ? "" : String(h.revision) }),
                el("td", { "class": "ucm-sub", text: h.note || "" })));
        });
        card.appendChild(spl);
        card.appendChild(el("details", { "class": "ucm-details" }, el("summary", { text: "History" }),
            el("table", { "class": "ucm-table" }, el("thead", {}, el("tr", {}, ["Time (UTC)", "Actor", "Action", "State", "Rev", "Note"].map(function (t) {
                return el("th", { text: t });
            }))), hist)));
        card.appendChild(ucm.fold("How deploying works", el("div", { "class": "ucm-sub", text: "Every deploy and rollback writes the saved search disabled. Enabling is a separate, audited step. The search runs as its owner. To see it in Settings > Searches, reports, and alerts, set Owner to All: that page lists only your own searches by default." })));
        return card;
    }

    var ACTION_ORDER = ["draft", "submit", "approve", "reject", "withdraw", "deploy", "enable", "cancel_enable", "disable", "rollback", "retire", "verify", "controltest", "outcome"];

    /* Why an action is not offered, from the documented workflow (deployment/service.py allowed_actions). */
    function whyNot(action, dep, view) {
        var state = dep ? dep.state : null;
        var live = dep && dep.live && dep.live.status ? dep.live.status : "absent";
        var settings = view.settings || {};
        var shown = state ? state.replace("_", " ") : "";
        var deployed = !!(dep && dep.deployed_revision);
        var capability = "Needs the ucm_deploy capability.";
        switch (action) {
        case "draft": return "Needs the ucm_run_discovery or ucm_deploy capability.";
        case "submit":
            if (!dep) { return "Save a draft first."; }
            if (state !== "draft") { return "Only a draft can be submitted; this deployment is " + shown + ". Save a new revision to start a draft."; }
            return "Needs the ucm_run_discovery or ucm_deploy capability.";
        case "approve":
        case "reject":
            if (state !== "pending_approval") { return "Nothing is waiting for approval" + (dep ? " (state: " + shown + ")." : "."); }
            return action === "approve" && !settings.allow_self_approval
                ? "Needs the ucm_deploy capability and a person other than the one who submitted it (self-approval is off)."
                : capability;
        case "withdraw":
            return "Needs an approved revision that is not deployed yet, and the ucm_deploy capability.";
        case "cancel_enable":
            return "Only while a request to enable is open and the search is disabled.";
        case "outcome":
            return deployed ? capability : "Nothing is deployed yet.";
        case "deploy":
            if (!dep) { return "Nothing to deploy yet: save a draft, submit it and have it approved."; }
            if (state !== "approved" && state !== "failed") { return "Needs an approved revision (state: " + shown + ")."; }
            return capability;
        case "enable":
        case "disable":
            if (!deployed) { return "Nothing is deployed yet."; }
            if (live !== "enabled" && live !== "disabled") { return "The saved search is " + live + ", so it cannot be switched."; }
            if (action === "enable" && live === "enabled") { return "Already enabled."; }
            if (action === "disable" && live === "disabled") { return "Already disabled."; }
            return capability;
        case "rollback":
            return deployed ? "Needs an earlier deployed revision to return to, and the ucm_deploy capability." : "Nothing is deployed yet.";
        case "retire":
            if (!dep) { return "Nothing to retire."; }
            return state === "retired" ? "Already retired." : capability;
        case "verify":
            return deployed ? capability : "Nothing is deployed yet.";
        case "controltest":
            return deployed ? "Needs the ucm_deploy capability, and control tests must be available on this server." : "Nothing is deployed yet.";
        default: return "Not available in the current state.";
        }
    }

    function unavailableActions(view) {
        var allowed = view.allowed_actions || [];
        var dep = view.deployment;
        var missing = ACTION_ORDER.filter(function (a) { return allowed.indexOf(a) < 0; });
        if (!missing.length) { return null; }
        return el("details", { "class": "ucm-details ucm-unavailable" },
            el("summary", { text: "Actions not available to you right now (" + missing.length + ")" }),
            el("dl", { "class": "ucm-kv" }, missing.map(function (a) {
                return [el("dt", { text: a === "draft" ? "Save draft" : actionLabel(a, view) }), el("dd", { text: whyNot(a, dep, view) })];
            })));
    }

    var PLAN_ANCHORS = ["ucm-sec-selection", "ucm-sec-deployment"];
    var plan = { open: false, toggle: null, panel: null };

    function setPlan(open) {
        plan.open = open;
        if (!plan.toggle || !plan.panel) { return; }
        plan.toggle.setAttribute("aria-expanded", open ? "true" : "false");
        plan.toggle.textContent = open ? "Hide deployment plan" : "Plan deployment";
        if (open) { plan.panel.removeAttribute("hidden"); } else { plan.panel.setAttribute("hidden", "hidden"); }
    }

    var TAB_OF = { "ucm-sec-requirements": "requirements", "ucm-sec-spl": "search", "ucm-sec-selection": "deploy",
        "ucm-sec-deployment": "deploy", "ucm-sec-details": "details" };
    var tabset = null;

    function jump(id, label) {
        return el("a", { href: "#" + id, text: label, onclick: function (ev) {
            if (ev && ev.preventDefault) { ev.preventDefault(); }
            if (tabset && TAB_OF[id]) { tabset.select(TAB_OF[id]); }
            if (PLAN_ANCHORS.indexOf(id) >= 0) { setPlan(true); }
            var target = document.getElementById(id);
            if (target && target.scrollIntoView) { target.scrollIntoView(); }
        } });
    }

    function tile(title, anchor, nodes) {
        return el("div", { "class": "ucm-card ucm-tile" }, el("div", { "class": "ucm-sub", text: title }),
            nodes, el("div", {}, jump(anchor, "Details")));
    }

    /* The one thing to do next, from the readiness state and where the deployment stands (D-105). */
    function nextStep(uc) {
        var rd = uc.readiness;
        var view = uc.deployment || {};
        var dep = view.deployment;
        var allowed = view.allowed_actions || [];
        var kind = "info", title, body, target = "ucm-sec-deployment", label = "Open the Deploy tab";
        if (!dep && view.blocked) {
            return ucm.stateBox("info", "Next step: none here", view.blocked);
        }
        if (dep) {
            var live = (dep.live && dep.live.status) || "absent";
            switch (dep.state) {
            case "draft":
                title = "Next step: submit the draft for approval";
                body = allowed.indexOf("submit") >= 0 ? "A draft is saved. Submit it from the Deploy tab." : "A draft is saved. Someone with ucm_run_discovery or ucm_deploy submits it.";
                break;
            case "pending_approval":
                kind = "warn"; title = "Next step: approval";
                body = "A person with ucm_deploy approves or rejects the submitted revision." + (allowed.indexOf("approve") >= 0 ? " You can approve it." : "");
                break;
            case "approved":
                title = "Next step: deploy";
                body = "The revision is approved. Deploying writes the saved search disabled; enabling is a separate step.";
                break;
            case "deployed":
                if (live === "enabled") { kind = "ok"; title = "Running"; body = "The saved search is enabled."; }
                else { title = "Deployed and disabled"; body = "Review the saved search, then enable it from the Deploy tab."; }
                break;
            case "rejected":
            case "failed":
                kind = "high"; title = "Next step: fix and resubmit";
                body = dep.state === "failed" ? "The last deployment failed" + (dep.last_error ? ": " + dep.last_error : ".") : "The revision was rejected. Save a new revision.";
                break;
            default:
                title = "Retired"; body = "This deployment was retired."; label = "Open the Deploy tab";
            }
            return ucm.stateBox(kind, title, [body, " ", jump(target, label)]);
        }
        if (!rd) {
            return ucm.stateBox("info", "Next step: assess this use case",
                ["It has not been evaluated against your data yet. Run discovery on Data Inventory; assessment follows. ", el("a", { href: "ucm_inventory", text: "Open Data Inventory" })]);
        }
        var open = (rd.blockers || []).length + (rd.gaps || []).length;
        if (rd.state === "ready") {
            return ucm.stateBox("ok", "Next step: select it and plan a deployment",
                ["Every requirement that was checked is met. ", jump("ucm-sec-deployment", "Open the Deploy tab")]);
        }
        kind = rd.state === "partially_ready" ? "warn" : "high";
        title = (rd.state === "partially_ready" ? "Partly ready" : "Not ready") + (open ? ": " + open + " requirement" + (open === 1 ? "" : "s") + " to fix" : "");
        return ucm.stateBox(kind, title, ["See what is missing on the Requirements and data tab. ", jump("ucm-sec-requirements", "Open it")]);
    }

    /* Requirements -> readiness -> deployment, then the user's own decision. */
    function summaryStrip(uc) {
        var rd = uc.readiness;
        var counts = (rd && rd.counts) || {};
        var reqs = uc.requirements || [];
        var byLevel = {};
        reqs.forEach(function (r) { byLevel[r.level] = (byLevel[r.level] || 0) + 1; });
        var levels = LEVEL_ORDER.filter(function (l) { return byLevel[l]; }).map(function (l) { return byLevel[l] + " " + l; }).join(", ");
        var reqTile = tile("Requirements", "ucm-sec-requirements", [
            el("div", { "class": "ucm-big", text: String(reqs.length) }),
            el("div", { "class": "ucm-sub", text: levels || "none derived" }),
            requirementRows(reqs, rd).extra ? el("div", { "class": "ucm-sub", text: "plus " + requirementRows(reqs, rd).extra + " additional check" + (requirementRows(reqs, rd).extra > 1 ? "s" : "") }) : null,
            rd ? el("div", { "class": "ucm-sub", text: "results: " + ucm.resultSummary(counts, rd.unverified) })
                : el("div", { "class": "ucm-sub", text: "not checked yet" })]);
        var rdTile = tile("Readiness", "ucm-sec-requirements", [
            el("div", {}, rd ? ucm.readinessBadge(rd.state) : ucm.badge("not assessed", "neutral"), rd && rd.stale ? ucm.badge("stale", "warn") : null),
            el("div", { "class": "ucm-big", text: rd && rd.score !== null && rd.score !== undefined ? rd.score + " / 100" : "–" }),
            el("div", { "class": "ucm-sub", text: rd ? "coverage " + Math.round((rd.coverage || 0) * 100) + "%" : "from the requirement results" })]);
        var view = uc.deployment || {};
        var dep = view.deployment;
        var depTile = tile("Deployment", "ucm-sec-deployment", [
            el("div", {}, dep ? ucm.badge(dep.state.replace("_", " "), STATE_KIND[dep.state] || "neutral") : ucm.badge("not deployed", "neutral")),
            el("div", { "class": "ucm-sub", text: dep ? "saved search: " + ((dep.live && dep.live.status) || "absent") : "no draft yet" }),
            (function () {
                var blocked = (view.settings && view.settings.block_enable_states) || [];
                var state = rd && rd.state;
                if (!state || blocked.indexOf(state) < 0) { return null; }
                return el("div", { "class": "ucm-sub", text: "Enabling is blocked while readiness is " + blocked.join(", ") + " (an override is audited)." });
            }())]);
        var sel = uc.selection;
        var selTile = tile("Your selection", "ucm-sec-selection", [
            el("div", {}, sel ? ucm.badge(sel.intent, sel.intent === "select" ? "ok" : "info") : ucm.badge("not selected", "neutral")),
            el("div", { "class": "ucm-sub", text: "private to you" })]);
        return el("div", { "class": "ucm-flow" }, reqTile, el("span", { "class": "ucm-arrow", text: "→" }), rdTile,
            el("span", { "class": "ucm-arrow", text: "→" }), depTile, selTile);
    }

    /* ---- Interactive search (D-058): SearchManager under the user's own permissions ---- */

    var SEARCH_RANGES = [["-15m", "Last 15 minutes"], ["-1h", "Last hour"], ["-4h", "Last 4 hours"], ["-24h", "Last 24 hours"], ["-7d", "Last 7 days"]];
    var SEARCH_ROW_CAP = 100;
    var SEARCH_MAX_SECONDS = 120;
    var CELL_CAP = 500;

    function cellText(value) {
        var t = Array.isArray(value) ? value.join(", ") : (value === null || value === undefined ? "" : String(value));
        return t.length > CELL_CAP ? t.slice(0, CELL_CAP) + "…" : t;
    }

    function visibleFields(fields) {
        return (fields || []).filter(function (f) { return f === "_time" || f === "_raw" || f.charAt(0) !== "_"; });
    }

    function renderResults(box, fields, rows, total) {
        ucm.clear(box);
        var names = visibleFields(fields);
        if (!rows.length) { box.appendChild(ucm.stateBox("empty", "The search returned no results.", "That is a result of the search, not an error.")); return; }
        var shown = rows.slice(0, SEARCH_ROW_CAP);
        var index = names.map(function (n) { return fields.indexOf(n); });
        box.appendChild(el("div", { "class": "ucm-sub", text: "Showing " + shown.length + (total && total > shown.length ? " of " + total : "") +
            " results (display limit " + SEARCH_ROW_CAP + "). The results are shown here only; SUNavigator does not store or export them." }));
        box.appendChild(el("div", { "class": "ucm-scroll" }, el("table", { "class": "ucm-table" },
            el("thead", {}, el("tr", {}, names.map(function (n) { return el("th", { text: n }); }))),
            el("tbody", {}, shown.map(function (row) {
                return el("tr", {}, index.map(function (i) { return el("td", { "class": "ucm-mono", text: cellText(row[i]) }); }));
            })))));
    }

    function searchBox(uc, sources) {
        var searchable = sources.filter(function (x) { return x.spl; });
        if (!searchable.length) { return null; }
        if (uc.interactive_search && uc.interactive_search.enabled === false) {
            return el("div", { "class": "ucm-card ucm-search" },
                el("strong", { text: "Run this search" }),
                ucm.stateBox("info", "Not available on this server.",
                    "An administrator has turned the interactive search off. Use the bounded preview above, or copy the SPL into Search."));
        }
        var which = el("select", { "aria-label": "Search to run" }, searchable.map(function (x, i) { return el("option", { value: String(i), text: x.label }); }));
        var range = el("select", { "aria-label": "Time range" }, SEARCH_RANGES.map(function (r) { return el("option", { value: r[0], text: r[1] }); }));
        range.value = "-24h";
        var runBtn = el("button", { "class": "btn btn-primary", type: "button", text: "Run search" });
        var stopBtn = el("button", { "class": "btn", type: "button", text: "Cancel", disabled: "disabled" });
        var reason = el("div", { "class": "ucm-sub ucm-search-reason" });
        var status = el("div", { "class": "ucm-sub", "aria-live": "polite" });
        var out = el("div", {});
        var canSearch = null;
        var active = null;

        function current() { return searchable[parseInt(which.value, 10) || 0]; }

        function refreshGuard() {
            var src = current();
            var guard = ucm.searchGuard(src.spl, uc.validation, uc.provenance.source_hash, src.primary);
            var why = guard.reason;
            var ok = guard.ok;
            if (ok && canSearch === false) { ok = false; why = "Your Splunk role does not have the search capability, so Splunk would refuse this search."; }
            if (ok && active) { ok = false; why = "A search is running. Cancel it first."; }
            runBtn.disabled = !ok;
            if (ok) { runBtn.removeAttribute("title"); } else { runBtn.setAttribute("title", why); }
            ucm.clear(reason);
            if (!ok) { reason.appendChild(ucm.stateBox("warn", "Run search is disabled.", why)); }
            guard.warnings.forEach(function (w) { reason.appendChild(ucm.stateBox("info", "Check before you run.", w)); });
            return guard;
        }

        function finish() {
            active = null;
            stopBtn.disabled = true;
            refreshGuard();
        }

        function stop(label) {
            if (!active) { return; }
            var run = active;
            active = null;
            try { run.manager.cancel(); } catch (e) { /* the job may already be gone */ }
            try { run.manager.dispose(); } catch (e2) { /* nothing to release */ }
            if (label) { status.textContent = label; }
            stopBtn.disabled = true;
            refreshGuard();
        }

        function start(SearchManager) {
            var src = current();
            var guard = ucm.searchGuard(src.spl, uc.validation, uc.provenance.source_hash, src.primary);
            if (!guard.ok) { refreshGuard(); return; }
            var run = { manager: null };
            var settings = { id: "ucm_run_" + Date.now(), search: ucm.searchableSpl(src.spl), earliest_time: range.value, latest_time: "now",
                autostart: false, preview: false, cache: false, status_buckets: 0, max_time: SEARCH_MAX_SECONDS, cancelOnUnload: true,
                app: "sunavigator" };
            run.manager = new SearchManager(settings, { tokens: false });
            active = run;
            ucm.clear(out);
            status.textContent = "Running…";
            stopBtn.disabled = false;
            refreshGuard();
            var manager = run.manager;
            manager.on("search:progress", function (p) {
                var c = (p && p.content) || {};
                if (active === run && !c.isDone) {
                    status.textContent = "Running… " + (c.scanCount || 0) + " events scanned, " + (c.resultCount || 0) + " results so far.";
                }
            });
            manager.on("search:done", function (p) {
                if (active !== run) { return; }
                var c = (p && p.content) || {};
                var total = c.resultCount || 0;
                status.textContent = "Done: " + total + " results from " + (c.scanCount || 0) + " events scanned" +
                    (c.runDuration !== undefined ? " in " + c.runDuration + " s" : "") + "." +
                    (c.isFinalized ? " The search was finalized before it completed (limit " + SEARCH_MAX_SECONDS + " s)." : "");
                if (c.resultCount === 0) {
                    renderResults(out, [], [], 0);
                    finish();
                    return;
                }
                var results = manager.data("results", { count: SEARCH_ROW_CAP, offset: 0, output_mode: "json_rows" });
                results.on("data", function () {
                    if (active !== run) { return; }
                    var d = results.data() || {};
                    renderResults(out, d.fields || [], d.rows || [], total);
                    finish();
                });
                results.on("error", function () {
                    ucm.clear(out).appendChild(ucm.stateBox("error", "The results could not be read.", "Splunk did not return them."));
                    finish();
                });
            });
            manager.on("search:failed", function (p) {
                var msgs = ((p && p.content && p.content.messages) || []).map(function (m) { return m.text; }).filter(Boolean);
                ucm.clear(out).appendChild(ucm.stateBox("error", "Splunk could not run the search.", msgs.join(" ") || "The job failed."));
                status.textContent = "Failed.";
                finish();
            });
            manager.on("search:error", function (message) {
                ucm.clear(out).appendChild(ucm.stateBox("error", "Splunk refused the search.", String(message || "The search could not be started.")));
                status.textContent = "Not run.";
                finish();
            });
            manager.on("search:cancelled", function () { if (active === run) { status.textContent = "Cancelled."; finish(); } });
            manager.startSearch();
        }

        runBtn.addEventListener("click", function () {
            if (runBtn.disabled) { return; }
            runBtn.disabled = true;
            require(["splunkjs/mvc/searchmanager"], start, function () {
                status.textContent = "The Splunk search component could not be loaded.";
                refreshGuard();
            });
        });
        stopBtn.addEventListener("click", function () { stop("Cancelled."); });
        which.addEventListener("change", function () { ucm.clear(out); status.textContent = ""; refreshGuard(); });
        if (window.addEventListener) { window.addEventListener("pagehide", function () { stop(); }); }

        ucm.rawGet("services/authentication/current-context").done(function (data) {
            var caps = (((data.entry || [])[0] || {}).content || {}).capabilities || [];
            canSearch = caps.indexOf("search") >= 0;
            refreshGuard();
        }).fail(function () { canSearch = null; refreshGuard(); });
        refreshGuard();

        return el("div", { "class": "ucm-card ucm-search" },
            el("strong", { text: "Run this search" }),
            ucm.stateBox("warn", "This runs as you, outside SUNavigator's guard rails.",
                "The search runs in your browser through Splunk's search API, as your own Splunk user and with your own permissions. " +
                "It is not subject to the bounded preview (forced short window, result cap, read-only command checks) that the server applies, " +
                "and SUNavigator cannot audit it; Splunk records the search under your account. Nothing runs until you click Run search, " +
                "and the results are shown here only. Searches with side-effect commands (also inside a map search), or that run SPL this page cannot show (savedsearch, loadjob, dbxquery), are not offered."),
            el("div", { "class": "ucm-toolbar" },
                searchable.length > 1 ? el("div", { "class": "ucm-field" }, el("label", { text: "Search" }), which) : null,
                el("div", { "class": "ucm-field" }, el("label", { text: "Time range" }), range),
                runBtn, stopBtn),
            el("div", { "class": "ucm-sub", text: "The time range applies unless the SPL sets its own earliest= or latest=, which take precedence. The search is stopped after " + SEARCH_MAX_SECONDS +
                " seconds or when you leave the page, and only the first " + SEARCH_ROW_CAP + " rows are displayed." }),
            reason, status, out);
    }

    function mitreLink(m) {
        var path = m.object_id.replace(".", "/");
        var base = m.object_type === "tactic" ? "https://attack.mitre.org/tactics/" : "https://attack.mitre.org/techniques/";
        var label = m.object_id + (m.domain ? " (" + m.domain + ")" : "");
        return el("a", { href: base + path + "/", target: "_blank", rel: "noopener noreferrer", text: label });
    }

    function frameworks(uc) {
        var mitre = uc.framework_mappings.filter(function (m) { return m.framework === "mitre_attack"; });
        var other = uc.framework_mappings.filter(function (m) { return m.framework !== "mitre_attack"; });
        var parts = [];
        if (mitre.length) {
            parts.push(el("div", {}, el("strong", { text: "MITRE ATT&CK " }),
                el("span", { "class": "ucm-sub", text: "(framework version: unversioned in provider content)" })));
            parts.push(el("div", {}, mitre.map(function (m) { return el("span", { "class": "ucm-badge ucm-badge-chip" }, mitreLink(m)); })));
        }
        if (uc.framework_na_reasons.length) {
            parts.push(el("div", { "class": "ucm-sub", text: "Not mapped to ATT&CK: " + uc.framework_na_reasons.join("; ") }));
        }
        if (other.length) {
            var body = el("tbody", {});
            other.forEach(function (m) {
                var a = m.attributes || {};
                body.appendChild(el("tr", {}, el("td", { text: a.regulation_label || m.framework.replace("regulation:", "") }),
                    el("td", { text: m.framework_version || "unversioned" }),
                    el("td", {}, a.clause_url ? el("a", { href: a.clause_url, target: "_blank", rel: "noopener noreferrer", text: m.object_id }) : m.object_id),
                    el("td", { text: a.mode || "" }),
                    el("td", {}, a.assurance || "", a.requires_sme_review ? " " : null,
                        a.requires_sme_review ? ucm.badge("SME review required", "warn") : null)));
                var notes = [["Control objective", a.control_objective], ["Evidence artifact", a.evidence_artifact],
                    ["Assurance rationale", a.assurance_rationale], ["SME caveat", a.sme_caveat]].filter(function (n) { return n[1]; });
                if (notes.length) {
                    body.appendChild(el("tr", { "class": "ucm-subrow" }, el("td", { colspan: "5" },
                        el("details", { "class": "ucm-details" }, el("summary", { text: "Objective, evidence and rationale" }), kv(notes)))));
                }
            });
            parts.push(el("table", { "class": "ucm-table" }, el("thead", {}, el("tr", {},
                el("th", { text: "Framework" }), el("th", { text: "Version" }), el("th", { text: "Control" }),
                el("th", { text: "Mode" }), el("th", { text: "Assurance" }))), body));
        }
        return parts.length ? parts : text("", "No framework mappings supplied by the provider.");
    }

    function dependencies(uc) {
        var rows = [];
        uc.addons.forEach(function (a) {
            var name = a.url ? el("a", { href: a.url, target: "_blank", rel: "noopener noreferrer", text: a.name }) : a.name;
            rows.push(["Add-on", el("span", {}, name, a.min_version ? " ≥ " + a.min_version : "", a.role ? " — " + a.role : "")]);
        });
        uc.premium_apps.forEach(function (p) { rows.push(["Premium app", p]); });
        uc.macros.forEach(function (m) { rows.push(["Macro (from SPL)", el("span", { "class": "ucm-mono", text: m })]); });
        uc.lookups.forEach(function (l) { rows.push(["Lookup (from SPL)", el("span", { "class": "ucm-mono", text: l })]); });
        uc.cim_models.forEach(function (c) { rows.push(["CIM model", c]); });
        if ((uc.analytic_stories || []).length) { rows.push(["Analytic stories", filterLinks(uc.analytic_stories, "story")]); }
        if ((uc.data_sources || []).length) { rows.push(["Data sources (provider names)", filterLinks(uc.data_sources, "data_source")]); }
        if (uc.splunk_versions.length) { rows.push(["Splunk versions", uc.splunk_versions.join(", ")]); }
        if (uc.equipment.length) { rows.push(["Equipment", ucm.chips(uc.equipment)]); }
        if (uc.hardware) { rows.push(["Hardware / platform", uc.hardware]); }
        uc.prerequisite_use_cases.forEach(function (p) { rows.push(["Prerequisite use case", p]); });
        var parts = [rows.length ? kv(rows) : text("", "No structured dependencies supplied.")];
        if (uc.addons_text) { parts.push(el("details", { "class": "ucm-details" }, el("summary", { text: "Provider add-on notes" }), text(uc.addons_text))); }
        return parts;
    }

    var WAVE_TEXT = { crawl: "crawl — ship first", walk: "walk — builds on crawl use cases", run: "run — advanced, builds on walk" };

    function scopeAndTesting(uc) {
        var rows = [];
        if (uc.wave) { rows.push(["Maturity wave", WAVE_TEXT[uc.wave] || uc.wave]); }
        if (uc.exclusions) { rows.push(["Out of scope", uc.exclusions]); }
        var t = uc.control_test || {};
        [["positiveScenario", "Control test: should fire"], ["negativeScenario", "Control test: should stay quiet"],
            ["attackTechnique", "Test technique"], ["fixtureRef", "Test fixture"], ["fixtureStatus", "Fixture status"]].forEach(function (k) {
            if (t[k[0]]) { rows.push([k[1], t[k[0]]]); }
        });
        var body = rows.length ? kv(rows) : text("", "No scope or control-test information supplied.");
        if (!uc.source_filter) { return body; }
        return el("div", {},
            ucm.stateBox("info", "This search filters on source=.",
                "A control test rewrites that term to the per-run marker and labels a successful run adapted. The original source filter is not proven. Searches that use source!= or source IN stay not runnable."),
            body);
    }

    function extraValue(v) {
        if (typeof v === "string") { return v.length > 4000 ? v.slice(0, 4000) + "…" : v; }
        if (typeof v === "number" || typeof v === "boolean") { return String(v); }
        if (Array.isArray(v) && v.every(function (x) { return typeof x === "string"; })) { return v.join(", "); }
        var json = JSON.stringify(v, null, 2) || "";
        return el("pre", { "class": "ucm-pre ucm-mono", text: json.length > 4000 ? json.slice(0, 4000) + "…" : json });
    }

    var GUIDED = ["status", "supportedTA", "dataSourceDetails", "drilldowns", "riskEntities", "tests", "macroDefinitions",
        "howToImplement", "knownFalsePositives"];

    function safeLink(url, label) {
        return /^https:\/\//.test(url || "")
            ? el("a", { href: url, target: "_blank", rel: "noopener noreferrer", text: label || url })
            : el("span", { text: label || url || "" });
    }

    /* Provider guidance from the optional security_content enrichment (D-073): shown as supplied, never executed. */
    function guidanceBox(uc) {
        var x = uc.provider_extras || {};
        var blocks = [];
        if (x.status && x.status !== "production") {
            blocks.push(ucm.stateBox(x.status === "deprecated" ? "warn" : "info", "Provider status: " + x.status + ".",
                x.status === "deprecated" ? "The provider has marked this detection deprecated. Prefer its replacement." : "The provider has not yet promoted this detection to production."));
        }
        if ((x.supportedTA || []).length) {
            blocks.push(el("div", {}, el("strong", { text: "Supported add-ons" }),
                el("ul", {}, x.supportedTA.map(function (t) {
                    return el("li", {}, safeLink(t.url, t.name), t.version ? el("span", { "class": "ucm-sub", text: " (tested with " + t.version + ")" }) : null);
                })),
                el("div", { "class": "ucm-sub", text: "Install the add-on that matches your data so field names and sourcetypes are as the detection expects." })));
        }
        if ((x.dataSourceDetails || []).length) {
            blocks.push(el("div", {}, el("strong", { text: "Data sources" }),
                el("ul", {}, x.dataSourceDetails.map(function (d) {
                    var event = d.separator ? "  where " + d.separator + "=" + d.separatorValue : "";
                    return el("li", {}, el("span", { text: d.name }),
                        el("span", { "class": "ucm-mono ucm-sub", text: "  sourcetype=" + (d.sourcetype || "?") + event }));
                }))));
        }
        if ((x.riskEntities || []).length) {
            blocks.push(el("div", {}, el("strong", { text: "Risk entities" }), el("ul", {}, x.riskEntities.map(function (e) {
                return el("li", {}, el("span", { "class": "ucm-mono", text: e.field }),
                    el("span", { "class": "ucm-sub", text: " " + [e.type, e.score === null || e.score === undefined ? "" : "risk score " + e.score].filter(Boolean).join(", ") }));
            }))));
        }
        if ((x.drilldowns || []).length) {
            blocks.push(el("details", { "class": "ucm-details" }, el("summary", { text: "Drilldown searches (" + x.drilldowns.length + ")" }),
                x.drilldowns.map(function (d) { return el("div", {}, el("div", { text: d.name }), el("pre", { "class": "ucm-pre ucm-mono", text: d.search })); })));
        }
        var attack = [];
        (x.tests || []).forEach(function (t) { (t.attackData || []).forEach(function (a) { attack.push(a); }); });
        if (attack.length) {
            blocks.push(el("details", { "class": "ucm-details" }, el("summary", { text: "Test data references (" + attack.length + ")" }),
                el("div", { "class": "ucm-sub", text: "Sample events the provider uses to test this detection. SUNavigator never downloads them; load them into a lab index yourself if you want to try the detection." }),
                el("ul", {}, attack.map(function (a) {
                    return el("li", {}, safeLink(a.url), el("span", { "class": "ucm-sub ucm-mono", text: a.sourcetype ? "  " + a.sourcetype : "" }));
                }))));
        }
        return blocks.length ? section("Provider guidance", blocks) : null;
    }

    function providerExtras(uc) {
        var keys = Object.keys(uc.provider_extras || {}).filter(function (k) { return k.charAt(0) !== "$" && GUIDED.indexOf(k) < 0; }).sort();
        if (!keys.length) { return null; }
        return el("details", { "class": "ucm-details" }, el("summary", { text: "Other provider fields (" + keys.length + ")" }),
            el("div", { "class": "ucm-sub", text: "Shown as supplied by the provider; not interpreted by the app." }),
            kv(keys.map(function (k) { return [k, extraValue(uc.provider_extras[k])]; })));
    }

    function references(uc) {
        if (!uc.references.length) { return text("", "No references supplied."); }
        return el("ul", {}, uc.references.map(function (r) {
            if (r.url) {
                return el("li", {}, el("a", { href: r.url, target: "_blank", rel: "noopener noreferrer", text: r.title || r.url }),
                    r.retrieved ? el("span", { "class": "ucm-sub", text: " (retrieved " + r.retrieved + ")" }) : null);
            }
            return el("li", {}, (r.title || "") + " ", el("span", { "class": "ucm-mono", text: "[repository: " + r.repo_path + "]" }));
        }));
    }

    function filterLinks(values, param) {
        return el("span", {}, values.map(function (v) {
            return el("a", { "class": "ucm-badge ucm-badge-chip", href: "ucm_catalogue?" + param + "=" + encodeURIComponent(v),
                title: "Open the catalogue filtered to this value", text: v });
        }));
    }

    function twinLink(t) {
        return el("li", {},
            ucm.providerBadge(t.provider), " Same detection in " + ucm.providerLabel(t.provider) + ": ",
            el("a", { "class": "ucm-mono", href: "ucm_usecase?id=" + encodeURIComponent(t.key || t.content_id), text: t.content_id }),
            t.title ? el("span", { "class": "ucm-sub", text: " " + t.title }) : null,
            t.authority && t.authority.label ? el("span", { "class": "ucm-sub", text: " (" + t.authority.label + ")" }) : null);
    }

    /* Twins share the primary SPL text after whitespace normalisation; nothing more is claimed. */
    var STANZA_KIND = { enabled: "ok", disabled: "neutral", not_found: "neutral", unverified: "warn" };

    function appText(app, name) {
        if (!app) { return name + ": unknown"; }
        if (app.state === "installed") { return name + " " + (app.version || "(version unknown)") + " installed"; }
        if (app.state === "disabled") { return name + " " + (app.version || "") + " installed but disabled"; }
        if (app.state === "not_installed") { return name + " not installed"; }
        return name + " unverified" + (app.reason ? " (" + app.reason + ")" : "");
    }

    /* Same-origin link to another app's view: the locale and web root come from this page's own path. */
    function appViewUrl(appId, view) {
        var m = /^(.*?\/app\/)[^\/]+(\/|$)/.exec(window.location.pathname || "");
        if (!m || !/^[A-Za-z0-9_][A-Za-z0-9_.-]*$/.test(appId || "") || (view && !/^[A-Za-z0-9_]+$/.test(view))) { return ""; }
        return window.location.protocol + "//" + window.location.host + m[1] + appId + (view ? "/" + view : "");
    }

    function handoffBox(uc) {
        var h = uc.escu_handoff;
        if (!h) { return null; }
        var st = h.stanza;
        var state = st ? st.state : (h.code === "escu_not_installed" ? "not installed" : "unverified");
        var head = el("div", { "class": "ucm-readiness-head" }, el("strong", { text: "Shipped by ESCU" }),
            ucm.badge("state: " + state.replace("_", " "), st ? (STANZA_KIND[st.state] || "neutral") : "neutral"),
            h.es && h.es.state === "installed" ? ucm.badge("Enterprise Security installed", "info") : null);
        var rows = [];
        if (st) {
            var actions = [];
            if (st.notable !== null && st.notable !== undefined) { actions.push("notable " + (st.notable ? "yes" : "no")); }
            if (st.risk !== null && st.risk !== undefined) { actions.push("risk " + (st.risk ? "yes" : "no")); }
            rows.push(["Saved search", el("span", { "class": "ucm-mono", text: st.name })]);
            rows.push(["Schedule", st.state === "unverified" || st.state === "not_found" ? "" :
                (st.scheduled ? "scheduled" : "not scheduled") + (st.cron ? ", cron " + st.cron : "") +
                (st.earliest ? ", " + st.earliest + " → " + st.latest : "")]);
            rows.push(["Actions configured", actions.join(", ")]);
            rows.push(["Detail", st.reason]);
        }
        rows.push(["Apps", appText(h.escu, "ESCU") + "; " + appText(h.es, "Enterprise Security")]);
        var link = h.es_link;
        var box = el("div", { "class": "ucm-card ucm-handoff" }, head,
            el("div", { "class": "ucm-pre", text: h.text }),
            kv(rows),
            link ? el("div", { "class": "ucm-actions" },
                el("a", { "class": "btn", href: appViewUrl(link.app_id, link.content_management_view), target: "_blank",
                    rel: "noopener noreferrer", text: "Open ES Content Management" }),
                el("a", { href: appViewUrl(link.app_id, ""), target: "_blank", rel: "noopener noreferrer", text: "Open the ES app" })) : null,
            link ? el("div", { "class": "ucm-sub", text: link.note }) : null,
            el("div", { "class": "ucm-sub", text: h.coverage_note }),
            h.validated ? el("div", { "class": "ucm-sub", text: h.validated }) : null);
        return section("Enterprise Security hand-off", box);
    }

    function parallelWarning(uc) {
        var h = uc.escu_handoff;
        if (!h || !h.parallel_copy || !h.parallel_copy.warn) { return null; }
        var why = [];
        if (h.parallel_copy.es_installed) { why.push("Enterprise Security is installed"); }
        if (h.parallel_copy.escu_enabled) { why.push("ESCU's own copy of this search is enabled"); }
        return ucm.stateBox("warn", "A SUN deployment would be a parallel copy (" + why.join("; ") + ")", h.parallel_copy.text +
            " This is a warning only; it does not block the workflow.");
    }

    function recordedParallel(rev) {
        var pc = rev && rev.parallel_copy;
        if (!pc || !pc.warned) { return null; }
        return el("div", { "class": "ucm-sub", text: "Recorded when this revision was drafted: " +
            (pc.es_installed ? "Enterprise Security was installed" : "") +
            (pc.es_installed && pc.escu_enabled ? "; " : "") +
            (pc.escu_enabled ? "ESCU's copy was enabled" : "") + " (" + (pc.stanza || "ESCU saved search") + ", read " + (pc.read_at || "") + " UTC)." });
    }

    function lineageBox(uc) {
        var twins = uc.spl_twins || [];
        var twinIds = twins.map(function (t) { return t.content_id; });
        var same = (uc.spl_duplicates || []).filter(function (id) { return twinIds.indexOf(id) < 0; });
        if (!twins.length && !same.length) { return null; }
        var box = el("div", { "class": "ucm-lineage" });
        if (twins.length) {
            var own = uc.authority && uc.authority.label ? " This record comes from " + ucm.providerLabel(uc.provenance.provider) +
                ": " + uc.authority.label.toLowerCase() + "." : "";
            var inner = el("div", {}, el("ul", {}, twins.map(twinLink)),
                el("div", { "class": "ucm-sub", text: "The primary SPL is identical after whitespace is normalised. Title, schedule, severity and " +
                    "compliance mappings can still differ." + own }),
                el("div", { "class": "ucm-sub", text: "Provider rule: ESCU is the source for detection content; Fenre supplies compliance and mapping " +
                    "context. The rule comes from the provider roles, not from comparing the two records." }),
                el("div", { "class": "ucm-sub", text: "Deploy it once: deploying both creates two saved searches that run the same SPL." }));
            var twinBox = ucm.stateBox("info", "This search also exists in another provider");
            twinBox.appendChild(inner);
            box.appendChild(twinBox);
        }
        if (same.length) {
            box.appendChild(ucm.stateBox("warn", "The primary SPL is identical in other use cases of this provider",
                "Deploying more than one of them runs the same search twice: " + same.join(", ") + "."));
        }
        return box;
    }

    function planItem(label, node) {
        return el("span", { "class": "ucm-plan-item" }, el("span", { "class": "ucm-sub", text: label }), node);
    }

    /* Selection, review and deployment controls stay as they were; they sit behind one disclosure button. */
    function planSection(uc) {
        var view = uc.deployment || { deployment: null, allowed_actions: [] };
        var dep = view.deployment;
        var rd = uc.readiness;
        var sel = uc.selection;
        var drift = dep && dep.live && dep.live.drift ? dep.live.drift.length : 0;
        var can = (view.allowed_actions || []).filter(function (a) { return a !== "draft"; })
            .map(function (a) { return actionLabel(a, view); });
        var status = el("div", { "class": "ucm-plan-status" },
            planItem("Selection", sel ? ucm.badge(sel.intent, sel.intent === "select" ? "ok" : "info") : ucm.badge("not selected", "neutral")),
            planItem("Readiness", rd ? ucm.readinessBadge(rd.state) : ucm.badge("not assessed", "neutral")),
            planItem("Deployment", dep ? ucm.badge(dep.state.replace("_", " "), STATE_KIND[dep.state] || "neutral") : ucm.badge("not deployed", "neutral")),
            dep ? planItem("Saved search", ucm.badge((dep.live && dep.live.status) || "absent", LIVE_KIND[(dep.live && dep.live.status) || "absent"])) : null,
            drift ? ucm.badge("drift: " + drift, "warn") : null,
            dep && dep.content_changed ? ucm.badge("provider content changed", "warn") : null);
        var panel = el("div", { "class": "ucm-plan-panel", id: "ucm-plan-panel" },
            anchored("ucm-sec-selection", section("Your selection", selectionBox(uc))),
            section("Deployment", deploymentBox(uc)));
        var toggle = el("button", { "class": "btn btn-primary", type: "button", "aria-controls": "ucm-plan-panel",
            onclick: function () { setPlan(!plan.open); } });
        plan.toggle = toggle;
        plan.panel = panel;
        setPlan(plan.open);
        return anchored("ucm-sec-deployment", section("Plan deployment",
            el("div", { "class": "ucm-plan" }, status,
                el("div", { "class": "ucm-actions" }, toggle,
                    el("span", { "class": "ucm-sub", text: can.length ? "Available to you now: " + can.join(", ") + "." :
                        ((view.allowed_actions || []).indexOf("draft") >= 0
                            ? "You can save a draft. The other actions are not available to you now; the panel says why."
                            : "No deployment action is available to you right now; the panel explains why.") })),
                panel)));
    }

    function externalBox(uc) {
        var x = uc.external;
        if (!x || (!x.accepted && !x.proposed)) { return null; }
        var parts = [];
        if (x.accepted) {
            var names = (x.matches || []).map(function (m) { return m.name + " (" + m.app + (m.enabled ? "" : ", disabled") + ")"; });
            parts.push(x.enabled
                ? "Enabled elsewhere: " + x.enabled + " matched search" + (x.enabled === 1 ? "" : "es") + " in other apps " + (x.enabled === 1 ? "is" : "are") + " enabled." +
                    (names.length ? " " + names.join("; ") + "." : "")
                : "Matched to " + x.accepted + " search" + (x.accepted === 1 ? "" : "es") + " in other apps, none enabled." + (names.length ? " " + names.join("; ") + "." : ""));
        }
        if (x.proposed) {
            parts.push(x.proposed + " search" + (x.proposed === 1 ? "" : "es") + " in other apps may implement this use case. Review them under Data Inventory, Detections already running here.");
        }
        return ucm.stateBox("info", "Detections outside SUNavigator", parts.join(" ") +
            " These are not deployed by SUNavigator and do not change its coverage levels.");
    }

    function render(uc) {
        var p = uc.provenance;
        provider = uc.provider_extras || {};
        ucm.clear(root);
        root.appendChild(el("div", { "class": "ucm-header" },
            el("div", { "class": "ucm-sub" }, el("a", { href: "ucm_catalogue", text: "‹ Content Catalogue" })),
            el("h2", { text: uc.title }),
            el("div", {}, ucm.providerBadge(p.provider), el("span", { "class": "ucm-mono", text: " " + uc.content_id + "  " }), ucm.criticalityBadge(uc.criticality),
                ucm.badge(uc.difficulty, "neutral"), ucm.chips(uc.domains), ucm.badge("review: " + uc.review_status, "info"),
                ucm.qualityBadges(uc.quality_flags),
                uc.provider_status === "withdrawn" ? ucm.badge("withdrawn upstream", "warn") : null),
            el("div", { "class": "ucm-sub", text: [ucm.providerLabel(p.provider), uc.category_name, uc.subcategory].filter(Boolean).join(" › ") }),
            el("div", { "class": "ucm-sub", text: [p.provider_version ? "Catalogue version " + p.provider_version : "",
                p.imported_at ? "imported " + p.imported_at.replace("T", " ").replace("Z", " UTC") : ""].filter(Boolean).join(", ") })));

        var rd = uc.readiness;
        var elsewhere = externalBox(uc);
        var lineage = lineageBox(uc);
        var guidance = guidanceBox(uc);
        var handoff = handoffBox(uc);
        var open = rd ? (rd.blockers || []).length + (rd.gaps || []).length : 0;

        var summaryPanel = [summaryStrip(uc), nextStep(uc), elsewhere, lineage,
            section("Description", text(uc.description)),
            section("Business value", text(uc.business_value)),
            section("Scope and testing", scopeAndTesting(uc)),
            section("Known false positives", text(uc.known_false_positives))];

        var requirementsPanel = [anchored("ucm-sec-requirements", section("Requirements and readiness",
                readinessBox(uc),
                requirementsTable(uc.requirements, uc.readiness),
                macroBox(uc),
                ucm.fold("Where requirements come from", el("div", { "class": "ucm-sub", text: "Requirements come from the provider record or are derived from its SPL; derived requirements are hypotheses with lower confidence and weight. " +
                    "Readiness combines the requirement results, and enabling a deployment is gated on it (see Deployment)." })),
                ucm.legend("What the statuses mean", ucm.STATUSES, ucm.statusBadge, ucm.STATUS_HELP),
                el("details", { "class": "ucm-details" }, el("summary", { text: "Provider data-source description" }), text(uc.data_sources_text)),
                uc.required_fields.length ? el("div", {}, el("strong", { text: "Required fields: " }), ucm.chips(uc.required_fields)) : null,
                uc.datamodel_acceleration_text ? el("details", { "class": "ucm-details" }, el("summary", { text: "Data model acceleration notes" }), text(uc.datamodel_acceleration_text)) : null)),
            guidance,
            section("Dependencies", dependencies(uc))];

        var sources = [{ label: "Primary search", spl: uc.spl, primary: true }, { label: "CIM search", spl: uc.cim_spl, primary: false }]
            .concat(uc.spl_variants.map(function (v) { return { label: "Variant: " + v.model, spl: v.spl, primary: false }; }));
        var searchPanel = [anchored("ucm-sec-spl", section("SPL and search",
                ucm.stateBox("info", "Imported SPL is untrusted content.", "It is shown for review. The catalogue and SUNavigator's checks never run it; only the bounded preview and, at your request, the search below do."),
                uc.source_filter ? ucm.stateBox("info", "This search filters on source=.",
                    "A control test rewrites that term to the per-run marker and labels a successful run adapted. The original source filter is not proven.") : null,
                spl("Primary search", uc.spl) || text("", "No primary SPL supplied."), spl("CIM search", uc.cim_spl),
                uc.spl_variants.map(function (v) { return spl("Variant: " + v.model + " (" + v.sourcetypes.join(", ") + ")", v.spl); }),
                validationBox(uc),
                searchBox(uc, sources))),
            section("Implementation", text(uc.instructions),
                uc.detailed_instructions ? el("details", { "class": "ucm-details" }, el("summary", { text: "Detailed implementation guide" }), text(uc.detailed_instructions)) : null,
                uc.visualization ? el("details", { "class": "ucm-details" }, el("summary", { text: "Suggested visualization" }), text(uc.visualization)) : null)];

        var deployPanel = [handoff, planSection(uc)];

        var detailsPanel = [anchored("ucm-sec-details", el("div", { "class": "ucm-section" })),
            section("Framework mappings", frameworks(uc)),
            section("References", references(uc)),
            section("Provenance", kv([
                ["Provider", p.provider], ["Provider record id", p.provider_record_id],
                ["Catalogue version", p.provider_version], ["Source commit", el("span", { "class": "ucm-mono", text: p.source_ref })],
                ["Source", p.source_url.indexOf("https://") === 0
                    ? el("a", { href: p.source_url, target: "_blank", rel: "noopener noreferrer", text: p.source_path })
                    : p.source_url],
                ["Git blob SHA (verified)", el("span", { "class": "ucm-mono", text: p.source_blob_sha })],
                ["Content hash (SHA-256)", el("span", { "class": "ucm-mono", text: p.source_hash })],
                ["Schema", p.source_schema], ["Imported (UTC)", p.imported_at],
                ["Normalizer", p.normalizer_version + (uc.normalized_with !== p.normalizer_version ? " (displayed with " + uc.normalized_with + ")" : "")],
                ["Last reviewed", uc.last_reviewed], ["Reviewer", uc.reviewer],
                ["Validation warnings", String(uc.validation_warning_count || 0)]]), providerExtras(uc))];

        var hash = (window.location.hash || "").replace(/^#/, "");
        tabset = ucm.tabs({ param: "tab", initial: ucm.queryParams().tab || TAB_OF[hash] || "", tabs: [
            { id: "summary", label: "Summary", node: summaryPanel },
            { id: "requirements", label: "Requirements and data", count: open, node: requirementsPanel },
            { id: "search", label: "Search", node: searchPanel },
            { id: "deploy", label: "Deploy", node: deployPanel },
            { id: "details", label: "Details", node: detailsPanel }] });
        if (tabset.current() === "deploy") { plan.open = true; setPlan(true); }
        root.appendChild(tabset.node);
    }

    if (!id) {
        ucm.clear(root).appendChild(ucm.stateBox("error", "No use case selected.", "Open a use case from the Content Catalogue."));
        return;
    }
    if (/^#ucm-sec-(selection|deployment)$/.test(window.location.hash || "")) { plan.open = true; }

    function load() {
        ucm.withMe(function (who) {
            me = who;
            ucm.get("usecase", { id: id }).done(render).fail(function (err) {
                ucm.clear(root).appendChild(ucm.stateBox("error", "The use case could not be loaded.", err.message));
            });
        });
    }

    load();
}
