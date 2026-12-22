"""Match management models: matches, officials, match_officials, match_scorers, match_players."""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Match(Base):
    """Core fixture, toss, status, result, and provenance record for each match."""

    __tablename__ = "matches"
    __table_args__ = (
        UniqueConstraint("season_id", "match_number", name="uq_matches_season_number"),
        UniqueConstraint("data_source_id", "external_match_id", name="uq_matches_source_external"),
        CheckConstraint("team1_id <> team2_id", name="distinct_teams"),
        CheckConstraint("scheduled_overs BETWEEN 1 AND 50", name="valid_scheduled_overs"),
        CheckConstraint(
            "stage IN ('league', 'qualifier_1', 'eliminator', 'qualifier_2', 'final', 'warm_up')",
            name="valid_stage",
        ),
        CheckConstraint(
            "status IN ('scheduled', 'toss', 'live', 'innings_break', "
            "'completed', 'no_result', 'abandoned')",
            name="valid_match_status",
        ),
        CheckConstraint(
            "toss_winner_team_id IS NULL OR toss_winner_team_id IN (team1_id, team2_id)",
            name="toss_winner_is_participant",
        ),
        CheckConstraint(
            "toss_decision IS NULL OR toss_decision IN ('bat', 'bowl')",
            name="valid_toss_decision",
        ),
        CheckConstraint(
            "winner_team_id IS NULL OR winner_team_id IN (team1_id, team2_id)",
            name="winner_is_participant",
        ),
        CheckConstraint(
            "result_type IS NULL OR result_type IN "
            "('normal', 'dls', 'super_over', 'tie', 'no_result', 'abandoned')",
            name="valid_result_type",
        ),
        CheckConstraint(
            "win_margin_runs IS NULL OR win_margin_runs > 0",
            name="positive_margin_runs",
        ),
        CheckConstraint(
            "win_margin_wickets IS NULL OR win_margin_wickets BETWEEN 1 AND 10",
            name="valid_margin_wickets",
        ),
        CheckConstraint(
            "NOT (win_margin_runs IS NOT NULL AND win_margin_wickets IS NOT NULL)",
            name="exclusive_win_margin",
        ),
        CheckConstraint(
            "provenance_status IN ('verified', 'provisional', 'unverified')",
            name="valid_provenance_status",
        ),
        Index("idx_matches_season_status", "season_id", "status"),
        Index("idx_matches_scheduled", "scheduled_start_utc"),
        Index("idx_matches_teams", "team1_id", "team2_id"),
    )

    match_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    season_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("seasons.season_id", ondelete="RESTRICT"), nullable=False
    )
    match_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    stage: Mapped[str] = mapped_column(String(20), nullable=False, server_default="league")
    venue_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("venues.venue_id", ondelete="RESTRICT"), nullable=False
    )
    team1_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("teams.team_id", ondelete="RESTRICT"), nullable=False
    )
    team2_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("teams.team_id", ondelete="RESTRICT"), nullable=False
    )
    scheduled_start_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    scheduled_overs: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="20")
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="scheduled")
    toss_winner_team_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("teams.team_id", ondelete="RESTRICT"), nullable=True
    )
    toss_decision: Mapped[str | None] = mapped_column(String(10), nullable=True)
    result_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    winner_team_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("teams.team_id", ondelete="RESTRICT"), nullable=True
    )
    win_margin_runs: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    win_margin_wickets: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    player_of_match_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("players.player_id", ondelete="SET NULL"), nullable=True
    )
    result_summary: Mapped[str | None] = mapped_column(String(255), nullable=True)
    data_source_id: Mapped[int] = mapped_column(
        SmallInteger, ForeignKey("data_sources.data_source_id", ondelete="RESTRICT"), nullable=False
    )
    external_match_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    provenance_status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="verified"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    season = relationship("Season")
    venue = relationship("Venue")
    team1 = relationship("Team", foreign_keys=[team1_id])
    team2 = relationship("Team", foreign_keys=[team2_id])
    winner_team = relationship("Team", foreign_keys=[winner_team_id])
    innings_list = relationship(
        "Innings", back_populates="match", cascade="all, delete-orphan"
    )


class Official(Base):
    """Master directory of umpires and match referees."""

    __tablename__ = "officials"

    official_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    nationality: Mapped[str | None] = mapped_column(String(80), nullable=True)
    cricsheet_id: Mapped[str | None] = mapped_column(String(32), nullable=True, unique=True)


class MatchOfficial(Base):
    """Assigns umpires and referees to a match."""

    __tablename__ = "match_officials"
    __table_args__ = (
        UniqueConstraint("match_id", "official_id", "role", name="uq_match_officials_role"),
        CheckConstraint(
            "role IN ('on_field_umpire', 'third_umpire', 'match_referee', 'reserve_umpire')",
            name="valid_official_role",
        ),
    )

    match_official_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    match_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("matches.match_id", ondelete="CASCADE"), nullable=False
    )
    official_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("officials.official_id", ondelete="RESTRICT"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(30), nullable=False)


class MatchScorer(Base):
    """Authorizes specific scorer accounts to score specific matches."""

    __tablename__ = "match_scorers"
    __table_args__ = (
        UniqueConstraint("match_id", "user_id", name="uq_match_scorers_match_user"),
        Index("idx_match_scorers_user", "user_id"),
    )

    match_scorer_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    match_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("matches.match_id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False
    )
    assigned_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MatchPlayer(Base):
    """Playing XI and substitutes declared for a match."""

    __tablename__ = "match_players"
    __table_args__ = (
        UniqueConstraint("match_id", "player_id", name="uq_match_players_match_player"),
        CheckConstraint(
            "batting_position IS NULL OR batting_position BETWEEN 1 AND 12",
            name="valid_batting_position",
        ),
        Index("idx_match_players_match_team", "match_id", "team_id"),
        Index("idx_match_players_player", "player_id"),
    )

    match_player_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    match_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("matches.match_id", ondelete="CASCADE"), nullable=False
    )
    team_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("teams.team_id", ondelete="RESTRICT"), nullable=False
    )
    player_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("players.player_id", ondelete="RESTRICT"), nullable=False
    )
    is_playing_xi: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    is_captain: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    is_wicketkeeper: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    batting_position: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    is_substitute: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    replaced_player_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("players.player_id", ondelete="SET NULL"), nullable=True
    )
