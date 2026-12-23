import os

from cryptography.fernet import Fernet, InvalidToken


def get_encryption_key() -> bytes:
    key = os.getenv("AGRICULTURE_BANK_ENCRYPTION_KEY")

    if not key:
        raise RuntimeError(
            "AGRICULTURE_BANK_ENCRYPTION_KEY is not configured"
        )

    return key.encode("utf-8")


def encrypt_field(value: str) -> str:
    if not value:
        raise ValueError("Value cannot be empty")

    fernet = Fernet(get_encryption_key())

    return fernet.encrypt(
        value.encode("utf-8")
    ).decode("utf-8")


def decrypt_field(encrypted_value: str) -> str:
    if not encrypted_value:
        raise ValueError("Encrypted value cannot be empty")

    fernet = Fernet(get_encryption_key())

    try:
        return fernet.decrypt(
            encrypted_value.encode("utf-8")
        ).decode("utf-8")

    except InvalidToken:
        raise ValueError(
            "Unable to decrypt field. Check the encryption key."
        )