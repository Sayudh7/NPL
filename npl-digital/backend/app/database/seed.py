"""Idempotent structural seed script for NPL Digital.

Populates ONLY verified structural reference records (roles, data sources,
TU Ground venue, the 8 official NPL franchises, and dev admin/scorer accounts
configured via environment variables). Never fabricates historical match stats.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models.auth import Role, User
from app.models.provenance import DataSource
from app.models.tournament import Team, Venue

ROLES_DATA = [
    ("admin", "Full tournament, squad, user, and match administration"),
    ("scorer", "Live ball-by-ball scoring for assigned matches"),
]

DATA_SOURCES_DATA = [
    (
        "npl_live",
        "NPL Digital Live Scoring Engine",
        "live_platform",
        None,
        "verified",
        "Primary source for matches scored live inside NPL Digital.",
    ),
    (
        "cricsheet_npl",
        "Cricsheet NPL Ball-by-Ball Archive",
        "cricsheet",
        "https://cricsheet.org/",
        "verified",
        "Structured ball-by-ball JSON/YAML records from Cricsheet.",
    ),
    (
        "hf_npl_b2b",
        "Hugging Face NPL Ball-by-Ball Dataset",
        "huggingface",
        "https://huggingface.co/datasets/samarpanrai/Nepal-Premier-League-ball-by-ball",
        "provisional",
        "Community CSV dataset; requires scorecard reconciliation before verification.",
    ),
]

NPL_TEAMS_DATA = [
    (
        "Biratnagar Kings",
        "BK",
        "Biratnagar",
        "#0A2240",
        "#F59E0B",
        "Franchise representing Koshi Province and Biratnagar in the Nepal Premier League.",
    ),
    (
        "Chitwan Rhinos",
        "CR",
        "Bharatpur",
        "#1B365D",
        "#EA580C",
        "Franchise representing Chitwan and central Nepal in the Nepal Premier League.",
    ),
    (
        "Janakpur Bolts",
        "JB",
        "Janakpur",
        "#3B0764",
        "#EC4899",
        "Inaugural NPL 2024 champions representing Madhesh Province and Janakpur.",
    ),
    (
        "Kathmandu Gurkhas",
        "KG",
        "Kathmandu",
        "#1E3A8A",
        "#DC2626",
        "Capital city franchise representing Kathmandu in the Nepal Premier League.",
    ),
    (
        "Karnali Yaks",
        "KY",
        "Birendranagar",
        "#111827",
        "#D97706",
        "Franchise representing Karnali Province in the Nepal Premier League.",
    ),
    (
        "Lumbini Lions",
        "LL",
        "Siddharthanagar",
        "#7F1D1D",
        "#FACC15",
        "Franchise representing Lumbini Province in the Nepal Premier League.",
    ),
    (
        "Pokhara Avengers",
        "PA",
        "Pokhara",
        "#0F172A",
        "#38BDF8",
        "Franchise representing Gandaki Province and Pokhara in the Nepal Premier League.",
    ),
    (
        "Sudurpaschim Royals",
        "SR",
        "Dhangadhi",
        "#064E3B",
        "#FBBF24",
        "Franchise representing Sudurpaschim Province in the Nepal Premier League.",
    ),
]


def seed_reference_data(db: Session) -> dict[str, int]:
    """Insert structural reference data idempotently. Returns counts of newly inserted rows."""
    inserted = {"roles": 0, "data_sources": 0, "venues": 0, "teams": 0, "users": 0}

    # 1. Roles
    role_map: dict[str, Role] = {}
    for name, description in ROLES_DATA:
        role = db.execute(select(Role).where(Role.name == name)).scalar_one_or_none()
        if role is None:
            role = Role(name=name, description=description)
            db.add(role)
            db.flush()
            inserted["roles"] += 1
        role_map[name] = role

    # 2. Data Sources
    for code, name, source_type, source_url, trust_level, notes in DATA_SOURCES_DATA:
        existing = db.execute(
            select(DataSource).where(DataSource.code == code)
        ).scalar_one_or_none()
        if existing is None:
            db.add(
                DataSource(
                    code=code,
                    name=name,
                    source_type=source_type,
                    source_url=source_url,
                    trust_level=trust_level,
                    notes=notes,
                )
            )
            inserted["data_sources"] += 1

    # 3. Primary NPL Venue
    tu_venue = db.execute(
        select(Venue).where(
            Venue.name == "Tribhuvan University International Cricket Ground",
            Venue.city == "Kirtipur, Kathmandu",
        )
    ).scalar_one_or_none()
    if tu_venue is None:
        db.add(
            Venue(
                name="Tribhuvan University International Cricket Ground",
                city="Kirtipur, Kathmandu",
                country="Nepal",
                capacity=15000,
                pitch_type="Balanced / Spin-friendly",
                timezone="Asia/Kathmandu",
            )
        )
        inserted["venues"] += 1

    # 4. Official 8 NPL Franchise Teams
    for name, short_name, city, primary_color, secondary_color, description in NPL_TEAMS_DATA:
        existing_team = db.execute(
            select(Team).where(Team.short_name == short_name)
        ).scalar_one_or_none()
        if existing_team is None:
            db.add(
                Team(
                    name=name,
                    short_name=short_name,
                    city=city,
                    primary_color=primary_color,
                    secondary_color=secondary_color,
                    description=description,
                    founded_year=2024,
                    is_active=True,
                )
            )
            inserted["teams"] += 1

    # 5. Environment-configured Dev Accounts (Admin & Scorer)
    settings = get_settings()
    seed_users = [
        (
            settings.SEED_ADMIN_USERNAME,
            settings.SEED_ADMIN_EMAIL,
            settings.SEED_ADMIN_PASSWORD,
            "NPL System Administrator",
            "admin",
        ),
        (
            settings.SEED_SCORER_USERNAME,
            settings.SEED_SCORER_EMAIL,
            settings.SEED_SCORER_PASSWORD,
            "NPL Official Scorer 1",
            "scorer",
        ),
    ]
    for username, email, raw_password, full_name, role_name in seed_users:
        if not raw_password:
            continue
        existing_user = db.execute(
            select(User).where(User.username == username)
        ).scalar_one_or_none()
        if existing_user is None:
            db.add(
                User(
                    role_id=role_map[role_name].role_id,
                    username=username,
                    email=email,
                    password_hash=hash_password(raw_password),
                    full_name=full_name,
                    is_active=True,
                )
            )
            inserted["users"] += 1

    db.commit()
    return inserted


def main() -> None:
    """CLI entrypoint: `python -m app.database.seed`."""
    with SessionLocal() as db:
        summary = seed_reference_data(db)
    print(f"Seed complete. Newly inserted rows: {summary}")


if __name__ == "__main__":
    main()
