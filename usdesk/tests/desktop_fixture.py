"""A separate local app for testing the window and process lifetime without running any workers."""
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import patch

from usdesk import server, ibkr, paper
from usdesk.autopilot import Engine
from usdesk.desktop_service import run
from usdesk.tests.fixtures import candles


@asynccontextmanager
async def idle(app):
    yield


async def fixture(scope,receive,send):
    if scope["type"]=="http":
        # Read-only, temporary ledgers, no startup hooks, no market or model connections.
        if scope["method"]!="GET":
            return await server.error("read-only",403)(scope,receive,send)
        scope={**scope,"headers":[(k,b"127.0.0.1:8778" if k==b"host" else v) for k,v in scope["headers"]]}
    await server.app(scope,receive,send)


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as d, (
        patch.object(server.app.router,"lifespan_context",idle)
    ), patch.object(server,"engine",Engine(Path(d)/"sim.json")), \
            patch.object(server.m,"LOCAL",candles(d,["AAPL"])), \
            patch.object(server,"LOCAL",Path(d)), \
            patch.object(server.research,"key",return_value=None), \
            patch.object(server,"watched",return_value=["AAPL"]), \
            patch.object(server.live_limits,"DB",Path(d)/"live.sqlite3"), \
            patch.object(ibkr.login,"path",Path(d)/"none"), \
            patch.object(paper,"FILE",Path(d)/"paper.ledger"):
        run(fixture,18778)
