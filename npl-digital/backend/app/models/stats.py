"""Derived match statistics (system-maintained) and content announcements models."""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class PlayerMatchStatistic(Base):
    """System-recomputed per-match player summary derived strictly from active deliveries."""

    __tablename__ = "player_match_statistics"
    __table_args__ = (
        UniqueConstraint("match_id", "player_id", "is_super_over", name="uq_pms_match_player_so"),
        Index(
            "idx_pms_player_regular",
            "player_id",
            postgresql_where=text("is_super_over = FALSE"),
        ),
    )

    stat_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    match_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("matches.match_id", ondelete="CASCADE"), nullable=False
    )
    player_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("players.player_id", ondelete="RESTRICT"), nullable=False
    )
    team_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("teams.team_id", ondelete="RESTRICT"), nullable=False
    )
    is_super_over: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    runs_scored: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    balls_faced: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    fours: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    sixes: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    is_dismissed: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    balls_bowled: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    maidens: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    runs_conceded: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    wickets_taken: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    wides_bowled: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    noballs_bowled: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    catches: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    stumpings: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    run_outs: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    recomputed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TeamMatchStatistic(Base):
    """System-recomputed per-match team totals including ICC-compliant NRR metrics."""

    __tablename__ = "team_match_statistics"
    __table_args__ = (
        UniqueConstraint("match_id", "team_id", name="uq_tms_match_team"),
        Index("idx_tms_team", "team_id"),
    )

    team_stat_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    match_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("matches.match_id", ondelete="CASCADE"), nullable=False
    )
    team_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("teams.team_id", ondelete="RESTRICT"), nullable=False
    )
    runs_scored: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    wickets_lost: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    legal_balls_faced: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    is_all_out: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    nrr_runs_scored: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    nrr_balls_faced: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    nrr_runs_conceded: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    nrr_balls_bowled: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    fours: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    sixes: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    extras_conceded: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    recomputed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Announcement(Base):
    """Tournament news, official announcements, and match reports."""

    __tablename__ = "announcements"
    __table_args__ = (
        CheckConstraint(
            "category IN ('news', 'announcement', 'match_report', 'schedule_update')",
            name="valid_announcement_category",
        ),
        Index("idx_announcements_published", "is_published", "published_at"),
    )

    announcement_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    season_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("seasons.season_id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(220), nullable=False, unique=True)
    category: Mapped[str] = mapped_column(
        String(25), nullable=False, server_default="announcement"
    )
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    cover_image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    author_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
