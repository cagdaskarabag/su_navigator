"""Create and remove search macros a use case requires but this instance lacks (D-092, issue #10).

* Only a ``ucm_admin`` holder reaches these methods (the REST handler checks it), and creating needs
  ``[macros] create_enabled`` (default true) in ``ucm.conf``.
* A macro is written only into this app: the app SUNavigator deploys its searches into, whose objects are removed
  with it. The client refuses any other app, so nothing is ever written into Enterprise Security, ESCU or another
  product's app.
* Preview first. It shows the exact ``macros.conf`` stanza, the target app, the sharing and the permissions, every
  macro of the same name in any app or at any sharing level, the SPL lint findings and the write-command guard.
  Creating needs the digest of that preview, so what is written is what was shown; any change in between, a new
  macro of the same name elsewhere included, refuses the request.
* Nothing is overwritten: a macro with the same stanza name, compared without case, in any app and at any sharing
  level (private ones included: they are read with the system token) refuses the create.
* The write is splunkd REST with the caller's session (``configs/conf-macros`` and its ``acl``), so Splunk's own
  permissions apply as well and, on a search head cluster, the change replicates like any other REST change.
* Every macro created is recorded in ``uc_macros``. Removing deletes it only while its definition and arguments are
  still the ones SUNavigator wrote.
"""

import json
import re
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import quote

from .. import APP_NAME
from ..audit import AuditService
from ..errors import ConflictError, NotFoundError, StorageError, ValidationError
from ..log import get_logger
from ..spl.expand import MacroCatalog, check, commands_run
from ..spl.lint import lint
from ..spl.policy import classify
from ..storage import collections as C
from ..storage.collections import DOC_SCHEMA
from ..storage.kvstore import DocumentStore
from ..storage.transport import SplunkdTransport, splunkd_text
from ..util import safe_key, sha256_text, utc_now_iso

log = get_logger(__name__)

STANZA = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9_\-]{0,99})(?:\((\d{1,2})\))?$")
ARG = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,49}$")
_TOKEN = re.compile(r"\$([A-Za-z_][A-Za-z0-9_]*)\$")
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
MAX_ARGS = 10
MAX_DEFINITION = 10000
SHARING = ("global", "app")
OWNER = "nobody"
PERMS = {"read": ["*"], "write": ["admin", "sc_admin"]}
ARGUMENT = "sunavigator_macro_argument"
_MATCH_ALL = {"*", "search *", "search", "()", "( )", "index=*", "(index=*)", "search index=*", "true()"}


def _norm(text: str) -> str:
    return " ".join(str(text or "").split())


def _args_list(value: Any) -> List[str]:
    if isinstance(value, str):
        return [a.strip() for a in value.split(",") if a.strip()]
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValidationError("args must be a list of argument names", {"code": "bad_arguments"})
    return [str(a).strip() for a in value if str(a).strip()]


def request_spec(body: Any) -> Dict[str, Any]:
    """The checked request: stanza name, arguments, definition, sharing. Raises ValidationError when malformed."""
    if not isinstance(body, dict):
        raise ValidationError("body must be an object")
    m = STANZA.match(str(body.get("name") or "").strip())
    if not m:
        raise ValidationError("macro name: letters, digits, _ and -, up to 100 characters, optionally followed by "
                              "the argument count in brackets", {"code": "bad_name"})
    base, arity = m.group(1), m.group(2)
    args = _args_list(body.get("args"))
    if len(args) > MAX_ARGS:
        raise ValidationError("at most %d arguments" % MAX_ARGS, {"code": "bad_arguments"})
    bad = [a for a in args if not ARG.match(a)]
    if bad:
        raise ValidationError("argument names: a letter or _, then letters, digits or _", {
            "code": "bad_arguments", "arguments": bad[:5]})
    if len({a.lower() for a in args}) != len(args):
        raise ValidationError("argument names must be unique", {"code": "bad_arguments"})
    if arity is not None and int(arity) != len(args):
        raise ValidationError("the name says %s argument(s) but %d are named" % (arity, len(args)),
                              {"code": "bad_arguments"})
    definition = body.get("definition")
    if not isinstance(definition, str):
        raise ValidationError("definition must be text", {"code": "bad_definition"})
    definition = definition.replace("\r\n", "\n").strip()
    if not definition:
        raise ValidationError("the definition is empty; an empty macro reads as met while the search finds nothing",
                              {"code": "empty_definition"})
    if len(definition) > MAX_DEFINITION:
        raise ValidationError("the definition is longer than %d characters" % MAX_DEFINITION,
                              {"code": "bad_definition"})
    if _CONTROL.search(definition):
        raise ValidationError("the definition contains control characters", {"code": "bad_definition"})
    sharing = str(body.get("sharing") or "global").strip()
    if sharing not in SHARING:
        raise ValidationError("sharing must be global or app", {"code": "bad_sharing"})
    return {"name": base, "stanza": "%s(%d)" % (base, len(args)) if args else base, "args": args,
            "definition": definition, "sharing": sharing, "use_case": str(body.get("use_case") or "")[:200]}


