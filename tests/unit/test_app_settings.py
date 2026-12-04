import ast
import importlib
import json
import os
import unittest
from urllib.parse import unquote

import helpers
from splunk_ucm.api.app import CAP_ADMIN, CAP_MANAGE_CONTENT, Context
from splunk_ucm.appsettings import registry as R
from splunk_ucm.appsettings.service import SettingsService
from splunk_ucm.audit import AuditService
from splunk_ucm.config import AppConfig
from splunk_ucm.conf import parse
from splunk_ucm.errors import ConflictError, PermissionDenied, ValidationError
from splunk_ucm.storage import collections as C
from splunk_ucm.storage.kvstore import InMemoryStore
from splunk_ucm.storage.transport import SplunkdTransport
from unit.test_api_worker import call

SHIPPED = os.path.join(helpers.ROOT, "sunavigator", "default", "ucm.conf")
LIB = os.path.join(helpers.ROOT, "sunavigator", "lib", "splunk_ucm")
BASE = "/servicesNS/nobody/sunavigator/configs/conf-ucm"

NOT_IN_PANEL = {
    "owner", "repo", "ref", "allowed_refs", "api_base", "raw_base", "download_base", "content_root", "schema_path",
    "version_path", "allowed_hosts", "asset_name", "pack", "timeout", "max_attempts", "max_package_mb", "proxy_url",
    "ca_bundle"}


class FakeConf(SplunkdTransport):
    """What splunkd's conf-ucm endpoint does: the shipped file, local changes on top, and optional misbehaviour."""

    def __init__(self, deny=None, pinned=None):
        with open(SHIPPED, "r", encoding="utf-8") as handle:
            self.shipped = {name: dict(values) for name, values in parse(handle.read())}
        self.local = {}
        self.deny = deny
        self.pinned = pinned or {}
        self.writes = []

    def _merged(self):
        merged = {name: dict(values) for name, values in self.shipped.items()}
        for name, values in self.local.items():
            merged.setdefault(name, {}).update(values)
        for (stanza, key), value in self.pinned.items():
            merged.setdefault(stanza, {})[key] = value
        return merged

    def request(self, method, path, query=None, json_body=None, form=None, timeout=60.0):
        if method == "GET":
            entries = [{"name": n, "content": v} for n, v in self._merged().items()]
            return 200, json.dumps({"entry": entries}).encode()
        if self.deny:
            return self.deny, b"{}"
        self.writes.append((path, dict(form)))
        if path == BASE:
            form = dict(form)
            name = form.pop("name")
            self.local.setdefault(name, {}).update(form)
            return 201, b"{}"
        stanza = unquote(path[len(BASE) + 1:])
        if stanza not in self.shipped and stanza not in self.local:
            return 404, b"{}"
        self.local.setdefault(stanza, {}).update(form)
        return 200, b"{}"


class FailingAuditStore(InMemoryStore):
    def upsert(self, collection, doc):
        if collection == C.AUDIT:
            raise RuntimeError("audit store is down")
        return super().upsert(collection, doc)


def service(transport=None, store=None):
    transport = transport or FakeConf()
    store = store or InMemoryStore()
    return SettingsService(transport, AuditService(store)), transport, store


def audit_rows(store, prefix="settings."):
    return [r for r in store.query(C.AUDIT, None, sort=[("time", 1)]) if r["action"].startswith(prefix)]


