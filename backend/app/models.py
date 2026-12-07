from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import BigInteger, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base

def utcnow() -> datetime:
    """Naive UTC, used for every timestamp column."""
    return datetime.now(timezone.utc).replace(tzinfo=None)

CASCADE = {"ondelete": "CASCADE"}

class User(Base):  # optional; authentication is not enforced in the local MVP
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

class Scan(Base):
    __tablename__ = "scans"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scan_name: Mapped[str] = mapped_column(String(255))
    root_folder: Mapped[str] = mapped_column(String(2048))
    scan_status: Mapped[str] = mapped_column(String(20), default="pending")
    total_files: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_groups: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_files: Mapped[int] = mapped_column(Integer, default=0)  # extra copies (files beyond the first in each group)
    recoverable_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    total_bytes: Mapped[int] = mapped_column(BigInteger, default=0)  # size of ALL scanned files
    options_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    roots: Mapped[list["ScanRoot"]] = relationship(lazy="selectin", order_by="ScanRoot.position",
                                                   cascade="all, delete-orphan", passive_deletes=True)
    __table_args__ = (Index("ix_scans_status", "scan_status"), Index("ix_scans_created_at", "created_at"))

    @property
    def root_folders(self) -> list[str]:
        """All scanned folders; older scans (before multi-folder support) fall back to root_folder."""
        return [r.path for r in self.roots] or [self.root_folder]

class File(Base):  # only files that belong to a duplicate group are stored; contents are never stored
    __tablename__ = "files"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id", **CASCADE))
    filename: Mapped[str] = mapped_column(String(512))
    file_path: Mapped[str] = mapped_column(String(2048))
    extension: Mapped[str] = mapped_column(String(32), default="")
    file_size: Mapped[int] = mapped_column(BigInteger)
    sha256_hash: Mapped[str] = mapped_column(String(64))
    modified_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    __table_args__ = (UniqueConstraint("scan_id", "file_path", name="uq_files_scan_path"),
                      Index("ix_files_scan_id", "scan_id"), Index("ix_files_sha256", "sha256_hash"))

class DupGroup(Base):
    __tablename__ = "duplicate_groups"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id", **CASCADE))
    sha256_hash: Mapped[str] = mapped_column(String(64))
    file_size: Mapped[int] = mapped_column(BigInteger)
    duplicate_count: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    members: Mapped[list["DupGroupFile"]] = relationship(back_populates="group", cascade="all, delete-orphan",
                                                         passive_deletes=True, order_by="DupGroupFile.id")
    __table_args__ = (Index("ix_dg_scan_id", "scan_id"), Index("ix_dg_hash", "sha256_hash"))

class DupGroupFile(Base):
    __tablename__ = "duplicate_group_files"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("duplicate_groups.id", **CASCADE))
    file_id: Mapped[int] = mapped_column(ForeignKey("files.id", **CASCADE))
    suggested_keep: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    group: Mapped[DupGroup] = relationship(back_populates="members")
    file: Mapped[File] = relationship(lazy="joined")
    __table_args__ = (UniqueConstraint("group_id", "file_id", name="uq_dgf_group_file"), Index("ix_dgf_file_id", "file_id"))

class DeletionRecord(Base):
    __tablename__ = "deletion_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id", **CASCADE))
    file_path: Mapped[str] = mapped_column(String(2048))
    original_hash: Mapped[str] = mapped_column(String(64))
    file_size: Mapped[int] = mapped_column(BigInteger)
    deletion_status: Mapped[str] = mapped_column(String(32))  # moved_to_recycle_bin | failed
    moved_to_recycle_bin_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    __table_args__ = (Index("ix_del_scan_id", "scan_id"), Index("ix_del_created_at", "created_at"))

class ScanError(Base):
    __tablename__ = "scan_errors"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id", **CASCADE))
    file_path: Mapped[str] = mapped_column(String(2048))
    error_message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    __table_args__ = (Index("ix_err_scan_id", "scan_id"),)

class AppSetting(Base):
    __tablename__ = "application_settings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    setting_key: Mapped[str] = mapped_column(String(100), unique=True)
    setting_value: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class ScanRoot(Base):  # one row per folder in a scan; the set of roots is the deletion scope
    __tablename__ = "scan_roots"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id", **CASCADE))
    path: Mapped[str] = mapped_column(String(2048))
    position: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (Index("ix_scan_roots_scan_id", "scan_id"),)

