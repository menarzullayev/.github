"""Tests of the logging template (decisions 0008.75-0008.79). A project that copies the template
keeps
the tests it needs and changes only the imports below.

Run: uv run --no-project --with structlog==26.1.0 --with aiogram==3.34.0 --with aiohttp==3.14.5
     --with pytest==9.2.0 --with pytest-asyncio==1.5.0 python -m pytest standards/logging/tests -q
"""

import io
import json
import logging
from collections.abc import MutableMapping
from types import SimpleNamespace
from typing import Any

import pytest
import structlog
from context_aiogram import HandlerLogContext, UpdateLogContext
from context_aiohttp import aiohttp_log_context
from context_asgi import RequestLogContext
from context_kurigram import log_context
from context_update import update_ids, update_log_context
from context_wsgi import WSGIRequestLogContext
from logging_setup import MASK, configure_logging

# Built at run time so no token-shaped literal sits in the source (secret scanners).
FAKE_BOT_TOKEN = "12345678" + ":" + "fake" * 9
FAKE_SECRET = "not-a-real-secret-" + "value"


@pytest.fixture
def buf(monkeypatch: pytest.MonkeyPatch) -> io.StringIO:
    monkeypatch.delenv("LOG_FORMAT", raising=False)
    structlog.contextvars.clear_contextvars()
    out = io.StringIO()
    configure_logging(stream=out)
    return out


def lines(out: io.StringIO) -> list[dict[str, Any]]:
    return [json.loads(line) for line in out.getvalue().splitlines() if line.strip()]


def test_structlog_line_is_json_with_required_keys(buf: io.StringIO) -> None:
    structlog.get_logger("app").info("started", workers=2)
    (line,) = lines(buf)
    assert line["event"] == "started"
    assert line["level"] == "info"
    assert line["logger"] == "app"
    assert line["workers"] == 2
    assert line["timestamp"].endswith("Z")


def test_stdlib_line_goes_through_the_same_chain(buf: io.StringIO) -> None:
    logging.getLogger("aiogram.dispatcher").warning(
        "polling %s", "stopped", extra={"api_key": FAKE_SECRET}
    )
    (line,) = lines(buf)
    assert line["event"] == "polling stopped"
    assert line["level"] == "warning"
    assert line["api_key"] == MASK


def test_secret_keys_and_bot_tokens_are_masked(buf: io.StringIO) -> None:
    log = structlog.get_logger("app")
    log.info(
        f"connecting with {FAKE_BOT_TOKEN}",
        token=FAKE_SECRET,
        db={"dsn": FAKE_SECRET, "host": "db"},
        headers=[{"Authorization": FAKE_SECRET}],
        init_data=FAKE_SECRET,
        phone_number=FAKE_SECRET,
        url=f"https://api.telegram.org/bot{FAKE_BOT_TOKEN}/getMe",
        user_id=42,
    )
    raw = buf.getvalue()
    assert FAKE_SECRET not in raw
    assert FAKE_BOT_TOKEN not in raw
    (line,) = lines(buf)
    assert line["token"] == MASK
    assert line["db"] == {"dsn": MASK, "host": "db"}
    assert line["user_id"] == 42  # numeric ids are not secrets (0008.76)


def test_exception_text_is_masked(buf: io.StringIO) -> None:
    try:
        raise RuntimeError(f"bad token {FAKE_BOT_TOKEN}")
    except RuntimeError:
        logging.getLogger("app").exception("send failed")
    assert FAKE_BOT_TOKEN not in buf.getvalue()
    assert "RuntimeError" in lines(buf)[0]["exception"]


def test_bound_context_is_on_structlog_and_stdlib_lines(buf: io.StringIO) -> None:
    structlog.contextvars.bind_contextvars(update_id=7, user_id=8, chat_id=9)
    structlog.get_logger("app").info("a")
    logging.getLogger("lib").info("b")
    for line in lines(buf):
        assert (line["update_id"], line["user_id"], line["chat_id"]) == (7, 8, 9)
    structlog.contextvars.clear_contextvars()