def conf_text(spec: Dict[str, Any]) -> str:
    lines = ["[%s]" % spec["stanza"]]
    if spec["args"]:
        lines.append("args = %s" % ",".join(spec["args"]))
    lines.append("definition = %s" % " \\\n".join(spec["definition"].split("\n")))
    lines.append("iseval = 0")
    return "\n".join(lines) + "\n"


def meta_text(spec: Dict[str, Any]) -> str:
    return "\n".join([
        "[macros/%s]" % quote(spec["stanza"], safe=""),
        "export = %s" % ("system" if spec["sharing"] == "global" else "none"),
        "owner = %s" % OWNER,
        "access = read : [ %s ], write : [ %s ]" % (", ".join(PERMS["read"]), ", ".join(PERMS["write"]))]) + "\n"


def digest(spec: Dict[str, Any], app: str) -> str:
    return sha256_text(json.dumps({"stanza": spec["stanza"], "args": spec["args"], "definition": spec["definition"],
                                   "sharing": spec["sharing"], "app": app, "owner": OWNER, "perms": PERMS},
                                  sort_keys=True))


def analysis_text(spec: Dict[str, Any]) -> str:
    """The definition with every argument replaced by a neutral word, as the guard and lint read it."""
    text = spec["definition"]
    for a in spec["args"]:
        text = text.replace("$%s$" % a, ARGUMENT)
    return text


class MacroClient:
    """splunkd REST for macros. ``writer`` is the caller's session; ``reader`` sees every app, user and sharing level."""

    def __init__(self, writer: SplunkdTransport, reader: SplunkdTransport, app: str = APP_NAME):
        if app != APP_NAME:
            raise ValueError("SUNavigator writes macros only into its own app, not into %s" % app)
        self.writer = writer
        self.reader = reader
        self.app = app
        self.base = "/servicesNS/%s/%s/configs/conf-macros" % (OWNER, quote(app, safe=""))

    def entries(self) -> List[Dict[str, Any]]:
        status, body = self.reader.request("GET", "/servicesNS/-/-/configs/conf-macros",
                                           {"output_mode": "json", "count": "0"}, timeout=60.0)
        if status != 200:
            raise StorageError("macro definitions could not be read, so a conflict cannot be ruled out", status)
        try:
            data = json.loads(splunkd_text(body, "configs/conf-macros") if body else "{}")
        except ValueError as exc:
            raise StorageError("invalid JSON from configs/conf-macros") from exc
        return [e for e in (data or {}).get("entry") or [] if isinstance(e, dict) and e.get("name")]

    def _entity(self, stanza: str) -> str:
        return "%s/%s" % (self.base, quote(stanza, safe=""))

    def get(self, stanza: str) -> Optional[Dict[str, Any]]:
        """The macro of this stanza name defined in the target app, or None."""
        status, body = self.reader.request("GET", self._entity(stanza), {"output_mode": "json"})
        if status == 404:
            return None
        if status != 200:
            raise StorageError("macro read failed", status)
        for e in json.loads(splunkd_text(body, self._entity(stanza)) or "{}").get("entry") or []:
            if e.get("name") == stanza and (e.get("acl") or {}).get("app") == self.app:
                return row(e)
        return None

    def create(self, spec: Dict[str, Any]) -> None:
        form = {"name": spec["stanza"], "definition": spec["definition"], "iseval": "0"}
        if spec["args"]:
            form["args"] = ",".join(spec["args"])
        status, body = self.writer.request("POST", self.base, {"output_mode": "json"}, form=form)
        if status == 409:
            raise ConflictError("a macro named %s already exists in %s" % (spec["stanza"], self.app),
                                {"code": "name_conflict"})
        if status not in (200, 201):
            raise StorageError("macro write failed", status, {"body": body[:300].decode("utf-8", "replace")})

    def set_acl(self, stanza: str, sharing: str) -> None:
        form = {"sharing": sharing, "owner": OWNER, "perms.read": ",".join(PERMS["read"]),
                "perms.write": ",".join(PERMS["write"])}
        status, body = self.writer.request("POST", self._entity(stanza) + "/acl", {"output_mode": "json"}, form=form)
        if status not in (200, 201):
            raise StorageError("macro permissions could not be set", status,
                               {"body": body[:300].decode("utf-8", "replace")})

    def delete(self, stanza: str) -> None:
        status, _ = self.writer.request("DELETE", self._entity(stanza), {"output_mode": "json"})
        if status not in (200, 404):
            raise StorageError("macro delete failed", status)


