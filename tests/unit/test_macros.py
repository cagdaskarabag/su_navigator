"""Creating and removing search macros for missing macro requirements (D-092, issue #10)."""

import json
import unittest
from urllib.parse import unquote

import helpers  # noqa: F401  (sets sys.path)
from splunk_ucm import APP_NAME
from splunk_ucm.api.app import CAP_ADMIN, CAP_DEPLOY, Context
from splunk_ucm.audit import AuditService
from splunk_ucm.config import AppConfig
from splunk_ucm.errors import ConflictError, NotFoundError, StorageError, ValidationError
from splunk_ucm.macros.service import (
    ARGUMENT, MacroClient, MacroService, conf_text, meta_text, request_spec)
from splunk_ucm.storage import collections as C
from splunk_ucm.storage.kvstore import InMemoryStore
from splunk_ucm.storage.transport import SplunkdTransport
from unit.test_api_worker import call

BASE = "/servicesNS/nobody/%s/configs/conf-macros" % APP_NAME


class FakeMacros(SplunkdTransport):
    """splunkd's configs/conf-macros for macros in several apps, owners and sharing levels."""

    def __init__(self, macros=()):
        self.macros = [dict(m) for m in macros]
        self.calls = []
        self.list_status = 200
        self.acl_status = 200
        self.readback = None

    def _entry(self, m):
        return {"name": m["name"], "content": {"definition": m["definition"], "args": ",".join(m.get("args") or []),
                                               "iseval": "0"},
                "acl": {"app": m["app"], "sharing": m.get("sharing", "app"), "owner": m.get("owner", "nobody")}}

    def _find(self, name, app):
        return next((m for m in self.macros if m["name"] == name and m["app"] == app), None)

    def request(self, method, path, query=None, json_body=None, form=None, timeout=60.0):
        self.calls.append((method, path, dict(form or {})))
        if method == "GET" and path == "/servicesNS/-/-/configs/conf-macros":
            if self.list_status != 200:
                return self.list_status, b"{}"
            return 200, json.dumps({"entry": [self._entry(m) for m in self.macros]}).encode()
        if not path.startswith(BASE):
            raise AssertionError("write outside the app: %s %s" % (method, path))
        rest = path[len(BASE):]
        if method == "POST" and rest == "":
            if self._find(form["name"], APP_NAME):
                return 409, b"{}"
            self.macros.append({"name": form["name"], "definition": form["definition"], "app": APP_NAME,
                                "args": [a for a in form.get("args", "").split(",") if a], "sharing": "app"})
            return 201, b"{}"
        name = unquote(rest.lstrip("/").split("/")[0])
        m = self._find(name, APP_NAME)
        if method == "POST" and rest.endswith("/acl"):
            if self.acl_status != 200 or m is None:
                return self.acl_status if m else 404, b"{}"
            m["sharing"] = form["sharing"]
            m["owner"] = form["owner"]
            return 200, b"{}"
        if method == "GET":
            if m is None:
                return 404, b"{}"
            entry = self._entry(m)
            if self.readback:
                entry["content"]["definition"] = self.readback
            return 200, json.dumps({"entry": [entry]}).encode()
        if method == "DELETE":
            if m is None:
                return 404, b"{}"
            self.macros.remove(m)
            return 200, b"{}"
        raise AssertionError("unexpected %s %s" % (method, path))


class FlakyStore(InMemoryStore):
    """Refuses the n-th write to uc_macros, as a KV Store that is still initialising does."""

    def __init__(self, fail_on):
        super().__init__()
        self.fail_on = fail_on
        self.writes = 0

    def upsert(self, collection, doc):
        if collection == C.MACROS:
            self.writes += 1
            if self.writes == self.fail_on:
                raise StorageError("KV Store is initializing. Please try again later.", 503)
        return super().upsert(collection, doc)


def service(macros=(), enabled=True):
    t = FakeMacros(macros)
    store = InMemoryStore()
    return MacroService(store, AuditService(store), MacroClient(t, t), enabled=enabled), t, store


def body(**kw):
    b = {"name": "windows_index", "definition": "index=wineventlog", "sharing": "global",
         "use_case": "escu:abc"}
    b.update(kw)
    return b


