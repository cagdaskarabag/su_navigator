"""Macro expansion and the pre-parse guard (docs/DECISIONS.md D-083, D-091).

Splunk's ``search/parser`` expands macros and runs subsearches while it parses, so a write
command hidden in a macro that a subsearch uses ran before the app could see it (D-083). The
guard closes that gap by doing the expansion itself, before anything is sent to splunkd:

* every macro is resolved from the definitions the caller can read (all apps, all sharing
  levels: every definition with the name is expanded, so precedence cannot hide one), with
  arguments substituted, recursively;
* the expanded text, and every ``map search="..."`` string in it, is scanned for commands;
* a command name is read with quotes and backslashes removed and in lower case, so
  ``| OutPut"lookup"`` reads as ``outputlookup``.

The guard refuses when a write command (``SIDE_EFFECT_COMMANDS``, ``fit ... into``) appears
anywhere, when a subsearch runs anything that is not on the read-only list, and when a macro
cannot be expanded with certainty (computed ``iseval`` macros, nesting or size limits). A macro
that no definition matches is left as it is: Splunk cannot expand it either, and the parse fails.
"""

import dataclasses
import itertools
import re
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from .analysis import (GENERATING_COMMANDS, INDIRECT_COMMANDS, SIDE_EFFECT_COMMANDS, _backtick_end, _mask_quotes,
                       _split_pipeline, _subsearch_hosts)

MAX_DEPTH = 10
MAX_EXPANSIONS = 400
MAX_VARIANTS = 16
MAX_LENGTH = 400000
_NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_\-.:]{0,199}$")
_ARG_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
_MACRO_BODY = re.compile(r"^\s*([A-Za-z0-9_\-.:]+)\s*(?:\((.*)\))?\s*$", re.DOTALL)
_TOKEN = re.compile(r"\s*([^\s|\[\]]+)")
_FIT_INTO = re.compile(r"(?:^|[|\[])\s*fit\b[^|\]]*?\binto\b", re.IGNORECASE)
_MAP_SEARCH = re.compile(r'(?:^|[^\w.])search\s*=\s*"((?:[^"\\]|\\.)*)"', re.IGNORECASE)
_ESCAPED = re.compile(r'\\(["\\])')
_NESTED_MAP_LIMIT = 3


@dataclasses.dataclass(frozen=True)
class MacroDefinition:
    name: str  # stanza name: "name" or "name(2)"
    definition: str
    args: Tuple[str, ...] = ()
    iseval: bool = False
    app: str = ""
    sharing: str = ""


class MacroCatalog:
    """Every macro definition the caller can read, by stanza name (case-insensitive)."""

    def __init__(self, definitions: Iterable[MacroDefinition] = ()):
        self._by_name: Dict[str, List[MacroDefinition]] = {}
        for d in definitions:
            self._by_name.setdefault(d.name.lower(), []).append(d)

    def candidates(self, stanza: str) -> List[MacroDefinition]:
        return list(self._by_name.get(stanza.lower(), []))

    def __len__(self) -> int:
        return sum(len(v) for v in self._by_name.values())

    @classmethod
    def from_entries(cls, entries: Iterable[dict]) -> "MacroCatalog":
        """From splunkd ``configs/conf-macros`` entries (``name``, ``content``, ``acl``)."""
        out = []
        for e in entries or []:
            if not isinstance(e, dict) or not e.get("name"):
                continue
            content = e.get("content") or {}
            acl = e.get("acl") or {}
            args = tuple(a.strip() for a in str(content.get("args") or "").split(",") if a.strip())
            out.append(MacroDefinition(
                name=str(e["name"]), definition=str(content.get("definition") or ""), args=args,
                iseval=str(content.get("iseval") or "0").strip().lower() in ("1", "true", "t", "yes", "y"),
                app=str(acl.get("app") or ""), sharing=str(acl.get("sharing") or "")))
        return cls(out)


