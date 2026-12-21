import os
from dataclasses import dataclass, field

from sqlalchemy import URL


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
        port = int(os.getenv("POSTGRES_PORT", "5432"))
        if not 1 <= port <= 65535:
            raise ValueError("Invalid PostgreSQL port")
        return cls(
            password=password,
            user=os.getenv("POSTGRES_USER", cls.user),
            database=os.getenv("POSTGRES_DB", cls.database),
            host=os.getenv("POSTGRES_HOST", cls.host),
            port=port,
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
