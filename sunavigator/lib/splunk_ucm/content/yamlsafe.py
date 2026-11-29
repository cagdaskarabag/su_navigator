"""Restricted YAML reading for untrusted content (Sigma rules, later ESCU repository files).

PyYAML ships with Splunk's Python. This module only ever uses its ``SafeLoader`` and tightens it:

* anchors, aliases and merge keys are refused (no expansion bombs, none occur in Sigma),
* a tag other than the plain YAML ones is refused,
* dates stay strings (a rule's ``date`` is text, not a ``datetime``),
* duplicate keys and non-string keys are refused,
* the document size, nesting depth and node count are capped before any object is built.

Nothing here executes content or opens files; the caller passes text.
"""

from typing import Any

from ..errors import ValidationError

MAX_DOCUMENT_BYTES = 512 * 1024
MAX_DEPTH = 24
MAX_NODES = 50000

try:  # pragma: no cover - exercised through ``available()``
    import yaml
except ImportError:  # pragma: no cover
    yaml = None


def available() -> bool:
    return yaml is not None


def _loader():
    class _Loader(yaml.SafeLoader):
        pass

    _Loader.yaml_implicit_resolvers = {
        key: [(tag, regexp) for tag, regexp in resolvers if tag != "tag:yaml.org,2002:timestamp"]
        for key, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()}

    def construct_mapping(loader, node, deep=False):
        seen = set()
        for key_node, _ in node.value:
            if key_node.tag == "tag:yaml.org,2002:merge":
                raise ValidationError("YAML merge keys are not accepted")
            key = loader.construct_object(key_node, deep=True)
            if not isinstance(key, str):
                raise ValidationError("YAML mapping keys must be strings")
            if key in seen:
                raise ValidationError("duplicate YAML key", {"key": key[:80]})
            seen.add(key)
        return yaml.SafeLoader.construct_mapping(loader, node, deep)

    _Loader.construct_mapping = construct_mapping
    return _Loader


def _check_node(node, depth: int, counter: list) -> None:
    counter[0] += 1
    if counter[0] > MAX_NODES:
        raise ValidationError("YAML document has too many nodes")
    if depth > MAX_DEPTH:
        raise ValidationError("YAML document is nested too deeply")
    if isinstance(node, yaml.MappingNode):
        for key_node, value_node in node.value:
            _check_node(key_node, depth + 1, counter)
            _check_node(value_node, depth + 1, counter)
    elif isinstance(node, yaml.SequenceNode):
        for child in node.value:
            _check_node(child, depth + 1, counter)


def load(text: Any) -> Any:
    """Parse one YAML document; raises ``ValidationError`` for anything outside the restricted subset."""
    if yaml is None:
        raise ValidationError("PyYAML is not available in this Python")
    if isinstance(text, bytes):
        if len(text) > MAX_DOCUMENT_BYTES:
            raise ValidationError("YAML document is too large")
        try:
            text = text.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValidationError("YAML document is not UTF-8") from exc
    if not isinstance(text, str) or len(text.encode("utf-8")) > MAX_DOCUMENT_BYTES:
        raise ValidationError("YAML document is too large")
    if "\x00" in text:
        raise ValidationError("YAML document contains NUL bytes")
    try:
        for event in yaml.parse(text, Loader=yaml.SafeLoader):
            if isinstance(event, yaml.AliasEvent) or getattr(event, "anchor", None):
                raise ValidationError("YAML anchors and aliases are not accepted")
            tag = getattr(event, "tag", None)
            if tag and (not tag.startswith("tag:yaml.org,2002:") or "/" in tag[len("tag:yaml.org,2002:"):]):
                raise ValidationError("YAML tags are not accepted")
        loader = _loader()(text)
        try:
            node = loader.get_single_node()
            if node is None:
                return None
            _check_node(node, 0, [0])
            return loader.construct_document(node)
        finally:
            loader.dispose()
    except ValidationError:
        raise
    except yaml.YAMLError as exc:
        raise ValidationError("invalid YAML: %s" % str(exc).splitlines()[0][:200]) from exc
    except RecursionError as exc:
        raise ValidationError("YAML document is nested too deeply") from exc
