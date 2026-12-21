"""Use the application connection settings or the disposable test connection."""

from contextlib import nullcontext

from alembic import context

from app.config import DatabaseSettings, load_local
from app.db import build_engine
from app.models import Base

load_local()
supplied = context.config.attributes.get("connection")
engine = None if supplied is not None else build_engine(DatabaseSettings.from_env())
try:
    with engine.connect() if engine is not None else nullcontext(supplied) as connection:
        context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
finally:
    if engine is not None:
        engine.dispose()
