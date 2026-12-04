"""Read and change ``ucm.conf`` settings from the app (D-102).

A change is written to ``local/ucm.conf`` through splunkd's configuration endpoint with the caller's own session, so
Splunk's permissions on the file apply on top of the app's ``ucm_admin`` check. Every change is audited twice, before
and after the write, with the old value, the new value, who and why; if the first row cannot be stored nothing is
written. The value is read back after the write, so a setting that something with higher precedence overrides is
reported instead of looking changed.
"""

from typing import Any, Dict, List, Optional
from urllib.parse import quote

from .. import APP_NAME
from ..audit import AuditService
from ..config import load_config
from ..errors import ConflictError, PermissionDenied, StorageError, UcmError, ValidationError
from ..storage import collections as C
from ..storage.transport import SplunkdTransport
from .registry import (EXCLUDED, GOVERNANCE, GROUPS, SETTINGS, Setting, canonical, cross_check, lookup,
                       shipped_defaults)

MIN_REASON = 10
MAX_REASON = 500
RECENT = 15


class SettingsUnavailable(UcmError):
    code = "settings_unavailable"
    http_status = 502


def confirmation_phrase(setting: Setting) -> str:
    return setting.id


class SettingsService:
    def __init__(self, transport: SplunkdTransport, audit: AuditService, app: str = APP_NAME,
                 defaults: Optional[Dict[str, str]] = None):
        self.transport = transport
        self.audit = audit
        self.app = app
        self.defaults = defaults if defaults is not None else shipped_defaults()

    def _values(self) -> Dict[str, str]:
        """``stanza.key`` to the value in effect now (the file's value, else the shipped default)."""
        cfg = load_config(self.transport, self.app)
        out: Dict[str, str] = {}
        for sid, setting in ((s.id, s) for s in SETTINGS):
            raw = cfg.stanzas.get(setting.stanza, {}).get(setting.key)
            out[sid] = self.defaults.get(sid, "") if raw is None else str(raw)
        return out

    def _row(self, setting: Setting, raw: str) -> Dict[str, Any]:
        default = self.defaults.get(setting.id, "")
        problem = ""
        try:
            setting.normalize(raw)
        except ValidationError as exc:
            problem = exc.message
        row = {"id": setting.id, "stanza": setting.stanza, "key": setting.key, "kind": setting.kind,
               "label": setting.label, "help": setting.help, "group": setting.group, "tier": setting.tier,
               "value": raw, "default": default, "changed": canonical(setting, raw) != canonical(setting, default),
               "problem": problem, "unit": setting.unit}
        if setting.lo is not None:
            row["min"], row["max"] = setting.lo, setting.hi
        if setting.choices:
            row["choices"] = list(setting.choices)
        if setting.tier == GOVERNANCE:
            row["confirm_with"] = confirmation_phrase(setting)
        return row

    def describe(self) -> Dict[str, Any]:
        values = self._values()
        rows = [self._row(s, values[s.id]) for s in SETTINGS]
        recent = self.audit.recent(RECENT, "settings.changed")
        return {
            "groups": [{"id": gid, "title": title, "description": text} for gid, title, text in GROUPS],
            "settings": rows,
            "excluded": [{"what": what, "why": why} for what, why in EXCLUDED],
            "self_approval": canonical(lookup("deployment.allow_self_approval"),
                                       values["deployment.allow_self_approval"]) == "true",
            "recent": [{"time": r.get("time_iso"), "actor": r.get("actor"), "setting": r.get("object_id"),
                        "outcome": r.get("outcome"), "details": r.get("details") or {}} for r in recent],
            "min_reason": MIN_REASON,
        }

    def change(self, actor: str, setting_id: str, value: Any = None, expected: Any = None, reason: str = "",
               confirm: str = "", reset: bool = False) -> Dict[str, Any]:
        setting = lookup(str(setting_id or ""))
        if setting is None:
            raise ValidationError("this setting cannot be changed here", {"setting": str(setting_id)[:80]})
        reason = " ".join(str(reason or "").split())
        if len(reason) > MAX_REASON:
            raise ValidationError("the reason is longer than %d characters" % MAX_REASON)
        new = canonical(setting, self.defaults.get(setting.id, "")) if reset else setting.normalize(value)
        values = self._values()
        old_raw = values[setting.id]
        old = canonical(setting, old_raw)
        if expected is not None and canonical(setting, expected) != old:
            raise ConflictError("this setting was changed after the page was loaded; refresh and try again",
                                {"code": "settings_changed", "setting": setting.id, "current": old_raw})
        cross_check(setting, new, values)
        if new == old and old_raw.strip() == new:
            return {"changed": False, "setting": self._row(setting, old_raw)}
        if setting.tier == GOVERNANCE:
            if len(reason) < MIN_REASON:
                raise ValidationError("a governance setting needs a reason of at least %d characters" % MIN_REASON,
                                      {"code": "reason_required", "setting": setting.id})
            if str(confirm or "").strip() != confirmation_phrase(setting):
                raise ValidationError("type %s to confirm" % confirmation_phrase(setting),
                                      {"code": "confirmation_required", "setting": setting.id})
        details = {"setting": setting.id, "tier": setting.tier, "old": old_raw, "new": new, "reason": reason,
                   "reset": bool(reset)}
        key = self.audit.record(actor, "settings.change_requested", "setting", setting.id, "success", details)
        if not self.audit.store.query(C.AUDIT, {"_key": key}, limit=1, fields=["_key"]):
            raise SettingsUnavailable("the audit trail could not be written, so nothing was changed")
        try:
            self._write(setting, new)
        except StorageError as exc:
            self.audit.record(actor, "settings.changed", "setting", setting.id, "failure",
                              dict(details, status=exc.status))
            if exc.status in (401, 403):
                raise PermissionDenied("Splunk did not allow this account to write local/ucm.conf (HTTP %s). The app "
                                       "accepts ucm_admin; Splunk also has to allow the write." % exc.status,
                                       {"code": "conf_write_denied", "setting": setting.id})
            raise SettingsUnavailable("splunkd could not write the setting (HTTP %s)" % exc.status,
                                      {"setting": setting.id, "status": exc.status})
        after = self._values()[setting.id]
        if canonical(setting, after) != new:
            self.audit.record(actor, "settings.changed", "setting", setting.id, "failure",
                              dict(details, effective=after))
            raise ConflictError("the write was accepted but the value in effect is still %s; a file with higher "
                                "precedence (for example system/local/ucm.conf) overrides it" % after,
                                {"code": "write_not_effective", "setting": setting.id, "effective": after})
        self.audit.record(actor, "settings.changed", "setting", setting.id, "success", details)
        return {"changed": True, "setting": self._row(setting, after)}

    def _write(self, setting: Setting, value: str) -> None:
        base = "/servicesNS/nobody/%s/configs/conf-ucm" % quote(self.app, safe="")
        path = "%s/%s" % (base, quote(setting.stanza, safe=""))
        status, _ = self.transport.request("POST", path, {"output_mode": "json"}, form={setting.key: value})
        if status == 404:
            status, _ = self.transport.request("POST", base, {"output_mode": "json"},
                                               form={"name": setting.stanza, setting.key: value})
        if status not in (200, 201):
            raise StorageError("splunkd returned HTTP %d" % status, status, {"path": path})
