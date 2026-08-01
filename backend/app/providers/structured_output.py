"""Provider-independent contracts for strict structured AI responses."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, TypeVar

from pydantic import BaseModel

OutputT = TypeVar("OutputT", bound=BaseModel)


@dataclass(frozen=True, slots=True)
class BinaryAttachment:
    """Binary prompt content without provider-specific SDK types."""

    data: bytes
    media_type: str


type PromptPart = str | BinaryAttachment


class StructuredOutputProvider(Protocol):
    """Generate a validated Pydantic result from text and optional binary content."""

    def generate(
        self,
        *,
        instructions: str,
        user_parts: Sequence[PromptPart],
        output_type: type[OutputT],
    ) -> OutputT:
        """Return one strict provider-independent structured response."""
