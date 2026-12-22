"""Data provenance and historical ETL import tracking models."""

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class DataSource(Base):
    """Catalog of match data origins (live platform scoring, Cricsheet, Kaggle, etc.)."""

    __tablename__ = "data_sources"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('live_platform', 'cricsheet', 'kaggle', "
            "'huggingface', 'github', 'official_manual')",
            name="valid_source_type",
        ),
        CheckConstraint(
            "trust_level IN ('verified', 'provisional', 'unverified')",
            name="valid_trust_level",
        ),
    )

    data_source_id: Mapped[int] = mapped_column(
        SmallInteger, primary_key=True, autoincrement=True
    )
    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    trust_level: Mapped[str] = mapped_column(String(20), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    import_runs: Mapped[list["ImportRun"]] = relationship(back_populates="data_source")


class ImportRun(Base):
    """Audit log of every historical ETL pipeline execution."""

    __tablename__ = "import_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('running', 'completed', 'completed_with_errors', 'failed')",
            name="valid_import_status",
        ),
        CheckConstraint("records_processed >= 0", name="non_neg_processed"),
        CheckConstraint("records_imported >= 0", name="non_neg_imported"),
        CheckConstraint("records_skipped >= 0", name="non_neg_skipped"),
        CheckConstraint("error_count >= 0", name="non_neg_errors"),
        Index("idx_import_runs_source_started", "data_source_id", "started_at"),
    )

    import_run_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    data_source_id: Mapped[int] = mapped_column(
        SmallInteger,
        ForeignKey("data_sources.data_source_id", ondelete="RESTRICT"),
        nullable=False,
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(25), nullable=False)
    records_processed: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    records_imported: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    records_skipped: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    report_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    initiated_by: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.user_id", ondelete="SET NULL"),
        nullable=True,
    )

    data_source: Mapped["DataSource"] = relationship(back_populates="import_runs")