class RegistryTest(unittest.TestCase):
    def test_every_setting_has_a_shipped_default_that_it_accepts(self):
        defaults = R.shipped_defaults()
        with open(SHIPPED, "r", encoding="utf-8") as handle:
            shipped = dict(parse(handle.read()))
        for setting in R.SETTINGS:
            self.assertIn(setting.key, shipped.get(setting.stanza, {}), setting.id)
            default = defaults[setting.id]
            try:
                setting.normalize(default)
            except ValidationError as exc:
                self.fail("%s: shipped default %r is refused: %s" % (setting.id, default, exc.message))

    def test_ids_are_unique_and_groups_exist(self):
        ids = [s.id for s in R.SETTINGS]
        self.assertEqual(len(ids), len(set(ids)))
        groups = {g[0] for g in R.GROUPS}
        self.assertEqual({s.group for s in R.SETTINGS} - groups, set())
        self.assertEqual(groups - {s.group for s in R.SETTINGS}, set())

    def test_every_shipped_setting_is_in_the_panel_or_deliberately_not(self):
        with open(SHIPPED, "r", encoding="utf-8") as handle:
            shipped = parse(handle.read())
        missing = [(stanza, key) for stanza, values in shipped for key in values
                   if R.lookup("%s.%s" % (stanza, key)) is None and key not in NOT_IN_PANEL]
        self.assertEqual(missing, [], "add these to appsettings/registry.py or to NOT_IN_PANEL with a reason in EXCLUDED")

    def test_secrets_and_egress_settings_are_not_editable(self):
        keys = {s.key for s in R.SETTINGS}
        self.assertEqual(keys & NOT_IN_PANEL - {"timeout", "max_attempts"}, set())
        self.assertFalse(any("token" in s.key or "password" in s.key for s in R.SETTINGS))

    def test_governance_tier_is_what_the_decision_says(self):
        governance = {s.id for s in R.SETTINGS if s.tier == R.GOVERNANCE}
        for must in ("deployment.allow_self_approval", "deployment.require_approval", "deployment.block_enable_states",
                     "deployment.enable_second_person", "deployment.override_second_person",
                     "deployment.enable_request_hours", "deployment.override_days", "actions.email_domains",
                     "actions.webhook_hosts", "actions.webhook_allow_http", "spl.extra_safe_commands", "audit.refusals",
                     "retention.audit_days"):
            self.assertIn(must, governance)


def _call_sites():
    """Every read of a registry setting in the code: (setting id, method, default, lo, hi, file)."""
    sites = []
    for dirpath, _dirs, files in os.walk(LIB):
        for name in files:
            if not name.endswith(".py"):
                continue
            path = os.path.join(dirpath, name)
            module = os.path.relpath(path, os.path.dirname(LIB))[:-3].replace(os.sep, ".")
            if module.endswith(".__init__"):
                module = module[:-9]
            with open(path, encoding="utf-8") as handle:
                tree = ast.parse(handle.read())
            for node in ast.walk(tree):
                if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and node.func.attr in ("get", "get_int", "get_float", "get_bool") and len(node.args) >= 3):
                    continue
                first, second = node.args[0], node.args[1]
                if not (isinstance(first, ast.Constant) and isinstance(second, ast.Constant)):
                    continue
                sid = "%s.%s" % (first.value, second.value)
                if R.lookup(sid) is None:
                    continue
                values = [_value(arg, module) for arg in node.args[2:]]
                sites.append((sid, node.func.attr, values, "%s:%d" % (module, node.lineno)))
    return sites


def _value(node, module):
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return getattr(importlib.import_module("splunk_ucm." + module.split("splunk_ucm.")[-1]), node.id)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
        return _value(node.left, module) * _value(node.right, module)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_value(node.operand, module)
    raise AssertionError("cannot read %s in %s" % (ast.dump(node), module))


class CodeAgreementTest(unittest.TestCase):
    """The panel only accepts what the code reads as typed: ranges and defaults are the code's own."""

    @classmethod
    def setUpClass(cls):
        cls.sites = _call_sites()
        cls.defaults = R.shipped_defaults()

    def test_ranges_and_defaults_match_every_read(self):
        self.assertGreater(len(self.sites), 80)
        problems = []
        for sid, method, values, where in self.sites:
            setting = R.lookup(sid)
            shipped = self.defaults[sid]
            if method in ("get_int", "get_float"):
                default, lo, hi = values
                if (float(default), float(lo), float(hi)) != (float(shipped), float(setting.lo), float(setting.hi)):
                    problems.append("%s (%s): code %s, registry/shipped %s" % (
                        sid, where, (default, lo, hi), (shipped, setting.lo, setting.hi)))
            elif method == "get_bool":
                if bool(values[0]) != (setting.normalize(shipped) == "true"):
                    problems.append("%s (%s): code default %s, shipped %s" % (sid, where, values[0], shipped))
            elif method == "get":
                if str(values[0]) != shipped and not (str(values[0]) and shipped == ""):
                    problems.append("%s (%s): code default %r, shipped %r" % (sid, where, values[0], shipped))
        self.assertEqual(problems, [])

    def test_every_setting_is_read_by_the_code(self):
        read = {sid for sid, _m, _v, _w in self.sites}
        dynamic = {s.id for s in R.SETTINGS if s.stanza.startswith("provider:") and s.key in ("enabled", "remote_sync_enabled")}
        self.assertEqual([s.id for s in R.SETTINGS if s.id not in read and s.id not in dynamic], [])


