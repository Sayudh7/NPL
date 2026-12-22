"""Tournament management models: venues, teams, seasons, players, season_teams, team_squads."""

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Venue(Base):
    """Cricket grounds hosting NPL matches."""

    __tablename__ = "venues"
    __table_args__ = (
        UniqueConstraint("name", "city", name="uq_venues_name_city"),
        CheckConstraint("capacity IS NULL OR capacity > 0", name="positive_capacity"),
        Index("idx_venues_city", "city"),
    )

    venue_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    country: Mapped[str] = mapped_column(String(80), nullable=False, server_default="Nepal")
    capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pitch_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    timezone: Mapped[str] = mapped_column(
        String(64), nullable=False, server_default="Asia/Kathmandu"
    )


class Team(Base):
    """Master franchise record for participating NPL teams."""

    __tablename__ = "teams"
    __table_args__ = (
        CheckConstraint(
            "primary_color IS NULL OR primary_color ~ '^#[0-9A-Fa-f]{6}$'",
            name="valid_primary_hex",
        ),
        CheckConstraint(
            "secondary_color IS NULL OR secondary_color ~ '^#[0-9A-Fa-f]{6}$'",
            name="valid_secondary_hex",
        ),
    )

    team_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    short_name: Mapped[str] = mapped_column(String(10), nullable=False, unique=True)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    logo_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    primary_color: Mapped[str | None] = mapped_column(String(7), nullable=True)
    secondary_color: Mapped[str | None] = mapped_column(String(7), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    founded_year: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    season_entries: Mapped[list["SeasonTeam"]] = relationship(back_populates="team")


class Season(Base):
    """An individual Nepal Premier League season/edition."""

    __tablename__ = "seasons"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="valid_date_range"),
        CheckConstraint("default_overs BETWEEN 1 AND 50", name="valid_default_overs"),
        CheckConstraint(
            "status IN ('upcoming', 'ongoing', 'completed')",
            name="valid_season_status",
        ),
        Index("idx_seasons_year", "year"),
    )

    season_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    year: Mapped[int] = mapped_column(SmallInteger, nullable=False, unique=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    default_overs: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="20")
    points_for_win: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="2")
    points_for_tie: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="1")
    points_for_no_result: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default="1"
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="upcoming")
    champion_team_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("teams.team_id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    champion_team: Mapped["Team | None"] = relationship(foreign_keys=[champion_team_id])
    season_teams: Mapped[list["SeasonTeam"]] = relationship(back_populates="season")


class Player(Base):
    """Master player profile across all NPL seasons."""

    __tablename__ = "players"
    __table_args__ = (
        CheckConstraint(
            "playing_role IN ('batter', 'bowler', 'all_rounder', 'wicketkeeper_batter')",
            name="valid_playing_role",
        ),
        CheckConstraint(
            "batting_style IS NULL OR batting_style IN ('right_hand', 'left_hand')",
            name="valid_batting_style",
        ),
        Index("idx_players_full_name_lower", text("lower(full_name)")),
        Index("idx_players_nationality", "nationality"),
        Index("idx_players_role", "playing_role"),
    )

    player_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    short_name: Mapped[str | None] = mapped_column(String(60), nullable=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    nationality: Mapped[str] = mapped_column(String(80), nullable=False)
    playing_role: Mapped[str] = mapped_column(String(30), nullable=False)
    batting_style: Mapped[str | None] = mapped_column(String(20), nullable=True)
    bowling_style: Mapped[str | None] = mapped_column(String(40), nullable=True)
    photo_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    cricsheet_id: Mapped[str | None] = mapped_column(String(32), nullable=True, unique=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SeasonTeam(Base):
    """Per-season participation record for a team (captain, coach, seasonal display name)."""

    __tablename__ = "season_teams"
    __table_args__ = (
        UniqueConstraint("season_id", "team_id", name="uq_season_teams_season_team"),
        Index("idx_season_teams_season", "season_id"),
        Index("idx_season_teams_team", "team_id"),
    )

    season_team_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    season_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("seasons.season_id", ondelete="CASCADE"), nullable=False
    )
    team_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("teams.team_id", ondelete="RESTRICT"), nullable=False
    )
    season_display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    captain_player_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("players.player_id", ondelete="SET NULL"), nullable=True
    )
    head_coach: Mapped[str | None] = mapped_column(String(100), nullable=True)
    home_venue_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("venues.venue_id", ondelete="SET NULL"), nullable=True
    )

    season: Mapped["Season"] = relationship(back_populates="season_teams")
    team: Mapped["Team"] = relationship(back_populates="season_entries")
    captain: Mapped["Player | None"] = relationship(foreign_keys=[captain_player_id])
    squad_members: Mapped[list["TeamSquad"]] = relationship(back_populates="season_team")


class TeamSquad(Base):
    """Player registration in a specific team's squad for a specific season."""

    __tablename__ = "team_squads"
    __table_args__ = (
        UniqueConstraint("season_team_id", "player_id", name="uq_team_squads_st_player"),
        CheckConstraint(
            "jersey_number IS NULL OR jersey_number BETWEEN 0 AND 999",
            name="valid_jersey_number",
        ),
        CheckConstraint(
            "acquisition_type IN ('marquee', 'retained', 'auction', "
            "'overseas', 'replacement', 'draft')",
            name="valid_acquisition_type",
        ),
        CheckConstraint(
            "left_date IS NULL OR joined_date IS NULL OR left_date >= joined_date",
            name="valid_squad_dates",
        ),
        Index("idx_team_squads_player", "player_id"),
    )

    squad_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    season_team_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("season_teams.season_team_id", ondelete="CASCADE"), nullable=False
    )
    player_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("players.player_id", ondelete="RESTRICT"), nullable=False
    )
    jersey_number: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    acquisition_type: Mapped[str] = mapped_column(
        String(25), nullable=False, server_default="auction"
    )
    is_overseas: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    is_active_in_squad: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true"
    )
    joined_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    left_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    season_team: Mapped["SeasonTeam"] = relationship(back_populates="squad_members")
    player: Mapped["Player"] = relationship()