class RequestSpecTest(unittest.TestCase):
    def test_names(self):
        for bad in ("", "has space", "semi;colon", "a" * 101, "dollar$", "x(2", "../etc", "-lead"):
            with self.assertRaises(ValidationError, msg=bad):
                request_spec(body(name=bad))
        self.assertEqual(request_spec(body(name="cim_Authentication-idx"))["stanza"], "cim_Authentication-idx")

    def test_argument_count_must_match_the_name(self):
        spec = request_spec(body(name="by_host(2)", args=["host", "idx"], definition="index=$idx$ host=$host$"))
        self.assertEqual((spec["name"], spec["stanza"], spec["args"]), ("by_host", "by_host(2)", ["host", "idx"]))
        self.assertEqual(request_spec(body(name="by_host", args="host, idx",
                                           definition="host=$host$ $idx$"))["stanza"], "by_host(2)")
        with self.assertRaises(ValidationError):
            request_spec(body(name="by_host(1)", args=["host", "idx"]))
        for args in (["a", "A"], ["1x"], ["a-b"], ["a"] * 11):
            with self.assertRaises(ValidationError, msg=str(args)):
                request_spec(body(name="m", args=args))

    def test_definition_and_sharing(self):
        for bad in ("", "   \n ", None, 5, "index=a\x00", "x" * 10001):
            with self.assertRaises(ValidationError, msg=repr(bad)[:20]):
                request_spec(body(definition=bad))
        with self.assertRaises(ValidationError):
            request_spec(body(sharing="user"))
        self.assertEqual(request_spec(body(sharing=None))["sharing"], "global")
        self.assertEqual(request_spec(body(definition=" index=a\r\nOR index=b "))["definition"], "index=a\nOR index=b")


class StanzaTextTest(unittest.TestCase):
    def test_conf_and_meta_are_what_splunk_stores(self):
        spec = request_spec(body(name="by_host(1)", args=["host"], definition="index=a\nhost=$host$"))
        self.assertEqual(conf_text(spec), "[by_host(1)]\nargs = host\ndefinition = index=a \\\nhost=$host$\niseval = 0\n")
        self.assertEqual(meta_text(spec), "[macros/by_host%281%29]\nexport = system\nowner = nobody\n"
                                          "access = read : [ * ], write : [ admin, sc_admin ]\n")
        self.assertIn("export = none", meta_text(request_spec(body(sharing="app"))))


