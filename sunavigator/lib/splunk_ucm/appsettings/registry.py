"""The settings of ``ucm.conf`` an administrator may change from the app (D-102).

Every entry says how a value is checked before it is written. The ranges are the ones the code applies when it reads the
setting (``tests/unit/test_app_settings.py`` compares them with every read in the code), so a value the panel accepts is
a value the app uses as typed. The shipped default of each setting is the line in ``default/ucm.conf``: it is read from
that file, not repeated here.

Not in this list, on purpose: the GitHub token (it lives in ``storage/passwords``), proxy and CA bundle settings, and the
settings that choose where content is fetched from (owner, repo, ref, allowed refs, API and download bases, allowed
hosts). Those stay in the file; see ``EXCLUDED``.
"""

import dataclasses
import os
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..conf import parse
from ..deployment import actions as _actions
from ..deployment import spec as _spec
from ..discovery import profile as _profile
from ..discovery import spl as _discovery_spl
from ..errors import ValidationError
from ..readiness.scoring import STATES as READINESS_STATES
from ..spl import analysis as _analysis
from ..spl import policy as _policy

GOVERNANCE = "governance"
OPERATIONAL = "operational"

_TRUE = ("1", "true", "t", "yes", "y", "on")
_FALSE = ("0", "false", "f", "no", "n", "off")
OVERRIDE_ACTIONS = ("remind", "disable")
ALERT_MODES = _spec.ALERT_MODES
MAX_TEXT = 200
_USER = re.compile(r"^[A-Za-z0-9_.@\-]{1,64}$")


@dataclasses.dataclass(frozen=True)
class Setting:
    stanza: str
    key: str
    kind: str
    label: str
    help: str
    group: str
    tier: str = OPERATIONAL
    lo: Optional[float] = None
    hi: Optional[float] = None
    choices: Tuple[str, ...] = ()
    unit: str = ""

    @property
    def id(self) -> str:
        return "%s.%s" % (self.stanza, self.key)

    def normalize(self, value: Any) -> str:
        """The value as it is written to the file, or a ValidationError that names the setting."""
        text = "" if value is None else str(value)
        try:
            return _NORMALIZERS[self.kind](self, text)
        except ValidationError as exc:
            details = dict(exc.details)
            details.setdefault("setting", self.id)
            raise ValidationError("%s: %s" % (self.label, exc.message), details) from exc


def _bool(s: Setting, text: str) -> str:
    low = text.strip().lower()
    if low in _TRUE:
        return "true"
    if low in _FALSE:
        return "false"
    raise ValidationError("must be true or false")


def _number(s: Setting, text: str, cast) -> str:
    try:
        number = cast(text.strip())
    except ValueError:
        raise ValidationError("must be a number")
    if number != number or number in (float("inf"), float("-inf")):
        raise ValidationError("must be a finite number")
    if number < s.lo or number > s.hi:
        raise ValidationError("must be between %s and %s" % (_fmt(s.lo), _fmt(s.hi)), {"min": s.lo, "max": s.hi})
    return _fmt(number)


def _fmt(number: float) -> str:
    if float(number).is_integer():
        return str(int(number))
    return repr(round(float(number), 6))


def _int(s: Setting, text: str) -> str:
    return _number(s, text, int)


def _float(s: Setting, text: str) -> str:
    return _number(s, text, float)


def _choice(s: Setting, text: str) -> str:
    value = text.strip()
    if value not in s.choices:
        raise ValidationError("must be one of %s" % ", ".join(s.choices))
    return value


def _plain(text: str) -> str:
    value = text.strip()
    if len(value) > MAX_TEXT:
        raise ValidationError("is longer than %d characters" % MAX_TEXT)
    if any(ord(c) < 32 or ord(c) == 127 for c in value) or value.endswith("\\"):
        raise ValidationError("contains a control character or ends in a backslash")
    return value


def _cron(s: Setting, text: str) -> str:
    return _spec.validate_cron(text)


def _time(s: Setting, text: str) -> str:
    return _spec.validate_time(text, s.key)


def _relative_time(s: Setting, text: str) -> str:
    return _discovery_spl.validate_time(text, s.key)


def _window(s: Setting, text: str) -> str:
    return _spec.validate_schedule_window(text)


def _user(s: Setting, text: str) -> str:
    value = _plain(text)
    if value and not _USER.match(value):
        raise ValidationError("must be a Splunk user name (letters, digits, . _ @ -) or empty")
    return value


def _index(s: Setting, text: str) -> str:
    return _discovery_spl.validate_index_name(text.strip())


