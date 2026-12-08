"use strict";
var assert = require("assert");
var fs = require("fs");
var path = require("path");
var vm = require("vm");
var runView = require("./fake_dom").runView;

var ROOT = path.join(__dirname, "..", "..");
var STATIC = path.join(ROOT, "sunavigator", "appserver", "static");
var BASE = "../app/sunavigator/guide/";
var IDS = ["user-guide", "operator-guide", "feature-status", "security", "architecture", "roadmap", "fenre-findings", "changelog"];
var SOURCES = { "user-guide": "docs/USER_GUIDE.md", "operator-guide": "docs/OPERATOR_GUIDE.md", "feature-status": "docs/FEATURE_STATUS.md",
    "security": "docs/SECURITY.md", "architecture": "docs/ARCHITECTURE.md", "roadmap": "docs/ROADMAP.md",
    "fenre-findings": "docs/FENRE_FINDINGS.md", "changelog": "CHANGELOG.md" };

function bundled(id) {
    var out;
    vm.runInNewContext(fs.readFileSync(path.join(STATIC, "guide", id + ".js"), "utf8"), { define: function (deps, f) { out = f(); } });
    return out;
}
var ALL = {};
IDS.forEach(function (id) { ALL[id] = bundled(id); });

function open(texts, opts) {
    var amd = {};
    var map = typeof texts === "string" ? { "user-guide": texts } : texts;
    Object.keys(map).forEach(function (id) { amd[BASE + id] = map[id]; });
    return runView("ucm_guide.js", "ucm-guide", {}, Object.assign({ amd: amd }, opts || {}));
}
function byClass(v, name) { return v.root.find(function (n) { return n.getAttribute("class") === name; })[0]; }
function toc(v) { return byClass(v, "ucm-guide-toc"); }
function content(v) { return byClass(v, "ucm-guide-content"); }
function tocLinks(v) { return toc(v).find(function (n) { return n.tagName === "A"; }); }
function docLinks(v) { return byClass(v, "ucm-guide-docs").find(function (n) { return n.tagName === "A"; }); }
function anchorsOf(v, pred) { return v.root.find(function (n) { return n.tagName === "A" && pred(n); }); }
function h2(v) { var h = v.root.find(function (n) { return n.tagName === "H2"; }); return h.length ? h[0].textContent : ""; }
function lastUrl(v) { return v.urls[v.urls.length - 1] || ""; }
function lastChapter(v) { return (/[?&]c=([^&]*)/.exec(lastUrl(v)) || [])[1]; }
function openDocument(v, id) { docLinks(v).filter(function (a) { return a.getAttribute("data-guide-doc") === id; })[0].dispatch("click"); }
function eachChapter(v, fn) {
    var count = tocLinks(v).length;
    for (var i = 0; i < count; i++) { tocLinks(v)[i].dispatch("click"); fn(i, content(v)); }
    return count;
}