class PreviewTest(unittest.TestCase):
    def test_clean_preview_shows_target_and_gives_a_digest(self):
        svc, t, _ = service()
        out = svc.preview(body())
        self.assertTrue(out["ok"], out["problems"])
        self.assertEqual((out["app"], out["sharing"], out["owner"]), (APP_NAME, "global", "nobody"))
        self.assertEqual(out["perms"], {"read": ["*"], "write": ["admin", "sc_admin"]})
        self.assertIn("[windows_index]\ndefinition = index=wineventlog\n", out["conf"])
        self.assertEqual(len(out["confirm"]), 64)
        self.assertEqual([c[0] for c in t.calls], ["GET"], "a preview writes nothing")

    def test_conflict_in_any_app_or_sharing_level_blocks(self):
        for other in ({"name": "windows_index", "app": "search", "sharing": "app"},
                      {"name": "Windows_Index", "app": "DA-ESS-ContentUpdate", "sharing": "global"},
                      {"name": "windows_index", "app": "search", "sharing": "user", "owner": "bob"},
                      {"name": "windows_index", "app": APP_NAME, "sharing": "app"}):
            svc, _, _ = service([dict(other, definition="index=old")])
            out = svc.preview(body())
            self.assertFalse(out["ok"], other)
            self.assertEqual(out["confirm"], "")
            self.assertEqual(len(out["conflicts"]), 1)
            self.assertIn("never overwrites", out["problems"][0])

    def test_other_argument_count_is_a_warning_only(self):
        svc, _, _ = service([{"name": "windows_index(1)", "app": "search", "definition": "index=$i$", "args": ["i"]}])
        out = svc.preview(body())
        self.assertTrue(out["ok"])
        self.assertEqual([s["name"] for s in out["similar"]], ["windows_index(1)"])
        self.assertTrue(any("another argument count" in w for w in out["warnings"]))

    def test_write_commands_are_refused_anywhere_and_through_macros(self):
        hidden = [{"name": "sneaky", "app": "search", "sharing": "global", "definition": "| collect index=x"}]
        for definition in ("index=a | outputlookup x.csv", "index=a [ | makeresults | OutputLookup x.csv ]",
                           "index=a `sneaky`", 'index=a | map search="| sendemail to=x@example.com"',
                           "index=a | fit LinearRegression y from x into model"):
            svc, _, _ = service(hidden)
            out = svc.preview(body(definition=definition))
            self.assertFalse(out["ok"], definition)
            self.assertTrue(any("refused" in p or "writes data" in p for p in out["problems"]), (definition, out["problems"]))

    def test_indirect_and_opaque_definitions_are_refused(self):
        svc, _, _ = service([{"name": "loop", "app": "search", "definition": "`loop`"}])
        self.assertFalse(svc.preview(body(definition="index=a | map search=\"search index=$x$\"" ))["ok"])
        out = svc.preview(body(definition="index=a `loop`"))
        self.assertFalse(out["ok"])
        self.assertTrue(any("cannot be expanded" in p or "itself" in p for p in out["problems"]), out["problems"])

    def test_argument_in_command_position_is_refused(self):
        svc, _, _ = service()
        for definition in ("index=a | $cmd$ x", "$cmd$ index=a"):
            out = svc.preview(body(name="run(1)", args=["cmd"], definition=definition))
            self.assertFalse(out["ok"], definition)
            self.assertIn("command name", out["problems"][-1])
        self.assertTrue(svc.preview(body(name="f(1)", args=["v"], definition="index=a user=$v$"))["ok"])
        self.assertNotIn(ARGUMENT, svc.preview(body(name="f(1)", args=["v"], definition="user=$v$"))["conf"])

    def test_warnings_for_match_all_unused_and_stray_tokens(self):
        svc, _, _ = service()
        out = svc.preview(body(name="w_filter", definition="search *"))
        self.assertTrue(out["ok"])
        self.assertTrue(any("matches every event" in w for w in out["warnings"]))
        out = svc.preview(body(name="x(1)", args=["a"], definition="index=$idx$"))
        self.assertTrue(any("not used" in w for w in out["warnings"]))
        self.assertTrue(any("$idx$" in w for w in out["warnings"]))
        out = svc.preview(body(definition="index=a `undefined_one`"))
        self.assertTrue(any("undefined_one" in w for w in out["warnings"]))

    def test_lint_runs_on_the_definition(self):
        svc, _, _ = service()
        out = svc.preview(body(definition='index=a | eval t=strftime(_time, "%Y") | where like(x, "a.*")'))
        self.assertIsInstance(out["lint"], list)

    def test_an_unreadable_macro_list_fails_closed(self):
        svc, t, _ = service()
        t.list_status = 403
        with self.assertRaises(StorageError):
            svc.preview(body())


