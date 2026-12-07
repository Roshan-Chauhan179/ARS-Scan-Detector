"""local document similarity results"""
import sqlalchemy as sa
from alembic import op

revision, down_revision = "0003", "0002"
ID = lambda: sa.Column("id", sa.Integer, primary_key=True)
FK = lambda col, tgt: sa.Column(col, sa.Integer, sa.ForeignKey(tgt, ondelete="CASCADE"), nullable=False)
INT = lambda n: sa.Column(n, sa.Integer, nullable=False, server_default="0")

def upgrade():
    op.create_table("similarity_runs", ID(), FK("scan_id", "scans.id"), sa.Column("threshold", sa.Float, nullable=False),
                    sa.Column("status", sa.String(20), nullable=False), INT("documents_found"), INT("documents_compared"),
                    INT("documents_skipped"), INT("exact_duplicates_excluded"), INT("group_count"),
                    sa.Column("error_message", sa.Text), sa.Column("started_at", sa.DateTime, nullable=False),
                    sa.Column("completed_at", sa.DateTime))
    op.create_index("ix_sim_runs_scan_id", "similarity_runs", ["scan_id"])
    op.create_table("similarity_groups", ID(), FK("run_id", "similarity_runs.id"),
                    sa.Column("file_count", sa.Integer, nullable=False), sa.Column("min_score", sa.Float, nullable=False),
                    sa.Column("avg_score", sa.Float, nullable=False))
    op.create_index("ix_sim_groups_run_id", "similarity_groups", ["run_id"])
    op.create_table("similarity_group_files", ID(), FK("group_id", "similarity_groups.id"),
                    sa.Column("file_path", sa.String(2048), nullable=False), sa.Column("filename", sa.String(512), nullable=False),
                    sa.Column("file_size", sa.BigInteger, nullable=False))
    op.create_index("ix_sim_gfiles_group_id", "similarity_group_files", ["group_id"])
    op.create_table("similarity_pairs", ID(), FK("group_id", "similarity_groups.id"),
                    FK("file_a_id", "similarity_group_files.id"), FK("file_b_id", "similarity_group_files.id"),
                    sa.Column("score", sa.Float, nullable=False))
    op.create_index("ix_sim_pairs_group_id", "similarity_pairs", ["group_id"])
    op.create_table("similarity_skipped", ID(), FK("run_id", "similarity_runs.id"),
                    sa.Column("file_path", sa.String(2048), nullable=False), sa.Column("reason", sa.String(255), nullable=False))
    op.create_index("ix_sim_skipped_run_id", "similarity_skipped", ["run_id"])

def downgrade():
    for t in ("similarity_skipped", "similarity_pairs", "similarity_group_files", "similarity_groups", "similarity_runs"):
        op.drop_table(t)
