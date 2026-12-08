# Resilience and test-tools template (decisions 0008.81-0008.85, 0008.88)

| File | Copy when | Gives |
|---|---|---|
| `retry.py` | the project calls Telegram, an AI provider, HTTP or a database | `@external_retry()`: bounded retries with backoff and jitter, Telegram flood waits honoured (0008.81) |
| `limiter.py` | the project broadcasts, notifies in bulk or calls a quota-bound API | `TelegramSendLimiter().slot(chat_id)`: 25 msg/s overall, 1/s per private chat, 20/min per group (0008.82) |
| `tests/test_resilience_template.py` | with the files above | retry and limiter tests, imports changed to the project package |

Replace hand-made retry loops (`while ... except ...: await asyncio.sleep(...)`, flood-wait handlers) with
`external_retry` when the repo's next PR touches them; keep behaviour tests green. Retry only idempotent calls
or calls whose duplicate is harmless (sending the same message twice is a user-visible bug: retry the send only
on errors raised before Telegram accepted it, which is what the transient list covers).

## Test rules (every Python project)

1. Dev dependencies (`[dependency-groups] dev`): `hypothesis`, `pytest-socket`, `time-machine` (required by
   `check_versions.py` from v1.10); `aioresponses` when the code uses aiohttp as a client, `respx` when it uses httpx.
2. `pyproject.toml`:

   ```toml
   [tool.pytest.ini_options]
   addopts = ["--allow-hosts=127.0.0.1,::1"]   # 0008.84: no real network in tests
   ```

   The database matrix and Redis run on 127.0.0.1 in CI. `_tools/db_matrix_local.sh` adds its container names
   through `PYTEST_ADDOPTS`. The block works where asyncio uses the selector loop (Linux: CI and the verify
   containers); the Windows proactor loop connects around it, so a Windows-only run does not prove it.
3. `tests/conftest.py`, hypothesis profile (0008.83):

   ```python
   import os
   from hypothesis import HealthCheck, settings

   settings.register_profile(
       "ci", max_examples=50, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow]
   )
   settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "ci"))
   ```

   Property tests are mandatory for parsers, input validation, money and time arithmetic, and callback-data /
   deep-link encoding: at least one `@given` test per such function.
4. Time (0008.85): tests move the clock with `time_machine.travel(...)` (fixture `time_machine`) instead of
   `asyncio.sleep` / `time.sleep`; code reads time through `datetime.now(UTC)` or an injected clock.
5. HTTP mocks (0008.84): `aioresponses()` for aiohttp clients, `respx.mock` for httpx clients; never a real URL.