class CreateTest(unittest.TestCase):
    def test_create_needs_the_confirmed_digest(self):
        svc, t, store = service()
        with self.assertRaises(ConflictError):
            svc.create("ann", body())
        with self.assertRaises(ConflictError):
            svc.create("ann", body(confirm="0" * 64))
        digest = svc.preview(body())["confirm"]
        with self.assertRaises(ConflictError):
            svc.create("ann", body(confirm=digest, definition="index=other"))
        self.assertEqual(t.macros, [])
        self.assertEqual(store.count(C.MACROS), 0)

    def test_create_writes_into_this_app_with_the_shown_acl_and_records_it(self):
        svc, t, store = service()
        b = body(name="by_host(1)", args=["host"], definition="index=a host=$host$")
        rec = svc.create("ann", dict(b, confirm=svc.preview(b)["confirm"]))
        writes = [c for c in t.calls if c[0] != "GET"]
        self.assertEqual(writes[0], ("POST", BASE, {"name": "by_host(1)", "definition": "index=a host=$host$",
                                                    "iseval": "0", "args": "host"}))
        self.assertEqual(writes[1], ("POST", BASE + "/by_host%281%29/acl", {
            "sharing": "global", "owner": "nobody", "perms.read": "*", "perms.write": "admin,sc_admin"}))
        self.assertEqual(len(writes), 2)
        self.assertEqual((rec["stanza"], rec["app"], rec["sharing"], rec["created_by"], rec["use_case"]),
                         ("by_host(1)", APP_NAME, "global", "ann", "escu:abc"))
        self.assertEqual(store.get(C.MACROS, rec["_key"])["definition"], "index=a host=$host$")
        audit = store.query(C.AUDIT, {"action": "macro.created"})
        self.assertEqual(len(audit), 1)
        self.assertEqual(audit[0]["object_id"], "by_host(1)")
        self.assertEqual(svc.status(True)["created"], ["by_host(1)"])

    def test_a_macro_appearing_after_the_preview_is_not_overwritten(self):
        svc, t, store = service()
        digest = svc.preview(body())["confirm"]
        t.macros.append({"name": "windows_index", "app": "search", "definition": "index=theirs", "sharing": "user"})
        with self.assertRaises(ConflictError) as cm:
            svc.create("ann", body(confirm=digest))
        self.assertIn("never overwrites", cm.exception.message)
        self.assertEqual([m["definition"] for m in t.macros], ["index=theirs"])

    def test_a_failed_acl_or_readback_removes_the_half_written_macro(self):
        for broken in ("acl", "readback"):
            svc, t, store = service()
            if broken == "acl":
                t.acl_status = 403
            else:
                t.readback = "index=tampered"
            digest = svc.preview(body())["confirm"]
            with self.assertRaises(StorageError):
                svc.create("ann", body(confirm=digest))
            self.assertEqual(t.macros, [], broken)
            self.assertEqual(store.count(C.MACROS), 0)
            self.assertEqual(store.query(C.AUDIT, {"action": "macro.created"}), [])

    def test_a_kv_store_that_cannot_record_the_macro_leaves_nothing_in_splunk(self):
        """Live finding on 10.6.2.5: right after a restart the KV Store refused the record after splunkd had
        written the macro, which left a macro the app could not remove."""
        for failing_write in (1, 2):
            t = FakeMacros()
            store = FlakyStore(failing_write)
            svc = MacroService(store, AuditService(store), MacroClient(t, t))
            digest = svc.preview(body())["confirm"]
            with self.assertRaises(StorageError):
                svc.create("ann", body(confirm=digest))
            self.assertEqual(t.macros, [], failing_write)
            self.assertEqual(store.count(C.MACROS), 0, failing_write)
            if failing_write == 1:
                self.assertEqual([c for c in t.calls if c[0] != "GET"], [], "nothing is sent to splunkd")

    def test_client_refuses_any_other_app(self):
        t = FakeMacros()
        for app in ("SplunkEnterpriseSecuritySuite", "DA-ESS-ContentUpdate", "search", ""):
            with self.assertRaises(ValueError):
                MacroClient(t, t, app=app)


class RemoveTest(unittest.TestCase):
    def created(self):
        svc, t, store = service()
        svc.create("ann", body(confirm=svc.preview(body())["confirm"]))
        return svc, t, store

    def test_remove_deletes_what_the_app_created(self):
        svc, t, store = self.created()
        out = svc.remove("ann", "windows_index")
        self.assertEqual(out, {"stanza": "windows_index", "removed": True, "already_gone": False})
        self.assertEqual(t.macros, [])
        self.assertEqual(store.count(C.MACROS), 0)
        self.assertEqual(len(store.query(C.AUDIT, {"action": "macro.removed"})), 1)

    def test_remove_refuses_macros_it_did_not_create_or_that_changed(self):
        svc, t, store = service([{"name": "windows_index", "app": APP_NAME, "definition": "index=x"}])
        with self.assertRaises(NotFoundError):
            svc.remove("ann", "windows_index")
        self.assertEqual(len(t.macros), 1)
        svc, t, store = self.created()
        t.macros[0]["definition"] = "index=edited_by_hand"
        with self.assertRaises(ConflictError):
            svc.remove("ann", "windows_index")
        self.assertEqual(len(t.macros), 1)
        with self.assertRaises(ValidationError):
            svc.remove("ann", "../x")

    def test_remove_of_a_macro_already_deleted_in_splunk_clears_the_record(self):
        svc, t, store = self.created()
        t.macros.clear()
        self.assertTrue(svc.remove("ann", "windows_index")["already_gone"])
        self.assertEqual(store.count(C.MACROS), 0)


