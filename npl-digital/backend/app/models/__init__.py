"""Export all ORM models so Alembic autogenerate and SQLAlchemy metadata register every table."""

from app.models.auth import Role, User
from app.models.match import Match, MatchOfficial, MatchPlayer, MatchScorer, Official
from app.models.provenance import DataSource, ImportRun
from app.models.scoring import Delivery, DeliveryAuditLog, DeliveryExtra, Innings, Wicket
from app.models.stats import Announcement, PlayerMatchStatistic, TeamMatchStatistic
from app.models.tournament import Player, Season, SeasonTeam, Team, TeamSquad, Venue

__all__ = [
    "Announcement",
    "DataSource",
    "Delivery",
    "DeliveryAuditLog",
    "DeliveryExtra",
    "ImportRun",
    "Innings",
    "Match",
    "MatchOfficial",
    "MatchPlayer",
    "MatchScorer",
    "Official",
    "Player",
    "PlayerMatchStatistic",
    "Role",
    "Season",
    "SeasonTeam",
    "Team",
    "TeamMatchStatistic",
    "TeamSquad",
    "User",
    "Venue",
    "Wicket",
]
