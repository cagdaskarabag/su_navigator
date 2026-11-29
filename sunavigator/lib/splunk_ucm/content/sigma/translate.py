"""Sigma detection → SPL, written from the public-domain Sigma specification.

Pure and deterministic: the same rule gives the same search. What cannot be translated faithfully is refused with
``Untranslatable`` (never guessed): aggregation, ``timeframe``, correlation, the ``expand`` modifier, an unknown
modifier, a field name that cannot be written safely.

A rule compiles to a boolean tree of leaves. A leaf that the ``search`` command can express (equality with ``*``
wildcards, CIDR, comparison, field existence, keywords) is rendered there; if a rule has any leaf that it cannot
(a ``?`` wildcard, ``re``, ``base64``, ``fieldref``), the whole tree is rendered as one ``where`` expression with
``match()``. ``search`` values compare case-insensitively like Sigma; ``where`` leaves use ``(?i)`` for the same.
"""

import base64
import ipaddress
import itertools
import re
from typing import Any, Dict, List, Optional, Set, Tuple

TRANSLATOR_VERSION = "1.0.0"
MAX_LEAVES = 4000
MAX_SPL_CHARS = 60000
MAX_WINDASH_SLOTS = 3

# Wildcards are carried inside one string as private-use characters, so a literal ``*`` stays distinguishable.
STAR = "\ue000"
ONE = "\ue001"
_FIELD_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.\-:@]{0,127}$")
_NAME_RE = re.compile(r"^[A-Za-z0-9_\-]+$")
_DASHES = ("-", "/", "\u2013", "\u2014", "\u2015")
_MODIFIERS = {"contains", "startswith", "endswith", "all", "windash", "re", "cidr", "base64", "base64offset", "wide",
              "utf16le", "fieldref", "exists", "lt", "lte", "gt", "gte", "i", "m", "s"}
_CMP = {"lt": "<", "lte": "<=", "gt": ">", "gte": ">="}


