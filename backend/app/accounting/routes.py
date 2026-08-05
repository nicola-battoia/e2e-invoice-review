"""HTTP interface for the application-owned GL catalog."""

from fastapi import APIRouter, Depends

from app.accounting.catalog import GENERAL_GL_CATALOG, GlAccount
from app.auth.dependencies import get_current_user

router = APIRouter(
    prefix="/api/gl-accounts",
    tags=["accounting"],
    dependencies=[Depends(get_current_user)],
)


@router.get("")
def list_gl_accounts() -> list[GlAccount]:
    """Return every GL account a reviewer is allowed to select."""

    return list(GENERAL_GL_CATALOG)
