from alembic import context
from sqlalchemy import create_engine

from config.settings import get_settings
from subsidie_scraper.db.models import Base

url = context.config.get_main_option("sqlalchemy.url") or get_settings().db_url

if context.is_offline_mode():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url)
    with engine.connect() as conn:
        # batch-modus is nodig omdat SQLite nauwelijks ALTER TABLE ondersteunt
        context.configure(connection=conn, target_metadata=Base.metadata, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
