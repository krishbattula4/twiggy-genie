"""Local evaluator-style smoke run against a disposable PostgreSQL database."""

import asyncio
import os
import secrets
import socket
import threading
import time
from contextlib import ExitStack, contextmanager
from unittest.mock import patch

import httpx
import httpx2
import uvicorn
from jsonschema import Draft202012Validator
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client

from app.db import build_engine
from app.main import app
from fixtures_catalog import synthetic
from seed import official_catalog, seed
from testing import disposable, migrate, runtime_role

REQUIRED = {
    "search_restaurants": [],
    "get_menu": ["restaurant_id"],
    "add_to_cart": ["dish_id"],
    "view_cart": [],
    "preview_order": [],
    "place_order": ["confirmation_id"],
    "track_order": ["order_id"],
    "cancel_order": ["order_id"],
}


@contextmanager
def running(official=False, restricted=False):
    """Restricted servers connect with production's runtime rights instead of the table owner's."""
    with disposable() as settings, socket.socket() as sock, ExitStack() as cleanup:
        engine = build_engine(settings)
        cleanup.callback(engine.dispose)
        migrate(engine)
        with engine.begin() as conn:
            if official:
                seed(conn, *official_catalog())
            else:
                synthetic(conn)
        login = cleanup.enter_context(runtime_role(engine)) if restricted else {}
        engine.dispose()

        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        with patch.dict(
            os.environ,
            POSTGRES_DB=settings.database,
            MCP_ORIGIN=origin,
            AI_ENABLED="false",
            JWT_SECRET=secrets.token_hex(48),
            **login,
        ):
            server = uvicorn.Server(
                uvicorn.Config(
                    app, access_log=False, log_level="warning", proxy_headers=False, lifespan="on"
                )
            )
            thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            thread.start()
            try:
                for _ in range(500):
                    if server.started or not thread.is_alive():
                        break
                    time.sleep(0.02)
                assert server.started
                with httpx.Client(base_url=origin, trust_env=False, timeout=15) as http:
                    yield http
                assert app.state.engine.pool.checkedout() == 0
            finally:
                server.should_exit = True
                thread.join(10)
                assert not thread.is_alive()


def issue(http, **changes):
    profile = dict(city="Pune", diet="veg", allergens=["peanut"], budget=500)
    response = http.post("/api/eval/token", json=profile | changes)
    assert response.status_code == 200 and list(response.json()) == ["token"]
    return {"Authorization": "Bearer " + response.json()["token"]}


async def workflow(http, *, mode="auto", cancel=False):
    headers = issue(http)
    async with (
        httpx2.AsyncClient(headers=headers, trust_env=False, timeout=15) as transport,
        Client(
            streamable_http_client(str(http.base_url.join("/mcp")), http_client=transport),
            mode=mode,
            read_timeout_seconds=15,
        ) as client,
    ):
        listing = await client.list_tools()
        assert len(listing.tools) == len(REQUIRED)
        schemas = {tool.name: tool for tool in listing.tools}
        assert schemas.keys() == REQUIRED.keys()
        for name, tool in schemas.items():
            assert tool.input_schema.get("required", []) == REQUIRED[name]
            assert tool.input_schema["additionalProperties"] is False
            assert tool.output_schema["type"] == "object"
            Draft202012Validator.check_schema(tool.input_schema)
            Draft202012Validator.check_schema(tool.output_schema)

        async def call(name, **args):
            result = await client.call_tool(name, args)
            assert not result.is_error and result.content[0].text
            data = result.structured_content
            Draft202012Validator(schemas[name].output_schema).validate(data)
            return data

        error = await client.call_tool("place_order", {})
        assert error.is_error and error.structured_content["error"] == "confirmation_missing"
        matches = (await call("search_restaurants"))["matches"]
        restaurant = matches[0]["restaurant"]["id"]
        menu = await call("get_menu", restaurant_id=restaurant)
        dish = menu["matches"][0]["dish"]
        assert dish["veg_type"] == "veg" and "peanut" not in dish["allergens"]
        basket = await call("add_to_cart", dish_id=dish["id"])
        assert basket == await call("view_cart")
        quote = await call("preview_order")
        assert quote["cart"] == basket and basket["total_paise"] <= 50000
        assert quote["approvals_required"] == 1 and quote["destination"]["source"] == "simulated"
        assert http.get("/api/orders", headers=headers).json() == []
        # The test host deliberately authorizes this one disposable simulated order.
        receipt = await call("place_order", confirmation_id=quote["confirmation_id"])
        order = dict(order_id=receipt["order_id"])
        assert receipt["simulated"] and receipt["cart"] == basket
        assert (await call("track_order", **order))["status"] == "PLACED"
        if cancel:
            assert (await call("cancel_order", **order))["status"] == "CANCELLED"
            assert (await call("track_order", **order))["status"] == "CANCELLED"
        print(
            "Verified eight tools and simulated workflow",
            client.protocol_version,
            "cancelled" if cancel else "tracked",
        )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--official", action="store_true", help="Use verified local files")
    with running(parser.parse_args().official) as http:
        asyncio.run(workflow(http))
        asyncio.run(workflow(http, mode="legacy", cancel=True))
