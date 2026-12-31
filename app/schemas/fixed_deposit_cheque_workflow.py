from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator


class FixedDepositChequeClearanceDecision(BaseModel):
    status: Literal["credited", "not_credited"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_note_when_not_credited(self) -> Self:
        if self.status == "not_credited" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when the cheque has not cleared")
        return self
