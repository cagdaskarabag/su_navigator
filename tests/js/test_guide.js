"use strict";
var assert = require("assert");
var fs = require("fs");
var path = require("path");
var vm = require("vm");
var runView = require("./fake_dom").runView;

var STATIC = path.join(__dirname, "..", "..", "sunavigator", "appserver", "static");
var TEXT_URL = "../app/sunavigator/guide/text";

function bundled() {
    var out;
    vm.runInNewContext(fs.readFileSync(path.join(STATIC, "guide", "text.js"), "utf8"), { define: function (deps, f) { out = f(); } });
    return out;
}
function open(text, opts) {
    var amd = {};
    amd[TEXT_URL] = text;
    return runView("ucm_guide.js", "ucm-guide", {}, Object.assign({ amd: amd }, opts || {}));
}
function anchorsOf(v, pred) { return v.root.find(function (n) { return n.tagName === "A" && pred(n); }); }
function tocLinks(v) { return anchorsOf(v, function (n) { return /^\?c=/.test(n.getAttribute("href") || "") && n.textContent.indexOf(":") !== 0; }); }
function h2(v) { var h = v.root.find(function (n) { return n.tagName === "H2"; }); return h.length ? h[0].textContent : ""; }
function clickLink(v, node) { node.dispatch("click"); }
function lastChapter(v) { var u = v.urls[v.urls.length - 1] || ""; return (/[?&]c=([^&]*)/.exec(u) || [])[1]; }