def test_console_format_only_on_request(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOG_FORMAT", "console")
    out = io.StringIO()
    configure_logging(stream=out)
    structlog.get_logger("app").info("hello", token=FAKE_SECRET)
    text = out.getvalue()
    assert "hello" in text
    assert FAKE_SECRET not in text
    with pytest.raises(json.JSONDecodeError):
        json.loads(text.splitlines()[0])


def test_unknown_log_format_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOG_FORMAT", "xml")
    with pytest.raises(ValueError, match="LOG_FORMAT"):
        configure_logging(stream=io.StringIO())


def test_known_log_level_is_applied() -> None:
    configure_logging("debug", stream=io.StringIO())
    assert logging.getLogger().level == logging.DEBUG


def test_unknown_log_level_falls_back_to_info_with_one_warning() -> None:
    out = io.StringIO()
    configure_logging("verbose", stream=out)
    assert logging.getLogger().level == logging.INFO
    warned = [line for line in lines(out) if line["event"] == "log_level_invalid"]
    assert len(warned) == 1
    assert warned[0]["given"] == "verbose"
    assert warned[0]["level"] == "warning"


async def test_aiogram_middlewares_bind_and_clear_context() -> None:
    from aiogram.types import Update

    update = Update.model_validate(
        {
            "update_id": 5,
            "message": {
                "message_id": 1,
                "date": 0,
                "chat": {"id": 9, "type": "private"},
                "from": {"id": 7, "is_bot": False, "first_name": "u"},
                "text": "hi",
            },
        }
    )
    seen: dict[str, Any] = {}

    async def on_message(*_: Any) -> None: ...

    async def inner(event: Any, data: dict[str, Any]) -> None:
        async def leaf(_e: Any, _d: dict[str, Any]) -> None:
            seen.update(structlog.contextvars.get_contextvars())

        await HandlerLogContext()(leaf, event, data)

    data = {
        "event_from_user": SimpleNamespace(id=7),
        "event_chat": SimpleNamespace(id=9),
        "handler": SimpleNamespace(callback=on_message),
    }
    structlog.contextvars.bind_contextvars(stale="x")
    await UpdateLogContext()(inner, update, data)
    assert seen["update_id"] == 5
    assert (seen["user_id"], seen["chat_id"], seen["event_type"]) == (7, 9, "message")
    assert seen["handler"].endswith("on_message")
    assert "stale" not in seen
    assert structlog.contextvars.get_contextvars() == {}


async def test_kurigram_wrapper_binds_ids_and_handler() -> None:
    seen: dict[str, Any] = {}

    @log_context
    async def on_callback(_client: Any, _update: Any) -> str:
        seen.update(structlog.contextvars.get_contextvars())
        return "ok"

    query = SimpleNamespace(
        id=3, from_user=SimpleNamespace(id=7), message=SimpleNamespace(chat=SimpleNamespace(id=9))
    )
    assert await on_callback(object(), query) == "ok"
    assert (seen["update_id"], seen["user_id"], seen["chat_id"]) == (3, 7, 9)
    assert seen["handler"].endswith("on_callback")
    assert structlog.contextvars.get_contextvars() == {}


async def test_asgi_middleware_binds_request_id() -> None:
    seen: dict[str, Any] = {}
    sent: list[MutableMapping[str, Any]] = []

    async def app(_scope: Any, _receive: Any, send: Any) -> None:
        seen.update(structlog.contextvars.get_contextvars())
        await send({"type": "http.response.start", "status": 200, "headers": []})

    async def send(message: MutableMapping[str, Any]) -> None:
        sent.append(message)

    async def receive() -> dict[str, Any]:
        return {"type": "http.request"}

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/health",
        "headers": [(b"x-request-id", b"abc-1")],
    }
    await RequestLogContext(app)(scope, receive, send)
    assert (seen["request_id"], seen["method"], seen["path"]) == ("abc-1", "GET", "/health")
    assert (b"x-request-id", b"abc-1") in sent[0]["headers"]

    scope["headers"] = [(b"x-request-id", b"bad id; drop table")]
    await RequestLogContext(app)(scope, receive, send)
    assert seen["request_id"] != "bad id; drop table"
    assert len(seen["request_id"]) == 32