def _items(text: str) -> List[str]:
    out: List[str] = []
    for item in text.replace(";", ",").split(","):
        item = item.strip()
        if item and item not in out:
            out.append(item)
    return out


def _states(s: Setting, text: str) -> str:
    items = [i.lower() for i in _items(text)]
    bad = [i for i in items if i not in READINESS_STATES]
    if bad:
        raise ValidationError("unknown readiness state %s; use %s" % (bad[0], ", ".join(READINESS_STATES)))
    return ", ".join(items)


def _hosts(s: Setting, text: str) -> str:
    items = [i.lower() for i in _items(text)]
    bad = [i for i in items if not _actions._HOST.match(i)]
    if bad:
        raise ValidationError("%s is not a host or domain name" % bad[0][:60])
    return ", ".join(items)


def _commands(s: Setting, text: str) -> str:
    items = [i.lower() for i in _items(text)]
    for item in items:
        if not _policy._NAME.match(item):
            raise ValidationError("%s is not a search command name" % item[:60])
        if item in _analysis.SIDE_EFFECT_COMMANDS or item in _analysis.INDIRECT_COMMANDS:
            raise ValidationError("%s can change data or run other searches and can never be marked safe" % item)
    return ", ".join(items)


def _placeholders(s: Setting, text: str) -> str:
    items = _items(text)
    for item in items:
        if not _profile.PLACEHOLDER.match(item):
            raise ValidationError("%s cannot be used (no quotes, backslashes or control characters; 40 characters at most)"
                                  % item[:40])
    return ", ".join(items)


_NORMALIZERS = {
    "bool": _bool, "int": _int, "float": _float, "choice": _choice, "cron": _cron, "time": _time,
    "relative_time": _relative_time, "window": _window, "user": _user, "index": _index, "states": _states,
    "hosts": _hosts, "commands": _commands, "placeholders": _placeholders,
}

# Ordered groups, as the panel lists them.
GROUPS: Tuple[Tuple[str, str, str], ...] = (
    ("approvals", "Approvals and four-eyes", "Who must approve a deployment and what blocks one. Changing these changes who can put "
                                             "a search on a schedule, so each change needs a reason and is recorded."),
    ("actions", "Alert actions", "Where deployed searches may send mail or webhooks. Changing these changes what can leave Splunk."),
    ("safety", "Search safety and audit", "What the app treats as safe SPL and how much of its audit trail it keeps."),
    ("deployment", "Deployment defaults", "What a new deployment draft starts with and how deployed searches are kept in step."),
    ("content", "Content and imports", "Synchronization, providers, import size and catalogue paging."),
    ("discovery", "Data discovery", "What the discovery run reads and how much of it."),
    ("readiness", "Readiness", "When an assessment is stale and where the Ready and Partial lines are."),
    ("validation", "Validation", "Time range and limits for previews and sample checks of a use case."),
    ("maintenance", "Retention and jobs", "How long records are kept and how often cleanup runs."),
)


def _s(stanza, key, kind, label, help, group, tier=OPERATIONAL, lo=None, hi=None, choices=(), unit=""):
    return Setting(stanza, key, kind, label, help, group, tier, lo, hi, tuple(choices), unit)


