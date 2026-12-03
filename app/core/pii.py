import base64
import os

from cryptography.fernet import Fernet
from fastapi import HTTPException, status


def aadhaar_cipher() -> tuple[Fernet, bytes]:
    key = os.getenv("AADHAAR_ENCRYPTION_KEY")
    if not key:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Aadhaar encryption is not configured",
        )
    try:
        encoded_key = key.encode()
        return Fernet(encoded_key), base64.urlsafe_b64decode(encoded_key)
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Aadhaar encryption key is invalid",
        ) from exc