def ctx_for(caps, transport=None, config=None):
    store = InMemoryStore()
    t = transport or FakeMacros()
    ctx = Context(t, t, "ann", store=store, audit_store=store, config=config or AppConfig({}), record_store=store)
    ctx._caps = list(caps)
    return ctx, t, store


class RoutesTest(unittest.TestCase):
    def test_every_macro_route_needs_ucm_admin(self):
        for caps in ([], [CAP_DEPLOY]):
            ctx, t, store = ctx_for(caps)
            for method, path in (("GET", "macros"), ("POST", "macros/preview"), ("POST", "macros/create"),
                                 ("POST", "macros/remove")):
                status, _ = call(ctx, method, path, body=body(confirm="x") if method == "POST" else b"")
                self.assertEqual(status, 403, (caps, path))
            self.assertEqual(t.calls, [])
            self.assertEqual(len(store.query(C.AUDIT, {"action": "refused.macros.create"})), 1)

    def test_preview_then_create_then_remove(self):
        ctx, t, store = ctx_for([CAP_ADMIN])
        status, prev = call(ctx, "POST", "macros/preview", body=body())
        self.assertEqual(status, 200)
        status, out = call(ctx, "POST", "macros/create", body=body(confirm=prev["confirm"]))
        self.assertEqual(status, 200, out)
        self.assertIn("Run discovery", out["next"])
        status, listed = call(ctx, "GET", "macros")
        self.assertEqual([m["stanza"] for m in listed["macros"]], ["windows_index"])
        status, out = call(ctx, "POST", "macros/remove", body={"name": "windows_index"})
        self.assertEqual((status, out["removed"]), (200, True))

    def test_switched_off_blocks_creation_but_not_removal(self):
        off = AppConfig({"macros": {"create_enabled": "false"}})
        ctx, t, store = ctx_for([CAP_ADMIN], config=off)
        for path in ("macros/preview", "macros/create"):
            status, out = call(ctx, "POST", path, body=body())
            self.assertEqual(status, 403, path)
            self.assertIn("switched off", out["error"]["message"])
        self.assertEqual(t.calls, [])
        self.assertFalse(ctx.macro_service().status(True)["can_create"])
        status, out = call(ctx, "POST", "macros/remove", body={"name": "windows_index"})
        self.assertEqual(status, 404)

    def test_refused_create_is_audited(self):
        ctx, t, store = ctx_for([CAP_ADMIN], FakeMacros([{"name": "windows_index", "app": "search",
                                                           "definition": "index=x"}]))
        status, out = call(ctx, "POST", "macros/create", body=body(confirm="x"))
        self.assertEqual(status, 409)
        rows = store.query(C.AUDIT, {"action": "refused.macros.create"})
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["object_id"], "windows_index")


class UseCasePayloadTest(unittest.TestCase):
    def test_the_use_case_says_whether_the_caller_may_create_macros(self):
        from unit.test_api_worker import make_ctx
        from unit.test_hardening import loaded_catalog
        for caps, can in (([], False), ([CAP_DEPLOY], False), ([CAP_ADMIN], True)):
            status, out = call(make_ctx(loaded_catalog(), caps), "GET", "usecase", {"id": "fenre:UC-9.1.1"})
            self.assertEqual(status, 200)
            self.assertEqual((out["macro_creation"]["can_create"], out["macro_creation"]["app"]), (can, APP_NAME))
        off = AppConfig({"macros": {"create_enabled": "false"}})
        status, out = call(make_ctx(loaded_catalog(), [CAP_ADMIN], config=off), "GET", "usecase", {"id": "fenre:UC-9.1.1"})
        self.assertEqual((out["macro_creation"]["enabled"], out["macro_creation"]["can_create"]), (False, False))


if __name__ == "__main__":
    unittest.main()
