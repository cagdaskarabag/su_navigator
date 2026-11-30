"""Prepare SPL for Splunk's ``/services/search/parser`` (docs/DECISIONS.md D-026).

A leading ``index=`` is a generating search term, not a command; the parser
requires the ``search`` command or a generating ``|`` command.

Nothing reaches the parser before the pre-parse guard (D-083, D-091) has expanded the macros
itself and found no command that writes, and no subsearch command off the read-only list:
Splunk runs subsearches, including those that macros bring in, while it parses.
"""

from typing import Any, Dict, List, Sequence

from ..errors import StorageError, UnsupportedOperation, ValidationError
from ..platform.search import ParseResult, SearchClient
from .analysis import HIGH_COST_COMMANDS
from .expand import MacroCatalog, check, has_macros

MAX_EXPANDED_IN_DETAILS = 4


class GuardRefused(ValidationError):
    """The search was not sent to Splunk because the pre-parse guard refused it."""


def for_parser(spl: str) -> str:
    """Return the preferred parser form (search prefix when the first token is not a command)."""
    return parser_candidates(spl)[0]


def parser_candidates(spl: str) -> List[str]:
    text = (spl or "").strip()
    if not text:
        raise ValidationError("empty search")
    if len(text) > 200000:
        raise ValidationError("search is too large to parse")
    out: List[str] = []
    lowered = text.lstrip().lower()
    out.append(text)
    if not (lowered.startswith("|") or lowered.startswith("search ") or lowered.startswith("search\n")):
        out.append("search " + text)
    seen = []
    for item in out:
        if item not in seen:
            seen.append(item)
    return seen


def _catalog(client: Any, spl: str) -> MacroCatalog:
    if not has_macros(spl):
        return MacroCatalog()
    loader = getattr(client, "macro_catalog", None)
    if loader is None:
        raise GuardRefused("not sent to Splunk's parser: the search uses macros and their definitions cannot be read",
                           {"code": "pre_parse_guard", "commands": [], "reasons": ["macro definitions not readable"]})
    try:
        return loader()
    except (StorageError, UnsupportedOperation) as exc:
        raise GuardRefused("not sent to Splunk's parser: the search uses macros and their definitions could not be "
                           "read (%s)" % str(exc)[:200],
                           {"code": "pre_parse_guard", "commands": [], "reasons": ["macro definitions not readable"]}
                           ) from exc


def _exists(client: Any, app: str):
    """Ask Splunk whether a name is a search command: a one-command parse with no subsearch, so nothing runs."""
    from .policy import command_exists
    if not hasattr(client, "parse"):
        return None
    cache: Dict[str, bool] = {}

    def exists(name: str) -> bool:
        if name not in cache:
            try:
                cache[name] = command_exists(client, name, app)
            except (StorageError, UnsupportedOperation):
                cache[name] = True
        return cache[name]
    return exists


def guard(client: Any, spl: str, safe: Sequence[str] = (), app: str = "") -> Dict[str, Any]:
    """Raise ``GuardRefused`` unless ``spl`` may be sent to splunkd; return the expansion facts otherwise."""
    result = check(spl, _catalog(client, spl), safe, exists=_exists(client, app))
    details = {"code": "pre_parse_guard", "commands": result.refused, "reasons": result.reasons,
               "macros_expanded": result.expansion.expanded, "macros_unresolved": result.expansion.unresolved,
               "expanded": [v[:20000] for v in result.expansion.variants[:MAX_EXPANDED_IN_DETAILS]]}
    if result.refused:
        raise GuardRefused("not sent to Splunk's parser: %s" % "; ".join(result.reasons[:3]), details)
    if result.expansion.opaque:
        raise GuardRefused("not sent to Splunk's parser: the macros cannot be expanded with certainty (%s)"
                           % "; ".join(result.expansion.opaque[:2]), details)
    return details


def parse(client: SearchClient, spl: str, app: str = "", safe: Sequence[str] = ()) -> ParseResult:
    guard(client, spl, safe, app)
    last = None
    for candidate in parser_candidates(spl):
        last = client.parse(candidate, app=app) if app else client.parse(candidate)
        if last.ok:
            last.normalized = candidate
            return last
    return last


def merge_refused(doc: Dict[str, Any], commands: Sequence[str]) -> None:
    """Add what the guard refused to a policy result: writes to ``side_effects``, the rest to review."""
    from .analysis import INDIRECT_COMMANDS, SIDE_EFFECT_COMMANDS
    for command in commands:
        if command in SIDE_EFFECT_COMMANDS or command == "fit into":
            key = "side_effects"
        elif command in INDIRECT_COMMANDS:
            key = "indirect_commands"
        else:
            key = "unknown_commands"
        for k in (key, "review_commands") if key != "side_effects" else (key,):
            items = doc.setdefault(k, [])
            if command not in items:
                items.append(command)


def high_cost(commands: List[str]) -> List[str]:
    return [c for c in commands if c in HIGH_COST_COMMANDS]
