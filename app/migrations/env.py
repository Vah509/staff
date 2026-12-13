from alembic import context
from sqlmodel import SQLModel

from app import models  # noqa: F401  (регистрирует таблицы)

connection = context.config.attributes["connection"]
context.configure(connection=connection, target_metadata=SQLModel.metadata, render_as_batch=True)
with context.begin_transaction():
    context.run_migrations()
