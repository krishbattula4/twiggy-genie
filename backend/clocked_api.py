"""Browser-test API with a movable commerce clock. It refuses any non-disposable database.

The test runner alone sets SIMULATOR_CLOCK_FILE. The file holds whole seconds added to the
order simulator's clock. Authentication and rate limits keep real time.
"""

import os
from datetime import timedelta
from pathlib import Path

from app import commerce_api
from app.commerce import context
from app.main import app  # noqa: F401 - served by Uvicorn

if not os.environ["POSTGRES_DB"].startswith("twiggy_test_"):
    raise RuntimeError("The clocked API runs only on a disposable test database")

clock_file = Path(os.environ["SIMULATOR_CLOCK_FILE"])
real_utc = context.utc


def shifted():
    return real_utc() + timedelta(seconds=int(clock_file.read_text() or 0))


context.Context.__init__.__kwdefaults__["clock"] = shifted
context.transaction.__wrapped__.__kwdefaults__["clock"] = shifted
commerce_api.STREAM_POLL_SECONDS = 0.5
commerce_api.STREAM_MAX_SECONDS = float(os.environ.get("SIMULATOR_STREAM_SECONDS", 90))
