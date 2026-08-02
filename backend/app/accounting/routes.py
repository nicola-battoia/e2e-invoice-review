"""HTTP interface for the application-owned GL catalog."""

from fastapi import APIRouter

from app.accounting.catalog import GENERAL_GL_CATALOG, GlAccount

router = APIRouter(prefix="/api/gl-accounts", tags=["accounting"])


@router.get("")
def list_gl_accounts() -> list[GlAccount]:
    """Return every GL account a reviewer is allowed to select."""

    return list(GENERAL_GL_CATALOG)
