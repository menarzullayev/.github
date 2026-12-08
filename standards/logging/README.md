# Logging template (decisions 0008.75-0008.80)

Every Python bot and service logs through structlog: one JSON object per line on stdout, the update or
request context on every line, secrets masked. The CI step `Logging smoke (0008.79)` of `ci-python.yml`
(v1.9+) runs the project's own setup and checks its real output.

## Files

| File | Copy when | Gives |
|---|---|---|
| `logging_setup.py` | always | `configure_logging()`: structlog + stdlib through one chain, JSON (or `LOG_FORMAT=console` locally), masking |
| `context_aiogram.py` | aiogram bot | `UpdateLogContext` (outer update middleware), `HandlerLogContext` (inner) |
| `context_kurigram.py` | Kurigram/Pyrogram userbot | `@log_context` handler decorator |
| `context_asgi.py` | FastAPI/Starlette service | `RequestLogContext` ASGI middleware |
| `context_aiohttp.py` | aiohttp service | `aiohttp_log_context` middleware |
| `context_wsgi.py` | Flask or another WSGI app (v1.10) | `WSGIRequestLogContext` (`app.wsgi_app = WSGIRequestLogContext(app.wsgi_app)`) |
| `context_update.py` | a bot that dispatches raw Bot API update dicts itself (v1.10) | `with update_log_context(update, handler=...)` |
| `tests/test_logging_template.py` | always (keep the tests of the files you copied) | JSON, keys, masking, context, middlewares |

## Adopting it in a project

1. Copy `logging_setup.py` to `src/<pkg>/infrastructure/observability/logging.py` (or the project's
   observability module) and the context module(s) the project needs next to it. Replace an existing
   setup instead of keeping two.
2. Call `configure_logging(settings.log_level)` once at the entry point, before anything logs.
3. Register the context: aiogram `dp.update.outer_middleware(UpdateLogContext())` and
   `dp.message.middleware(HandlerLogContext())` (plus the other routers' event types the bot uses);
   userbot handlers get `@log_context` under the `@app.on_...` decorator; HTTP apps add the middleware.
4. Declare the entry point for the CI smoke check in `pyproject.toml`:

   ```toml
   [tool.tg-standard]
   logging = "<pkg>.infrastructure.observability.logging:configure_logging"
   ```

   and set `logging-smoke-required: true` in the repo's CI caller.
5. Copy the tests, change their imports to the project package, keep the ones for the files you copied.
6. Production never sets `LOG_FORMAT`; `.env.example` may document `LOG_FORMAT=console` for local runs.

Rules: log numeric ids only (never username, phone or message text); pass secrets nowhere near a logger,
the masking is the safety net, not the plan. Masked keys contain one of: token, password, secret, api_key,
authorization, cookie, phone, init_data, session_string, dsn; Telegram bot-token-shaped substrings are
masked anywhere.