class ValidationTest(unittest.TestCase):
    def check(self, sid, value):
        return R.lookup(sid).normalize(value)

    def refused(self, sid, value):
        with self.assertRaises(ValidationError, msg="%s=%r" % (sid, value)):
            self.check(sid, value)

    def test_numbers_use_the_ranges_of_the_code(self):
        self.assertEqual(self.check("readiness.stale_hours", " 48 "), "48")
        for value in ("0", "2161", "x", "", "1.5", "nan"):
            self.refused("readiness.stale_hours", value)
        self.assertEqual(self.check("readiness.min_coverage", "0.75"), "0.75")
        for value in ("1.5", "-0.1", "inf", "abc"):
            self.refused("readiness.min_coverage", value)

    def test_booleans_choices_and_lists(self):
        self.assertEqual(self.check("deployment.allow_self_approval", "TRUE"), "true")
        self.assertEqual(self.check("deployment.allow_self_approval", "off"), "false")
        self.refused("deployment.allow_self_approval", "maybe")
        self.assertEqual(self.check("deployment.override_expiry_action", "disable"), "disable")
        self.refused("deployment.override_expiry_action", "ignore")
        self.assertEqual(self.check("deployment.block_enable_states", "blocked, Not_Ready"), "blocked, not_ready")
        self.refused("deployment.block_enable_states", "bogus")
        self.assertEqual(self.check("actions.email_domains", "Example.com; corp.example.org"), "example.com, corp.example.org")
        self.refused("actions.email_domains", "exa mple.com")
        self.refused("actions.webhook_hosts", "https://x.example.com/hook")

    def test_commands_that_change_data_can_never_be_marked_safe(self):
        self.assertEqual(self.check("spl.extra_safe_commands", "MyCmd, other_cmd"), "mycmd, other_cmd")
        for bad in ("outputlookup", "map", "my cmd", "1abc"):
            self.refused("spl.extra_safe_commands", bad)

    def test_time_and_schedule_values(self):
        self.assertEqual(self.check("deployment.default_cron", " */5  * * * * "), "*/5 * * * *")
        self.refused("deployment.default_cron", "@daily")
        self.assertEqual(self.check("deployment.default_earliest", "-20m@m"), "-20m@m")
        self.refused("deployment.default_earliest", "yesterday")
        self.assertEqual(self.check("discovery.earliest", "-7d"), "-7d")
        self.refused("discovery.earliest", "-7d@d")
        self.assertEqual(self.check("deployment.default_schedule_window", "AUTO"), "auto")
        self.refused("deployment.default_schedule_window", "2000")
        self.assertEqual(self.check("deployment.scheduled_owner", ""), "")
        self.refused("deployment.scheduled_owner", "a b")
        self.refused("controltest.index", "bad index")

    def test_values_that_would_corrupt_the_file_are_refused(self):
        self.refused("discovery.profile_placeholders", 'a"b')
        self.refused("deployment.scheduled_owner", "x\ny")
        self.refused("deployment.default_earliest", "-5m\n[x]")

    def test_thresholds_keep_their_order(self):
        current = {"readiness.ready_threshold": "90", "readiness.partial_threshold": "50"}
        with self.assertRaises(ValidationError):
            R.cross_check(R.lookup("readiness.partial_threshold"), "95", current)
        with self.assertRaises(ValidationError):
            R.cross_check(R.lookup("readiness.ready_threshold"), "40", current)
        R.cross_check(R.lookup("readiness.ready_threshold"), "60", current)