var REAL = ALL["user-guide"];
var tests = {
    "the documents are the current ones, in order, without screenshots": function () {
        var v = open(ALL);
        assert.deepStrictEqual(docLinks(v).map(function (a) { return a.getAttribute("data-guide-doc"); }), IDS);
        assert.strictEqual(docLinks(v)[0].parentNode.getAttribute("class"), "ucm-guide-current");
        IDS.forEach(function (id) {
            var doc = fs.readFileSync(path.join(ROOT, SOURCES[id]), "utf8");
            assert.strictEqual(ALL[id].indexOf("!["), -1, id + " has no screenshots");
            assert.strictEqual((ALL[id].match(/^## /gm) || []).length, (doc.match(/^## /gm) || []).length, id);
        });
    },
    "the user guide opens first with one chapter per second-level heading": function () {
        var v = open(ALL);
        var doc = fs.readFileSync(path.join(ROOT, "docs", "USER_GUIDE.md"), "utf8");
        assert.strictEqual(tocLinks(v).length, (doc.match(/^## /gm) || []).length + 1);
        assert.ok(/Chapters/.test(toc(v).textContent) && /Tasks/.test(toc(v).textContent));
        assert.ok(!/Task: /.test(toc(v).textContent), "task titles are shown without the prefix");
        assert.ok(/SUNavigator user guide/.test(v.root.textContent));
    },
    "every chapter of every document renders without markdown left over and loads no pictures": function () {
        var v = open(ALL);
        var total = 0;
        IDS.forEach(function (id) {
            openDocument(v, id);
            total += eachChapter(v, function (i, node) {
                var t = node.textContent;
                ["**", "](", "<a id", "|---", "![", "\\|"].forEach(function (bad) {
                    assert.strictEqual(t.indexOf(bad), -1, id + " chapter " + i + " shows raw markdown: " + bad + " near " + t.slice(Math.max(0, t.indexOf(bad) - 40), t.indexOf(bad) + 40));
                });
                assert.strictEqual(node.find(function (n) { return n.tagName === "IMG"; }).length, 0, id + " chapter " + i + " loads a picture");
            });
        });
        assert.ok(total > 120, "chapters rendered: " + total);
    },
    "every chapter that is about an app page opens it, and only pages that exist": function () {
        var src = fs.readFileSync(path.join(STATIC, "ucm_guide.js"), "utf8");
        var block = src.slice(src.indexOf("var APP_LINKS"), src.indexOf("};", src.indexOf("var APP_LINKS")));
        var keys = block.match(/"[a-z0-9\-]+": \[/g).map(function (k) { return k.slice(1, k.indexOf('"', 1)); });
        var doc = fs.readFileSync(path.join(ROOT, "docs", "USER_GUIDE.md"), "utf8");
        assert.ok(keys.length >= 30, "the map covers the page and task chapters: " + keys.length);
        keys.forEach(function (k) { assert.ok(doc.indexOf('<a id="' + k + '"></a>') >= 0, "APP_LINKS names a chapter the guide does not have: " + k); });
        var views = path.join(ROOT, "sunavigator", "default", "data", "ui", "views");
        var nav = fs.readFileSync(path.join(ROOT, "sunavigator", "default", "data", "ui", "nav", "default.xml"), "utf8");
        var v = open(ALL);
        var withBar = 0, seen = {};
        eachChapter(v, function (i, node) {
            var bars = v.root.find(function (n) { return n.getAttribute("class") === "ucm-guide-open"; });
            if (!bars.length) { return; }
            withBar++;
            bars[0].find(function (n) { return n.tagName === "A"; }).forEach(function (a) {
                var view = a.getAttribute("href");
                seen[view] = true;
                assert.ok(/^ucm_[a-z_]+$/.test(view), view);
                assert.ok(fs.existsSync(path.join(views, view + ".xml")), "no such page: " + view);
                assert.ok(nav.indexOf('name="' + view + '"') >= 0, "not in the menu: " + view);
                assert.ok(a.textContent.length > 3);
            });
        });
        assert.strictEqual(withBar, keys.length, "one bar per mapped chapter");
        ["ucm_catalogue", "ucm_readiness", "ucm_inventory", "ucm_deployments", "ucm_content_admin", "ucm_app_admin", "ucm_coverage"].forEach(function (view) { assert.ok(seen[view], view + " is linked"); });
        openDocument(v, "operator-guide");
        assert.strictEqual(v.root.find(function (n) { return n.getAttribute("class") === "ucm-guide-open"; }).length, 0, "only the user guide maps chapters to pages");
    },
    "every link inside every document goes somewhere": function () {
        var v = open(ALL);
        var checked = 0, crossDoc = 0;
        IDS.forEach(function (id) {
            openDocument(v, id);
            var count = tocLinks(v).length;
            for (var i = 0; i < count; i++) {
                tocLinks(v)[i].dispatch("click");
                content(v).find(function (n) { return n.tagName === "A" && n.getAttribute("data-guide-link") !== null; }).forEach(function (a) {
                    var before = v.urls.length;
                    a.dispatch("click");
                    assert.strictEqual(v.urls.length, before + 1, id + ": a link to #" + a.getAttribute("data-guide-link") + " goes nowhere (chapter " + i + ")");
                    checked++;
                    tocLinks(v)[i].dispatch("click");
                });
                content(v).find(function (n) { return n.tagName === "A" && n.getAttribute("data-guide-doc") !== null; }).forEach(function (a) {
                    assert.ok(IDS.indexOf(a.getAttribute("data-guide-doc")) >= 0, a.getAttribute("href"));
                    var wanted = a.getAttribute("data-guide-doc");
                    a.dispatch("click");
                    assert.ok(docLinks(v).filter(function (d) { return d.parentNode.getAttribute("class") === "ucm-guide-current"; })[0].getAttribute("data-guide-doc") === wanted,
                        id + ": the link to " + a.getAttribute("href") + " did not open that document");
                    crossDoc++;
                    openDocument(v, id);
                    tocLinks(v)[i].dispatch("click");
                });
                content(v).find(function (n) { return n.tagName === "A" && n.getAttribute("target") === "_blank"; }).forEach(function (a) {
                    assert.ok(/^https?:\/\//.test(a.getAttribute("href")), a.getAttribute("href"));
                    assert.strictEqual(a.getAttribute("rel"), "noopener noreferrer");
                });
            }
        });
        assert.ok(checked > 60, "internal links checked: " + checked);
        assert.ok(crossDoc > 5, "links between documents checked: " + crossDoc);
    },
    "a document opens from the list and the address names it": function () {
        var v = open(ALL);
        openDocument(v, "operator-guide");
        assert.ok(/doc=operator-guide/.test(lastUrl(v)), lastUrl(v));
        assert.ok(/Operator guide/i.test(v.root.textContent) || /operator guide/i.test(content(v).textContent));
        openDocument(v, "user-guide");
        assert.ok(!/doc=/.test(lastUrl(v)), "the user guide is the default and needs no parameter");
    },
    "?doc= and ?c= open that document and chapter; an unknown document opens the user guide": function () {
        var v = open(ALL, { search: "?doc=changelog" });
        assert.ok(/doc=changelog/.test(lastUrl(v)));
        assert.ok(/0\.\d+\.\d+/.test(h2(v)) || /Changelog/i.test(content(v).textContent), h2(v));
        var w = open(ALL, { search: "?doc=operator-guide&c=2-requirements" });
        assert.ok(/Requirements/.test(h2(w)), h2(w));
        assert.ok(/SUNavigator user guide/.test(open(ALL, { search: "?doc=nope" }).root.textContent));
    },
    "a long chapter lists its sections at the top": function () {
        var v = open(ALL, { search: "?doc=operator-guide" });
        var found = 0;
        eachChapter(v, function (i, node) {
            var bars = v.root.find(function (n) { return n.getAttribute("class") === "ucm-guide-onpage"; });
            if (bars.length) {
                found++;
                var links = bars[0].find(function (n) { return n.tagName === "A"; });
                assert.ok(links.length >= 3);
                links.forEach(function (a) { assert.ok(/^#/.test(a.getAttribute("href"))); assert.ok(node.find(function (n) { return n.getAttribute("id") === a.getAttribute("href").slice(1); }).length >= 1, a.getAttribute("href")); });
            }
        });
        assert.ok(found >= 5, "chapters with an on-this-page list: " + found);
    },
    "a contents link opens the chapter it names": function () {
        var v = open(ALL);
        anchorsOf(v, function (n) { return n.getAttribute("data-guide-link") === "page-readiness"; })[0].dispatch("click");
        assert.strictEqual(h2(v), "Readiness");
        assert.strictEqual(lastChapter(v), "readiness");
    },
    "?c= opens that chapter and the address follows the reader": function () {
        var v = open(ALL, { search: "?c=troubleshooting" });
        assert.strictEqual(h2(v), "Troubleshooting");
        anchorsOf(v, function (n) { return /^Next: /.test(n.textContent); })[0].dispatch("click");
        assert.notStrictEqual(h2(v), "Troubleshooting");
        assert.ok(anchorsOf(v, function (n) { return /^Previous: Troubleshooting/.test(n.textContent); }).length === 1);
    },
    "an unknown ?c= opens the first chapter": function () {
        assert.ok(/SUNavigator user guide/.test(open(ALL, { search: "?c=nope" }).root.textContent));
    },
    "the Home links land on chapters": function () {
        ["quick-start", "glossary", "page-readiness", "page-use-case", "roles-and-permissions", "troubleshooting"].forEach(function (id) {
            var v = open(ALL, { search: "?c=" + id });
            assert.ok(h2(v) !== "", id);
            assert.strictEqual(lastChapter(v) !== undefined, true, id);
        });
    },
    "search narrows the contents of the open document and counts the hits": function () {
        var v = open(ALL);
        var box = v.root.find(function (n) { return n.tagName === "INPUT"; })[0];
        box.value = "second person";
        box.dispatch("input");
        assert.ok(/chapters? match/.test(toc(v).textContent) && /\d+ hits?\)/.test(toc(v).textContent), toc(v).textContent);
        tocLinks(v)[0].dispatch("click");
        assert.ok(/second person/i.test(content(v).textContent));
        box.value = "zzzzqqqq";
        box.dispatch("input");
        assert.ok(/No chapter matches/.test(toc(v).textContent));
        openDocument(v, "security");
        assert.strictEqual(box.value, "", "the search box is cleared when the document changes");
    },
    "markdown: lists with indented pictures, tables with a pipe in code, emphasis and escapes": function () {
        var md = ["# T", "", "1. first", "", "   ![Shot](images/user-guide/02-home.png)", "", "2. second **bold** and *it*", "- a", "- b", "",
            "| Name | Value |", "|---|---|", "| `a|b` | x \\| y |", "", "Plain \\*not italic\\* and `code *x*`."].join("\n");
        var v = open(md);
        var ol = v.root.find(function (n) { return n.tagName === "OL"; });
        assert.strictEqual(ol.length, 1, "items 1 and 2 are one list");
        assert.strictEqual(ol[0].find(function (n) { return n.tagName === "LI"; }).length, 2);
        assert.strictEqual(ol[0].find(function (n) { return n.tagName === "IMG"; }).length, 0);
        assert.ok(/\[Shot\]/.test(ol[0].textContent), "a picture is shown as its description");
        assert.strictEqual(v.root.find(function (n) { return n.getAttribute("class") === "ucm-guide-content"; })[0].find(function (n) { return n.tagName === "UL"; }).length, 1);
        var cells = v.root.find(function (n) { return n.tagName === "TD"; }).map(function (n) { return n.textContent; });
        assert.deepStrictEqual(cells, ["a|b", "x | y"]);
        assert.ok(v.root.find(function (n) { return n.tagName === "STRONG"; }).length === 1 && v.root.find(function (n) { return n.tagName === "EM"; }).length === 1);
        assert.ok(/Plain \*not italic\* and code \*x\*\./.test(v.root.textContent));
    },
    "markdown: unsafe links, raw html and foreign images are not turned into live elements": function () {
        var md = ["# T", "", "[bad](javascript:alert(1)) and [ok](https://example.org/x) and [doc](DECISIONS.md)", "",
            "<script>alert(1)</script> ![evil](https://evil.example/x.png) ![up](../../etc/x.png)"].join("\n");
        var v = open(md);
        var hrefs = v.root.find(function (n) { return n.tagName === "A" && n.getAttribute("target") === "_blank"; }).map(function (n) { return n.getAttribute("href"); });
        assert.ok(hrefs.indexOf("https://example.org/x") >= 0);
        assert.ok(hrefs.indexOf("https://github.com/cagdaskarabag/su_navigator/blob/main/docs/DECISIONS.md") >= 0);
        assert.ok(!hrefs.some(function (h) { return /javascript:/i.test(h); }));
        assert.strictEqual(v.root.find(function (n) { return n.tagName === "SCRIPT" || n.tagName === "IMG"; }).length, 0);
        assert.ok(/<script>alert\(1\)<\/script>/.test(v.root.textContent), "raw html is shown as text");
    },
    "a missing document module says so and points to GitHub, and the others still open": function () {
        var v = runView("ucm_guide.js", "ucm-guide", {}, { amd: {} });
        assert.ok(/could not be loaded/.test(v.root.textContent) && /github\.com/.test(v.root.textContent));
        var w = open({ "user-guide": REAL });
        openDocument(w, "security");
        assert.ok(/could not be loaded/.test(w.root.textContent) && /SECURITY\.md/.test(w.root.textContent));
        openDocument(w, "user-guide");
        assert.ok(/SUNavigator user guide/.test(content(w).textContent));
    },
    "a link to another bundled document opens it in the app and any other file goes to GitHub": function () {
        var md = ["# T", "", "[ops](OPERATOR_GUIDE.md#2-requirements) and [dec](DECISIONS.md) and [chg](../CHANGELOG.md)"].join("\n");
        var v = open({ "user-guide": md, "operator-guide": ALL["operator-guide"], changelog: ALL.changelog });
        var inApp = content(v).find(function (n) { return n.tagName === "A" && n.getAttribute("data-guide-doc") !== null; });
        assert.deepStrictEqual(inApp.map(function (a) { return a.getAttribute("data-guide-doc"); }), ["operator-guide", "changelog"]);
        var out = content(v).find(function (n) { return n.tagName === "A" && n.getAttribute("target") === "_blank"; });
        assert.deepStrictEqual(out.map(function (a) { return a.getAttribute("href"); }), ["https://github.com/cagdaskarabag/su_navigator/blob/main/docs/DECISIONS.md"]);
        inApp[0].dispatch("click");
        assert.ok(/Requirements/.test(h2(v)), h2(v));
    }
};

var failed = 0;
Object.keys(tests).forEach(function (name) {
    try { tests[name](); console.log("ok   " + name); } catch (e) { failed++; console.log("FAIL " + name + ": " + (e.stack || e.message)); }
});
process.exit(failed ? 1 : 0);