@dataclasses.dataclass
class Expansion:
    variants: List[str]
    expanded: List[str] = dataclasses.field(default_factory=list)  # stanza names that were expanded
    unresolved: List[str] = dataclasses.field(default_factory=list)  # stanza names no definition matched
    opaque: List[str] = dataclasses.field(default_factory=list)  # why the expansion is not certain


@dataclasses.dataclass
class GuardResult:
    refused: List[str]
    reasons: List[str]
    expansion: Expansion

    @property
    def ok(self) -> bool:
        return not self.refused and not self.expansion.opaque


def _uniq(values: Iterable[str]) -> List[str]:
    out: List[str] = []
    for v in values:
        if v and v not in out:
            out.append(v)
    return out


def split_macro_args(text: str) -> List[str]:
    """Arguments of a macro call: commas outside double quotes and parentheses separate them."""
    if not text.strip():
        return []
    out, depth, quoted, start, i = [], 0, False, 0, 0
    while i < len(text):
        ch = text[i]
        if ch == "\\" and quoted:
            i += 2
            continue
        if ch == '"':
            quoted = not quoted
        elif not quoted and ch == "(":
            depth += 1
        elif not quoted and ch == ")" and depth:
            depth -= 1
        elif not quoted and not depth and ch == ",":
            out.append(text[start:i].strip())
            start = i + 1
        i += 1
    out.append(text[start:].strip())
    return out


def _named_args(args: List[str], names: Sequence[str]) -> Dict[str, str]:
    """Splunk accepts ``name=value`` for every argument or for none."""
    pairs = {}
    for a in args:
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", a, re.DOTALL)
        if not m or m.group(1) not in names:
            return {}
        pairs[m.group(1)] = m.group(2)
    return pairs if len(pairs) == len(args) else {}


def substitute(definition: MacroDefinition, args: List[str]) -> str:
    names = [n for n in definition.args if _ARG_NAME.match(n)]
    values = _named_args(args, names) or dict(zip(names, args))
    text = definition.definition
    for name in sorted(values, key=len, reverse=True):
        text = text.replace("$%s$" % name, values[name])
    return text


_PLAIN_STRING = re.compile(r'^\s*"([^"\\]*)"\s*$')


def _string_literal(definition: str) -> Optional[str]:
    """The text an ``iseval`` definition evaluates to when it is one plain string, else None.

    Splunk's own ``comment(1)`` is ``iseval = 1`` with the definition ``""``: its result is certain, so
    catalogue SPL that uses it can be checked. Any other expression stays opaque."""
    match = _PLAIN_STRING.match(definition)
    return match.group(1) if match else None


def _macro_calls(text: str) -> List[Tuple[int, int, str, List[str]]]:
    """``(start, end, stanza, args)`` of every single-backtick macro call; comments are skipped."""
    calls = []
    i = 0
    while i < len(text):
        if text[i] != "`":
            i += 1
            continue
        end = _backtick_end(text, i)
        if end is None:
            i += 1
            continue
        if text.startswith("```", i):
            i = end
            continue
        m = _MACRO_BODY.match(text[i + 1:end - 1])
        if m:
            args = split_macro_args(m.group(2)) if m.group(2) is not None else []
            stanza = m.group(1) if m.group(2) is None else "%s(%d)" % (m.group(1), len(args))
            calls.append((i, end, stanza, args))
        i = end
    return calls


