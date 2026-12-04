/* A tiny AMD loader for the screenshot harness (tools/render_screenshots.py). Splunk's own loader is not available. */
(function () {
    var modules = { "jquery": window.jQuery, "splunk.util": {
        make_url: function (p) { return p; }, getFormKey: function () { return "harness"; } } };
    var waiting = {};
    var lastDefine = null;

    function load(id, done, failed) {
        if (Object.prototype.hasOwnProperty.call(modules, id)) { return done(modules[id]); }
        if (/!$/.test(id)) { modules[id] = true; return done(true); }
        if (!/^(https?:|\/)/.test(id)) { return failed(new Error("unknown module " + id)); }
        if (waiting[id]) { waiting[id].push([done, failed]); return; }
        waiting[id] = [[done, failed]];
        var s = document.createElement("script");
        s.src = id;
        s.onload = function () {
            var d = lastDefine; lastDefine = null;
            resolve(d.deps, function (args) {
                modules[id] = d.fn.apply(null, args);
                waiting[id].forEach(function (w) { w[0](modules[id]); });
            }, function (e) { waiting[id].forEach(function (w) { w[1](e); }); });
        };
        s.onerror = function () { waiting[id].forEach(function (w) { w[1](new Error("cannot load " + id)); }); };
        document.head.appendChild(s);
    }

    function resolve(deps, done, failed) {
        var out = [], i = 0;
        (function next() {
            if (i >= deps.length) { return done(out); }
            load(deps[i], function (m) { out.push(m); i++; next(); }, failed);
        }());
    }

    window.define = function (deps, fn) { lastDefine = { deps: deps, fn: fn }; };
    window.require = function (deps, fn, errFn) {
        resolve(deps, function (args) { fn.apply(null, args); }, function (e) { if (errFn) { errFn(e); } else { throw e; } });
    };
}());