class ScanExtensionStat(Base):  # per-extension totals over ALL scanned files (no per-file rows, no contents)
    __tablename__ = "scan_extension_stats"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id", **CASCADE))
    extension: Mapped[str] = mapped_column(String(32), default="")
    file_count: Mapped[int] = mapped_column(Integer, default=0)
    total_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    __table_args__ = (UniqueConstraint("scan_id", "extension", name="uq_ext_stats_scan_ext"),
                      Index("ix_ext_stats_scan_id", "scan_id"))

class SimilarityRun(Base):  # local TF-IDF / cosine analysis of the documents under a scan's folders
    __tablename__ = "similarity_runs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id", **CASCADE))
    threshold: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20), default="running")  # running | completed | cancelled | failed
    documents_found: Mapped[int] = mapped_column(Integer, default=0)
    documents_compared: Mapped[int] = mapped_column(Integer, default=0)
    documents_skipped: Mapped[int] = mapped_column(Integer, default=0)
    exact_duplicates_excluded: Mapped[int] = mapped_column(Integer, default=0)
    group_count: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    __table_args__ = (Index("ix_sim_runs_scan_id", "scan_id"),)

class SimilarityGroup(Base):
    __tablename__ = "similarity_groups"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("similarity_runs.id", **CASCADE))
    file_count: Mapped[int] = mapped_column(Integer)
    min_score: Mapped[float] = mapped_column(Float)
    avg_score: Mapped[float] = mapped_column(Float)
    files: Mapped[list["SimilarityGroupFile"]] = relationship(cascade="all, delete-orphan", passive_deletes=True,
                                                              order_by="SimilarityGroupFile.id", lazy="selectin")
    pairs: Mapped[list["SimilarityPair"]] = relationship(cascade="all, delete-orphan", passive_deletes=True,
                                                         order_by="SimilarityPair.score.desc()", lazy="selectin")
    __table_args__ = (Index("ix_sim_groups_run_id", "run_id"),)

class SimilarityGroupFile(Base):
    __tablename__ = "similarity_group_files"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("similarity_groups.id", **CASCADE))
    file_path: Mapped[str] = mapped_column(String(2048))
    filename: Mapped[str] = mapped_column(String(512))
    file_size: Mapped[int] = mapped_column(BigInteger)
    __table_args__ = (Index("ix_sim_gfiles_group_id", "group_id"),)

class SimilarityPair(Base):
    __tablename__ = "similarity_pairs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("similarity_groups.id", **CASCADE))
    file_a_id: Mapped[int] = mapped_column(ForeignKey("similarity_group_files.id", **CASCADE))
    file_b_id: Mapped[int] = mapped_column(ForeignKey("similarity_group_files.id", **CASCADE))
    score: Mapped[float] = mapped_column(Float)
    __table_args__ = (Index("ix_sim_pairs_group_id", "group_id"),)

class SimilaritySkipped(Base):  # documents that could not be compared, with a user-safe reason
    __tablename__ = "similarity_skipped"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("similarity_runs.id", **CASCADE))
    file_path: Mapped[str] = mapped_column(String(2048))
    reason: Mapped[str] = mapped_column(String(255))
    __table_args__ = (Index("ix_sim_skipped_run_id", "run_id"),)


class CleanupItem(Base):  # findings of one scan: large file | junk file | empty folder. Metadata only, never contents.
    __tablename__ = "cleanup_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id", **CASCADE))
    kind: Mapped[str] = mapped_column(String(20))  # large | junk | empty_folder
    path: Mapped[str] = mapped_column(String(2048))
    filename: Mapped[str] = mapped_column(String(512))
    size: Mapped[int] = mapped_column(BigInteger, default=0)
    mtime: Mapped[float] = mapped_column(Float, default=0.0)  # st_mtime at scan time, used to detect later changes
    reason: Mapped[str] = mapped_column(String(255), default="")
    __table_args__ = (UniqueConstraint("scan_id", "kind", "path", name="uq_cleanup_scan_kind_path"),
                      Index("ix_cleanup_scan_kind", "scan_id", "kind"))
