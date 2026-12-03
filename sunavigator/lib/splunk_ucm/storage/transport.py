"""Transports to splunkd's management REST API.

This is the only module that imports ``splunk.*``. Services receive a
``SplunkdTransport`` and therefore run unchanged in unit tests and tools
(``tools/splunkd_http.py`` provides an HTTP transport outside Splunk).
"""

import abc
import json
from typing import Any, Dict, Optional, Tuple

from ..errors import StorageError
from ..log import get_logger

Query = Optional[Dict[str, Any]]

log = get_logger(__name__)


def splunkd_text(body: bytes, path: str = "") -> str:
    """Decode a splunkd response body, replacing bytes that are not UTF-8.

    splunkd copies other apps' file contents into listings as they are on disk (a lookup's CSV header in
    ``fields_array``, a macro definition), so one file saved in another encoding must not make the listing unreadable.
    """
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError as exc:
        log.warning("splunkd response is not valid UTF-8; invalid bytes replaced",
                    extra={"path": path, "offset": exc.start})
        return body.decode("utf-8", "replace")


class SplunkdTransport(abc.ABC):
    @abc.abstractmethod
    def request(self, method: str, path: str, query: Query = None, json_body: Any = None,
                form: Optional[Dict[str, Any]] = None, timeout: float = 60.0) -> Tuple[int, bytes]:
        """Perform a request; ``path`` starts with ``/services`` or ``/servicesNS``."""

    def post_raw(self, path: str, query: Query, body: str, timeout: float = 60.0) -> Tuple[int, bytes]:
        """POST an unencoded body (raw event receivers). Implemented by transports that can send one."""
        raise NotImplementedError("this transport cannot send a raw body")

    def json(self, method: str, path: str, query: Query = None, json_body: Any = None,
             form: Optional[Dict[str, Any]] = None, ok=(200, 201), timeout: float = 60.0) -> Any:
        q = dict(query or {})
        q.setdefault("output_mode", "json")
        status, body = self.request(method, path, q, json_body, form, timeout)
        if status not in ok:
            raise StorageError("splunkd returned HTTP %d" % status, status,
                               {"path": path, "body": body[:500].decode("utf-8", "replace")})
        if not body:
            return None
        try:
            return json.loads(splunkd_text(body, path))
        except ValueError as exc:
            raise StorageError("invalid JSON from splunkd (%s %s)" % (method, path), status,
                               {"path": path, "body": body[:200].decode("utf-8", "replace")}) from exc


class SimpleRequestTransport(SplunkdTransport):
    """In-Splunk transport using ``splunk.rest.simpleRequest`` and a session key."""

    def __init__(self, session_key: str):
        self.session_key = session_key

    def post_raw(self, path, query, body, timeout=60.0):
        import splunk.rest  # type: ignore  # provided by Splunk at runtime

        kwargs: Dict[str, Any] = {
            "sessionKey": self.session_key, "method": "POST", "getargs": query or None,
            "raiseAllErrors": False, "rawResult": True, "timeout": timeout, "jsonargs": body,
        }
        try:
            response, content = splunk.rest.simpleRequest(path, **kwargs)
        except Exception as exc:
            raise StorageError("splunkd connection failed: %s" % exc) from exc
        if isinstance(content, str):
            content = content.encode("utf-8")
        return int(response.status), content or b""

    def request(self, method, path, query=None, json_body=None, form=None, timeout=60.0):
        import splunk.rest  # type: ignore  # provided by Splunk at runtime

        kwargs: Dict[str, Any] = {
            "sessionKey": self.session_key, "method": method, "getargs": query or None,
            "raiseAllErrors": False, "rawResult": True, "timeout": timeout,
        }
        if json_body is not None:
            kwargs["jsonargs"] = json.dumps(json_body)
        elif form is not None:
            kwargs["postargs"] = form
        try:
            response, content = splunk.rest.simpleRequest(path, **kwargs)
        except Exception as exc:  # splunk.SplunkdConnectionException and friends
            raise StorageError("splunkd connection failed: %s" % exc) from exc
        if isinstance(content, str):
            content = content.encode("utf-8")
        return int(response.status), content or b""
