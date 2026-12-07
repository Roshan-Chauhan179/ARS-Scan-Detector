import re
from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_EXT = re.compile(r"^\.?[A-Za-z0-9]{1,10}$")

def _check_exts(v):
    for e in v:
        if not _EXT.match(e):
            raise ValueError("invalid file extension")
    return [e.strip().lower() for e in v]

class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")

class ScanCreate(Strict):
    root_folder: Optional[str] = Field(default=None, min_length=1, max_length=2048)  # kept for compatibility
    root_folders: list[str] = Field(default_factory=list, max_length=100)
    files: list[str] = Field(default_factory=list, max_length=500)  # individually selected files (absolute paths)
    scan_name: Optional[str] = Field(default=None, max_length=255)
    recursive: bool = True
    extensions: list[str] = Field(default_factory=list, max_length=50)
    excluded_dirs: list[str] = Field(default_factory=list, max_length=100)
    large_file_mb: int = Field(default=100, ge=1, le=1_000_000)  # files at or above this size are listed as "large"
    _e = field_validator("extensions")(_check_exts)

    @field_validator("root_folders")
    @classmethod
    def _roots(cls, v):
        if any(not d or len(d) > 2048 for d in v):
            raise ValueError("invalid folder")
        return v

    @model_validator(mode="after")
    def _need_a_root(self):
        if not self.root_folder and not self.root_folders and not self.files:
            raise ValueError("select at least one folder or file to scan")
        return self

    @field_validator("files")
    @classmethod
    def _files(cls, v):
        if any(not f or len(f) > 2048 or "\x00" in f for f in v):
            raise ValueError("invalid file path")
        return v

    @field_validator("excluded_dirs")
    @classmethod
    def _dirs(cls, v):
        if any(len(d) > 2048 or "\x00" in d for d in v):
            raise ValueError("invalid excluded directory")
        return v

class ScanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int; scan_name: str; root_folder: str; root_folders: list[str] = []; scan_status: str
    total_bytes: int = 0
    total_files: int; duplicate_groups: int; duplicate_files: int; recoverable_bytes: int
    started_at: Optional[datetime]; completed_at: Optional[datetime]; created_at: datetime

class ScanList(BaseModel):
    total: int; items: list[ScanOut]

class ScanErrorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    file_path: str; error_message: str; created_at: datetime

class CancelOut(BaseModel):
    scan_id: int; status: str

class GroupFileOut(BaseModel):
    file_id: int; filename: str; file_path: str; extension: str; file_size: int
    sha256_hash: str; modified_at: Optional[datetime]; suggested_keep: bool
    exists_on_disk: Optional[bool] = None

class GroupOut(BaseModel):
    id: int; scan_id: int; sha256_hash: str; file_size: int; duplicate_count: int
    recoverable_bytes: int; files: list[GroupFileOut]

class GroupList(BaseModel):
    scan_id: Optional[int]; total: int; items: list[GroupOut]

class DeletionRequest(Strict):
    scan_id: int = Field(ge=1)
    file_ids: list[int] = Field(min_length=1, max_length=1000)

    @field_validator("file_ids")
    @classmethod
    def _uniq(cls, v):
        if len(set(v)) != len(v) or any(i < 1 for i in v):
            raise ValueError("file_ids must be unique positive integers")
        return v

class DeletionConfirm(DeletionRequest):
    confirm: bool  # required; must be exactly true

class PreviewFile(BaseModel):
    file_id: int; filename: str; file_path: str; file_size: int

class PreviewOut(BaseModel):
    scan_id: int; count: int; total_bytes: int; files: list[PreviewFile]

class ResultItem(BaseModel):
    file_id: int; file_path: str; success: bool; message: str

class ConfirmOut(BaseModel):
    scan_id: int; requested: int; succeeded: int; failed: int
    results: list[ResultItem]; scan: ScanOut

class DeletionRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int; scan_id: int; file_path: str; original_hash: str; file_size: int
    deletion_status: str; moved_to_recycle_bin_at: Optional[datetime]
    error_message: Optional[str]; created_at: datetime

class DeletionHistory(BaseModel):
    total: int; items: list[DeletionRecordOut]

