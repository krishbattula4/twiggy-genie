import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL

ROOT = Path(__file__).resolve().parents[2]


def load_local():
    load_dotenv(ROOT / ".env", override=False, interpolate=False)


def signing_key() -> bytes:
    raw = os.getenv("JWT_SECRET", "")
    if not re.fullmatch(r"[a-fA-F0-9]{96}", raw) or len(set(raw.lower())) < 10:
        raise ValueError("Generate JWT_SECRET with secrets.token_hex(48)")
    return bytes.fromhex(raw)


@dataclass(frozen=True)
class DatabaseSettings:
    password: str = field(repr=False)
    user: str = "twiggy"
    database: str = "twiggy"
    host: str = "127.0.0.1"
    port: int = 5432

    @classmethod
    def from_env(cls):
        if not (password := os.getenv("POSTGRES_PASSWORD")):
            raise ValueError("Set POSTGRES_PASSWORD before using PostgreSQL")
        raw = os.getenv("POSTGRES_PORT", "5432")
        if not raw.isascii() or not raw.isdigit() or len(raw) > 5 or not 1 <= int(raw) <= 65535:
            raise ValueError("Invalid PostgreSQL port")
        if any(
            not os.getenv(name, "default").strip()
            for name in ("POSTGRES_HOST", "POSTGRES_USER", "POSTGRES_DB")
        ):
            raise ValueError("Invalid PostgreSQL settings")
        return cls(
            password=password,
            user=os.getenv("POSTGRES_USER", cls.user),
            database=os.getenv("POSTGRES_DB", cls.database),
            host=os.getenv("POSTGRES_HOST", cls.host),
            port=int(raw),
        )

    def url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
            database=self.database,
        )
