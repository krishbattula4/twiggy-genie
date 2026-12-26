"""Offline validator for P10 deployment configuration (stdlib only, zero network)."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_GITIGNORE_TOKENS = (
    "/data/",
    ".env",
    "/docs/dataset-analysis.json",
    "/docs/dataset-analysis.md",
    "/docs/dataset-security-findings.md",
    "/docs/evaluation-intent-matrix.md",
    ".cache/",
)
SECRET_ENV_KEYS = (
    "CF_API_TOKEN",
    "CF_ACCOUNT_ID",
    "CF_REVIEW_ACCOUNT_ID",
    "PROVIDER_LEDGER_ID",
    "POSTGRES_PASSWORD",
    "JWT_SECRET",
    "GEMINI_API_KEY",
    "POSTGRES_HOST",
    "POSTGRES_USER",
    "POSTGRES_DB",
    "MCP_ORIGIN",
)


def _check_render(errors: list[str], warnings: list[str]) -> None:
    path = ROOT / "render.yaml"
    if not path.exists():
        errors.append("Missing render.yaml")
        return
    text = path.read_text("utf-8")
    required_snippets = {
        "plan: free": "Render plan must be free (₹0 cost)",
        "autoDeploy: false": "Render autoDeploy must remain false until approved",
        "healthCheckPath: /api/health": "Render healthCheckPath must target /api/health",
        "rootDir: backend": "Render rootDir must be backend",
        "--require-hashes --only-binary=:all: -r requirements.lock": (
            "Render build must use hash-checked requirements.lock"
        ),
        "--workers 1": "Render start must use single worker (--workers 1)",
        "--no-proxy-headers": "Render start must keep --no-proxy-headers until proxy fix",
        "--no-access-log": "Render start must keep --no-access-log to avoid token leaks",
        "PGSSLMODE": "Render env must include PGSSLMODE=verify-full for Neon TLS",
    }
    for snippet, message in required_snippets.items():
        if snippet not in text:
            errors.append(f"render.yaml: {message}")
    if re.search(r"key:\s*AI_ENABLED\s*\n\s*value:\s*[\"']?true", text, re.IGNORECASE):
        errors.append("render.yaml: AI_ENABLED must default to false")
    for key, value in (
        ("AI_PROVIDER", "cloudflare"),
        ("CF_QUOTA_MODE", "production"),
        ("CF_FREE_ACCOUNT_REVIEWED", "false"),
    ):
        if not re.search(rf"key:\s*{key}\s*\n\s*value:\s*[\"']?{value}[\"']?\s*$", text, re.M):
            errors.append(f"render.yaml: expected {key}={value}")
    if re.search(r"key:\s*GEMINI_API_KEY\s*\n\s*value:\s*\S+", text):
        errors.append("render.yaml: GEMINI_API_KEY must never have a literal value")
    for key in SECRET_ENV_KEYS:
        if re.search(rf"key:\s*{key}\s*\n\s*value:\s*\S+", text):
            if key == "POSTGRES_PORT":
                continue
            errors.append(f"render.yaml: secret/env {key} must use sync: false, not literal value")
    if "value: verify-full" not in text:
        errors.append("render.yaml: PGSSLMODE must be set to verify-full")


def _check_vercel(errors: list[str], warnings: list[str]) -> None:
    path = ROOT / "vercel.json"
    if not path.exists():
        errors.append("Missing vercel.json")
        return
    try:
        data = json.loads(path.read_text("utf-8"))
    except json.JSONDecodeError as exc:
        errors.append(f"vercel.json: invalid JSON ({exc})")
        return
    rewrites = data.get("rewrites") or []
    api_idx = next((i for i, r in enumerate(rewrites) if r.get("source") == "/api/:path*"), None)
    if api_idx is None:
        errors.append("vercel.json: missing /api/:path* rewrite to Render backend")
    else:
        dest = str(rewrites[api_idx].get("destination", ""))
        if not dest.startswith("https://") or not dest.endswith("/api/:path*"):
            errors.append("vercel.json: /api/:path* destination must be HTTPS .../api/:path*")
        if "REPLACE_WITH_RENDER_SERVICE" in dest:
            warnings.append(
                "vercel.json: placeholder Render hostname must be replaced at approved deploy time"
            )
    if any("/mcp" in str(r.get("source", "")) for r in rewrites):
        errors.append("vercel.json: must NOT rewrite /mcp (clients call Render /mcp directly)")
    spa_idx = next(
        (i for i, r in enumerate(rewrites) if r.get("destination") == "/index.html"), None
    )
    if spa_idx is None:
        errors.append("vercel.json: missing SPA /index.html fallback rewrite")
    elif api_idx is not None and spa_idx < api_idx:
        errors.append("vercel.json: /api/:path* rewrite must appear before SPA fallback")
    header_rules = {
        h.get("source"): {item.get("key"): item.get("value") for item in h.get("headers") or []}
        for h in data.get("headers") or []
    }
    api_headers = header_rules.get("/api/(.*)", {})
    if api_headers.get("Cache-Control") != "no-store":
        errors.append("vercel.json: /api/(.*) must set Cache-Control: no-store")
    if api_headers.get("X-Accel-Buffering") != "no":
        warnings.append("vercel.json: /api/(.*) should keep X-Accel-Buffering: no for SSE")
    root_headers = header_rules.get("/(.*)", {})
    for key in ("X-Content-Type-Options", "Referrer-Policy", "X-Frame-Options"):
        if key not in root_headers:
            errors.append(f"vercel.json: /(.*) missing security header {key}")


def _check_python_version(errors: list[str]) -> None:
    pv = ROOT / ".python-version"
    ci = ROOT / ".github/workflows/ci.yml"
    if not pv.exists():
        errors.append("Missing .python-version")
        return
    version = pv.read_text("utf-8").strip()
    if version != "3.11.8":
        errors.append(f".python-version expected 3.11.8 to match wheel lock, got {version!r}")
    if ci.exists() and f'python-version: "{version}"' not in ci.read_text("utf-8"):
        errors.append(".python-version does not match .github/workflows/ci.yml")


def _check_env_template(errors: list[str]) -> None:
    path = ROOT / ".env.deploy.example"
    if not path.exists():
        errors.append("Missing .env.deploy.example")
        return
    for lineno, raw in enumerate(path.read_text("utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key, val = key.strip(), val.strip()
        if key.startswith("VITE_") and any(
            bad in key.upper() for bad in ("SECRET", "PASSWORD", "KEY", "TOKEN")
        ):
            errors.append(f".env.deploy.example:{lineno}: forbidden secret in VITE_ var {key}")
        if key in SECRET_ENV_KEYS and val:
            errors.append(f".env.deploy.example:{lineno}: {key} must be blank in template")
        if key == "AI_ENABLED" and val.lower() != "false":
            errors.append(f".env.deploy.example:{lineno}: AI_ENABLED must default to false")
        if key in {"GENIE_UNDERSTANDING", "GENIE_RECOVERY"} and val.lower() != "false":
            errors.append(f".env.deploy.example:{lineno}: {key} must default to false")
        if key == "CF_FREE_ACCOUNT_REVIEWED" and val.lower() != "false":
            errors.append(f".env.deploy.example:{lineno}: account review must default to false")


def _check_gitignore(errors: list[str]) -> None:
    path = ROOT / ".gitignore"
    if not path.exists():
        errors.append("Missing .gitignore")
        return
    lines = {line.strip() for line in path.read_text("utf-8").splitlines()}
    for token in REQUIRED_GITIGNORE_TOKENS:
        if token not in lines:
            errors.append(f".gitignore missing required exclusion: {token}")


def _check_app_contracts_readonly(errors: list[str], warnings: list[str]) -> None:
    main_py = (ROOT / "backend/app/main.py").read_text("utf-8")
    mcp_py = (ROOT / "backend/app/mcp_transport.py").read_text("utf-8")
    api_ts = (ROOT / "frontend/src/api.ts").read_text("utf-8")
    config_py = (ROOT / "backend/app/config.py").read_text("utf-8")
    if 'Route("/mcp", Endpoint())' not in main_py:
        errors.append("backend/app/main.py: expected exact /mcp route not found")
    if "allowed_hosts=[url.netloc]" not in mcp_py:
        errors.append("backend/app/mcp_transport.py: expected allowed_hosts check not found")
    if "Expected a same-origin API path" in api_ts:
        warnings.append(
            "Design: frontend/src/api.ts enforces same-origin API paths "
            "(Vercel rewrite required)"
        )
    if "DATABASE_URL" not in config_py:
        warnings.append(
            "Design: separated POSTGRES settings; use PGSSLMODE=verify-full (locked Certifi CA bundle)"
        )
    if "CORSMiddleware" not in main_py:
        warnings.append(
            "Design: no CORSMiddleware; browser API must use the same-origin rewrite"
        )


def _check_uptime_workflow(errors: list[str], warnings: list[str]) -> None:
    path = ROOT / ".github/workflows/uptime-smoke.yml"
    if not path.exists():
        errors.append("Missing .github/workflows/uptime-smoke.yml")
        return
    text = path.read_text("utf-8")
    required_snippets = {
        "workflow_dispatch:": "workflow must remain manual only",
        "inputs.approved == true": "workflow requires explicit boolean opt-in",
        "backend/remote_mcp_smoke.py": "uptime-smoke.yml must run backend/remote_mcp_smoke.py",
        "--require-hashes --only-binary=:all: -r backend/requirements.lock": (
            "uptime-smoke.yml must use hash-checked requirements.lock"
        ),
    }
    for snippet, message in required_snippets.items():
        if snippet not in text:
            errors.append(f"uptime-smoke.yml: {message}")
    if "schedule:" in text:
        errors.append("uptime-smoke.yml: scheduling must remain disabled")
    if "--full-order" in text:
        errors.append("uptime-smoke.yml: must be read-only (no --full-order write spam)")
    for forbidden in ("GEMINI_API_KEY", "POSTGRES_PASSWORD", "JWT_SECRET", "secrets."):
        if forbidden in text:
            errors.append(f"uptime-smoke.yml: must not reference {forbidden}")
    if '"connect_timeout": 5' in (ROOT / "backend/app/db.py").read_text("utf-8"):
        warnings.append(
            "App blocker: backend/app/db.py connect_timeout=5 may fail on Neon cold wake-up (>5s)"
        )


def main() -> int:
    errors: list[str] = []
    warnings: list[str] = []
    _check_render(errors, warnings)
    _check_vercel(errors, warnings)
    _check_python_version(errors)
    _check_env_template(errors)
    _check_gitignore(errors)
    _check_uptime_workflow(errors, warnings)
    _check_app_contracts_readonly(errors, warnings)
    report = {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
    }
    print(json.dumps(report, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
