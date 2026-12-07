"""persistent local file index for cross-folder duplicate detection (authorized folders + hashed files)"""
from alembic import op
from app.core import library

revision, down_revision = "0005", "0004"

def upgrade():
    for stmt in library.SCHEMA:  # single definition shared with the code and the tests
        op.execute(stmt)

def downgrade():
    for stmt in library.DROP:
        op.execute(stmt)
