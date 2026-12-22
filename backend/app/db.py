import os

import certifi
from sqlalchemy import Engine, create_engine

from .config import DatabaseSettings


def build_engine(settings: DatabaseSettings) -> Engine:
    """Create once at startup and dispose on shutdown."""
    connect_args = {"connect_timeout": 15}
    if os.getenv("PGSSLMODE") == "verify-full":
        connect_args["sslrootcert"] = os.getenv("PGSSLROOTCERT") or certifi.where()
    return create_engine(
        settings.url(),
        pool_size=3,
        max_overflow=0,
        pool_timeout=5,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args=connect_args,
    )
