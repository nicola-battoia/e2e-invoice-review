"""SQLAlchemy-backed local persistence for financial-document reviews."""

from collections.abc import Sequence
from datetime import UTC, datetime

from pydantic import TypeAdapter
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, select
from sqlalchemy.orm import Mapped, mapped_column

from app.accounting.catalog import GlAccountCode
from app.accounting.schemas import GlSuggestion
from app.database import Base, Database
from app.invoices.schemas import ReviewRecord, ReviewStatus
from app.invoices.validation import ValidationIssue
from app.schemas.document_classification import DocumentClassification
from app.schemas.financial_document import FinancialDocumentExtractionResult

_EXTRACTION_ADAPTER = TypeAdapter(FinancialDocumentExtractionResult)
_ISSUES_ADAPTER = TypeAdapter(list[ValidationIssue])


class ReviewRow(Base):
    """SQLite representation of one review aggregate."""

    __tablename__ = "reviews"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    owner_user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
    )
    original_filename: Mapped[str] = mapped_column(String(255))
    stored_filename: Mapped[str] = mapped_column(String(80), unique=True)
    content_type: Mapped[str] = mapped_column(String(40))
    size_bytes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), index=True)
    classification_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    extraction_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    model_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    validation_issues_json: Mapped[str] = mapped_column(Text, default="[]")
    gl_suggestion_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    selected_gl_account_code: Mapped[str | None] = mapped_column(String(10), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    processing_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class ReviewRepository:
    """Own all SQLite access for review aggregates."""

    def __init__(self, database: Database) -> None:
        self._sessions = database.sessions

    def create(self, review: ReviewRecord) -> ReviewRecord:
        """Insert one newly uploaded review."""

        with self._sessions.begin() as session:
            session.add(_to_row(review))
        return review

    def get(self, owner_user_id: str, review_id: str) -> ReviewRecord | None:
        """Return one review or ``None`` when it does not exist."""

        with self._sessions() as session:
            row = session.scalar(
                select(ReviewRow).where(
                    ReviewRow.id == review_id,
                    ReviewRow.owner_user_id == owner_user_id,
                )
            )
            return _to_record(row) if row is not None else None

    def list(self, owner_user_id: str) -> Sequence[ReviewRecord]:
        """Return one user's newest reviews first for the history screen."""

        with self._sessions() as session:
            rows = session.scalars(
                select(ReviewRow)
                .where(ReviewRow.owner_user_id == owner_user_id)
                .order_by(ReviewRow.created_at.desc())
            ).all()
            return tuple(_to_record(row) for row in rows)

    def save(self, review: ReviewRecord) -> ReviewRecord:
        """Replace the mutable state of an existing review."""

        with self._sessions.begin() as session:
            row = session.scalar(
                select(ReviewRow).where(
                    ReviewRow.id == review.id,
                    ReviewRow.owner_user_id == review.owner_user_id,
                )
            )
            if row is None:
                raise LookupError(f"Review {review.id} does not exist.")
            _update_row(row, review)
        return review

    def delete(self, owner_user_id: str, review_id: str) -> bool:
        """Delete one review row and report whether it existed."""

        with self._sessions.begin() as session:
            row = session.scalar(
                select(ReviewRow).where(
                    ReviewRow.id == review_id,
                    ReviewRow.owner_user_id == owner_user_id,
                )
            )
            if row is None:
                return False
            session.delete(row)
        return True


def _to_row(review: ReviewRecord) -> ReviewRow:
    row = ReviewRow(id=review.id)
    _update_row(row, review)
    return row


def _update_row(row: ReviewRow, review: ReviewRecord) -> None:
    row.owner_user_id = review.owner_user_id
    row.original_filename = review.original_filename
    row.stored_filename = review.stored_filename
    row.content_type = review.content_type
    row.size_bytes = review.size_bytes
    row.status = review.status.value
    row.classification_json = (
        review.classification.model_dump_json() if review.classification is not None else None
    )
    row.extraction_json = (
        review.extraction.model_dump_json() if review.extraction is not None else None
    )
    row.model_id = review.model_id
    row.validation_issues_json = _ISSUES_ADAPTER.dump_json(review.validation_issues).decode()
    row.gl_suggestion_json = (
        review.gl_suggestion.model_dump_json() if review.gl_suggestion is not None else None
    )
    row.selected_gl_account_code = (
        review.selected_gl_account_code.value
        if review.selected_gl_account_code is not None
        else None
    )
    row.rejection_reason = review.rejection_reason
    row.processing_error = review.processing_error
    row.created_at = review.created_at
    row.updated_at = review.updated_at


def _to_record(row: ReviewRow) -> ReviewRecord:
    return ReviewRecord(
        id=row.id,
        owner_user_id=row.owner_user_id,
        original_filename=row.original_filename,
        stored_filename=row.stored_filename,
        content_type=row.content_type,
        size_bytes=row.size_bytes,
        status=ReviewStatus(row.status),
        classification=(
            DocumentClassification.model_validate_json(row.classification_json)
            if row.classification_json is not None
            else None
        ),
        extraction=(
            _EXTRACTION_ADAPTER.validate_json(row.extraction_json)
            if row.extraction_json is not None
            else None
        ),
        model_id=row.model_id,
        validation_issues=_ISSUES_ADAPTER.validate_json(row.validation_issues_json),
        gl_suggestion=(
            GlSuggestion.model_validate_json(row.gl_suggestion_json)
            if row.gl_suggestion_json is not None
            else None
        ),
        selected_gl_account_code=(
            GlAccountCode(row.selected_gl_account_code)
            if row.selected_gl_account_code is not None
            else None
        ),
        rejection_reason=row.rejection_reason,
        processing_error=row.processing_error,
        created_at=_as_utc(row.created_at),
        updated_at=_as_utc(row.updated_at),
    )


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
