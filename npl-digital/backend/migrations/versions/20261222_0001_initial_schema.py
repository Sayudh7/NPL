"""Initial normalized NPL Digital PostgreSQL schema (22 tables + v_fall_of_wickets view).

Revision ID: 20261222_0001
Revises:
Create Date: 2026-12-22 21:45:00+05:45
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20261222_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Roles & Users
    op.create_table(
        "roles",
        sa.Column("role_id", sa.SmallInteger(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=32), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.CheckConstraint("name IN ('admin', 'scorer')", name="ck_roles_valid_role_name"),
        sa.PrimaryKeyConstraint("role_id", name="pk_roles"),
        sa.UniqueConstraint("name", name="uq_roles_name"),
    )

    op.create_table(
        "users",
        sa.Column("user_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("role_id", sa.SmallInteger(), nullable=False),
        sa.Column("username", sa.String(length=50), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("char_length(username) >= 3", name="ck_users_username_min_length"),
        sa.ForeignKeyConstraint(
            ["role_id"], ["roles.role_id"], name="fk_users_role_id_roles", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("user_id", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.UniqueConstraint("username", name="uq_users_username"),
    )
    op.create_index("idx_users_role_id", "users", ["role_id"], unique=False)

    # 2. Data Provenance & ETL Runs
    op.create_table(
        "data_sources",
        sa.Column("data_source_id", sa.SmallInteger(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("source_type", sa.String(length=30), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("trust_level", sa.String(length=20), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "source_type IN ('live_platform', 'cricsheet', 'kaggle', "
            "'huggingface', 'github', 'official_manual')",
            name="ck_data_sources_valid_source_type",
        ),
        sa.CheckConstraint(
            "trust_level IN ('verified', 'provisional', 'unverified')",
            name="ck_data_sources_valid_trust_level",
        ),
        sa.PrimaryKeyConstraint("data_source_id", name="pk_data_sources"),
        sa.UniqueConstraint("code", name="uq_data_sources_code"),
    )

    op.create_table(
        "import_runs",
        sa.Column("import_run_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("data_source_id", sa.SmallInteger(), nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=25), nullable=False),
        sa.Column("records_processed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("records_imported", sa.Integer(), server_default="0", nullable=False),
        sa.Column("records_skipped", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("report_path", sa.Text(), nullable=True),
        sa.Column("initiated_by", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "status IN ('running', 'completed', 'completed_with_errors', 'failed')",
            name="ck_import_runs_valid_import_status",
        ),
        sa.CheckConstraint("records_processed >= 0", name="ck_import_runs_non_neg_processed"),
        sa.CheckConstraint("records_imported >= 0", name="ck_import_runs_non_neg_imported"),
        sa.CheckConstraint("records_skipped >= 0", name="ck_import_runs_non_neg_skipped"),
        sa.CheckConstraint("error_count >= 0", name="ck_import_runs_non_neg_errors"),
        sa.ForeignKeyConstraint(
            ["data_source_id"],
            ["data_sources.data_source_id"],
            name="fk_import_runs_data_source_id_data_sources",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["initiated_by"],
            ["users.user_id"],
            name="fk_import_runs_initiated_by_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("import_run_id", name="pk_import_runs"),
    )
    op.create_index(
        "idx_import_runs_source_started", "import_runs", ["data_source_id", "started_at"]
    )

    # 3. Venues, Teams, Seasons, Players, SeasonTeams, TeamSquads
    op.create_table(
        "venues",
        sa.Column("venue_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("country", sa.String(length=80), server_default="Nepal", nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=True),
        sa.Column("pitch_type", sa.String(length=50), nullable=True),
        sa.Column(
            "timezone", sa.String(length=64), server_default="Asia/Kathmandu", nullable=False
        ),
        sa.CheckConstraint("capacity IS NULL OR capacity > 0", name="ck_venues_positive_capacity"),
        sa.PrimaryKeyConstraint("venue_id", name="pk_venues"),
        sa.UniqueConstraint("name", "city", name="uq_venues_name_city"),
    )
    op.create_index("idx_venues_city", "venues", ["city"])

    op.create_table(
        "teams",
        sa.Column("team_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("short_name", sa.String(length=10), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("logo_url", sa.Text(), nullable=True),
        sa.Column("primary_color", sa.String(length=7), nullable=True),
        sa.Column("secondary_color", sa.String(length=7), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("founded_year", sa.SmallInteger(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "primary_color IS NULL OR primary_color ~ '^#[0-9A-Fa-f]{6}$'",
            name="ck_teams_valid_primary_hex",
        ),
        sa.CheckConstraint(
            "secondary_color IS NULL OR secondary_color ~ '^#[0-9A-Fa-f]{6}$'",
            name="ck_teams_valid_secondary_hex",
        ),
        sa.PrimaryKeyConstraint("team_id", name="pk_teams"),
        sa.UniqueConstraint("name", name="uq_teams_name"),
        sa.UniqueConstraint("short_name", name="uq_teams_short_name"),
    )

    op.create_table(
        "seasons",
        sa.Column("season_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("year", sa.SmallInteger(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("default_overs", sa.SmallInteger(), server_default="20", nullable=False),
        sa.Column("points_for_win", sa.SmallInteger(), server_default="2", nullable=False),
        sa.Column("points_for_tie", sa.SmallInteger(), server_default="1", nullable=False),
        sa.Column("points_for_no_result", sa.SmallInteger(), server_default="1", nullable=False),
        sa.Column("status", sa.String(length=20), server_default="upcoming", nullable=False),
        sa.Column("champion_team_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("end_date >= start_date", name="ck_seasons_valid_date_range"),
        sa.CheckConstraint(
            "default_overs BETWEEN 1 AND 50", name="ck_seasons_valid_default_overs"
        ),
        sa.CheckConstraint(
            "status IN ('upcoming', 'ongoing', 'completed')",
            name="ck_seasons_valid_season_status",
        ),
        sa.ForeignKeyConstraint(
            ["champion_team_id"],
            ["teams.team_id"],
            name="fk_seasons_champion_team_id_teams",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("season_id", name="pk_seasons"),
        sa.UniqueConstraint("name", name="uq_seasons_name"),
        sa.UniqueConstraint("year", name="uq_seasons_year"),
    )
    op.create_index("idx_seasons_year", "seasons", ["year"])

    op.create_table(
        "players",
        sa.Column("player_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("short_name", sa.String(length=60), nullable=True),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("nationality", sa.String(length=80), nullable=False),
        sa.Column("playing_role", sa.String(length=30), nullable=False),
        sa.Column("batting_style", sa.String(length=20), nullable=True),
        sa.Column("bowling_style", sa.String(length=40), nullable=True),
        sa.Column("photo_url", sa.Text(), nullable=True),
        sa.Column("cricsheet_id", sa.String(length=32), nullable=True),
        sa.Column("bio", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "playing_role IN ('batter', 'bowler', 'all_rounder', 'wicketkeeper_batter')",
            name="ck_players_valid_playing_role",
        ),
        sa.CheckConstraint(
            "batting_style IS NULL OR batting_style IN ('right_hand', 'left_hand')",
            name="ck_players_valid_batting_style",
        ),
        sa.PrimaryKeyConstraint("player_id", name="pk_players"),
        sa.UniqueConstraint("cricsheet_id", name="uq_players_cricsheet_id"),
    )
    op.create_index("idx_players_full_name_lower", "players", [sa.text("lower(full_name)")])
    op.create_index("idx_players_nationality", "players", ["nationality"])
    op.create_index("idx_players_role", "players", ["playing_role"])

    op.create_table(
        "season_teams",
        sa.Column("season_team_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("season_id", sa.Integer(), nullable=False),
        sa.Column("team_id", sa.Integer(), nullable=False),
        sa.Column("season_display_name", sa.String(length=100), nullable=False),
        sa.Column("captain_player_id", sa.Integer(), nullable=True),
        sa.Column("head_coach", sa.String(length=100), nullable=True),
        sa.Column("home_venue_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["captain_player_id"],
            ["players.player_id"],
            name="fk_season_teams_captain_player_id_players",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["home_venue_id"],
            ["venues.venue_id"],
            name="fk_season_teams_home_venue_id_venues",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["season_id"],
            ["seasons.season_id"],
            name="fk_season_teams_season_id_seasons",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["team_id"],
            ["teams.team_id"],
            name="fk_season_teams_team_id_teams",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("season_team_id", name="pk_season_teams"),
        sa.UniqueConstraint("season_id", "team_id", name="uq_season_teams_season_team"),
    )
    op.create_index("idx_season_teams_season", "season_teams", ["season_id"])
    op.create_index("idx_season_teams_team", "season_teams", ["team_id"])

    op.create_table(
        "team_squads",
        sa.Column("squad_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("season_team_id", sa.Integer(), nullable=False),
        sa.Column("player_id", sa.Integer(), nullable=False),
        sa.Column("jersey_number", sa.SmallInteger(), nullable=True),
        sa.Column(
            "acquisition_type", sa.String(length=25), server_default="auction", nullable=False
        ),
        sa.Column("is_overseas", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "is_active_in_squad", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column("joined_date", sa.Date(), nullable=True),
        sa.Column("left_date", sa.Date(), nullable=True),
        sa.CheckConstraint(
            "jersey_number IS NULL OR jersey_number BETWEEN 0 AND 999",
            name="ck_team_squads_valid_jersey_number",
        ),
        sa.CheckConstraint(
            "acquisition_type IN ('marquee', 'retained', 'auction', "
            "'overseas', 'replacement', 'draft')",
            name="ck_team_squads_valid_acquisition_type",
        ),
        sa.CheckConstraint(
            "left_date IS NULL OR joined_date IS NULL OR left_date >= joined_date",
            name="ck_team_squads_valid_squad_dates",
        ),
        sa.ForeignKeyConstraint(
            ["player_id"],
            ["players.player_id"],
            name="fk_team_squads_player_id_players",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["season_team_id"],
            ["season_teams.season_team_id"],
            name="fk_team_squads_season_team_id_season_teams",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("squad_id", name="pk_team_squads"),
        sa.UniqueConstraint("season_team_id", "player_id", name="uq_team_squads_st_player"),
    )
    op.create_index("idx_team_squads_player", "team_squads", ["player_id"])

    # 4. Matches, Officials, Scorers, Playing XI
    op.create_table(
        "matches",
        sa.Column("match_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("season_id", sa.Integer(), nullable=False),
        sa.Column("match_number", sa.SmallInteger(), nullable=False),
        sa.Column("stage", sa.String(length=20), server_default="league", nullable=False),
        sa.Column("venue_id", sa.Integer(), nullable=False),
        sa.Column("team1_id", sa.Integer(), nullable=False),
        sa.Column("team2_id", sa.Integer(), nullable=False),
        sa.Column("scheduled_start_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("scheduled_overs", sa.SmallInteger(), server_default="20", nullable=False),
        sa.Column("status", sa.String(length=20), server_default="scheduled", nullable=False),
        sa.Column("toss_winner_team_id", sa.Integer(), nullable=True),
        sa.Column("toss_decision", sa.String(length=10), nullable=True),
        sa.Column("result_type", sa.String(length=20), nullable=True),
        sa.Column("winner_team_id", sa.Integer(), nullable=True),
        sa.Column("win_margin_runs", sa.SmallInteger(), nullable=True),
        sa.Column("win_margin_wickets", sa.SmallInteger(), nullable=True),
        sa.Column("player_of_match_id", sa.Integer(), nullable=True),
        sa.Column("result_summary", sa.String(length=255), nullable=True),
        sa.Column("data_source_id", sa.SmallInteger(), nullable=False),
        sa.Column("external_match_id", sa.String(length=100), nullable=True),
        sa.Column(
            "provenance_status", sa.String(length=20), server_default="verified", nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("team1_id <> team2_id", name="ck_matches_distinct_teams"),
        sa.CheckConstraint(
            "scheduled_overs BETWEEN 1 AND 50", name="ck_matches_valid_scheduled_overs"
        ),
        sa.CheckConstraint(
            "stage IN ('league', 'qualifier_1', 'eliminator', 'qualifier_2', 'final', 'warm_up')",
            name="ck_matches_valid_stage",
        ),
        sa.CheckConstraint(
            "status IN ('scheduled', 'toss', 'live', 'innings_break', "
            "'completed', 'no_result', 'abandoned')",
            name="ck_matches_valid_match_status",
        ),
        sa.CheckConstraint(
            "toss_winner_team_id IS NULL OR toss_winner_team_id IN (team1_id, team2_id)",
            name="ck_matches_toss_winner_is_participant",
        ),
        sa.CheckConstraint(
            "toss_decision IS NULL OR toss_decision IN ('bat', 'bowl')",
            name="ck_matches_valid_toss_decision",
        ),
        sa.CheckConstraint(
            "winner_team_id IS NULL OR winner_team_id IN (team1_id, team2_id)",
            name="ck_matches_winner_is_participant",
        ),
        sa.CheckConstraint(
            "result_type IS NULL OR result_type IN "
            "('normal', 'dls', 'super_over', 'tie', 'no_result', 'abandoned')",
            name="ck_matches_valid_result_type",
        ),
        sa.CheckConstraint(
            "win_margin_runs IS NULL OR win_margin_runs > 0",
            name="ck_matches_positive_margin_runs",
        ),
        sa.CheckConstraint(
            "win_margin_wickets IS NULL OR win_margin_wickets BETWEEN 1 AND 10",
            name="ck_matches_valid_margin_wickets",
        ),
        sa.CheckConstraint(
            "NOT (win_margin_runs IS NOT NULL AND win_margin_wickets IS NOT NULL)",
            name="ck_matches_exclusive_win_margin",
        ),
        sa.CheckConstraint(
            "provenance_status IN ('verified', 'provisional', 'unverified')",
            name="ck_matches_valid_provenance_status",
        ),
        sa.ForeignKeyConstraint(
            ["data_source_id"],
            ["data_sources.data_source_id"],
            name="fk_matches_data_source_id_data_sources",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["player_of_match_id"],
            ["players.player_id"],
            name="fk_matches_player_of_match_id_players",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["season_id"],
            ["seasons.season_id"],
            name="fk_matches_season_id_seasons",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["team1_id"], ["teams.team_id"], name="fk_matches_team1_id_teams", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["team2_id"], ["teams.team_id"], name="fk_matches_team2_id_teams", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["toss_winner_team_id"],
            ["teams.team_id"],
            name="fk_matches_toss_winner_team_id_teams",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["venue_id"],
            ["venues.venue_id"],
            name="fk_matches_venue_id_venues",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["winner_team_id"],
            ["teams.team_id"],
            name="fk_matches_winner_team_id_teams",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("match_id", name="pk_matches"),
        sa.UniqueConstraint("season_id", "match_number", name="uq_matches_season_number"),
        sa.UniqueConstraint(
            "data_source_id", "external_match_id", name="uq_matches_source_external"
        ),
    )
    op.create_index("idx_matches_season_status", "matches", ["season_id", "status"])
    op.create_index("idx_matches_scheduled", "matches", ["scheduled_start_utc"])
    op.create_index("idx_matches_teams", "matches", ["team1_id", "team2_id"])

    op.create_table(
        "officials",
        sa.Column("official_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("nationality", sa.String(length=80), nullable=True),
        sa.Column("cricsheet_id", sa.String(length=32), nullable=True),
        sa.PrimaryKeyConstraint("official_id", name="pk_officials"),
        sa.UniqueConstraint("cricsheet_id", name="uq_officials_cricsheet_id"),
    )

    op.create_table(
        "match_officials",
        sa.Column("match_official_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("match_id", sa.Integer(), nullable=False),
        sa.Column("official_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=30), nullable=False),
        sa.CheckConstraint(
            "role IN ('on_field_umpire', 'third_umpire', 'match_referee', 'reserve_umpire')",
            name="ck_match_officials_valid_official_role",
        ),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["matches.match_id"],
            name="fk_match_officials_match_id_matches",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["official_id"],
            ["officials.official_id"],
            name="fk_match_officials_official_id_officials",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("match_official_id", name="pk_match_officials"),
        sa.UniqueConstraint("match_id", "official_id", "role", name="uq_match_officials_role"),
    )

    op.create_table(
        "match_scorers",
        sa.Column("match_scorer_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("match_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("assigned_by", sa.Integer(), nullable=True),
        sa.Column(
            "assigned_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["assigned_by"],
            ["users.user_id"],
            name="fk_match_scorers_assigned_by_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["matches.match_id"],
            name="fk_match_scorers_match_id_matches",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.user_id"],
            name="fk_match_scorers_user_id_users",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("match_scorer_id", name="pk_match_scorers"),
        sa.UniqueConstraint("match_id", "user_id", name="uq_match_scorers_match_user"),
    )
    op.create_index("idx_match_scorers_user", "match_scorers", ["user_id"])

    op.create_table(
        "match_players",
        sa.Column("match_player_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("match_id", sa.Integer(), nullable=False),
        sa.Column("team_id", sa.Integer(), nullable=False),
        sa.Column("player_id", sa.Integer(), nullable=False),
        sa.Column("is_playing_xi", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("is_captain", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_wicketkeeper", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("batting_position", sa.SmallInteger(), nullable=True),
        sa.Column("is_substitute", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("replaced_player_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "batting_position IS NULL OR batting_position BETWEEN 1 AND 12",
            name="ck_match_players_valid_batting_position",
        ),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["matches.match_id"],
            name="fk_match_players_match_id_matches",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["player_id"],
            ["players.player_id"],
            name="fk_match_players_player_id_players",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["replaced_player_id"],
            ["players.player_id"],
            name="fk_match_players_replaced_player_id_players",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["team_id"],
            ["teams.team_id"],
            name="fk_match_players_team_id_teams",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("match_player_id", name="pk_match_players"),
        sa.UniqueConstraint("match_id", "player_id", name="uq_match_players_match_player"),
    )
    op.create_index("idx_match_players_match_team", "match_players", ["match_id", "team_id"])
    op.create_index("idx_match_players_player", "match_players", ["player_id"])

    # 5. Innings, Deliveries, DeliveryExtras, Wickets, Audit Logs
    op.create_table(
        "innings",
        sa.Column("innings_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("match_id", sa.Integer(), nullable=False),
        sa.Column("innings_number", sa.SmallInteger(), nullable=False),
        sa.Column("is_super_over", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("batting_team_id", sa.Integer(), nullable=False),
        sa.Column("bowling_team_id", sa.Integer(), nullable=False),
        sa.Column("max_legal_balls", sa.SmallInteger(), server_default="120", nullable=False),
        sa.Column("target_runs", sa.SmallInteger(), nullable=True),
        sa.Column("is_dls_revised", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("dls_par_score", sa.SmallInteger(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="not_started", nullable=False),
        sa.Column("completion_reason", sa.String(length=25), nullable=True),
        sa.Column("total_runs", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("total_wickets", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("legal_balls_bowled", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("current_striker_id", sa.Integer(), nullable=True),
        sa.Column("current_non_striker_id", sa.Integer(), nullable=True),
        sa.Column("current_bowler_id", sa.Integer(), nullable=True),
        sa.Column("state_version", sa.Integer(), server_default="0", nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("innings_number >= 1", name="ck_innings_positive_innings_number"),
        sa.CheckConstraint(
            "batting_team_id <> bowling_team_id", name="ck_innings_distinct_innings_teams"
        ),
        sa.CheckConstraint(
            "max_legal_balls BETWEEN 6 AND 300", name="ck_innings_valid_max_legal_balls"
        ),
        sa.CheckConstraint(
            "target_runs IS NULL OR target_runs > 0", name="ck_innings_positive_target_runs"
        ),
        sa.CheckConstraint(
            "status IN ('not_started', 'in_progress', 'completed', 'abandoned')",
            name="ck_innings_valid_innings_status",
        ),
        sa.CheckConstraint(
            "completion_reason IS NULL OR completion_reason IN "
            "('all_out', 'overs_completed', 'target_chased', 'abandoned', 'forfeited')",
            name="ck_innings_valid_completion_reason",
        ),
        sa.CheckConstraint("total_runs >= 0", name="ck_innings_non_neg_runs"),
        sa.CheckConstraint("total_wickets BETWEEN 0 AND 10", name="ck_innings_valid_wickets_count"),
        sa.CheckConstraint("legal_balls_bowled >= 0", name="ck_innings_non_neg_balls"),
        sa.ForeignKeyConstraint(
            ["batting_team_id"],
            ["teams.team_id"],
            name="fk_innings_batting_team_id_teams",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["bowling_team_id"],
            ["teams.team_id"],
            name="fk_innings_bowling_team_id_teams",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["current_bowler_id"],
            ["players.player_id"],
            name="fk_innings_current_bowler_id_players",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["current_non_striker_id"],
            ["players.player_id"],
            name="fk_innings_current_non_striker_id_players",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["current_striker_id"],
            ["players.player_id"],
            name="fk_innings_current_striker_id_players",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["matches.match_id"],
            name="fk_innings_match_id_matches",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("innings_id", name="pk_innings"),
        sa.UniqueConstraint("match_id", "innings_number", name="uq_innings_match_number"),
    )
    op.create_index(
        "uq_single_live_innings",
        "innings",
        ["match_id"],
        unique=True,
        postgresql_where=sa.text("status = 'in_progress'"),
    )
    op.create_index("idx_innings_match", "innings", ["match_id"])
    op.create_index("idx_innings_batting_team", "innings", ["batting_team_id"])

    op.create_table(
        "deliveries",
        sa.Column("delivery_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("innings_id", sa.Integer(), nullable=False),
        sa.Column("innings_sequence", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=15), server_default="delivery", nullable=False),
        sa.Column("over_number", sa.SmallInteger(), nullable=False),
        sa.Column("ball_in_over", sa.SmallInteger(), nullable=False),
        sa.Column("legal_ball_in_over", sa.SmallInteger(), nullable=True),
        sa.Column("striker_id", sa.Integer(), nullable=False),
        sa.Column("non_striker_id", sa.Integer(), nullable=False),
        sa.Column("bowler_id", sa.Integer(), nullable=False),
        sa.Column("batter_runs", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("extra_runs", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("total_runs", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("bowler_conceded_runs", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column(
            "is_legal_delivery", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "counts_as_ball_faced", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "is_boundary_four", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("is_boundary_six", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("commentary", sa.Text(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=64), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("recorded_by", sa.Integer(), nullable=True),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("voided_by", sa.Integer(), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("void_reason", sa.Text(), nullable=True),
        sa.CheckConstraint("innings_sequence >= 1", name="ck_deliveries_positive_innings_seq"),
        sa.CheckConstraint(
            "event_type IN ('delivery', 'penalty')", name="ck_deliveries_valid_event_type"
        ),
        sa.CheckConstraint("over_number >= 1", name="ck_deliveries_positive_over_num"),
        sa.CheckConstraint("ball_in_over >= 1", name="ck_deliveries_positive_ball_in_over"),
        sa.CheckConstraint(
            "legal_ball_in_over IS NULL OR legal_ball_in_over BETWEEN 1 AND 6",
            name="ck_deliveries_valid_legal_ball_in_over",
        ),
        sa.CheckConstraint("striker_id <> non_striker_id", name="ck_deliveries_distinct_batters"),
        sa.CheckConstraint("batter_runs >= 0", name="ck_deliveries_non_neg_batter_runs"),
        sa.CheckConstraint("extra_runs >= 0", name="ck_deliveries_non_neg_extra_runs"),
        sa.CheckConstraint(
            "total_runs = batter_runs + extra_runs", name="ck_deliveries_total_runs_sum"
        ),
        sa.CheckConstraint(
            "bowler_conceded_runs BETWEEN 0 AND total_runs",
            name="ck_deliveries_valid_bowler_conceded_runs",
        ),
        sa.CheckConstraint(
            "(is_legal_delivery = TRUE AND legal_ball_in_over IS NOT NULL) "
            "OR (is_legal_delivery = FALSE AND legal_ball_in_over IS NULL)",
            name="ck_deliveries_consistent_legal_ball_flag",
        ),
        sa.CheckConstraint(
            "NOT (is_boundary_four AND is_boundary_six)",
            name="ck_deliveries_exclusive_boundary_flags",
        ),
        sa.ForeignKeyConstraint(
            ["bowler_id"],
            ["players.player_id"],
            name="fk_deliveries_bowler_id_players",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["innings_id"],
            ["innings.innings_id"],
            name="fk_deliveries_innings_id_innings",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["non_striker_id"],
            ["players.player_id"],
            name="fk_deliveries_non_striker_id_players",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["recorded_by"],
            ["users.user_id"],
            name="fk_deliveries_recorded_by_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["striker_id"],
            ["players.player_id"],
            name="fk_deliveries_striker_id_players",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["voided_by"],
            ["users.user_id"],
            name="fk_deliveries_voided_by_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("delivery_id", name="pk_deliveries"),
    )
    op.create_index(
        "uq_deliveries_active_seq",
        "deliveries",
        ["innings_id", "innings_sequence"],
        unique=True,
        postgresql_where=sa.text("is_active = TRUE"),
    )
    op.create_index(
        "uq_deliveries_active_over_ball",
        "deliveries",
        ["innings_id", "over_number", "ball_in_over"],
        unique=True,
        postgresql_where=sa.text("is_active = TRUE"),
    )
    op.create_index(
        "uq_deliveries_idempotency",
        "deliveries",
        ["innings_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.create_index(
        "idx_deliveries_striker_active",
        "deliveries",
        ["striker_id"],
        postgresql_where=sa.text("is_active = TRUE"),
    )
    op.create_index(
        "idx_deliveries_bowler_active",
        "deliveries",
        ["bowler_id"],
        postgresql_where=sa.text("is_active = TRUE"),
    )

    op.create_table(
        "delivery_extras",
        sa.Column("delivery_extra_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("delivery_id", sa.BigInteger(), nullable=False),
        sa.Column("extra_type", sa.String(length=15), nullable=False),
        sa.Column("runs", sa.SmallInteger(), nullable=False),
        sa.Column("charged_to_bowler", sa.Boolean(), nullable=False),
        sa.CheckConstraint(
            "extra_type IN ('wide', 'no_ball', 'bye', 'leg_bye', 'penalty')",
            name="ck_delivery_extras_valid_extra_type",
        ),
        sa.CheckConstraint("runs > 0", name="ck_delivery_extras_positive_extra_runs"),
        sa.CheckConstraint(
            "(extra_type IN ('wide', 'no_ball') AND charged_to_bowler = TRUE) "
            "OR (extra_type IN ('bye', 'leg_bye', 'penalty') AND charged_to_bowler = FALSE)",
            name="ck_delivery_extras_consistent_bowler_extra_charge",
        ),
        sa.ForeignKeyConstraint(
            ["delivery_id"],
            ["deliveries.delivery_id"],
            name="fk_delivery_extras_delivery_id_deliveries",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("delivery_extra_id", name="pk_delivery_extras"),
        sa.UniqueConstraint("delivery_id", "extra_type", name="uq_delivery_extras_type"),
    )
    op.create_index("idx_delivery_extras_delivery", "delivery_extras", ["delivery_id"])

    op.create_table(
        "wickets",
        sa.Column("wicket_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("delivery_id", sa.BigInteger(), nullable=False),
        sa.Column("innings_id", sa.Integer(), nullable=False),
        sa.Column("wicket_number", sa.SmallInteger(), nullable=True),
        sa.Column("dismissed_player_id", sa.Integer(), nullable=False),
        sa.Column("dismissal_type", sa.String(length=30), nullable=False),
        sa.Column("bowler_id", sa.Integer(), nullable=True),
        sa.Column("fielder1_player_id", sa.Integer(), nullable=True),
        sa.Column("fielder2_player_id", sa.Integer(), nullable=True),
        sa.Column("credited_to_bowler", sa.Boolean(), nullable=False),
        sa.Column(
            "counts_as_team_wicket", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column("team_score_at_fall", sa.SmallInteger(), nullable=False),
        sa.Column("legal_balls_at_fall", sa.SmallInteger(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.CheckConstraint(
            "dismissal_type IN ('bowled', 'caught', 'caught_and_bowled', 'lbw', 'run_out', "
            "'stumped', 'hit_wicket', 'retired_out', 'retired_hurt', 'obstructing_the_field', "
            "'hit_the_ball_twice', 'timed_out')",
            name="ck_wickets_valid_dismissal_type",
        ),
        sa.CheckConstraint(
            "wicket_number IS NULL OR wicket_number BETWEEN 1 AND 10",
            name="ck_wickets_valid_wicket_number",
        ),
        sa.CheckConstraint("team_score_at_fall >= 0", name="ck_wickets_non_neg_score_at_fall"),
        sa.CheckConstraint("legal_balls_at_fall >= 0", name="ck_wickets_non_neg_balls_at_fall"),
        sa.CheckConstraint(
            "NOT (dismissal_type = 'retired_hurt' "
            "AND (counts_as_team_wicket = TRUE OR credited_to_bowler = TRUE))",
            name="ck_wickets_retired_hurt_rules",
        ),
        sa.CheckConstraint(
            "NOT (dismissal_type IN ('run_out', 'retired_out', 'retired_hurt', "
            "'obstructing_the_field', 'hit_the_ball_twice', 'timed_out') "
            "AND credited_to_bowler = TRUE)",
            name="ck_wickets_non_bowler_dismissal_rules",
        ),
        sa.ForeignKeyConstraint(
            ["bowler_id"],
            ["players.player_id"],
            name="fk_wickets_bowler_id_players",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["delivery_id"],
            ["deliveries.delivery_id"],
            name="fk_wickets_delivery_id_deliveries",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["dismissed_player_id"],
            ["players.player_id"],
            name="fk_wickets_dismissed_player_id_players",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["fielder1_player_id"],
            ["players.player_id"],
            name="fk_wickets_fielder1_player_id_players",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["fielder2_player_id"],
            ["players.player_id"],
            name="fk_wickets_fielder2_player_id_players",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["innings_id"],
            ["innings.innings_id"],
            name="fk_wickets_innings_id_innings",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("wicket_id", name="pk_wickets"),
    )
    op.create_index(
        "uq_active_wicket_num",
        "wickets",
        ["innings_id", "wicket_number"],
        unique=True,
        postgresql_where=sa.text("is_active = TRUE AND counts_as_team_wicket = TRUE"),
    )
    op.create_index(
        "idx_wickets_bowler_active",
        "wickets",
        ["bowler_id"],
        postgresql_where=sa.text("is_active = TRUE AND credited_to_bowler = TRUE"),
    )
    op.create_index(
        "idx_wickets_dismissed_active",
        "wickets",
        ["dismissed_player_id"],
        postgresql_where=sa.text("is_active = TRUE"),
    )

    op.create_table(
        "delivery_audit_logs",
        sa.Column("audit_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("delivery_id", sa.BigInteger(), nullable=False),
        sa.Column("innings_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(length=15), nullable=False),
        sa.Column("previous_state", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("new_state", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("performed_by", sa.Integer(), nullable=False),
        sa.Column(
            "performed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action IN ('create', 'correct', 'void')", name="ck_delivery_audit_logs_valid_action"
        ),
        sa.ForeignKeyConstraint(
            ["delivery_id"],
            ["deliveries.delivery_id"],
            name="fk_delivery_audit_logs_delivery_id_deliveries",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["innings_id"],
            ["innings.innings_id"],
            name="fk_delivery_audit_logs_innings_id_innings",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["performed_by"],
            ["users.user_id"],
            name="fk_delivery_audit_logs_performed_by_users",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("audit_id", name="pk_delivery_audit_logs"),
    )
    op.create_index("idx_audit_innings_time", "delivery_audit_logs", ["innings_id", "performed_at"])

    # 6. Derived Statistics & Announcements
    op.create_table(
        "player_match_statistics",
        sa.Column("stat_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("match_id", sa.Integer(), nullable=False),
        sa.Column("player_id", sa.Integer(), nullable=False),
        sa.Column("team_id", sa.Integer(), nullable=False),
        sa.Column("is_super_over", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("runs_scored", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("balls_faced", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("fours", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("sixes", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("is_dismissed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("balls_bowled", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("maidens", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("runs_conceded", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("wickets_taken", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("wides_bowled", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("noballs_bowled", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("catches", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("stumpings", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("run_outs", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column(
            "recomputed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["matches.match_id"],
            name="fk_player_match_statistics_match_id_matches",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["player_id"],
            ["players.player_id"],
            name="fk_player_match_statistics_player_id_players",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["team_id"],
            ["teams.team_id"],
            name="fk_player_match_statistics_team_id_teams",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("stat_id", name="pk_player_match_statistics"),
        sa.UniqueConstraint(
            "match_id", "player_id", "is_super_over", name="uq_pms_match_player_so"
        ),
    )
    op.create_index(
        "idx_pms_player_regular",
        "player_match_statistics",
        ["player_id"],
        postgresql_where=sa.text("is_super_over = FALSE"),
    )

    op.create_table(
        "team_match_statistics",
        sa.Column("team_stat_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("match_id", sa.Integer(), nullable=False),
        sa.Column("team_id", sa.Integer(), nullable=False),
        sa.Column("runs_scored", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("wickets_lost", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("legal_balls_faced", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("is_all_out", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("nrr_runs_scored", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("nrr_balls_faced", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("nrr_runs_conceded", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("nrr_balls_bowled", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("fours", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("sixes", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("extras_conceded", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column(
            "recomputed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["matches.match_id"],
            name="fk_team_match_statistics_match_id_matches",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["team_id"],
            ["teams.team_id"],
            name="fk_team_match_statistics_team_id_teams",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("team_stat_id", name="pk_team_match_statistics"),
        sa.UniqueConstraint("match_id", "team_id", name="uq_tms_match_team"),
    )
    op.create_index("idx_tms_team", "team_match_statistics", ["team_id"])

    op.create_table(
        "announcements",
        sa.Column("announcement_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("season_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("slug", sa.String(length=220), nullable=False),
        sa.Column("category", sa.String(length=25), server_default="announcement", nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("cover_image_url", sa.Text(), nullable=True),
        sa.Column("is_published", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("author_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "category IN ('news', 'announcement', 'match_report', 'schedule_update')",
            name="ck_announcements_valid_announcement_category",
        ),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["users.user_id"],
            name="fk_announcements_author_id_users",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["season_id"],
            ["seasons.season_id"],
            name="fk_announcements_season_id_seasons",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("announcement_id", name="pk_announcements"),
        sa.UniqueConstraint("slug", name="uq_announcements_slug"),
    )
    op.create_index(
        "idx_announcements_published", "announcements", ["is_published", "published_at"]
    )

    # 7. Logical SQL View: Fall of Wickets
    op.execute(
        """
        CREATE VIEW v_fall_of_wickets AS
        SELECT
            w.innings_id,
            w.wicket_number,
            w.dismissed_player_id,
            p.full_name AS dismissed_player_name,
            w.dismissal_type,
            w.team_score_at_fall,
            w.legal_balls_at_fall,
            CONCAT(w.legal_balls_at_fall / 6, '.', w.legal_balls_at_fall % 6) AS overs_at_fall,
            w.delivery_id
        FROM wickets w
        JOIN players p ON p.player_id = w.dismissed_player_id
        WHERE w.is_active = TRUE
          AND w.counts_as_team_wicket = TRUE
        ORDER BY w.innings_id, w.wicket_number;
        """
    )


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS v_fall_of_wickets;")
    op.drop_table("announcements")
    op.drop_table("team_match_statistics")
    op.drop_table("player_match_statistics")
    op.drop_table("delivery_audit_logs")
    op.drop_table("wickets")
    op.drop_table("delivery_extras")
    op.drop_table("deliveries")
    op.drop_table("innings")
    op.drop_table("match_players")
    op.drop_table("match_scorers")
    op.drop_table("match_officials")
    op.drop_table("officials")
    op.drop_table("matches")
    op.drop_table("team_squads")
    op.drop_table("season_teams")
    op.drop_table("players")
    op.drop_table("seasons")
    op.drop_table("teams")
    op.drop_table("venues")
    op.drop_table("import_runs")
    op.drop_table("data_sources")
    op.drop_table("users")
    op.drop_table("roles")
