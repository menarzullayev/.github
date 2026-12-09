"""Bind a request context to every log line of an aiohttp service (decision 0008.76).

    web.Application(middlewares=[aiohttp_log_context])

request_id comes from the `X-Request-ID` header when it is a short safe token, otherwise a new
uuid4;
it is echoed back in the response header. The path is logged without its query string.
"""

import re
import uuid
from collections.abc import Awaitable, Callable

import structlog
from aiohttp import web

REQUEST_ID_HEADER = "X-Request-ID"
_SAFE_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


def request_id_from(header: str | None) -> str:
    if header and _SAFE_ID.fullmatch(header):
        return header
    return uuid.uuid4().hex


@web.middleware
async def aiohttp_log_context(
    request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]
) -> web.StreamResponse:
    rid = request_id_from(request.headers.get(REQUEST_ID_HEADER))
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id=rid, method=request.method, path=request.path)
    try:
        response = await handler(request)
        response.headers[REQUEST_ID_HEADER] = rid
        return response
    finally:
        structlog.contextvars.clear_contextvars()