class SettingsOut(Strict):
    theme: Literal["light", "dark", "system"] = "system"
    default_recursive: bool = True
    default_extensions: list[str] = Field(default_factory=list, max_length=50)
    excluded_dirs: list[str] = Field(default_factory=list, max_length=100)
    _e = field_validator("default_extensions")(_check_exts)

class SettingsUpdate(Strict):
    theme: Optional[Literal["light", "dark", "system"]] = None
    default_recursive: Optional[bool] = None
    default_extensions: Optional[list[str]] = Field(default=None, max_length=50)
    excluded_dirs: Optional[list[str]] = Field(default=None, max_length=100)

    @field_validator("default_extensions")
    @classmethod
    def _e2(cls, v):
        return None if v is None else _check_exts(v)


# ---- similarity ----
class SimilarityCreate(Strict):
    scan_id: int = Field(ge=1)
    threshold: float = Field(default=0.8, ge=0.5, le=1.0)

class SimilarityRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int; scan_id: int; threshold: float; status: str
    documents_found: int; documents_compared: int; documents_skipped: int
    exact_duplicates_excluded: int; group_count: int
    error_message: Optional[str]; started_at: datetime; completed_at: Optional[datetime]
    progress: Optional[dict] = None   # live while running

class SimilarityRunList(BaseModel):
    total: int; items: list[SimilarityRunOut]

class SimilarityFileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int; file_path: str; filename: str; file_size: int

class SimilarityPairOut(BaseModel):
    file_a_id: int; file_b_id: int; score: float   # 0..1; the UI shows it as a percentage

class SimilarityGroupOut(BaseModel):
    id: int; run_id: int; file_count: int; min_score: float; avg_score: float
    files: list[SimilarityFileOut]; pairs: list[SimilarityPairOut]

class SimilarityGroupList(BaseModel):
    run_id: int; total: int; items: list[SimilarityGroupOut]

class SkippedOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    file_path: str; reason: str

class ComparisonOut(BaseModel):
    score: float; shared_terms: list[str]; only_in_a: list[str]; only_in_b: list[str]
    excerpt_a: str; excerpt_b: str; file_a: SimilarityFileOut; file_b: SimilarityFileOut


# ---- cleanup (large files, junk files, empty folders) ----
class CleanupItemOut(BaseModel):
    id: int; kind: str; filename: str; path: str; size: int; reason: str; modified_at: Optional[datetime] = None

class CleanupList(BaseModel):
    scan_id: Optional[int]; kind: str; total: int; total_bytes: int; items: list[CleanupItemOut]

class CleanupKindSummary(BaseModel):
    count: int; bytes: int

class CleanupSummary(BaseModel):
    scan_id: Optional[int]; has_data: bool; large_threshold_bytes: int
    large: CleanupKindSummary; junk: CleanupKindSummary; empty_folder: CleanupKindSummary

class CleanupRequest(Strict):
    scan_id: int = Field(ge=1)
    item_ids: list[int] = Field(min_length=1, max_length=1000)

    @field_validator("item_ids")
    @classmethod
    def _uniq(cls, v):
        if len(set(v)) != len(v) or any(i < 1 for i in v):
            raise ValueError("item_ids must be unique positive integers")
        return v

class CleanupConfirm(CleanupRequest):
    confirm: bool

class CleanupPreviewItem(BaseModel):
    id: int; kind: str; path: str; size: int; will_move: bool; problem: Optional[str] = None

class CleanupPreview(BaseModel):
    scan_id: int; count: int; will_move: int; skipped: int; total_bytes: int; items: list[CleanupPreviewItem]

class CleanupResultItem(BaseModel):
    id: int; path: str; success: bool; message: str

class CleanupConfirmOut(BaseModel):
    scan_id: int; requested: int; succeeded: int; failed: int; results: list[CleanupResultItem]


class EmptyFolderResult(BaseModel):
    id: int; path: str; status: str; message: str   # status: ready | deleted | skipped | failed

class EmptyFolderPreview(BaseModel):
    scan_id: int; count: int; will_delete: int; skipped: int; failed: int; items: list[EmptyFolderResult]

class EmptyFolderDeleteOut(BaseModel):
    scan_id: int; processed: int; deleted: int; skipped: int; failed: int; results: list[EmptyFolderResult]
