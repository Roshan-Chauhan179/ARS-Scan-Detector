"""multi-folder scans and per-extension statistics"""
import sqlalchemy as sa
from alembic import op

revision, down_revision = "0002", "0001"
FK = lambda col, tgt: sa.Column(col, sa.Integer, sa.ForeignKey(tgt, ondelete="CASCADE"), nullable=False)

def upgrade():
    with op.batch_alter_table("scans") as b:
        b.add_column(sa.Column("total_bytes", sa.BigInteger, nullable=False, server_default="0"))
    op.create_table("scan_roots", sa.Column("id", sa.Integer, primary_key=True), FK("scan_id", "scans.id"),
                    sa.Column("path", sa.String(2048), nullable=False), sa.Column("position", sa.Integer, nullable=False))
    op.create_index("ix_scan_roots_scan_id", "scan_roots", ["scan_id"])
    op.create_table("scan_extension_stats", sa.Column("id", sa.Integer, primary_key=True), FK("scan_id", "scans.id"),
                    sa.Column("extension", sa.String(32), nullable=False), sa.Column("file_count", sa.Integer, nullable=False),
                    sa.Column("total_bytes", sa.BigInteger, nullable=False),
                    sa.UniqueConstraint("scan_id", "extension", name="uq_ext_stats_scan_ext"))
    op.create_index("ix_ext_stats_scan_id", "scan_extension_stats", ["scan_id"])

def downgrade():
    op.drop_table("scan_extension_stats"); op.drop_table("scan_roots")
    with op.batch_alter_table("scans") as b:
        b.drop_column("total_bytes")