G = GOVERNANCE
SETTINGS: Tuple[Setting, ...] = (
    _s("deployment", "require_approval", "bool", "Require approval",
       "A deployment needs an approver before it is enabled.", "approvals", G),
    _s("deployment", "allow_self_approval", "bool", "Allow self-approval",
       "The person who drafted a deployment may approve it. Off keeps the second person (four-eyes) rule.", "approvals", G),
    _s("deployment", "block_enable_states", "states", "Readiness states that block enabling",
       "Comma-separated readiness states (ready, partially_ready, not_ready, blocked, insufficient_evidence) that stop a deployment "
       "from being enabled.", "approvals", G),
    _s("deployment", "enable_second_person", "bool", "Enabling needs a second person",
       "A different person than the requester must enable an approved deployment.", "approvals", G),
    _s("deployment", "override_second_person", "bool", "Overrides need a second person",
       "A readiness override must be approved by someone other than the requester.", "approvals", G),
    _s("deployment", "enable_request_hours", "int", "Enable request lifetime", "How long a request to enable stays open.",
       "approvals", G, 1, 720, unit="hours"),
    _s("deployment", "override_days", "int", "Override lifetime", "How long a readiness override lasts; 0 means it does not expire.",
       "approvals", G, 0, 365, unit="days"),
    _s("deployment", "override_expiry_action", "choice", "When an override expires",
       "remind keeps the search enabled and reminds; disable disables it.", "approvals", G, choices=OVERRIDE_ACTIONS),
    _s("deployment", "scheduled_owner", "user", "Owner of deployed searches",
       "The Splunk user that owns the saved searches the app creates. Empty uses the app default.", "approvals", G),

    _s("actions", "enabled", "bool", "Alert actions allowed", "Off refuses every email and webhook action on a deployment.",
       "actions", G),
    _s("actions", "email_domains", "hosts", "Allowed mail domains", "Comma-separated domains an email action may address. "
       "Empty allows none.", "actions", G),
    _s("actions", "webhook_hosts", "hosts", "Allowed webhook hosts", "Comma-separated hosts a webhook action may call; "
       "*.example.com is allowed. Empty allows none.", "actions", G),
    _s("actions", "webhook_allow_http", "bool", "Allow plain HTTP webhooks", "Off requires https.", "actions", G),
    _s("actions", "max_recipients", "int", "Most mail recipients", "Per deployment.", "actions", G, 1, 50),
    _s("actions", "require_suppression", "bool", "Require suppression on alert actions",
       "An alert with an action must say how repeats are suppressed.", "actions", G),

    _s("spl", "extra_safe_commands", "commands", "Extra safe search commands",
       "Comma-separated commands the app treats as safe in addition to its built-in list. Commands that can write data or "
       "run other searches are refused.", "safety", G),
    _s("audit", "refusals", "bool", "Audit refused requests", "Write an audit row when a governed request is refused.",
       "safety", G),
    _s("audit", "refusal_window_seconds", "int", "Repeat window for refusal rows",
       "The same refusal is written once in this window; 0 writes every one.", "safety", OPERATIONAL, 0, 3600, unit="seconds"),
    _s("audit", "refusal_actor_per_hour", "int", "Refusal rows per person per hour", "", "safety", OPERATIONAL, 1, 1000),
    _s("audit", "refusal_total_per_hour", "int", "Refusal rows per hour, everyone", "", "safety", OPERATIONAL, 1, 100000),
    _s("audit", "verify_window_seconds", "int", "Audit check repeat window",
       "A passing chain check is recorded once in this window; 0 records each.", "safety", OPERATIONAL, 0, 3600,
       unit="seconds"),
    _s("retention", "audit_days", "int", "Keep audit rows for",
       "Older audit rows are deleted by the cleanup job; 0 keeps them for ever.", "safety", G, 0, 3650, unit="days"),

    _s("deployment", "default_cron", "cron", "Default schedule (cron)", "Five fields. Example: */15 * * * *.", "deployment"),
    _s("deployment", "default_earliest", "time", "Default earliest", "Example: -20m@m.", "deployment"),
    _s("deployment", "default_latest", "time", "Default latest", "Example: -5m@m.", "deployment"),
    _s("deployment", "default_schedule_window", "window", "Default schedule window", "auto or 0 to 1440 minutes.",
       "deployment"),
    _s("deployment", "default_alert_mode", "choice", "Default alert mode", "track raises an alert; none only reports.",
       "deployment", choices=ALERT_MODES),
    _s("deployment", "max_revisions", "int", "Revisions kept per deployment", "", "deployment", OPERATIONAL, 2, 100),
    _s("deployment", "cron_jitter", "bool", "Spread schedules (jitter)", "Move each search a few minutes so they do not "
       "all start together.", "deployment"),
    _s("deployment", "verify_interval_minutes", "int", "Check deployed searches every",
       "How often the worker compares deployed searches with their records; 0 turns it off.", "deployment", OPERATIONAL,
       0, 10080, unit="minutes"),
    _s("macros", "create_enabled", "bool", "Create search macros", "Let the app create the macros a use case needs.",
       "deployment"),
    _s("interactive_search", "enabled", "bool", "Interactive search", "Offer Open in Search on the use case page.",
       "deployment"),
    _s("controltest", "index", "index", "Control test index", "The index that post-deploy control tests write to.",
       "deployment"),

    _s("sync", "schedule_interval_hours", "int", "Scheduled synchronization", "0 turns it off.", "content", OPERATIONAL,
       0, 720, unit="hours"),
    _s("sync", "job_timeout_seconds", "int", "Synchronization time limit", "", "content", OPERATIONAL, 60, 86400,
       unit="seconds"),
    _s("sync", "max_invalid_ratio", "float", "Largest share of invalid records",
       "A category with a larger share is not updated.", "content", OPERATIONAL, 0.0, 1.0),
    _s("import", "max_bundle_mb", "int", "Largest import", "Offline bundles and custom use cases.", "content", OPERATIONAL,
       1, 500, unit="MB"),
    _s("catalog", "max_page_size", "int", "Largest catalogue page", "", "content", OPERATIONAL, 10, 500),
    _s("catalog", "max_join_keys", "int", "Largest key list per query", "", "content", OPERATIONAL, 1, 5000),
    _s("catalog", "kv_row_limit", "int", "Catalogue row limit", "Warn when the catalogue reaches this many rows.", "content",
       OPERATIONAL, 1000, 10000000),
    _s("provider:fenre", "enabled", "bool", "Fenre offered", "", "content"),
    _s("provider:fenre", "remote_sync_enabled", "bool", "Fenre: synchronize from GitHub",
       "Off on stacks without outbound internet access; offline import still works.", "content"),
    _s("provider:fenre", "fetch_concurrency", "int", "Fenre: parallel downloads", "", "content", OPERATIONAL, 1, 16),
    _s("provider:escu", "enabled", "bool", "ESCU offered", "", "content"),
    _s("provider:escu", "remote_sync_enabled", "bool", "ESCU: synchronize from GitHub", "", "content"),
    _s("provider:sigma", "enabled", "bool", "Sigma offered", "", "content"),
    _s("provider:sigma", "remote_sync_enabled", "bool", "Sigma: synchronize from GitHub", "", "content"),

    _s("discovery", "earliest", "relative_time", "Look back from", "now or -N followed by s, m, h, d or w. Example: -7d.",
       "discovery"),
    _s("discovery", "latest", "relative_time", "Look back to", "Example: now.", "discovery"),
    _s("discovery", "include_internal", "bool", "Include internal indexes", "", "discovery"),
    _s("discovery", "max_pairs", "int", "Most index and sourcetype pairs", "", "discovery", OPERATIONAL, 100, 20000),
    _s("discovery", "search_timeout_seconds", "int", "Time limit per search", "", "discovery", OPERATIONAL, 15, 600,
       unit="seconds"),
    _s("discovery", "job_timeout_seconds", "int", "Discovery time limit", "", "discovery", OPERATIONAL, 60, 3600,
       unit="seconds"),
    _s("discovery", "schedule_interval_hours", "int", "Scheduled discovery", "0 turns it off.", "discovery", OPERATIONAL,
       0, 720, unit="hours"),
    _s("discovery", "freshness_days", "int", "Data is stale after", "0 turns the check off.", "discovery", OPERATIONAL, 0,
       365, unit="days"),
    _s("discovery", "populated_check", "bool", "Check data models are populated", "", "discovery"),
    _s("discovery", "populated_max_models", "int", "Most data models checked", "", "discovery", OPERATIONAL, 1, 100),
    _s("discovery", "populated_timeout_seconds", "int", "Time limit per data model", "", "discovery", OPERATIONAL, 5, 300,
       unit="seconds"),
    _s("discovery", "field_profile", "bool", "Profile fields", "", "discovery"),
    _s("discovery", "profile_max_sourcetypes", "int", "Most sourcetypes profiled", "", "discovery", OPERATIONAL, 0, 200),
    _s("discovery", "profile_max_fields", "int", "Most fields per sourcetype", "", "discovery", OPERATIONAL, 1, 200),
    _s("discovery", "profile_sample_events", "int", "Events sampled per sourcetype", "", "discovery", OPERATIONAL, 100,
       10000),
    _s("discovery", "profile_timeout_seconds", "int", "Time limit per profile search", "", "discovery", OPERATIONAL, 10,
       600, unit="seconds"),
    _s("discovery", "profile_budget_seconds", "int", "Time limit for all profiling", "", "discovery", OPERATIONAL, 30,
       3600, unit="seconds"),
    _s("discovery", "profile_placeholders", "placeholders", "Values counted as empty",
       "Comma-separated. Empty uses the built-in list (-, N/A, null, unknown, none, 0.0.0.0).", "discovery"),
    _s("discovery", "event_check", "bool", "Check that events carry the fields", "", "discovery"),
    _s("discovery", "event_max_checks", "int", "Most event checks", "", "discovery", OPERATIONAL, 0, 1000),
    _s("discovery", "event_timeout_seconds", "int", "Time limit per event check", "", "discovery", OPERATIONAL, 5, 300,
       unit="seconds"),
    _s("discovery", "event_budget_seconds", "int", "Time limit for all event checks", "", "discovery", OPERATIONAL, 30,
       3600, unit="seconds"),
    _s("discovery", "external_match", "bool", "Match against other apps' searches", "", "discovery"),
    _s("discovery", "external_max_searches", "int", "Most searches read from other apps", "", "discovery", OPERATIONAL,
       100, 100000),

    _s("readiness", "auto_assess", "bool", "Assess after discovery", "", "readiness"),
    _s("readiness", "stale_hours", "int", "Assessment is stale after", "", "readiness", OPERATIONAL, 1, 24 * 90,
       unit="hours"),
    _s("readiness", "ready_threshold", "int", "Ready from score", "Must not be below the Partial score.", "readiness",
       OPERATIONAL, 1, 100),
    _s("readiness", "partial_threshold", "int", "Partial from score", "Must not be above the Ready score.", "readiness",
       OPERATIONAL, 0, 100),
    _s("readiness", "min_coverage", "float", "Least coverage for Ready", "A share between 0 and 1.", "readiness",
       OPERATIONAL, 0.0, 1.0),
    _s("readiness", "job_timeout_seconds", "int", "Assessment time limit", "", "readiness", OPERATIONAL, 60, 86400,
       unit="seconds"),

    _s("validation", "earliest", "time", "Earliest", "Example: -15m.", "validation"),
    _s("validation", "latest", "time", "Latest", "Example: now.", "validation"),
    _s("validation", "preview_max_events", "int", "Events shown in a preview", "", "validation", OPERATIONAL, 1, 200),
    _s("validation", "preview_timeout_seconds", "int", "Preview time limit", "", "validation", OPERATIONAL, 5, 120,
       unit="seconds"),
    _s("validation", "sample_events", "int", "Events in a sample check", "", "validation", OPERATIONAL, 10, 1000),
    _s("validation", "sample_timeout_seconds", "int", "Sample check time limit", "", "validation", OPERATIONAL, 5, 120,
       unit="seconds"),
    _s("validation", "sample_window_minutes", "int", "Sample window", "", "validation", OPERATIONAL, 1, 10080,
       unit="minutes"),

    _s("retention", "job_history", "int", "Jobs kept per kind", "", "maintenance", OPERATIONAL, 10, 200),
    _s("retention", "interval_hours", "int", "Cleanup runs every", "0 turns the cleanup off.", "maintenance", OPERATIONAL,
       0, 720, unit="hours"),
)