async def test_aiohttp_middleware_binds_request_id() -> None:
    from aiohttp import web
    from aiohttp.test_utils import make_mocked_request

    seen: dict[str, Any] = {}

    async def handler(_request: web.Request) -> web.Response:
        seen.update(structlog.contextvars.get_contextvars())
        return web.Response(text="ok")

    request = make_mocked_request("POST", "/webhook?x=1", headers={"X-Request-ID": "r-9"})
    response = await aiohttp_log_context(request, handler)
    assert (seen["request_id"], seen["method"], seen["path"]) == ("r-9", "POST", "/webhook")
    assert response.headers["X-Request-ID"] == "r-9"
    assert structlog.contextvars.get_contextvars() == {}


def test_wsgi_middleware_binds_request_id_and_echoes_it() -> None:
    seen: dict[str, Any] = {}
    sent: list[Any] = []

    def app(_environ: dict[str, Any], start_response: Any) -> list[bytes]:
        seen.update(structlog.contextvars.get_contextvars())
        start_response("200 OK", [("Content-Type", "text/plain")])
        return [b"ok"]

    def start_response(status: str, headers: list[tuple[str, str]], exc_info: Any = None) -> Any:
        sent.append((status, headers))
        return lambda _data: None

    environ = {"REQUEST_METHOD": "GET", "PATH_INFO": "/stats", "HTTP_X_REQUEST_ID": "dash-7"}
    assert WSGIRequestLogContext(app)(environ, start_response) == [b"ok"]
    assert (seen["request_id"], seen["method"], seen["path"]) == ("dash-7", "GET", "/stats")
    assert ("X-Request-ID", "dash-7") in sent[0][1]
    assert structlog.contextvars.get_contextvars() == {}

    environ["HTTP_X_REQUEST_ID"] = "<script>"
    WSGIRequestLogContext(app)(environ, start_response)
    assert len(seen["request_id"]) == 32


def test_raw_update_ids_for_message_and_callback() -> None:
    message = {
        "update_id": 11,
        "message": {"message_id": 1, "from": {"id": 7}, "chat": {"id": -100}, "text": "hi"},
    }
    assert update_ids(message) == {
        "update_id": 11,
        "event_type": "message",
        "user_id": 7,
        "chat_id": -100,
    }
    callback = {
        "update_id": 12,
        "callback_query": {"id": "q", "from": {"id": 8}, "message": {"chat": {"id": 9}}},
    }
    assert update_ids(callback) == {
        "update_id": 12,
        "event_type": "callback_query",
        "user_id": 8,
        "chat_id": 9,
    }
    assert update_ids({"update_id": True}) == {
        "update_id": None,
        "event_type": None,
        "user_id": None,
        "chat_id": None,
    }


def test_raw_update_context_binds_and_clears(buf: io.StringIO) -> None:
    update = {
        "update_id": 5,
        "message": {"from": {"id": 7, "username": "secret_name"}, "chat": {"id": 9}},
    }
    with update_log_context(update, handler="dacha.on_update"):
        structlog.get_logger("bot").info("handled")
    (line,) = lines(buf)
    assert (line["update_id"], line["user_id"], line["chat_id"], line["handler"]) == (
        5,
        7,
        9,
        "dacha.on_update",
    )
    assert "secret_name" not in buf.getvalue()
    assert structlog.contextvars.get_contextvars() == {}
