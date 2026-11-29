#!/usr/bin/env python3
"""Run Sigma's own regression events against the searches this app translates, on a lab Splunk.

Sigma publishes ``regression_data/``: for rules with status test or stable, an event sample (JSON next to the EVTX)
and the number of events the rule must match. This tool translates each rule exactly as the app does, indexes
the sample events into a test index of the lab, runs the translated search over them and compares the match count.

Nothing from Sigma is copied into this repository: pass the path of a Sigma checkout (``--sigma``). The tool needs
admin access to the lab (``UCM_SPLUNK_URL``, ``UCM_SPLUNK_USER``, ``UCM_SPLUNK_PASSWORD``, ``UCM_SPLUNK_VERIFY_TLS``)
and writes only to the test index (default ``ucm_controltest``). For each sourcetype it uses it adds a temporary
``props.conf`` stanza with ``KV_MODE = json`` (removed at the end unless the stanza already existed or ``--keep``).
Windows events are sent as the stock add-ons index them: sourcetype ``XmlWinEventLog`` and the channel in ``source``
(for example ``XmlWinEventLog:Security``); each case is marked in ``host``.

  python3 tools/sigma_regression.py --sigma /path/to/sigma [--limit 50] [--output report.json]
"""

import argparse
import glob
import json
import os
import sys
import time
import uuid
from urllib.parse import quote

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sunavigator", "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from splunk_ucm.content import yamlsafe  # noqa: E402
from splunk_ucm.content.provider import ProviderCategory, ProviderManifest, ProviderRecord  # noqa: E402
from splunk_ucm.content.sigma import normalizer as sn  # noqa: E402
from splunk_ucm.platform.search import SearchClient  # noqa: E402
from splunkd_http import HttpTransport  # noqa: E402

TAG = "r0000-00-00"


def load_rules(sigma_dir):
    rules = {}
    for top in ("rules", "rules-emerging-threats"):
        for path in glob.glob(os.path.join(sigma_dir, top, "**", "*.yml"), recursive=True):
            try:
                with open(path, "rb") as handle:
                    rule = yamlsafe.load(handle.read())
            except Exception:  # noqa: BLE001 - a file the app would also skip
                continue
            if isinstance(rule, dict) and isinstance(rule.get("id"), str):
                rules[rule["id"]] = (os.path.relpath(path, sigma_dir).replace(os.sep, "/"), rule)
    return rules


def load_events(path):
    """Sigma's samples are one JSON document, a list, or several pretty-printed documents one after another."""
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    decoder = json.JSONDecoder()
    events, pos = [], 0
    while True:
        while pos < len(text) and text[pos].isspace():
            pos += 1
        if pos >= len(text):
            return events
        doc, pos = decoder.raw_decode(text, pos)
        events.extend(doc if isinstance(doc, list) else [doc])


def flatten(event):
    """A Windows event as the add-ons present it (EventData fields, EventCode, Channel); other JSON is kept as is."""
    body = event.get("Event") if isinstance(event, dict) else None
    if not isinstance(body, dict) or not isinstance(body.get("System"), dict):
        return event, ""
    system = body["System"]
    data = body.get("EventData") if isinstance(body.get("EventData"), dict) else {}
    flat = {k.replace(" ", ""): v for k, v in data.items() if not isinstance(v, (dict, list))}
    flat["EventCode"] = system.get("EventID")
    flat["Channel"] = system.get("Channel", "")
    provider = system.get("Provider", {}).get("#attributes", {}) if isinstance(system.get("Provider"), dict) else {}
    flat["Provider_Name"] = provider.get("Name", "")
    flat["Computer"] = system.get("Computer", "")
    return flat, "XmlWinEventLog:%s" % system.get("Channel", "")


def field_of(spl, name):
    """The value of the first ``name="..."`` term of a search (sourcetype, source)."""
    key = ' %s="' % name
    padded = " " + spl
    return padded.split(key, 1)[1].split('"', 1)[0] if key in padded else ""