EXCLUDED: Tuple[Tuple[str, str], ...] = (
    ("GitHub token", "It is stored in the Splunk credential store, never in a .conf file, and is not shown or changed here."),
    ("Proxy and CA bundle (proxy_url, ca_bundle)", "They decide where the app's outbound traffic goes and whom it trusts; "
     "they stay in local/ucm.conf."),
    ("Where content comes from (owner, repo, ref, allowed_refs, api_base, raw_base, download_base, content_root, "
     "schema_path, version_path, allowed_hosts, asset_name, pack)", "They decide which code and hosts the app trusts for "
     "content; they stay in local/ucm.conf. The ref and pack of a synchronization are chosen on Content Administration."),
    ("Download sizes and retries per provider (timeout, max_attempts, max_package_mb)", "Rarely changed; they stay in "
     "local/ucm.conf."),
)

_BY_ID: Dict[str, Setting] = {s.id: s for s in SETTINGS}
_APP_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
_defaults_cache: Dict[str, str] = {}


def lookup(setting_id: str) -> Optional[Setting]:
    return _BY_ID.get(setting_id)


def shipped_defaults(path: Optional[str] = None) -> Dict[str, str]:
    """``stanza.key`` to the value in ``default/ucm.conf`` for every setting in the registry."""
    target = path or os.path.join(_APP_DIR, "default", "ucm.conf")
    if target not in _defaults_cache:
        with open(target, "r", encoding="utf-8") as handle:
            stanzas = dict(parse(handle.read()))
        _defaults_cache[target] = {sid: stanzas.get(s.stanza, {}).get(s.key, "")
                                   for sid, s in _BY_ID.items()}
    return dict(_defaults_cache[target])


def canonical(setting: Setting, raw: Any) -> str:
    """The comparable form of a stored value; an invalid value compares as itself."""
    try:
        return setting.normalize(raw)
    except ValidationError:
        return "" if raw is None else str(raw).strip()


def cross_check(setting: Setting, value: str, current: Dict[str, str]) -> None:
    """Rules that involve a second setting. ``current`` maps ids to the values in effect."""
    if setting.id == "readiness.ready_threshold":
        other = canonical(_BY_ID["readiness.partial_threshold"], current.get("readiness.partial_threshold"))
        if other and int(value) < int(other):
            raise ValidationError("Ready from score cannot be below Partial from score (%s)" % other)
    if setting.id == "readiness.partial_threshold":
        other = canonical(_BY_ID["readiness.ready_threshold"], current.get("readiness.ready_threshold"))
        if other and int(value) > int(other):
            raise ValidationError("Partial from score cannot be above Ready from score (%s)" % other)