class ChangeTest(unittest.TestCase):
    def test_describe_lists_every_setting_with_default_and_value(self):
        svc, _t, _s = service()
        data = svc.describe()
        self.assertEqual(len(data["settings"]), len(R.SETTINGS))
        row = next(r for r in data["settings"] if r["id"] == "readiness.stale_hours")
        self.assertEqual((row["value"], row["default"], row["changed"], row["min"], row["max"]), ("24", "24", False, 1, 2160))
        self.assertFalse(data["self_approval"])
        gov = next(r for r in data["settings"] if r["id"] == "deployment.allow_self_approval")
        self.assertEqual(gov["confirm_with"], "deployment.allow_self_approval")
        self.assertNotIn("confirm_with", row)
        self.assertEqual(data["recent"], [])

    def test_operational_change_is_written_read_back_and_audited_twice(self):
        svc, transport, store = service()
        out = svc.change("alice", "readiness.stale_hours", "48", expected="24")
        self.assertTrue(out["changed"])
        self.assertEqual((out["setting"]["value"], out["setting"]["changed"]), ("48", True))
        self.assertEqual(transport.local, {"readiness": {"stale_hours": "48"}})
        rows = audit_rows(store)
        self.assertEqual([r["action"] for r in rows], ["settings.change_requested", "settings.changed"])
        self.assertEqual([r["outcome"] for r in rows], ["success", "success"])
        for row in rows:
            self.assertEqual((row["actor"], row["object_id"]), ("alice", "readiness.stale_hours"))
            self.assertEqual((row["details"]["old"], row["details"]["new"]), ("24", "48"))
        self.assertEqual(svc.describe()["recent"][0]["setting"], "readiness.stale_hours")

    def test_a_stanza_with_a_colon_is_addressed_and_created_when_missing(self):
        svc, transport, _s = service()
        transport.shipped.pop("provider:escu")
        svc.change("alice", "provider:escu.remote_sync_enabled", "false")
        path, form = transport.writes[-1]
        self.assertEqual(path, BASE)
        self.assertEqual(form, {"name": "provider:escu", "remote_sync_enabled": "false"})
        svc.change("alice", "provider:fenre.fetch_concurrency", "8")
        self.assertEqual(transport.writes[-1][0], BASE + "/provider%3Afenre")

    def test_governance_change_needs_a_reason_and_the_typed_name(self):
        svc, transport, store = service()
        sid = "deployment.allow_self_approval"
        for kwargs, code in (({}, "reason_required"), ({"reason": "short"}, "reason_required"),
                             ({"reason": "lab with one admin, two-person rule cannot be met"}, "confirmation_required"),
                             ({"reason": "lab with one admin, two-person rule cannot be met", "confirm": "yes"},
                              "confirmation_required")):
            with self.assertRaises(ValidationError) as ctx:
                svc.change("alice", sid, "true", **kwargs)
            self.assertEqual(ctx.exception.details["code"], code)
        self.assertEqual((transport.local, audit_rows(store)), ({}, []))
        out = svc.change("alice", sid, "true", reason="lab with one admin, two-person rule cannot be met", confirm=sid)
        self.assertEqual(out["setting"]["value"], "true")
        self.assertEqual(transport.local["deployment"]["allow_self_approval"], "true")
        rows = audit_rows(store)
        self.assertEqual(rows[-1]["details"]["reason"], "lab with one admin, two-person rule cannot be met")
        self.assertEqual(rows[-1]["details"]["tier"], "governance")
        self.assertTrue(svc.describe()["self_approval"])

    def test_reset_writes_the_shipped_default(self):
        svc, transport, store = service()
        svc.change("alice", "readiness.stale_hours", "48")
        out = svc.change("alice", "readiness.stale_hours", reset=True)
        self.assertEqual((out["setting"]["value"], out["setting"]["changed"]), ("24", False))
        self.assertEqual(audit_rows(store)[-1]["details"]["reset"], True)

    def test_a_governance_reset_also_needs_reason_and_confirmation(self):
        svc, _t, _s = service()
        sid = "deployment.require_approval"
        svc.change("alice", sid, "false", reason="temporary: migration window", confirm=sid)
        with self.assertRaises(ValidationError):
            svc.change("alice", sid, reset=True)
        out = svc.change("alice", sid, reset=True, reason="migration window is over", confirm=sid)
        self.assertEqual(out["setting"]["value"], "true")

    def test_unchanged_value_writes_and_audits_nothing(self):
        svc, transport, store = service()
        out = svc.change("alice", "readiness.stale_hours", "24")
        self.assertFalse(out["changed"])
        self.assertEqual((transport.writes, audit_rows(store)), ([], []))

    def test_a_stale_page_is_refused(self):
        svc, transport, store = service()
        svc.change("bob", "readiness.stale_hours", "48")
        with self.assertRaises(ConflictError) as ctx:
            svc.change("alice", "readiness.stale_hours", "72", expected="24")
        self.assertEqual(ctx.exception.details["code"], "settings_changed")
        self.assertEqual(transport.local["readiness"]["stale_hours"], "48")

    def test_unknown_and_excluded_settings_are_refused(self):
        svc, transport, _s = service()
        for sid in ("provider:fenre.owner", "provider:fenre.proxy_url", "provider:fenre.ca_bundle", "nope.nope", "", None,
                    "provider:fenre.api_base"):
            with self.assertRaises(ValidationError, msg=str(sid)):
                svc.change("alice", sid, "x")
        self.assertEqual(transport.writes, [])

    def test_a_bad_value_changes_nothing(self):
        svc, transport, store = service()
        with self.assertRaises(ValidationError):
            svc.change("alice", "readiness.stale_hours", "0")
        with self.assertRaises(ValidationError):
            svc.change("alice", "readiness.ready_threshold", "10")
        self.assertEqual((transport.writes, audit_rows(store)), ([], []))

    def test_when_splunk_refuses_the_write_nothing_changes_and_the_failure_is_audited(self):
        svc, transport, store = service(FakeConf(deny=403))
        with self.assertRaises(PermissionDenied) as ctx:
            svc.change("alice", "readiness.stale_hours", "48")
        self.assertEqual(ctx.exception.details["code"], "conf_write_denied")
        self.assertEqual([(r["action"], r["outcome"]) for r in audit_rows(store)],
                         [("settings.change_requested", "success"), ("settings.changed", "failure")])
        self.assertEqual(transport.local, {})

    def test_a_value_that_something_else_overrides_is_reported(self):
        svc, transport, store = service(FakeConf(pinned={("readiness", "stale_hours"): "24"}))
        with self.assertRaises(ConflictError) as ctx:
            svc.change("alice", "readiness.stale_hours", "48")
        self.assertEqual(ctx.exception.details["code"], "write_not_effective")
        self.assertEqual(audit_rows(store)[-1]["outcome"], "failure")

    def test_if_the_audit_row_cannot_be_stored_nothing_is_written(self):
        svc, transport, _s = service(store=FailingAuditStore())
        with self.assertRaises(Exception) as ctx:
            svc.change("alice", "deployment.require_approval", "false", reason="a reason that is long enough",
                       confirm="deployment.require_approval")
        self.assertEqual(ctx.exception.code, "settings_unavailable")
        self.assertEqual((transport.writes, transport.local), ([], {}))

    def test_a_value_outside_the_range_in_the_file_is_flagged(self):
        svc, transport, _s = service()
        transport.local["readiness"] = {"stale_hours": "0"}
        row = next(r for r in svc.describe()["settings"] if r["id"] == "readiness.stale_hours")
        self.assertTrue(row["problem"])
        self.assertTrue(row["changed"])