def translate(rule, path):
    category = sn.SigmaNormalizer().normalize_category(
        ProviderCategory("1", "x", "x", "rules/x", metadata={}), "sigma")
    manifest = ProviderManifest("sigma", TAG, "tool", "tool", sn.SIGMA_SCHEMA, "1.0", [], "")
    record = ProviderRecord("sigma", rule["id"], "1", path, rule, 0, "", "")
    uc = sn.SigmaNormalizer().normalize(record, category, manifest, "2000-01-01T00:00:00Z")
    out = [(uc.spl, None)] if uc.spl else []
    out += [(v.spl, v.sourcetypes) for v in uc.spl_variants]
    status = uc.provider_extras["sigma"]["translation"]
    return uc, out, status


def stype_of(spl):
    return field_of(spl, "sourcetype")


def pick(candidates, channel_source):
    """The translated search for the sample's Windows channel (the primary search when the sample names none)."""
    for spl, _ in candidates:
        if not channel_source or field_of(spl, "source") == channel_source:
            return spl
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sigma", required=True, help="path of a Sigma checkout (rules/ and regression_data/)")
    ap.add_argument("--index", default="ucm_controltest")
    ap.add_argument("--limit", type=int, default=0, help="stop after this many cases (0 = all)")
    ap.add_argument("--output", default="")
    ap.add_argument("--keep", action="store_true", help="keep the temporary props stanzas")
    ap.add_argument("--props-app", default="system",
                    help="app whose local props.conf gets the temporary stanzas; use an app such as 'search' when an "
                         "add-on (Splunk_TA_windows, the Sysmon add-on) already defines the sourcetypes, because app "
                         "local settings take precedence over another app's default")
    ap.add_argument("--settle", type=int, default=0,
                    help="seconds to wait after creating the stanzas, so the knowledge bundle reaches the indexer "
                         "peers before the first search (search-time KV_MODE runs on the peers)")
    args = ap.parse_args()
    props_path = "/servicesNS/nobody/%s/configs/conf-props" % quote(args.props_app, safe="")

    t = HttpTransport(os.environ.get("UCM_SPLUNK_URL", "https://localhost:8089"),
                      username=os.environ.get("UCM_SPLUNK_USER", "admin"),
                      password=os.environ.get("UCM_SPLUNK_PASSWORD", ""),
                      verify_tls=os.environ.get("UCM_SPLUNK_VERIFY_TLS", "1") != "0")
    search = SearchClient(t)
    rules = load_rules(args.sigma)
    run = uuid.uuid4().hex[:8]
    cases, results = [], []
    for info in sorted(glob.glob(os.path.join(args.sigma, "regression_data", "rules", "**", "info.yml"), recursive=True)):
        meta = yamlsafe.load(open(info, "rb").read())
        base = os.path.dirname(info)
        for rule_meta in meta.get("rule_metadata") or []:
            rid = rule_meta.get("id")
            for i, test in enumerate(meta.get("regression_tests_info") or []):
                sample = os.path.join(base, "%s.json" % rid)
                cases.append((rid, i, test, sample))
    if args.limit:
        cases = cases[:args.limit]

    created = []
    summary = {"pass": 0, "fail": 0, "skipped": 0, "error": 0, "pass_no_count": 0}

    shadowed = []

    def ensure_props(sourcetype):
        if sourcetype in created or not sourcetype:
            return
        status, current = t.request("GET", "%s/%s" % (props_path, quote(sourcetype, safe="")), {"output_mode": "json"})
        if status == 200:
            entry = json.loads(current.decode("utf-8") if isinstance(current, bytes) else current)["entry"][0]
            owner = str((entry.get("acl") or {}).get("app") or "")
            content = entry["content"]
            if owner == args.props_app or args.props_app == "system":
                if str(content.get("KV_MODE", "")).lower() != "json" or str(content.get("TRUNCATE", "")) != "0":
                    raise RuntimeError("props stanza %s exists without KV_MODE = json and TRUNCATE = 0; remove or fix "
                                       "it (an earlier aborted run may have left it), or pass --props-app" % sourcetype)
                return
            shadowed.append({"sourcetype": sourcetype, "defined_in": owner})
        status, body = t.request("POST", props_path,
                                 form={"name": sourcetype, "KV_MODE": "json", "SHOULD_LINEMERGE": "false",
                                       "TRUNCATE": "0"})
        if status not in (200, 201):
            raise RuntimeError("cannot create props for %s: %s %s" % (sourcetype, status, body[:200]))
        created.append(sourcetype)

    prepared = []
    for rid, idx, test, sample in cases:
        row = {"rule_id": rid, "case": idx, "name": test.get("name", ""), "expected": test.get("match_count")}
        results.append(row)
        try:
            if rid not in rules:
                row.update(status="skipped", why="rule is not in rules/ or rules-emerging-threats/")
            elif not os.path.exists(sample):
                row.update(status="skipped", why="no JSON sample next to the EVTX sample")
            else:
                path, rule = rules[rid]
                uc, candidates, tr = translate(rule, path)
                row["title"] = rule.get("title", "")
                events = [flatten(e) for e in load_events(sample)]
                channel_source = next((src for _, src in events if src), "")
                spl = pick(candidates, channel_source) if candidates else None
                if spl is None:
                    row.update(status="skipped", why="no search for this log source (%s)" % (
                        tr.get("code") or tr.get("status")))
                else:
                    stype = stype_of(spl)
                    ensure_props(stype)
                    prepared.append((row, rid, idx, test, events, spl, stype, channel_source or "sigma-regression"))
        except Exception as exc:  # noqa: BLE001 - report every case
            row.update(status="error", why="%s: %s" % (type(exc).__name__, str(exc)[:300]))
        if row.get("status"):
            summary[row["status"]] += 1
            if row["status"] == "error":
                print("ERROR %s %s %s" % (rid, row.get("title", ""), row.get("why", "")))
    if created and args.settle > 0:
        time.sleep(args.settle)

    for row, rid, idx, test, events, spl, stype, source in prepared:
        try:
            # The case is marked in host: source carries the Windows channel, as the add-ons write it.
            marker = "sigmareg-%s-%s-%d" % (run, rid, idx)
            for event, _ in events:
                status, body = t.post_raw("/services/receivers/simple",
                                          {"index": args.index, "sourcetype": stype, "source": source,
                                           "host": marker}, json.dumps(event))
                if status != 200:
                    raise RuntimeError("ingest failed: %s" % status)
            scoped = 'index=%s host="%s" %s' % (args.index, marker, spl)
            deadline = time.time() + 60
            count = -1
            while time.time() < deadline:
                seen = search.preview('search index=%s host="%s" | stats count' % (args.index, marker),
                                      timeout=30, earliest="0", latest="+5y")
                if seen.rows and int(seen.rows[0].get("count", 0)) >= len(events):
                    break
                time.sleep(1)
            res = search.preview("search %s | stats count" % scoped, timeout=60, earliest="0", latest="+5y")
            count = int(res.rows[0].get("count", 0)) if res.rows else 0
            expected = test.get("match_count")
            if expected is None:
                # A positive test with no count in info.yml: the sample is meant to trigger the rule.
                ok, row["note"] = count >= 1, "no match_count in info.yml; treated as at least 1"
            else:
                ok = count == expected
            row.update(actual=count, events=len(events), search="" if ok else spl)
            row["status"] = "pass" if ok else "fail"
            if ok and expected is None:
                summary["pass_no_count"] += 1
        except Exception as exc:  # noqa: BLE001 - report every case
            row.update(status="error", why="%s: %s" % (type(exc).__name__, str(exc)[:300]))
        summary[row["status"]] += 1
        if row["status"] in ("fail", "error"):
            print("%s %s %s expected=%s actual=%s %s" % (row["status"].upper(), rid, row.get("title", ""),
                                                         row.get("expected"), row.get("actual"), row.get("why", "")))
    if not args.keep:
        for st in created:
            t.request("DELETE", "%s/%s" % (props_path, quote(st, safe="")))
    report = {"run": run, "props_app": args.props_app, "shadowed": shadowed, "summary": summary, "cases": results}
    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=1)
    print(json.dumps(summary))
    return 0 if not summary["fail"] and not summary["error"] else 1


if __name__ == "__main__":
    sys.exit(main())
