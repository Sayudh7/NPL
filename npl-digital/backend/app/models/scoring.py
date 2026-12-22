"""Ball-by-ball cricket scoring ledger models: innings, deliveries, extras, wickets, audit logs."""

from datetime import datetime
from typing import Any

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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Innings(Base):
    """Represents a single innings (including Super Overs) within a match."""

    __tablename__ = "innings"
    __table_args__ = (
        UniqueConstraint("match_id", "innings_number", name="uq_innings_match_number"),
        CheckConstraint("innings_number >= 1", name="positive_innings_number"),
        CheckConstraint("batting_team_id <> bowling_team_id", name="distinct_innings_teams"),
        CheckConstraint("max_legal_balls BETWEEN 6 AND 300", name="valid_max_legal_balls"),
        CheckConstraint("target_runs IS NULL OR target_runs > 0", name="positive_target_runs"),
        CheckConstraint(
            "status IN ('not_started', 'in_progress', 'completed', 'abandoned')",
            name="valid_innings_status",
        ),
        CheckConstraint(
            "completion_reason IS NULL OR completion_reason IN "
            "('all_out', 'overs_completed', 'target_chased', 'abandoned', 'forfeited')",
            name="valid_completion_reason",
        ),
        CheckConstraint("total_runs >= 0", name="non_neg_runs"),
        CheckConstraint("total_wickets BETWEEN 0 AND 10", name="valid_wickets_count"),
        CheckConstraint("legal_balls_bowled >= 0", name="non_neg_balls"),
        Index(
            "uq_single_live_innings",
            "match_id",
            unique=True,
            postgresql_where=text("status = 'in_progress'"),
        ),
        Index("idx_innings_match", "match_id"),
        Index("idx_innings_batting_team", "batting_team_id"),
    )

    innings_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    match_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("matches.match_id", ondelete="CASCADE"), nullable=False
    )
    innings_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    is_super_over: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    batting_team_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("teams.team_id", ondelete="RESTRICT"), nullable=False
    )
    bowling_team_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("teams.team_id", ondelete="RESTRICT"), nullable=False
    )
    max_legal_balls: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="120")
    target_runs: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    is_dls_revised: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    dls_par_score: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="not_started")
    completion_reason: Mapped[str | None] = mapped_column(String(25), nullable=True)
    total_runs: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    total_wickets: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    legal_balls_bowled: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default="0"
    )
    current_striker_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("players.player_id", ondelete="RESTRICT"), nullable=True
    )
    current_non_striker_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("players.player_id", ondelete="RESTRICT"), nullable=True
    )
    current_bowler_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("players.player_id", ondelete="RESTRICT"), nullable=True
    )
    state_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    match = relationship("Match", back_populates="innings_list")
    deliveries: Mapped[list["Delivery"]] = relationship(
        back_populates="innings", cascade="all, delete-orphan"
    )


class Delivery(Base):
    """Atomic ball-by-ball event ledger (Single Source of Truth for all cricket stats)."""

    __tablename__ = "deliveries"
    __table_args__ = (
        CheckConstraint("innings_sequence >= 1", name="positive_innings_seq"),
        CheckConstraint("event_type IN ('delivery', 'penalty')", name="valid_event_type"),
        CheckConstraint("over_number >= 1", name="positive_over_num"),
        CheckConstraint("ball_in_over >= 1", name="positive_ball_in_over"),
        CheckConstraint(
            "legal_ball_in_over IS NULL OR legal_ball_in_over BETWEEN 1 AND 6",
            name="valid_legal_ball_in_over",
        ),
        CheckConstraint("striker_id <> non_striker_id", name="distinct_batters"),
        CheckConstraint("batter_runs >= 0", name="non_neg_batter_runs"),
        CheckConstraint("extra_runs >= 0", name="non_neg_extra_runs"),
        CheckConstraint("total_runs = batter_runs + extra_runs", name="total_runs_sum"),
        CheckConstraint(
            "bowler_conceded_runs BETWEEN 0 AND total_runs",
            name="valid_bowler_conceded_runs",
        ),
        CheckConstraint(
            "(is_legal_delivery = TRUE AND legal_ball_in_over IS NOT NULL) "
            "OR (is_legal_delivery = FALSE AND legal_ball_in_over IS NULL)",
            name="consistent_legal_ball_flag",
        ),
        CheckConstraint(
            "NOT (is_boundary_four AND is_boundary_six)",
            name="exclusive_boundary_flags",
        ),
        Index(
            "uq_deliveries_active_seq",
            "innings_id",
            "innings_sequence",
            unique=True,
            postgresql_where=text("is_active = TRUE"),
        ),
        Index(
            "uq_deliveries_active_over_ball",
            "innings_id",
            "over_number",
            "ball_in_over",
            unique=True,
            postgresql_where=text("is_active = TRUE"),
        ),
        Index(
            "uq_deliveries_idempotency",
            "innings_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
        Index(
            "idx_deliveries_striker_active",
            "striker_id",
            postgresql_where=text("is_active = TRUE"),
        ),
        Index(
            "idx_deliveries_bowler_active",
            "bowler_id",
            postgresql_where=text("is_active = TRUE"),
        ),
    )

    delivery_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    innings_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("innings.innings_id", ondelete="CASCADE"), nullable=False
    )
    innings_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(15), nullable=False, server_default="delivery")
    over_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    ball_in_over: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    legal_ball_in_over: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    striker_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("players.player_id", ondelete="RESTRICT"), nullable=False
    )
    non_striker_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("players.player_id", ondelete="RESTRICT"), nullable=False
    )
    bowler_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("players.player_id", ondelete="RESTRICT"), nullable=False
    )
    batter_runs: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    extra_runs: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    total_runs: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    bowler_conceded_runs: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default="0"
    )
    is_legal_delivery: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    counts_as_ball_faced: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true"
    )
    is_boundary_four: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    is_boundary_six: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    commentary: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    recorded_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    voided_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    void_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    innings: Mapped["Innings"] = relationship(back_populates="deliveries")
    extras: Mapped[list["DeliveryExtra"]] = relationship(
        back_populates="delivery", cascade="all, delete-orphan"
    )
    wickets: Mapped[list["Wicket"]] = relationship(
        back_populates="delivery", cascade="all, delete-orphan"
    )


