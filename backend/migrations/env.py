import os
from alembic import context
from sqlalchemy import create_engine, pool
from app.config import Config
from app.database import Base
import app.models  # noqa: F401  (register tables)

url = os.getenv("SMARTSCAN_DB_URL") or Config().database_url
meta = Base.metadata
batch = url.startswith("sqlite")

if context.is_offline_mode():
    context.configure(url=url, target_metadata=meta, literal_binds=True, render_as_batch=batch)
    with context.begin_transaction():
        context.run_migrations()
else:
    with create_engine(url, poolclass=pool.NullPool).connect() as conn:
        context.configure(connection=conn, target_metadata=meta, render_as_batch=batch)
        with context.begin_transaction():
            context.run_migrations()
