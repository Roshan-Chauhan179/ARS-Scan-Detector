"""large files, junk files and empty folders found by a scan"""
import sqlalchemy as sa
from alembic import op

revision, down_revision = "0004", "0003"

def upgrade():
    op.create_table("cleanup_items", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("scan_id", sa.Integer, sa.ForeignKey("scans.id", ondelete="CASCADE"), nullable=False),
                    sa.Column("kind", sa.String(20), nullable=False), sa.Column("path", sa.String(2048), nullable=False),
                    sa.Column("filename", sa.String(512), nullable=False),
                    sa.Column("size", sa.BigInteger, nullable=False, server_default="0"),
                    sa.Column("mtime", sa.Float, nullable=False, server_default="0"),
                    sa.Column("reason", sa.String(255), nullable=False, server_default=""),
                    sa.UniqueConstraint("scan_id", "kind", "path", name="uq_cleanup_scan_kind_path"))
    op.create_index("ix_cleanup_scan_kind", "cleanup_items", ["scan_id", "kind"])

def downgrade():
    op.drop_index("ix_cleanup_scan_kind", table_name="cleanup_items")
    op.drop_table("cleanup_items")
