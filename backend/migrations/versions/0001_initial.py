"""initial schema"""
import sqlalchemy as sa
from alembic import op

revision, down_revision = "0001", None
ID = lambda: sa.Column("id", sa.Integer, primary_key=True)
TS = lambda n: sa.Column(n, sa.DateTime, nullable=False)
FK = lambda col, tgt: sa.Column(col, sa.Integer, sa.ForeignKey(tgt, ondelete="CASCADE"), nullable=False)

def upgrade():
    op.create_table("users", ID(), sa.Column("email", sa.String(320), nullable=False, unique=True),
                    sa.Column("password_hash", sa.String(255), nullable=False), TS("created_at"), TS("updated_at"))
    op.create_table("scans", ID(), sa.Column("scan_name", sa.String(255), nullable=False),
                    sa.Column("root_folder", sa.String(2048), nullable=False), sa.Column("scan_status", sa.String(20), nullable=False),
                    sa.Column("total_files", sa.Integer, nullable=False), sa.Column("duplicate_groups", sa.Integer, nullable=False),
                    sa.Column("duplicate_files", sa.Integer, nullable=False), sa.Column("recoverable_bytes", sa.BigInteger, nullable=False),
                    sa.Column("options_json", sa.Text), sa.Column("started_at", sa.DateTime), sa.Column("completed_at", sa.DateTime),
                    TS("created_at"))
    op.create_index("ix_scans_status", "scans", ["scan_status"]); op.create_index("ix_scans_created_at", "scans", ["created_at"])
    op.create_table("files", ID(), FK("scan_id", "scans.id"), sa.Column("filename", sa.String(512), nullable=False),
                    sa.Column("file_path", sa.String(2048), nullable=False), sa.Column("extension", sa.String(32), nullable=False),
                    sa.Column("file_size", sa.BigInteger, nullable=False), sa.Column("sha256_hash", sa.String(64), nullable=False),
                    sa.Column("modified_at", sa.DateTime), TS("created_at"),
                    sa.UniqueConstraint("scan_id", "file_path", name="uq_files_scan_path"))
    op.create_index("ix_files_scan_id", "files", ["scan_id"]); op.create_index("ix_files_sha256", "files", ["sha256_hash"])
    op.create_table("duplicate_groups", ID(), FK("scan_id", "scans.id"), sa.Column("sha256_hash", sa.String(64), nullable=False),
                    sa.Column("file_size", sa.BigInteger, nullable=False), sa.Column("duplicate_count", sa.Integer, nullable=False),
                    TS("created_at"))
    op.create_index("ix_dg_scan_id", "duplicate_groups", ["scan_id"]); op.create_index("ix_dg_hash", "duplicate_groups", ["sha256_hash"])
    op.create_table("duplicate_group_files", ID(), FK("group_id", "duplicate_groups.id"), FK("file_id", "files.id"),
                    sa.Column("suggested_keep", sa.Boolean, nullable=False), TS("created_at"),
                    sa.UniqueConstraint("group_id", "file_id", name="uq_dgf_group_file"))
    op.create_index("ix_dgf_file_id", "duplicate_group_files", ["file_id"])
    op.create_table("deletion_records", ID(), FK("scan_id", "scans.id"), sa.Column("file_path", sa.String(2048), nullable=False),
                    sa.Column("original_hash", sa.String(64), nullable=False), sa.Column("file_size", sa.BigInteger, nullable=False),
                    sa.Column("deletion_status", sa.String(32), nullable=False), sa.Column("moved_to_recycle_bin_at", sa.DateTime),
                    sa.Column("error_message", sa.Text), TS("created_at"))
    op.create_index("ix_del_scan_id", "deletion_records", ["scan_id"]); op.create_index("ix_del_created_at", "deletion_records", ["created_at"])
    op.create_table("scan_errors", ID(), FK("scan_id", "scans.id"), sa.Column("file_path", sa.String(2048), nullable=False),
                    sa.Column("error_message", sa.Text, nullable=False), TS("created_at"))
    op.create_index("ix_err_scan_id", "scan_errors", ["scan_id"])
    op.create_table("application_settings", ID(), sa.Column("setting_key", sa.String(100), nullable=False, unique=True),
                    sa.Column("setting_value", sa.Text, nullable=False), TS("updated_at"))

def downgrade():
    for t in ("application_settings", "scan_errors", "deletion_records", "duplicate_group_files", "duplicate_groups",
              "files", "scans", "users"):
        op.drop_table(t)
