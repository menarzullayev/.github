"""Bind a request context to every log line of a WSGI app such as Flask (decision 0008.76).

    app.wsgi_app = WSGIRequestLogContext(app.wsgi_app)

request_id comes from the `X-Request-ID` header when it is a short safe token, otherwise a new
uuid4;
it is echoed back in the response header. The path is logged without its query string.
"""

import re
import uuid
from collections.abc import Callable, Iterable
from types import TracebackType
from typing import Any

import structlog

REQUEST_ID_HEADER = "X-Request-ID"
_SAFE_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")

ExcInfo = tuple[type[BaseException], BaseException, TracebackType] | tuple[None, None, None]
StartResponse = Callable[..., Callable[[bytes], object]]
WSGIApp = Callable[[dict[str, Any], StartResponse], Iterable[bytes]]


def request_id_from(header: str | None) -> str:
    if header and _SAFE_ID.fullmatch(header):
        return header
    return uuid.uuid4().hex


class WSGIRequestLogContext:
    """WSGI middleware: clean context per request with request_id, method and path."""

    def __init__(self, app: WSGIApp) -> None:
        self.app = app

    def __call__(self, environ: dict[str, Any], start_response: StartResponse) -> Iterable[bytes]:
        rid = request_id_from(environ.get("HTTP_X_REQUEST_ID"))

        def start_with_id(
            status: str, headers: list[tuple[str, str]], exc_info: ExcInfo | None = None
        ) -> Any:
            return start_response(status, [*headers, (REQUEST_ID_HEADER, rid)], exc_info)

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            request_id=rid, method=environ.get("REQUEST_METHOD"), path=environ.get("PATH_INFO")
        )
        try:
            # Materialise the body inside the context so lines logged while it is produced keep
            # request_id.
            return list(self.app(environ, start_with_id))
        finally:
            structlog.contextvars.clear_contextvars()