def row(entry: Dict[str, Any]) -> Dict[str, Any]:
    content = entry.get("content") or {}
    acl = entry.get("acl") or {}
    return {"name": str(entry.get("name") or ""), "app": str(acl.get("app") or ""),
            "sharing": str(acl.get("sharing") or ""), "owner": str(acl.get("owner") or ""),
            "definition": str(content.get("definition") or ""),
            "args": [a.strip() for a in str(content.get("args") or "").split(",") if a.strip()]}


def _base(stanza: str) -> str:
    return re.sub(r"\(\d+\)$", "", stanza or "").lower()


class MacroService:
    def __init__(self, store: DocumentStore, audit: AuditService, client: Optional[MacroClient],
                 enabled: bool = True, safe: Iterable[str] = ()):
        self.store = store
        self.audit = audit
        self.client = client
        self.enabled = enabled
        self.safe = list(safe)

    @property
    def app(self) -> str:
        return self.client.app if self.client else APP_NAME

    def status(self, is_admin: bool) -> Dict[str, Any]:
        return {"enabled": self.enabled, "can_create": self.enabled and is_admin, "admin": is_admin,
                "app": self.app, "created": [m["stanza"] for m in self.list()]}

    def list(self) -> List[Dict[str, Any]]:
        return self.store.query(C.MACROS, None, sort=[("created_at", -1)], limit=500,
                                fields=["stanza", "state", "name", "args", "definition", "app", "sharing", "use_case",
                                        "created_at", "created_by", "definition_sha256"])

    def _client(self) -> MacroClient:
        if self.client is None:
            raise ValidationError("macro creation is not available in this context")
        return self.client

    def preview(self, body: Any) -> Dict[str, Any]:
        spec = request_spec(body)
        client = self._client()
        entries = client.entries()
        rows = [row(e) for e in entries]
        conflicts = [r for r in rows if r["name"].lower() == spec["stanza"].lower()]
        similar = [r for r in rows if _base(r["name"]) == spec["name"].lower() and r not in conflicts]
        text = analysis_text(spec)
        guard = check(text, MacroCatalog.from_entries(entries), self.safe)
        policy = classify(text, None, self.safe, expanded_texts=guard.expansion.variants)
        problems: List[str] = []
        warnings: List[str] = []
        if conflicts:
            problems.append("a macro named %s already exists (%s); SUNavigator never overwrites one" % (
                spec["stanza"], "; ".join("%s in %s, %s" % (c["name"], c["app"] or "?", c["sharing"] or "?")
                                          for c in conflicts[:5])))
        if guard.refused:
            problems.append("the definition runs commands that are refused: %s" % ", ".join(guard.refused))
        problems.extend(guard.expansion.opaque)
        indirect = [c for c in policy.indirect if c not in guard.refused]
        if indirect:
            problems.append("the definition runs SPL this preview cannot show (%s)" % ", ".join(indirect))
        side = [c for c in policy.side_effects if c not in guard.refused]
        if side:
            problems.append("the definition writes data or changes state (%s)" % ", ".join(side))
        if spec["args"] and ARGUMENT in commands_run(text, leading=True):
            problems.append("an argument stands where a command name goes, so a search could make it any command")
        used = set(_TOKEN.findall(spec["definition"]))
        unused = [a for a in spec["args"] if a not in used]
        if unused:
            warnings.append("argument(s) not used in the definition: %s" % ", ".join(unused))
        stray = sorted(used - set(spec["args"]))
        if stray:
            warnings.append("$%s$ in the definition is not an argument and stays as written" % "$, $".join(stray))
        if _norm(spec["definition"]).lower() in _MATCH_ALL:
            warnings.append("the definition matches every event; the requirement will read as met while the search "
                            "is not narrowed at all")
        if policy.unknown:
            warnings.append("commands outside the read-only list need an acknowledgment when a search using this "
                            "macro is approved: %s" % ", ".join(policy.unknown))
        if guard.expansion.unresolved:
            warnings.append("the definition uses macro(s) not defined on this instance: %s"
                            % ", ".join(guard.expansion.unresolved))
        if similar:
            warnings.append("macro(s) with the same name and another argument count exist: %s"
                            % ", ".join("%s in %s" % (s["name"], s["app"]) for s in similar[:5]))
        out = dict(spec, app=self.app, owner=OWNER, perms=PERMS, conf=conf_text(spec), meta=meta_text(spec),
                   conflicts=conflicts, similar=similar, problems=problems, warnings=warnings,
                   lint=lint(text), commands=commands_run(text), macros_used=guard.expansion.expanded
                   + guard.expansion.unresolved, ok=not problems)
        out["confirm"] = digest(spec, self.app) if not problems else ""
        return out

    def create(self, actor: str, body: Any) -> Dict[str, Any]:
        client = self._client()
        prev = self.preview(body)
        if not prev["ok"]:
            raise ConflictError("the macro was not created: " + "; ".join(prev["problems"]),
                                {"code": "macro_refused", "problems": prev["problems"]})
        if str((body or {}).get("confirm") or "") != prev["confirm"]:
            raise ConflictError("the preview was not confirmed or has changed since; preview again and confirm",
                                {"code": "confirm_mismatch"})
        spec = request_spec(body)
        now = utc_now_iso()
        record = {"_key": safe_key("macro", spec["stanza"].lower()), "doc_schema": DOC_SCHEMA, "state": "pending",
                  "stanza": spec["stanza"], "name": spec["name"], "args": spec["args"],
                  "definition": spec["definition"], "definition_sha256": sha256_text(spec["definition"]),
                  "app": self.app, "sharing": spec["sharing"], "use_case": spec["use_case"],
                  "created_at": now, "created_by": actor}
        # Recorded before the write, so a KV Store that cannot take the record stops the request before Splunk
        # holds a macro the app could not remove later.
        self.store.upsert(C.MACROS, record)
        try:
            client.create(spec)
        except Exception:
            self._forget(record)
            raise
        try:
            client.set_acl(spec["stanza"], spec["sharing"])
            live = client.get(spec["stanza"])
            if live is None or _norm(live["definition"]) != _norm(spec["definition"]) \
                    or live["args"] != spec["args"] or live["sharing"] != spec["sharing"]:
                raise StorageError("the macro read back from Splunk does not match what was written")
            record["state"] = "created"
            self.store.upsert(C.MACROS, record)
        except Exception:
            try:
                client.delete(spec["stanza"])
            except Exception:  # noqa: BLE001
                log.exception("macro rollback failed", extra={"macro": spec["stanza"]})
            else:
                self._forget(record)
            raise
        self.audit.record(actor, "macro.created", "macro", spec["stanza"], details={
            "app": self.app, "sharing": spec["sharing"], "args": spec["args"],
            "definition_sha256": record["definition_sha256"], "use_case": spec["use_case"]})
        return record

    def _forget(self, record: Dict[str, Any]) -> None:
        try:
            self.store.delete(C.MACROS, record["_key"])
        except Exception:  # noqa: BLE001
            log.exception("macro record cleanup failed", extra={"macro": record.get("stanza")})

    def remove(self, actor: str, stanza: str) -> Dict[str, Any]:
        client = self._client()
        if not STANZA.match(stanza or ""):
            raise ValidationError("not a macro name", {"code": "bad_name"})
        key = safe_key("macro", stanza.lower())
        record = self.store.get(C.MACROS, key)
        if record is None:
            raise NotFoundError("%s was not created by SUNavigator" % stanza)
        live = client.get(record["stanza"])
        if live is not None:
            if _norm(live["definition"]) != _norm(record.get("definition") or "") \
                    or live["args"] != list(record.get("args") or []):
                raise ConflictError("%s was changed after SUNavigator created it; remove it in Splunk if it is not "
                                    "needed" % record["stanza"], {"code": "changed_since_created"})
            client.delete(record["stanza"])
        self.store.delete(C.MACROS, key)
        self.audit.record(actor, "macro.removed", "macro", record["stanza"], details={
            "app": record.get("app"), "already_gone": live is None, "use_case": record.get("use_case") or ""})
        return {"stanza": record["stanza"], "removed": live is not None, "already_gone": live is None}
