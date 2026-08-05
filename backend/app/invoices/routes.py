"""FastAPI routes and HTTP error translation for financial-document reviews."""

from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, File, Request, Response, UploadFile, status
from fastapi.responses import FileResponse, JSONResponse

from app.accounting.catalog import get_gl_account
from app.auth.dependencies import CurrentUserDependency, require_csrf
from app.correction_email.schemas import CorrectionEmailDraft
from app.invoices.schemas import (
    RejectionRequest,
    ReviewRecord,
    ReviewResponse,
    ReviewSummary,
    ReviewUpdate,
)
from app.invoices.service import (
    CorrectionEmailProviderError,
    InvalidCorrectionError,
    InvalidUploadError,
    ReviewConflictError,
    ReviewNotFoundError,
    ReviewProcessingError,
    ReviewService,
    UnsupportedReviewDocumentError,
    UnsupportedUploadTypeError,
    UploadTooLargeError,
    approval_blockers,
    supplier_action_required,
)

router = APIRouter(prefix="/api/reviews", tags=["reviews"])


def get_review_service(request: Request) -> ReviewService:
    """Resolve the application-scoped review service."""

    return request.app.state.review_service


ReviewServiceDependency = Annotated[ReviewService, Depends(get_review_service)]


@router.post(
    "",
    response_model=ReviewResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def upload_review(
    file: Annotated[
        UploadFile,
        File(description="One PDF, PNG, or JPEG financial document, up to 4 MB."),
    ],
    service: ReviewServiceDependency,
    current_user: CurrentUserDependency,
) -> ReviewResponse:
    """Persist one validated upload without triggering provider usage."""

    try:
        review = service.upload(
            owner_user_id=current_user.id,
            filename=file.filename,
            stream=file.file,
        )
    finally:
        file.file.close()
    return _to_response(review)


@router.get("", response_model=list[ReviewSummary])
def list_reviews(
    service: ReviewServiceDependency,
    current_user: CurrentUserDependency,
) -> list[ReviewSummary]:
    """Return compact local review history."""

    return [_to_summary(review) for review in service.list_reviews(current_user.id)]


@router.get("/{review_id}", response_model=ReviewResponse)
def get_review(
    review_id: str,
    service: ReviewServiceDependency,
    current_user: CurrentUserDependency,
) -> ReviewResponse:
    """Return the complete current state of one review."""

    return _to_response(service.get_review(current_user.id, review_id))


@router.get("/{review_id}/document", response_class=FileResponse)
def get_review_document(
    review_id: str,
    service: ReviewServiceDependency,
    current_user: CurrentUserDependency,
) -> FileResponse:
    """Stream the private source document for an inline frontend preview."""

    review, document_path = service.get_document(current_user.id, review_id)
    return FileResponse(
        document_path,
        media_type=review.content_type,
        filename=review.original_filename,
        content_disposition_type="inline",
    )


@router.post(
    "/{review_id}/process",
    response_model=ReviewResponse,
    dependencies=[Depends(require_csrf)],
)
def process_review(
    review_id: str,
    service: ReviewServiceDependency,
    current_user: CurrentUserDependency,
) -> ReviewResponse:
    """Run classification, extraction, validation, and GL suggestion synchronously."""

    return _to_response(service.process(current_user.id, review_id))


@router.patch(
    "/{review_id}",
    response_model=ReviewResponse,
    dependencies=[Depends(require_csrf)],
)
def update_review(
    review_id: str,
    update: ReviewUpdate,
    service: ReviewServiceDependency,
    current_user: CurrentUserDependency,
) -> ReviewResponse:
    """Apply reviewer corrections or choose a catalog-backed GL account."""

    return _to_response(service.update(current_user.id, review_id, update))


@router.post(
    "/{review_id}/approve",
    response_model=ReviewResponse,
    dependencies=[Depends(require_csrf)],
)
def approve_review(
    review_id: str,
    service: ReviewServiceDependency,
    current_user: CurrentUserDependency,
) -> ReviewResponse:
    """Approve a ready review after all deterministic errors are resolved."""

    return _to_response(service.approve(current_user.id, review_id))


@router.post(
    "/{review_id}/reject",
    response_model=ReviewResponse,
    dependencies=[Depends(require_csrf)],
)
def reject_review(
    review_id: str,
    request: RejectionRequest,
    service: ReviewServiceDependency,
    current_user: CurrentUserDependency,
) -> ReviewResponse:
    """Reject a ready review with an explicit reason."""

    return _to_response(service.reject(current_user.id, review_id, request))


@router.post(
    "/{review_id}/correction-email",
    response_model=CorrectionEmailDraft,
    dependencies=[Depends(require_csrf)],
)
def draft_correction_email(
    review_id: str,
    service: ReviewServiceDependency,
    current_user: CurrentUserDependency,
) -> CorrectionEmailDraft:
    """Generate one ephemeral supplier correction-email draft."""

    return service.draft_correction_email(current_user.id, review_id)


@router.delete(
    "/{review_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
def delete_review(
    review_id: str,
    service: ReviewServiceDependency,
    current_user: CurrentUserDependency,
) -> Response:
    """Delete a review and its source file from local storage."""

    service.delete(current_user.id, review_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def register_review_exception_handlers(app: FastAPI) -> None:
    """Translate service failures without leaking HTTP into orchestration code."""

    handlers: tuple[tuple[type[Exception], int], ...] = (
        (ReviewNotFoundError, status.HTTP_404_NOT_FOUND),
        (ReviewConflictError, status.HTTP_409_CONFLICT),
        (UploadTooLargeError, status.HTTP_413_CONTENT_TOO_LARGE),
        (UnsupportedUploadTypeError, status.HTTP_415_UNSUPPORTED_MEDIA_TYPE),
        (InvalidUploadError, status.HTTP_400_BAD_REQUEST),
        (InvalidCorrectionError, status.HTTP_422_UNPROCESSABLE_CONTENT),
        (UnsupportedReviewDocumentError, status.HTTP_422_UNPROCESSABLE_CONTENT),
        (ReviewProcessingError, status.HTTP_502_BAD_GATEWAY),
        (CorrectionEmailProviderError, status.HTTP_502_BAD_GATEWAY),
    )
    for exception_type, status_code in handlers:
        app.add_exception_handler(exception_type, _error_handler(status_code))


def _error_handler(status_code: int):
    async def handler(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=status_code, content={"detail": str(exc)})

    return handler


def _to_response(review: ReviewRecord) -> ReviewResponse:
    selected_account = (
        get_gl_account(review.selected_gl_account_code)
        if review.selected_gl_account_code is not None
        else None
    )
    return ReviewResponse(
        id=review.id,
        original_filename=review.original_filename,
        content_type=review.content_type,
        size_bytes=review.size_bytes,
        status=review.status,
        document_url=f"/api/reviews/{review.id}/document",
        classification=review.classification,
        extraction=review.extraction,
        model_id=review.model_id,
        validation_issues=review.validation_issues,
        gl_suggestion=review.gl_suggestion,
        selected_gl_account=selected_account,
        rejection_reason=review.rejection_reason,
        processing_error=review.processing_error,
        approval_blockers=approval_blockers(review),
        supplier_action_required=supplier_action_required(review),
        created_at=review.created_at,
        updated_at=review.updated_at,
    )


def _to_summary(review: ReviewRecord) -> ReviewSummary:
    extraction = review.extraction
    invoice_total = None
    if extraction is not None and extraction.invoice_total.value is not None:
        invoice_total = extraction.invoice_total.value.amount
    return ReviewSummary(
        id=review.id,
        original_filename=review.original_filename,
        content_type=review.content_type,
        size_bytes=review.size_bytes,
        status=review.status,
        document_type=extraction.document_type if extraction is not None else None,
        vendor_name=extraction.vendor_name.value if extraction is not None else None,
        invoice_number=extraction.invoice_number.value if extraction is not None else None,
        invoice_total=invoice_total,
        currency=extraction.currency.value if extraction is not None else None,
        issue_count=len(review.validation_issues),
        error_count=sum(issue.severity == "error" for issue in review.validation_issues),
        created_at=review.created_at,
        updated_at=review.updated_at,
    )
