#!/usr/bin/env python3
"""Render the SUNavigator pages to PNG files for the user guide, without Splunk.

The real page scripts and the real ucm.css run in headless Chromium. What is not real: the Splunk page chrome (menu, header,
Splunk's own CSS), the AMD loader, and the REST backend, which is a deterministic stand-in with made-up data
(tools/screenshots/mock_api.py). So these images show the app's own layout and wording as of the current code,
not a live Splunk session. docs/images/ui/manifest.json says so for each image.

    python3 tools/render_screenshots.py [--only NAME ...] [--jquery PATH]

Needs Playwright with Chromium and a jQuery 3 file (npm install jquery@3 in a scratch folder; it is not part of the repository).
"""

import argparse
import json
import os
import re
import sys
import threading
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STATIC = os.path.join(ROOT, "sunavigator", "appserver", "static")
VIEWS = os.path.join(ROOT, "sunavigator", "default", "data", "ui", "views")
SHOTS = os.path.join(HERE, "screenshots")
sys.path.insert(0, SHOTS)

import mock_api  # noqa: E402
import scenarios  # noqa: E402

JQUERY_CANDIDATES = (os.environ.get("JQUERY_JS", ""), "/tmp/shots/node_modules/jquery/dist/jquery.min.js")
STATE = {"role": "analyst"}


def read(path, mode="r"):
    with open(path, mode, **({} if "b" in mode else {"encoding": "utf-8"})) as handle:
        return handle.read()


def view_page(view, jquery_path):
    tree = ET.fromstring(read(os.path.join(VIEWS, view + ".xml")))
    label = (tree.findtext("label") or view).strip()
    description = (tree.findtext("description") or "").strip()
    script = tree.get("script")
    panels = "".join(ET.tostring(child, encoding="unicode", method="html") for html in tree.iter("html") for child in html)
    panels = re.sub(r"\sxmlns(:\w+)?=\"[^\"]*\"", "", panels)
    return """<!doctype html><html><head><meta charset="utf-8"><title>%s</title>
<link rel="stylesheet" href="/static/app/sunavigator/BASE.css">
<link rel="stylesheet" href="/static/app/sunavigator/ucm.css">
<script src="/vendor/jquery.js"></script><script src="/vendor/amd_shim.js"></script></head>
<body><div class="harness-page"><h2>%s</h2><p class="harness-desc">%s</p>%s</div>
<script src="/static/app/sunavigator/%s"></script></body></html>""" % (label, label, description, panels, script)


class Handler(BaseHTTPRequestHandler):
    jquery = ""

    def log_message(self, *args):
        pass

    def send(self, status, body, kind):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def route(self, method):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        params = {k: v[-1] for k, v in parse_qs(parsed.query, keep_blank_values=True).items()}
        if path.startswith("/splunkd/__raw/services/ucm/"):
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length).decode("utf-8") if length else ""
            status, payload = mock_api.handle(STATE["role"], method, path.split("/services/ucm/", 1)[1], params,
                                              json.loads(body) if body.strip() else {})
            return self.send(status, json.dumps(payload), "application/json")
        if path == "/splunkd/__raw/services/authentication/current-context":
            return self.send(200, json.dumps({"entry": [{"content": {"capabilities": ["search"], "username": STATE["role"]}}]}), "application/json")
        if path.startswith("/page/"):
            return self.send(200, view_page(path[6:], self.jquery), "text/html; charset=utf-8")
        if path == "/vendor/jquery.js":
            return self.send(200, read(self.jquery, "rb"), "application/javascript")
        if path == "/vendor/amd_shim.js":
            return self.send(200, read(os.path.join(SHOTS, "amd_shim.js"), "rb"), "application/javascript")
        if path.startswith("/static/app/sunavigator/"):
            name = path[len("/static/app/sunavigator/"):]
            full = os.path.normpath(os.path.join(STATIC, name))
            if name == "BASE.css":
                full = os.path.join(SHOTS, "BASE.css")
            if full.startswith(STATIC) or name == "BASE.css":
                if os.path.isfile(full):
                    return self.send(200, read(full, "rb"), "text/css" if full.endswith(".css") else "application/javascript")
        return self.send(404, "not found", "text/plain")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", nargs="*", default=[])
    parser.add_argument("--jquery", default="")
    parser.add_argument("--out", default=os.path.join(ROOT, "docs", "images", "ui"))
    args = parser.parse_args()
    jquery = next((p for p in (args.jquery,) + JQUERY_CANDIDATES if p and os.path.isfile(p)), "")
    if not jquery:
        sys.exit("No jQuery 3 file found. Pass --jquery PATH or set JQUERY_JS.")
    Handler.jquery = jquery
    from playwright.sync_api import sync_playwright

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % server.server_address[1]
    os.makedirs(args.out, exist_ok=True)
    chosen = [s for s in scenarios.SCENARIOS if not args.only or s["name"] in args.only]
    taken = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for scenario in chosen:
            STATE["role"] = scenario.get("role", "analyst")
            mock_api.reset(scenario.get("seed"))
            context = browser.new_context(viewport={"width": scenario.get("width", 1280), "height": scenario.get("height", 900)},
                                          device_scale_factor=1)
            page = context.new_page()
            problems = []
            page.on("pageerror", lambda e, p=problems: p.append("page error: %s" % e))
            page.on("console", lambda m, p=problems: p.append("console: %s" % m.text) if m.type == "error" else None)
            page.goto("%s/page/%s%s" % (base, scenario["view"], scenario.get("query", "")))
            page.wait_for_function("document.querySelector('.ucm-loading') === null", timeout=15000)
            page.wait_for_timeout(250)
            act = scenario.get("act")
            if act:
                act(page)
                page.wait_for_timeout(350)
            target = scenario.get("clip", ".harness-page")
            file = os.path.join(args.out, scenario["name"] + ".png")
            if target:
                page.locator(target).first.screenshot(path=file)
            else:
                page.screenshot(path=file, full_page=True)
            print("%-34s %s%s" % (scenario["name"], os.path.relpath(file, ROOT), ("   !! " + "; ".join(problems)) if problems else ""))
            taken.append((scenario, problems))
            context.close()
        browser.close()
    server.shutdown()
    if not args.only:
        manifest = [{"file": s["name"] + ".png", "view": s["view"] + s.get("query", ""), "role": s.get("role", "analyst"),
                     "shows": s["shows"], "guide_section": s.get("guide", "")} for s, _ in taken]
        with open(os.path.join(args.out, "manifest.json"), "w", encoding="utf-8") as handle:
            json.dump({"source": "tools/render_screenshots.py", "kind": "Real page scripts and ucm.css in headless Chromium; "
                       "stand-in Splunk chrome and a mock REST backend with made-up data. Not a live Splunk session.",
                       "images": manifest}, handle, indent=1)
            handle.write("\n")
    bad = [s["name"] for s, p in taken if p]
    if bad:
        sys.exit("Page problems in: " + ", ".join(bad))


if __name__ == "__main__":
    main()
