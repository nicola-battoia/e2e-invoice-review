"""Fixed, realistic general-ledger catalog for the tutorial application."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class GlAccountCode(StrEnum):
    """Stable codes accepted from GL categorization."""

    CLEANING_SERVICES = "6100"
    BUILDING_MAINTENANCE = "6110"
    ELECTRICAL_SERVICES = "6120"
    PLUMBING_AND_HVAC = "6130"
    EQUIPMENT_AND_TOOLS = "6140"
    OFFICE_SUPPLIES = "6150"
    PROFESSIONAL_FEES = "6160"
    TRAVEL_AND_TRANSPORT = "6170"
    UTILITIES = "6180"
    MISCELLANEOUS_OPEX = "6190"


class GlAccount(BaseModel):
    """One selectable account from the application-owned catalog."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    code: GlAccountCode
    name: str
    description: str


GENERAL_GL_CATALOG: tuple[GlAccount, ...] = (
    GlAccount(
        code=GlAccountCode.CLEANING_SERVICES,
        name="Cleaning services",
        description="Janitorial, window-cleaning, laundry, and waste-disposal services.",
    ),
    GlAccount(
        code=GlAccountCode.BUILDING_MAINTENANCE,
        name="Building maintenance",
        description="General repairs, handyman work, and routine property upkeep.",
    ),
    GlAccount(
        code=GlAccountCode.ELECTRICAL_SERVICES,
        name="Electrical services",
        description="Electrician labor, lighting, wiring, and electrical repairs.",
    ),
    GlAccount(
        code=GlAccountCode.PLUMBING_AND_HVAC,
        name="Plumbing and HVAC",
        description="Plumbing, heating, ventilation, and air-conditioning work.",
    ),
    GlAccount(
        code=GlAccountCode.EQUIPMENT_AND_TOOLS,
        name="Equipment and tools",
        description="Tool rental, small equipment, replacement parts, and safety gear.",
    ),
    GlAccount(
        code=GlAccountCode.OFFICE_SUPPLIES,
        name="Office supplies",
        description="Stationery, printer supplies, and other office consumables.",
    ),
    GlAccount(
        code=GlAccountCode.PROFESSIONAL_FEES,
        name="Professional fees",
        description="Legal, accounting, consulting, and other professional services.",
    ),
    GlAccount(
        code=GlAccountCode.TRAVEL_AND_TRANSPORT,
        name="Travel and transport",
        description="Fuel, parking, mileage, public transport, and business travel.",
    ),
    GlAccount(
        code=GlAccountCode.UTILITIES,
        name="Utilities",
        description="Electricity, water, gas, internet, and other utility costs.",
    ),
    GlAccount(
        code=GlAccountCode.MISCELLANEOUS_OPEX,
        name="Miscellaneous operating expenses",
        description="Operating costs that do not reasonably fit another catalog account.",
    ),
)

_GL_ACCOUNT_BY_CODE = {account.code: account for account in GENERAL_GL_CATALOG}
_GL_ACCOUNT_BY_VALUE = {account.code.value: account for account in GENERAL_GL_CATALOG}


def get_gl_account(code: GlAccountCode | str) -> GlAccount | None:
    """Return the catalog account for an enum or serialized code."""

    if isinstance(code, GlAccountCode):
        return _GL_ACCOUNT_BY_CODE.get(code)
    return _GL_ACCOUNT_BY_VALUE.get(code)


def require_gl_account(code: GlAccountCode | str) -> GlAccount:
    """Return a catalog account or reject a code outside application policy."""

    account = get_gl_account(code)
    if account is None:
        raise ValueError(f"Unknown GL account code: {code}")
    return account


def format_catalog_for_prompt() -> str:
    """Render the catalog as the model's closed set of allowed choices."""

    lines = ["General-ledger catalog (choose exactly one code):"]
    lines.extend(
        f"- {account.code.value}: {account.name} — {account.description}"
        for account in GENERAL_GL_CATALOG
    )
    return "\n".join(lines)