def make_ctx(transport, caps, store=None, user="alice"):
    store = store or InMemoryStore()
    ctx = Context(transport, None, user, store=store, audit_store=store, config=AppConfig({}))
    ctx._caps = list(caps)
    return ctx, store


class RouteTest(unittest.TestCase):
    ROUTES = (("GET", "settings", b""),
              ("POST", "settings/set", {"id": "readiness.stale_hours", "value": "48"}),
              ("POST", "settings/reset", {"id": "readiness.stale_hours"}))

    def test_only_ucm_admin_may_read_or_change(self):
        for caps in ([], [CAP_MANAGE_CONTENT, "ucm_deploy", "ucm_run_discovery"]):
            transport = FakeConf()
            ctx, store = make_ctx(transport, caps)
            for method, path, body in self.ROUTES:
                self.assertEqual(call(ctx, method, path, body=body)[0], 403, (caps, path))
            self.assertEqual(transport.writes, [])

    def test_admin_round_trip(self):
        transport = FakeConf()
        ctx, store = make_ctx(transport, [CAP_ADMIN])
        status, data = call(ctx, "GET", "settings")
        self.assertEqual(status, 200)
        status, out = call(ctx, "POST", "settings/set", body={"id": "readiness.stale_hours", "value": "48", "expected": "24"})
        self.assertEqual((status, out["changed"]), (200, True))
        status, out = call(ctx, "POST", "settings/reset", body={"id": "readiness.stale_hours"})
        self.assertEqual((status, out["setting"]["value"]), (200, "24"))
        status, out = call(ctx, "POST", "settings/set", body={"id": "readiness.stale_hours", "value": "0"})
        self.assertEqual(status, 400)
        status, out = call(ctx, "POST", "settings/set", body={"id": "deployment.allow_self_approval", "value": "true"})
        self.assertEqual((status, out["error"]["details"]["code"]), (400, "reason_required"))

    def test_a_refused_change_is_in_the_refusal_audit(self):
        transport = FakeConf()
        ctx, store = make_ctx(transport, [])
        call(ctx, "POST", "settings/set", body={"id": "deployment.allow_self_approval", "value": "true"})
        refused = [r for r in store.query(C.AUDIT, None) if r["action"].startswith("refused.")]
        self.assertTrue(refused and refused[0]["action"] == "refused.settings.set", refused)


if __name__ == "__main__":
    unittest.main()
