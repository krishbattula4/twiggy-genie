"""Remote (or local loopback dry-run) eval-token and Streamable HTTP MCP smoke test.

Never prints bearer tokens, headers, or secrets. Zero Gemini calls.
Refuses to contact any remote URL unless --target-origin https://... is explicitly passed
with --confirm-remote-writes, because every run creates temporary evaluation identities.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from time import monotonic
from urllib.parse import urlsplit

import httpx
import httpx2
from jsonschema import Draft202012Validator
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client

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


def _validate_target(origin: str, allow_loopback: bool) -> str:
    cleaned = origin.rstrip("/")
    parsed = urlsplit(cleaned)
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Credentials must not appear in target origin")
    if parsed.path or parsed.query or parsed.fragment:
        raise ValueError("Target origin must have no path, query, or fragment")
    if parsed.scheme == "https" and parsed.netloc:
        return cleaned
    if (
        allow_loopback
        and parsed.scheme == "http"
        and parsed.hostname in {"127.0.0.1", "localhost"}
        and parsed.port
    ):
        return cleaned
    raise ValueError(
        "Refusing target origin: use https://<host> (or http://127.0.0.1:<port> "
        "with --allow-loopback)"
    )


def _wait_for_ready(http: httpx.Client, timeout_seconds: int) -> dict[str, int]:
    """Wait through Render Free cold starts for /api/health and /api/ready."""
    deadline = monotonic() + timeout_seconds
    timings: dict[str, int] = {}
    for label, path in (("health_ms", "/api/health"), ("ready_ms", "/api/ready")):
        start = monotonic()
        last_error = "timeout"
        while monotonic() < deadline:
            try:
                resp = http.get(path)
                if resp.status_code == 200:
                    timings[label] = round((monotonic() - start) * 1000)
                    break
                last_error = f"HTTP {resp.status_code}"
            except httpx.HTTPError as exc:
                last_error = type(exc).__name__
            time.sleep(1.5)
        else:
            raise RuntimeError(f"Endpoint {path} did not become ready ({last_error})")
    return timings


async def _smoke_mode(
    origin: str,
    headers: dict[str, str],
    *,
    mode: str,
    full_order: bool,
    timeout_seconds: int,
) -> dict:
    start = monotonic()
    async with (
        httpx2.AsyncClient(
            headers=headers,
            trust_env=False,
            follow_redirects=False,
            timeout=timeout_seconds,
        ) as transport,
        Client(
            streamable_http_client(origin + "/mcp", http_client=transport),
            mode=mode,
            read_timeout_seconds=timeout_seconds,
        ) as client,
    ):
        listing = await client.list_tools()
        schemas = {tool.name: tool for tool in listing.tools}
        if len(listing.tools) != len(REQUIRED) or schemas.keys() != REQUIRED.keys():
            raise RuntimeError(f"Unexpected tool inventory: {sorted(schemas)}")
        for name, tool in schemas.items():
            if tool.input_schema.get("required", []) != REQUIRED[name]:
                raise RuntimeError(f"Unexpected required fields for {name}")
            if tool.input_schema.get("additionalProperties") is not False:
                raise RuntimeError(f"{name} must set additionalProperties=false")
            Draft202012Validator.check_schema(tool.input_schema)
            Draft202012Validator.check_schema(tool.output_schema)

        async def call(name: str, **args):
            result = await client.call_tool(name, args)
            if result.is_error or not result.content:
                raise RuntimeError(f"Tool {name} failed unexpectedly")
            data = result.structured_content
            Draft202012Validator(schemas[name].output_schema).validate(data)
            return data

        refusal = await client.call_tool("place_order", {})
        if not refusal.is_error or refusal.structured_content.get("error") != (
            "confirmation_missing"
        ):
            raise RuntimeError("place_order without confirmation did not fail closed")

        matches = (await call("search_restaurants"))["matches"]
        basket = await call("view_cart")
        order_status = None
        if full_order and not matches:
            raise RuntimeError("Full-order smoke requires eligible catalog matches")
        if full_order and matches:
            rid = matches[0]["restaurant"]["id"]
            menu = await call("get_menu", restaurant_id=rid)
            dish = menu["matches"][0]["dish"]
            basket = await call("add_to_cart", dish_id=dish["id"])
            quote = await call("preview_order")
            receipt = await call("place_order", confirmation_id=quote["confirmation_id"])
            tracked = await call("track_order", order_id=receipt["order_id"])
            cancelled = await call("cancel_order", order_id=receipt["order_id"])
            if tracked["status"] != "PLACED" or cancelled["status"] != "CANCELLED":
                raise RuntimeError("Unexpected simulated order lifecycle")
            order_status = {
                "tracked": tracked["status"],
                "cancelled": cancelled["status"],
            }

        return {
            "mode": mode,
            "protocol_version": client.protocol_version,
            "tool_count": len(schemas),
            "search_matches": len(matches),
            "cart_total_paise": basket["total_paise"],
            "missing_confirmation_rejected": True,
            "order_check": order_status,
            "elapsed_ms": round((monotonic() - start) * 1000),
        }


def run_smoke(
    origin: str,
    *,
    full_order: bool = False,
    cold_start_timeout: int = 75,
    request_timeout: int = 20,
    city: str = "Pune",
) -> dict:
    """Execute health, eval-token, MCP negotiation (auto + legacy), and logout cleanup."""
    results: list[dict] = []
    with httpx.Client(
        base_url=origin,
        trust_env=False,
        follow_redirects=False,
        timeout=request_timeout,
    ) as http:
        timings = _wait_for_ready(http, cold_start_timeout)
        profile = {"city": city, "diet": "veg", "allergens": ["peanut"], "budget": 500}
        for mode in ("auto", "legacy"):
            issued = http.post("/api/eval/token", json=profile)
            if issued.status_code != 200 or list(issued.json()) != ["token"]:
                raise RuntimeError(
                    f"Unexpected /api/eval/token response: HTTP {issued.status_code}"
                )
            headers = {"Authorization": "Bearer " + issued.json()["token"]}
            try:
                results.append(
                    asyncio.run(
                        _smoke_mode(
                            origin,
                            headers,
                            mode=mode,
                            full_order=full_order,
                            timeout_seconds=request_timeout,
                        )
                    )
                )
            finally:
                # Revoke the disposable evaluation token without printing it.
                http.post("/api/auth/logout", headers=headers).raise_for_status()
    return {
        "ok": True,
        "target_origin": origin,
        "timings": timings,
        "modes": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--target-origin",
        help="Public HTTPS origin (or loopback with --allow-loopback), no trailing slash.",
    )
    group.add_argument(
        "--local-dry-run",
        action="store_true",
        help="Run against a disposable local PostgreSQL synthetic server (zero external calls).",
    )
    parser.add_argument(
        "--allow-loopback",
        action="store_true",
        help="Permit http://127.0.0.1:<port> or http://localhost:<port> for local testing.",
    )
    parser.add_argument(
        "--full-order",
        action="store_true",
        help="Also exercise simulated add/preview/place/track/cancel flow.",
    )
    parser.add_argument(
        "--confirm-remote-writes",
        action="store_true",
        help="Required for a public origin: the run creates temporary evaluation identities.",
    )
    parser.add_argument("--cold-start-timeout", type=int, default=75)
    parser.add_argument("--request-timeout", type=int, default=20)
    parser.add_argument("--city", default="Pune")
    args = parser.parse_args(argv)

    if args.local_dry_run:
        from mcp_smoke import running

        with running(official=False) as http:
            origin = str(http.base_url).rstrip("/")
            report = run_smoke(
                origin,
                full_order=args.full_order,
                cold_start_timeout=15,
                request_timeout=15,
                city=args.city,
            )
            report["dry_run"] = True
    else:
        origin = _validate_target(args.target_origin, args.allow_loopback)
        if origin.startswith("https://") and not args.confirm_remote_writes:
            parser.error("a public origin also needs --confirm-remote-writes")
        report = run_smoke(
            origin,
            full_order=args.full_order,
            cold_start_timeout=args.cold_start_timeout,
            request_timeout=args.request_timeout,
            city=args.city,
        )
        report["dry_run"] = False

    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        # Transport exception text may contain URLs or authorization metadata.
        print(json.dumps({"ok": False, "error_type": type(exc).__name__}))
        sys.exit(1)