class Untranslatable(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _refuse(code: str, message: str):
    raise Untranslatable(code, message)


# --------------------------------------------------------------------------- leaves and tree
class Leaf:
    __slots__ = ("kind", "field", "value", "extra")

    def __init__(self, kind: str, field: str = "", value: Any = None, extra: Any = None):
        self.kind, self.field, self.value, self.extra = kind, field, value, extra

    def search_ok(self) -> bool:
        if self.kind == "eq":
            return ONE not in self.value
        if self.kind == "keyword":
            return ONE not in self.value
        return self.kind in ("cidr", "cmp", "exists", "null")


Node = Tuple[Any, ...]  # ("and"|"or", [children]) | ("not", child) | ("leaf", Leaf)


def _and(children: List[Node]) -> Node:
    flat: List[Node] = []
    for child in children:
        flat.extend(child[1] if child[0] == "and" else [child])
    return flat[0] if len(flat) == 1 else ("and", flat)


def _or(children: List[Node]) -> Node:
    flat: List[Node] = []
    for child in children:
        flat.extend(child[1] if child[0] == "or" else [child])
    return flat[0] if len(flat) == 1 else ("or", flat)


# --------------------------------------------------------------------------- values
def parse_value(text: str) -> str:
    """Sigma string → pattern string. ``\\`` escapes ``*``, ``?`` and ``\\``; any other backslash is literal."""
    if STAR in text or ONE in text:
        _refuse("bad_value", "value contains a reserved character")
    out: List[str] = []
    i = 0
    while i < len(text):
        c = text[i]
        if c == "\\" and i + 1 < len(text) and text[i + 1] in "*?\\":
            out.append(text[i + 1])
            i += 2
            continue
        out.append(STAR if c == "*" else ONE if c == "?" else c)
        i += 1
    return "".join(out)


def _collapse(pattern: str) -> str:
    return re.sub(STAR + "{2,}", STAR, pattern)


def _scalar_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        if any(ord(ch) < 32 for ch in value):
            _refuse("control_characters", "a value contains control characters")
        return value
    _refuse("bad_value", "unsupported value type %s" % type(value).__name__)


def _windash(pattern: str) -> List[str]:
    slots = [m.start() for m in re.finditer(r"(?:(?<=^)|(?<=\s))-", pattern)]
    if not slots:
        return [pattern]
    if len(slots) > MAX_WINDASH_SLOTS:
        _refuse("windash_too_wide", "windash on more than %d dashes" % MAX_WINDASH_SLOTS)
    out = []
    for combo in itertools.product(_DASHES, repeat=len(slots)):
        chars = list(pattern)
        for slot, dash in zip(slots, combo):
            chars[slot] = dash
        out.append("".join(chars))
    return out


def _b64_regexes(raw: str, offset: bool, wide: bool) -> List[str]:
    if STAR in raw or ONE in raw:
        _refuse("base64_wildcard", "wildcards in a base64 value")
    data = raw.encode("utf-16-le") if wide else raw.encode("utf-8")
    if not offset:
        return [base64.b64encode(data).decode("ascii")]
    out = []
    starts, ends = (0, 2, 3), (None, -3, -2)
    for i in range(3):
        encoded = base64.b64encode(i * b" " + data).decode("ascii")
        out.append(encoded[starts[i]:ends[(len(data) + i) % 3]])
    return out


# --------------------------------------------------------------------------- detection compile
def _field_leaves(key: str, value: Any, counter: List[int]) -> Node:
    parts = key.split("|")
    field, mods = parts[0], parts[1:]
    for mod in mods:
        if mod not in _MODIFIERS:
            _refuse("unknown_modifier", "unsupported modifier |%s" % mod[:40])
    if not field:
        values = value if isinstance(value, list) else [value]
        if mods and set(mods) - {"contains", "all", "re", "i", "m", "s"}:
            _refuse("keyword_modifier", "modifier on a keyword search")
        leaves = []
        for v in values:
            text = _scalar_text(v)
            if text is None:
                _refuse("null_keyword", "null keyword")
            leaves.append(("leaf", Leaf("keyword", "", _collapse(STAR + parse_value(text) + STAR))))
            counter[0] += 1
        return _and(leaves) if "all" in mods else _or(leaves)
    if not _FIELD_RE.match(field):
        _refuse("bad_field", "field name %r cannot be written safely" % field[:60])
    values = value if isinstance(value, list) else [value]
    if not values:
        _refuse("empty_values", "empty value list for %s" % field)
    kinds = [m for m in mods if m in ("contains", "startswith", "endswith")]
    if len(kinds) > 1:
        _refuse("conflicting_modifiers", "more than one of contains, startswith, endswith")
    flags = "".join(m for m in mods if m in ("i", "m", "s"))
    nodes: List[Node] = []
    for v in values:
        nodes.append(_value_node(field, v, mods, kinds[0] if kinds else "", flags, counter))
    return _and(nodes) if "all" in mods else _or(nodes)


def _value_node(field: str, value: Any, mods: List[str], kind: str, flags: str, counter: List[int]) -> Node:
    counter[0] += 1
    if counter[0] > MAX_LEAVES:
        _refuse("too_large", "the rule expands to too many conditions")
    if "exists" in mods:
        if not isinstance(value, bool):
            _refuse("bad_value", "exists needs true or false")
        return ("leaf", Leaf("exists", field, value))
    for mod, op in _CMP.items():
        if mod in mods:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                _refuse("bad_value", "%s needs a number" % mod)
            return ("leaf", Leaf("cmp", field, value, op))
    if "fieldref" in mods:
        if not isinstance(value, str) or not _FIELD_RE.match(value):
            _refuse("bad_field", "fieldref needs a field name")
        return ("leaf", Leaf("fieldref", field, value))
    if value is None:
        if mods:
            _refuse("null_modifier", "null with a modifier")
        return ("leaf", Leaf("null", field))
    text = _scalar_text(value)
    if "cidr" in mods:
        try:
            ipaddress.ip_network(text, strict=False)
        except ValueError:
            _refuse("bad_cidr", "not a CIDR network: %s" % text[:60])
        return ("leaf", Leaf("cidr", field, text))
    if "re" in mods:
        if kind:
            _refuse("conflicting_modifiers", "re with %s" % kind)
        try:
            re.compile(text)
        except re.error:
            _refuse("bad_regex", "regular expression does not compile")
        if any(ch in text for ch in (STAR, ONE)):
            _refuse("bad_value", "reserved character in a regular expression")
        return ("leaf", Leaf("re", field, text, flags))
    if "base64" in mods or "base64offset" in mods:
        wide = "wide" in mods or "utf16le" in mods
        encoded = _b64_regexes(text, "base64offset" in mods, wide)
        body = [_escape_regex(e) for e in encoded]
        regex = "(?:%s)" % "|".join(body)
        wrap = ("", "") if "base64" in mods and not kind else (".*", ".*")
        if kind == "startswith":
            wrap = ("", ".*")
        elif kind == "endswith":
            wrap = (".*", "")
        return ("leaf", Leaf("re", field, "^%s%s%s$" % (wrap[0], regex, wrap[1]), "cs"))
    if "wide" in mods or "utf16le" in mods:
        _refuse("unsupported_modifier", "wide without base64")
    variants = _windash(parse_value(text)) if "windash" in mods else [parse_value(text)]
    leaves = []
    for pattern in variants:
        if kind == "contains":
            pattern = STAR + pattern + STAR
        elif kind == "startswith":
            pattern += STAR
        elif kind == "endswith":
            pattern = STAR + pattern
        leaves.append(("leaf", Leaf("eq", field, _collapse(pattern))))
    return _or(leaves)


def _identifier(name: str, body: Any, counter: List[int]) -> Node:
    if isinstance(body, dict):
        if not body:
            _refuse("empty_selection", "selection %s is empty" % name)
        return _and([_field_leaves(str(k), v, counter) for k, v in body.items()])
    if isinstance(body, list):
        if not body:
            _refuse("empty_selection", "selection %s is empty" % name)
        if all(isinstance(item, dict) for item in body):
            return _or([_identifier(name, item, counter) for item in body])
        if all(not isinstance(item, (dict, list)) for item in body):
            return _field_leaves("", body, counter)
        _refuse("mixed_selection", "selection %s mixes maps and values" % name)
    _refuse("bad_selection", "selection %s is not a map or a list" % name)


# --------------------------------------------------------------------------- condition grammar
_TOKEN = re.compile(r"\s*(\(|\)|[A-Za-z0-9_\-*]+|.)")


class _Parser:
    def __init__(self, text: str, names: Dict[str, Node]):
        self.tokens = [t for t in _TOKEN.findall(text) if t.strip()]
        self.i = 0
        self.names = names
        self.used: Set[str] = set()

    def peek(self) -> Optional[str]:
        return self.tokens[self.i] if self.i < len(self.tokens) else None

    def take(self) -> str:
        tok = self.peek()
        if tok is None:
            _refuse("bad_condition", "the condition ends early")
        self.i += 1
        return tok

    def parse(self) -> Node:
        node = self.or_expr()
        if self.peek() is not None:
            _refuse("bad_condition", "unexpected %r in the condition" % self.peek()[:30])
        return node

    def or_expr(self) -> Node:
        parts = [self.and_expr()]
        while (self.peek() or "").lower() == "or":
            self.take()
            parts.append(self.and_expr())
        return _or(parts)

    def and_expr(self) -> Node:
        parts = [self.not_expr()]
        while (self.peek() or "").lower() == "and":
            self.take()
            parts.append(self.not_expr())
        return _and(parts)

    def not_expr(self) -> Node:
        if (self.peek() or "").lower() == "not":
            self.take()
            return ("not", self.not_expr())
        return self.atom()

    def atom(self) -> Node:
        tok = self.take()
        if tok == "(":
            node = self.or_expr()
            if self.take() != ")":
                _refuse("bad_condition", "missing closing parenthesis")
            return node
        if tok == "|" or tok in (")",):
            _refuse("aggregation", "aggregation and other pipe expressions are not translated")
        low = tok.lower()
        if (low in ("1", "all", "any")) and (self.peek() or "").lower() == "of":
            self.take()
            pattern = self.take()
            matched = self._match(pattern)
            nodes = [self.names[n] for n in matched]
            self.used.update(matched)
            return _and(nodes) if low == "all" else _or(nodes)
        if low in ("of", "and", "or", "not") or not _NAME_RE.match(tok):
            _refuse("bad_condition", "unexpected %r in the condition" % tok[:30])
        if tok not in self.names:
            _refuse("unknown_selection", "condition names %s, which is not defined" % tok[:60])
        self.used.add(tok)
        return self.names[tok]

    def _match(self, pattern: str) -> List[str]:
        if pattern.lower() == "them":
            found = [n for n in self.names if not n.startswith("_")]
        else:
            regex = re.compile("^" + ".*".join(re.escape(p) for p in pattern.split("*")) + "$")
            found = [n for n in self.names if regex.match(n)]
        if not found:
            _refuse("empty_quantifier", "no selection matches %s" % pattern[:60])
        return found


class Compiled:
    def __init__(self, tree: Node, leaves: List[Leaf]):
        self.tree = tree
        self.leaves = leaves
        self.use_where = any(not leaf.search_ok() for leaf in leaves)
        self.fields = sorted({leaf.field for leaf in leaves if leaf.field}
                             | {leaf.value for leaf in leaves if leaf.kind == "fieldref"})


def _collect(node: Node, out: List[Leaf]) -> None:
    if node[0] == "leaf":
        out.append(node[1])
    elif node[0] == "not":
        _collect(node[1], out)
    else:
        for child in node[1]:
            _collect(child, out)


def compile_rule(rule: Dict[str, Any]) -> Compiled:
    if not isinstance(rule, dict):
        _refuse("not_a_rule", "the rule is not a map")
    for key in ("correlation", "filter", "global"):
        if key in rule:
            _refuse("unsupported_rule_type", "%s rules are not translated" % key)
    detection = rule.get("detection")
    if not isinstance(detection, dict):
        _refuse("no_detection", "the rule has no detection")
    if "timeframe" in detection:
        _refuse("timeframe", "rules with a timeframe are not translated")
    condition = detection.get("condition")
    conditions = condition if isinstance(condition, list) else [condition]
    if not conditions or not all(isinstance(c, str) and c.strip() for c in conditions):
        _refuse("no_condition", "the rule has no usable condition")
    counter = [0]
    names: Dict[str, Node] = {}
    for name, body in detection.items():
        if name in ("condition", "timeframe"):
            continue
        if not isinstance(name, str) or not _NAME_RE.match(name):
            _refuse("bad_selection", "selection name %r is not usable" % str(name)[:40])
        names[name] = _identifier(name, body, counter)
    trees = []
    for text in conditions:
        parser = _Parser(text, names)
        trees.append(parser.parse())
    tree = _or(trees)
    leaves: List[Leaf] = []
    _collect(tree, leaves)
    return Compiled(tree, leaves)


# --------------------------------------------------------------------------- rendering
def _spl_string(pattern: str, search: bool) -> str:
    out = []
    for ch in pattern:
        if ch == STAR:
            out.append("*")
        elif ch == "*":
            out.append("\\*")
        elif ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        else:
            out.append(ch)
    return '"%s"' % "".join(out)


def _eval_string(text: str) -> str:
    return '"%s"' % text.replace("\\", "\\\\").replace('"', '\\"')


_REGEX_META = set("\\.^$|?*+()[]{}")


def _escape_regex(text: str) -> str:
    return "".join("\\" + ch if ch in _REGEX_META else ch for ch in text)


def _regex_of(pattern: str) -> str:
    out = []
    for ch in pattern:
        out.append(".*" if ch == STAR else "." if ch == ONE else _escape_regex(ch))
    return "".join(out)


def _name(mapping: Dict[str, str], field: str) -> str:
    return mapping.get(field, field)


def _leaf_search(leaf: Leaf, mapping: Dict[str, str]) -> str:
    field = _name(mapping, leaf.field)
    if leaf.kind == "eq":
        return "%s=%s" % (field, _spl_string(leaf.value, True))
    if leaf.kind == "keyword":
        return _spl_string(leaf.value, True)
    if leaf.kind == "cidr":
        return '%s="%s"' % (field, leaf.value)
    if leaf.kind == "cmp":
        return "%s%s%s" % (field, leaf.extra, leaf.value)
    if leaf.kind == "exists":
        return ("%s=*" if leaf.value else "NOT %s=*") % field
    if leaf.kind == "null":
        return "NOT %s=*" % field
    raise AssertionError(leaf.kind)


def _leaf_where(leaf: Leaf, mapping: Dict[str, str]) -> str:
    field = "'%s'" % _name(mapping, leaf.field) if leaf.field else "_raw"
    if leaf.kind == "eq":
        return "coalesce(match(%s, %s),false())" % (field, _eval_string("(?is)^%s$" % _regex_of(leaf.value)))
    if leaf.kind == "keyword":
        return "coalesce(match(_raw, %s),false())" % _eval_string("(?is)^%s$" % _regex_of(leaf.value))
    if leaf.kind == "re":
        flags = "" if leaf.extra == "cs" else leaf.extra
        prefix = "(?%s)" % flags if flags else ""
        return "coalesce(match(%s, %s),false())" % (field, _eval_string(prefix + leaf.value))
    if leaf.kind == "cidr":
        return "coalesce(cidrmatch(%s, %s),false())" % (_eval_string(leaf.value), field)
    if leaf.kind == "cmp":
        return "coalesce(tonumber(%s)%s%s,false())" % (field, leaf.extra, leaf.value)
    if leaf.kind == "exists":
        return ("isnotnull(%s)" if leaf.value else "isnull(%s)") % field
    if leaf.kind == "null":
        return "(isnull(%s) OR %s==\"\")" % (field, field)
    if leaf.kind == "fieldref":
        other = "'%s'" % _name(mapping, leaf.value)
        return "coalesce(lower(%s)==lower(%s),false())" % (field, other)
    raise AssertionError(leaf.kind)


def _render(node: Node, mapping: Dict[str, str], where: bool) -> str:
    kind = node[0]
    if kind == "leaf":
        text = _leaf_where(node[1], mapping) if where else _leaf_search(node[1], mapping)
        return "(%s)" % text if text.startswith("NOT ") else text
    if kind == "not":
        inner = _render(node[1], mapping, where)
        return "NOT " + (inner if inner.startswith("(") or node[1][0] == "leaf" else "(%s)" % inner)
    children = node[1]
    if not where and kind == "or" and len(children) > 1 and all(c[0] == "leaf" and c[1].kind == "eq" for c in children) \
            and len({c[1].field for c in children}) == 1:
        field = _name(mapping, children[0][1].field)
        return "(%s IN (%s))" % (field, ", ".join(_spl_string(c[1].value, True) for c in children))
    separator = " AND " if kind == "and" and where else " OR " if kind == "or" else " "
    return "(%s)" % separator.join(_render(c, mapping, where) for c in children)


def render(compiled: Compiled, mapping: Optional[Dict[str, str]] = None) -> Tuple[str, str]:
    """Return ``(mode, text)``: ``search`` text to follow the profile filter, or a ``where`` expression."""
    mapping = mapping or {}
    where = compiled.use_where
    text = _render(compiled.tree, mapping, where)
    if len(text) > MAX_SPL_CHARS:
        _refuse("too_long", "the translated search is longer than %d characters" % MAX_SPL_CHARS)
    return ("where" if where else "search"), text