var REAL = bundled();
var tests = {
    "the bundled text is the guide, with one chapter per second-level heading": function () {
        var doc = fs.readFileSync(path.join(__dirname, "..", "..", "docs", "USER_GUIDE.md"), "utf8");
        assert.strictEqual(REAL.indexOf("!["), -1, "the bundled text has no screenshots");
        assert.strictEqual((REAL.match(/^## /gm) || []).length, (doc.match(/^## /gm) || []).length);
        var v = open(REAL);
        var chapters = (doc.match(/^## /gm) || []).length + 1;
        var toc = v.root.find(function (n) { return n.getAttribute("class") === "ucm-guide-toc"; })[0];
        var links = toc.find(function (n) { return n.tagName === "A"; });
        assert.strictEqual(links.length, chapters);
        assert.ok(/Chapters/.test(toc.textContent) && /Tasks/.test(toc.textContent));
        assert.ok(!/Task: /.test(toc.textContent), "task titles are shown without the prefix");
        assert.ok(/SUNavigator user guide/.test(v.root.textContent));
    },
    "every chapter renders without markdown left over and loads no pictures": function () {
        var v = open(REAL);
        var toc = v.root.find(function (n) { return n.getAttribute("class") === "ucm-guide-toc"; })[0];
        var count = toc.find(function (n) { return n.tagName === "A"; }).length;
        for (var i = 0; i < count; i++) {
            var toc2 = v.root.find(function (n) { return n.getAttribute("class") === "ucm-guide-toc"; })[0];
            toc2.find(function (n) { return n.tagName === "A"; })[i].dispatch("click");
            var content = v.root.find(function (n) { return n.getAttribute("class") === "ucm-guide-content"; })[0];
            var t = content.textContent;
            ["**", "](", "<a id", "|---", "![", "\\|"].forEach(function (bad) {
                assert.strictEqual(t.indexOf(bad), -1, "chapter " + i + " shows raw markdown: " + bad + " near " + t.slice(Math.max(0, t.indexOf(bad) - 40), t.indexOf(bad) + 40));
            });
            assert.strictEqual(content.find(function (n) { return n.tagName === "IMG"; }).length, 0, "chapter " + i + " loads a picture");
        }
    },
    "every chapter that is about an app page opens it, and only pages that exist": function () {
        var src = fs.readFileSync(path.join(STATIC, "ucm_guide.js"), "utf8");
        var block = src.slice(src.indexOf("var APP_LINKS"), src.indexOf("};", src.indexOf("var APP_LINKS")));
        var keys = block.match(/"[a-z0-9\-]+": \[/g).map(function (k) { return k.slice(1, k.indexOf('"', 1)); });
        var doc = fs.readFileSync(path.join(__dirname, "..", "..", "docs", "USER_GUIDE.md"), "utf8");
        assert.ok(keys.length >= 30, "the map covers the page and task chapters: " + keys.length);
        keys.forEach(function (k) { assert.ok(doc.indexOf('<a id="' + k + '"></a>') >= 0, "APP_LINKS names a chapter the guide does not have: " + k); });
        var views = path.join(__dirname, "..", "..", "sunavigator", "default", "data", "ui", "views");
        var nav = fs.readFileSync(path.join(__dirname, "..", "..", "sunavigator", "default", "data", "ui", "nav", "default.xml"), "utf8");
        var v = open(REAL);
        var toc = v.root.find(function (n) { return n.getAttribute("class") === "ucm-guide-toc"; })[0];
        var count = toc.find(function (n) { return n.tagName === "A"; }).length;
        var withBar = 0, seen = {};
        for (var i = 0; i < count; i++) {
            v.root.find(function (n) { return n.getAttribute("class") === "ucm-guide-toc"; })[0].find(function (n) { return n.tagName === "A"; })[i].dispatch("click");
            var bars = v.root.find(function (n) { return n.getAttribute("class") === "ucm-guide-open"; });
            if (!bars.length) { continue; }
            withBar++;
            bars[0].find(function (n) { return n.tagName === "A"; }).forEach(function (a) {
                var view = a.getAttribute("href");
                seen[view] = true;
                assert.ok(/^ucm_[a-z_]+$/.test(view), view);
                assert.ok(fs.existsSync(path.join(views, view + ".xml")), "no such page: " + view);
                assert.ok(nav.indexOf('name="' + view + '"') >= 0, "not in the menu: " + view);
                assert.ok(a.textContent.length > 3);
            });
        }
        assert.strictEqual(withBar, keys.length, "one bar per mapped chapter");
        ["ucm_catalogue", "ucm_readiness", "ucm_inventory", "ucm_deployments", "ucm_content_admin", "ucm_app_admin", "ucm_coverage"].forEach(function (view) { assert.ok(seen[view], view + " is linked"); });
        v.root.find(function (n) { return n.getAttribute("class") === "ucm-guide-toc"; })[0].find(function (n) { return n.tagName === "A"; })
            .filter(function (n) { return /Readiness/.test(n.textContent); })[0].dispatch("click");
        assert.ok(/Open in the app/.test(v.root.textContent));
    },
    "every link inside the guide goes somewhere": function () {
        var v = open(REAL);
        var toc = v.root.find(function (n) { return n.getAttribute("class") === "ucm-guide-toc"; })[0];
        var count = toc.find(function (n) { return n.tagName === "A"; }).length;
        var checked = 0;
        for (var i = 0; i < count; i++) {
            v.root.find(function (n) { return n.getAttribute("class") === "ucm-guide-toc"; })[0]
                .find(function (n) { return n.tagName === "A"; })[i].dispatch("click");
            var content = v.root.find(function (n) { return n.getAttribute("class") === "ucm-guide-content"; })[0];
            content.find(function (n) { return n.tagName === "A" && n.getAttribute("data-guide-link") !== null; }).forEach(function (a) {
                var before = v.urls.length;
                a.dispatch("click");
                assert.strictEqual(v.urls.length, before + 1, "a link to #" + a.getAttribute("data-guide-link") + " goes nowhere (chapter " + i + ")");
                checked++;
                v.root.find(function (n) { return n.getAttribute("class") === "ucm-guide-toc"; })[0]
                    .find(function (n) { return n.tagName === "A"; })[i].dispatch("click");
            });
            content.find(function (n) { return n.tagName === "A" && n.getAttribute("target") === "_blank"; }).forEach(function (a) {
                assert.ok(/^https?:\/\//.test(a.getAttribute("href")), a.getAttribute("href"));
                assert.strictEqual(a.getAttribute("rel"), "noopener noreferrer");
            });
        }
        assert.ok(checked > 40, "internal links checked: " + checked);
    },
    "a contents link opens the chapter it names": function () {
        var v = open(REAL);
        anchorsOf(v, function (n) { return n.getAttribute("data-guide-link") === "page-readiness"; })[0].dispatch("click");
        assert.strictEqual(h2(v), "Readiness");
        assert.strictEqual(lastChapter(v), "readiness");
    },
    "?c= opens that chapter and the address follows the reader": function () {
        var v = open(REAL, { search: "?c=troubleshooting" });
        assert.strictEqual(h2(v), "Troubleshooting");
        anchorsOf(v, function (n) { return /^Next: /.test(n.textContent); })[0].dispatch("click");
        assert.notStrictEqual(h2(v), "Troubleshooting");
        assert.ok(anchorsOf(v, function (n) { return /^Previous: Troubleshooting/.test(n.textContent); }).length === 1);
    },
    "an unknown ?c= opens the first chapter": function () {
        assert.ok(/SUNavigator user guide/.test(open(REAL, { search: "?c=nope" }).root.textContent));
    },
    "the Home links land on chapters": function () {
        ["quick-start", "glossary", "page-readiness", "page-use-case", "roles-and-permissions", "troubleshooting"].forEach(function (id) {
            var v = open(REAL, { search: "?c=" + id });
            assert.ok(h2(v) !== "", id);
            assert.strictEqual(lastChapter(v) !== undefined, true, id);
        });
    },
    "search narrows the contents to chapters that match and counts the hits": function () {
        var v = open(REAL);
        var box = v.root.find(function (n) { return n.tagName === "INPUT"; })[0];
        box.value = "second person";
        box.dispatch("input");
        var toc = v.root.find(function (n) { return n.getAttribute("class") === "ucm-guide-toc"; })[0];
        assert.ok(/chapters? match/.test(toc.textContent) && /\d+ hits?\)/.test(toc.textContent), toc.textContent);
        var first = toc.find(function (n) { return n.tagName === "A"; })[0];
        first.dispatch("click");
        assert.ok(/second person/i.test(v.root.find(function (n) { return n.getAttribute("class") === "ucm-guide-content"; })[0].textContent));
        box.value = "zzzzqqqq";
        box.dispatch("input");
        assert.ok(/No chapter matches/.test(toc.textContent));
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
        var md = ["# T", "", "[bad](javascript:alert(1)) and [ok](https://example.org/x) and [doc](FEATURE_STATUS.md)", "",
            "<script>alert(1)</script> ![evil](https://evil.example/x.png) ![up](../../etc/x.png)"].join("\n");
        var v = open(md);
        var hrefs = v.root.find(function (n) { return n.tagName === "A" && n.getAttribute("target") === "_blank"; }).map(function (n) { return n.getAttribute("href"); });
        assert.ok(hrefs.indexOf("https://example.org/x") >= 0);
        assert.ok(hrefs.indexOf("https://github.com/cagdaskarabag/su_navigator/blob/main/docs/FEATURE_STATUS.md") >= 0);
        assert.ok(!hrefs.some(function (h) { return /javascript:/i.test(h); }));
        assert.strictEqual(v.root.find(function (n) { return n.tagName === "SCRIPT" || n.tagName === "IMG"; }).length, 0);
        assert.ok(/<script>alert\(1\)<\/script>/.test(v.root.textContent), "raw html is shown as text");
    },
    "a missing guide module says so and points to GitHub": function () {
        var v = runView("ucm_guide.js", "ucm-guide", {}, { amd: {} });
        assert.ok(/could not be loaded/.test(v.root.textContent) && /github\.com/.test(v.root.textContent));
    }
};

var failed = 0;
Object.keys(tests).forEach(function (name) {
    try { tests[name](); console.log("ok   " + name); } catch (e) { failed++; console.log("FAIL " + name + ": " + (e.stack || e.message)); }
});
process.exit(failed ? 1 : 0);
