import asyncio

import pytest

from app.config import ROOT
from mcp_smoke import running, workflow


@pytest.mark.parametrize("mode", ["auto", "legacy"])
def test_live_protocol(mode):
    with running() as http:
        asyncio.run(workflow(http, mode=mode, cancel=mode == "legacy"))


@pytest.mark.skipif(not (ROOT / "data").exists(), reason="Private catalog only")
def test_live_official():
    with running(official=True) as http:
        asyncio.run(workflow(http))
