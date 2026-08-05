"""Shared SQLite construction and explicit schema-version checks."""

from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import DateTime, Integer, create_engine, event, inspect, select, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

CURRENT_SCHEMA_VERSION = 1


class Base(DeclarativeBase):
    """Declarative base shared by repositories using the application database."""


class SchemaVersionRow(Base):
    """One applied application schema version."""

    __tablename__ = "schema_versions"

    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LegacyReviewDataError(RuntimeError):
    """Raised when ownership cannot be assigned safely to legacy review rows."""


class Database:
    """Own the shared engine, sessions, and additive schema initialization."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.engine = create_engine(
            f"sqlite:///{path}",
            connect_args={"check_same_thread": False},
        )
        event.listen(self.engine, "connect", _enable_sqlite_foreign_keys)
        self.sessions = sessionmaker(self.engine, expire_on_commit=False)

    def initialize(self) -> None:
        """Initialize schema v1 without guessing ownership for existing reviews."""

        self.path.parent.mkdir(parents=True, exist_ok=True)
        schema_inspector = inspect(self.engine)
        if schema_inspector.has_table("reviews"):
            review_columns = {column["name"] for column in schema_inspector.get_columns("reviews")}
            if "owner_user_id" not in review_columns:
                with self.engine.connect() as connection:
                    legacy_count = connection.execute(
                        text("SELECT COUNT(*) FROM reviews")
                    ).scalar_one()
                if legacy_count:
                    raise LegacyReviewDataError(
                        "The database contains legacy reviews without a Microsoft owner. "
                        "Back up backend/data, explicitly clear the fictional demo reviews and "
                        "uploads, then restart; ownership will never be guessed automatically."
                    )
                with self.engine.begin() as connection:
                    connection.execute(text("DROP TABLE reviews"))

        Base.metadata.create_all(self.engine)
        with self.sessions.begin() as session:
            versions = tuple(session.scalars(select(SchemaVersionRow.version)).all())
            if not versions:
                session.add(
                    SchemaVersionRow(
                        version=CURRENT_SCHEMA_VERSION,
                        applied_at=datetime.now(UTC),
                    )
                )
            elif versions != (CURRENT_SCHEMA_VERSION,):
                raise RuntimeError(
                    "Unsupported Invoice Review database schema version: "
                    f"{', '.join(str(version) for version in versions)}."
                )


def _enable_sqlite_foreign_keys(dbapi_connection: object, _connection_record: object) -> None:
    """Enable SQLite foreign-key enforcement for every application connection."""

    cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()