def expand(spl: str, catalog: MacroCatalog) -> Expansion:
    """Every text the search can become once its macros are expanded."""
    state = {"count": 0}
    result = Expansion(variants=[])

    def run(text: str, depth: int, chain: Tuple[str, ...]) -> List[str]:
        calls = _macro_calls(text)
        if not calls:
            return [text]
        if depth >= MAX_DEPTH:
            result.opaque.append("macros nested deeper than %d levels" % MAX_DEPTH)
            return [text]
        options: List[List[str]] = []
        for _, _, stanza, args in calls:
            if stanza.lower() in chain:
                result.opaque.append("macro %s refers to itself" % stanza)
                options.append([""])
                continue
            found = catalog.candidates(stanza)
            if not found:
                result.unresolved.append(stanza)
                options.append(["`%s`" % stanza])
                continue
            bodies: List[str] = []
            for d in found:
                state["count"] += 1
                if state["count"] > MAX_EXPANSIONS:
                    result.opaque.append("more than %d macro expansions" % MAX_EXPANSIONS)
                    return [text]
                definition = substitute(d, args)
                if d.iseval:
                    literal = _string_literal(definition)
                    if literal is None:
                        result.opaque.append("macro %s is computed (iseval) and cannot be checked before the parse" % stanza)
                        continue
                    definition = literal
                result.expanded.append(d.name)
                for body in run(definition, depth + 1, chain + (stanza.lower(),)):
                    if body not in bodies:
                        bodies.append(body)
            options.append(bodies or [""])
        out: List[str] = []
        for combo in itertools.product(*options):
            if len(out) >= MAX_VARIANTS:
                result.opaque.append("more than %d expansions of one search" % MAX_VARIANTS)
                break
            pieces, last = [], 0
            for (start, end, _, _), body in zip(calls, combo):
                pieces.append(text[last:start])
                pieces.append(" %s " % body)
                last = end
            pieces.append(text[last:])
            joined = "".join(pieces)
            if len(joined) > MAX_LENGTH:
                result.opaque.append("the expanded search is longer than %d characters" % MAX_LENGTH)
                break
            out.append(joined)
        return out or [text]

    result.variants = run(spl or "", 0, ())
    result.expanded = _uniq(result.expanded)
    result.unresolved = _uniq(result.unresolved)
    result.opaque = _uniq(result.opaque)
    return result


# Brackets that hold a subpipeline or a template, run on the results at search time, not a subsearch.
NOT_SUBSEARCH_HOSTS = frozenset({"appendpipe", "foreach"})


_HOST_WORD = re.compile(r"\s*([A-Za-z_][A-Za-z0-9_]*)")


def _depths(masked: str) -> List[int]:
    """Subsearch depth at every offset; macros, comments and subpipeline brackets do not change it."""
    depth_at = [0] * (len(masked) + 1)
    stack: List[bool] = []
    depth, i, cut = 0, 0, 0
    while i < len(masked):
        ch = masked[i]
        if ch == "`":
            end = _backtick_end(masked, i)
            if end is not None:
                for j in range(i, min(end, len(masked)) + 1):
                    depth_at[j] = depth
                i = end
                continue
        elif ch == "[":
            host = _HOST_WORD.match(masked, cut)
            counts = not (host and host.group(1).lower() in NOT_SUBSEARCH_HOSTS)
            stack.append(counts)
            depth += 1 if counts else 0
            cut = i + 1
        elif ch == "]" and stack:
            depth -= 1 if stack.pop() else 0
            cut = i + 1
        elif ch == "|":
            cut = i + 1
        depth_at[i + 1] = depth
        i += 1
    return depth_at


def command_name(raw_segment: str) -> str:
    """The first word of a segment as Splunk could read it: quotes and backslashes removed, lower case."""
    m = _TOKEN.match(raw_segment)
    if not m:
        return ""
    return m.group(1).replace('"', "").replace("\\", "").replace("'", "").lower()


_COMPARISON = re.compile(r"\s*(?:!=|[=<>])")


