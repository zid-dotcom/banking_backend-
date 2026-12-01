import re
from typing import Type

from sqlalchemy.orm import Session


def next_scheme_code(db: Session, model: Type, prefix: str) -> str:
    sequences = []
    for (code,) in db.query(model.code).all():
        match = re.fullmatch(rf"{re.escape(prefix)}-(\d+)", code)
        if match:
            sequences.append(int(match.group(1)))
    return f"{prefix}-{max(sequences, default=0) + 1:04d}"
