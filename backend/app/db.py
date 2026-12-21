from sqlalchemy import Engine, create_engine

from .config import DatabaseSettings


def build_engine(settings: DatabaseSettings) -> Engine:
    """Create once at startup when persistence is enabled. Dispose on shutdown."""
    return create_engine(
        settings.url(),
        pool_size=3,
        max_overflow=0,
        pool_timeout=5,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 5},
    )