def _segment_names(text: str) -> List[Tuple[str, int, bool]]:
    """``(name, depth, runs_as_command)`` for every segment that starts a command or a clause.

    A segment after ``|`` always runs its first word. The first clause of the search or of a bracket
    runs it only when Splunk reads a leading command name as the command (D-068); otherwise the
    words are search terms.
    """
    masked = _mask_quotes(text)
    segments, _ = _split_pipeline(masked)
    hosts = _subsearch_hosts(masked, segments)
    depth_at = _depths(masked)
    out = []
    for s, e, kind in segments:
        if kind == "cont":
            continue
        name = command_name(text[s:e])
        if kind == "pipe":
            out.append((name, depth_at[s], True))
            continue
        m = _TOKEN.match(text[s:e])
        compared = bool(m and _COMPARISON.match(text[s:e], m.end()))
        leading = name in SIDE_EFFECT_COMMANDS or name in INDIRECT_COMMANDS or (
            kind == "sub" and (name in GENERATING_COMMANDS or hosts.get(s, "") in ("appendpipe",)))
        out.append((name, depth_at[s], leading and not compared and "=" not in name))
    return out


def _map_strings(text: str) -> List[str]:
    return [_ESCAPED.sub(r"\1", m.group(1)) for m in _MAP_SEARCH.finditer(text)]


_COMMAND_WORD = re.compile(r"^[a-z_][a-z0-9_]*$")


def scan(text: str, safe: Set[str], nesting: int = 0,
         exists: Optional[Callable[[str], bool]] = None) -> Tuple[List[str], List[str]]:
    """``(refused commands, reasons)`` for one fully expanded text.

    ``exists`` asks Splunk whether a name off the read-only list is a search command. A name Splunk does not
    know cannot run (its parser rejects it), so a word that only static splitting took for a command is not
    refused. Without ``exists`` every such name is refused. It is never consulted for write commands.
    """
    refused: List[str] = []
    reasons: List[str] = []
    if _FIT_INTO.search(_mask_quotes(text)):
        refused.append("fit into")
        reasons.append("fit ... into writes a model")
    for name, depth, runs in _segment_names(text):
        if not runs or not name or name.startswith("`"):
            continue
        if name in SIDE_EFFECT_COMMANDS:
            refused.append(name)
            reasons.append("%s writes or sends data" % name)
        elif depth > 0 and name not in safe and _COMMAND_WORD.match(name):
            if name not in INDIRECT_COMMANDS and exists is not None and not exists(name):
                continue
            refused.append(name)
            reasons.append("a subsearch runs %s, which is not on the read-only list, and Splunk runs subsearches "
                           "while it parses a search" % name)
    for inner in _map_strings(text):
        if nesting >= _NESTED_MAP_LIMIT:
            refused.append("map")
            reasons.append("map searches nested deeper than %d levels" % _NESTED_MAP_LIMIT)
            break
        inner_refused, inner_reasons = scan(inner, safe, nesting + 1, exists)
        for command, reason in zip(inner_refused, inner_reasons):
            if command in SIDE_EFFECT_COMMANDS or command == "fit into":
                refused.append(command)
                reasons.append(reason + " (inside a map search)")
    return _uniq(refused), _uniq(reasons)


def check(spl: str, catalog: MacroCatalog, safe: Iterable[str] = (),
          exists: Optional[Callable[[str], bool]] = None) -> GuardResult:
    """Expand ``spl`` and decide whether it may be sent to Splunk at all."""
    from .policy import READ_ONLY_COMMANDS
    allowed = set(READ_ONLY_COMMANDS) | {s.lower() for s in safe}
    expansion = expand(spl, catalog)
    refused: List[str] = []
    reasons: List[str] = []
    for text in expansion.variants:
        r, why = scan(text, allowed, exists=exists)
        refused.extend(r)
        reasons.extend(why)
    reasons.extend(expansion.opaque)
    return GuardResult(_uniq(refused), _uniq(reasons), expansion)


def commands_run(text: str, leading: bool = False) -> List[str]:
    """Names of the commands ``text`` runs at any depth, as Splunk would read them. With ``leading`` also the
    first word of every clause, which runs as a command once the text is placed after a pipe (a macro body)."""
    return _uniq(name for name, _, runs in _segment_names(text or "") if runs or leading)


def has_macros(spl: str) -> bool:
    return bool(_macro_calls(spl or ""))