class DeliveryExtra(Base):
    """Normalized extras table supporting composite extras on a single delivery."""

    __tablename__ = "delivery_extras"
    __table_args__ = (
        UniqueConstraint("delivery_id", "extra_type", name="uq_delivery_extras_type"),
        CheckConstraint(
            "extra_type IN ('wide', 'no_ball', 'bye', 'leg_bye', 'penalty')",
            name="valid_extra_type",
        ),
        CheckConstraint("runs > 0", name="positive_extra_runs"),
        CheckConstraint(
            "(extra_type IN ('wide', 'no_ball') AND charged_to_bowler = TRUE) "
            "OR (extra_type IN ('bye', 'leg_bye', 'penalty') AND charged_to_bowler = FALSE)",
            name="consistent_bowler_extra_charge",
        ),
        Index("idx_delivery_extras_delivery", "delivery_id"),
    )

    delivery_extra_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )
    delivery_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("deliveries.delivery_id", ondelete="CASCADE"), nullable=False
    )
    extra_type: Mapped[str] = mapped_column(String(15), nullable=False)
    runs: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    charged_to_bowler: Mapped[bool] = mapped_column(Boolean, nullable=False)

    delivery: Mapped["Delivery"] = relationship(back_populates="extras")


class Wicket(Base):
    """Dismissal records linked to deliveries with MCC bowler-credit and team-wicket flags."""

    __tablename__ = "wickets"
    __table_args__ = (
        CheckConstraint(
            "dismissal_type IN ('bowled', 'caught', 'caught_and_bowled', 'lbw', 'run_out', "
            "'stumped', 'hit_wicket', 'retired_out', 'retired_hurt', 'obstructing_the_field', "
            "'hit_the_ball_twice', 'timed_out')",
            name="valid_dismissal_type",
        ),
        CheckConstraint(
            "wicket_number IS NULL OR wicket_number BETWEEN 1 AND 10",
            name="valid_wicket_number",
        ),
        CheckConstraint("team_score_at_fall >= 0", name="non_neg_score_at_fall"),
        CheckConstraint("legal_balls_at_fall >= 0", name="non_neg_balls_at_fall"),
        CheckConstraint(
            "NOT (dismissal_type = 'retired_hurt' "
            "AND (counts_as_team_wicket = TRUE OR credited_to_bowler = TRUE))",
            name="retired_hurt_rules",
        ),
        CheckConstraint(
            "NOT (dismissal_type IN ('run_out', 'retired_out', 'retired_hurt', "
            "'obstructing_the_field', 'hit_the_ball_twice', 'timed_out') "
            "AND credited_to_bowler = TRUE)",
            name="non_bowler_dismissal_rules",
        ),
        Index(
            "uq_active_wicket_num",
            "innings_id",
            "wicket_number",
            unique=True,
            postgresql_where=text("is_active = TRUE AND counts_as_team_wicket = TRUE"),
        ),
        Index(
            "idx_wickets_bowler_active",
            "bowler_id",
            postgresql_where=text("is_active = TRUE AND credited_to_bowler = TRUE"),
        ),
        Index(
            "idx_wickets_dismissed_active",
            "dismissed_player_id",
            postgresql_where=text("is_active = TRUE"),
        ),
    )

    wicket_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    delivery_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("deliveries.delivery_id", ondelete="CASCADE"), nullable=False
    )
    innings_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("innings.innings_id", ondelete="CASCADE"), nullable=False
    )
    wicket_number: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    dismissed_player_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("players.player_id", ondelete="RESTRICT"), nullable=False
    )
    dismissal_type: Mapped[str] = mapped_column(String(30), nullable=False)
    bowler_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("players.player_id", ondelete="RESTRICT"), nullable=True
    )
    fielder1_player_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("players.player_id", ondelete="RESTRICT"), nullable=True
    )
    fielder2_player_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("players.player_id", ondelete="RESTRICT"), nullable=True
    )
    credited_to_bowler: Mapped[bool] = mapped_column(Boolean, nullable=False)
    counts_as_team_wicket: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="true"
    )
    team_score_at_fall: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    legal_balls_at_fall: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")

    delivery: Mapped["Delivery"] = relationship(back_populates="wickets")


class DeliveryAuditLog(Base):
    """Immutable append-only audit log for delivery creations, corrections, and voids."""

    __tablename__ = "delivery_audit_logs"
    __table_args__ = (
        CheckConstraint("action IN ('create', 'correct', 'void')", name="valid_audit_action"),
        Index("idx_audit_innings_time", "innings_id", "performed_at"),
    )

    audit_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    delivery_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("deliveries.delivery_id", ondelete="CASCADE"), nullable=False
    )
    innings_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("innings.innings_id", ondelete="CASCADE"), nullable=False
    )
    action: Mapped[str] = mapped_column(String(15), nullable=False)
    previous_state: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    new_state: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    performed_by: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    performed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
