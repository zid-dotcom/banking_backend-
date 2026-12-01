import logging
import os
from functools import partial
from uuid import uuid4

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException, UploadFile, status
from starlette.concurrency import run_in_threadpool

logger = logging.getLogger(__name__)

MAX_IMAGE_BYTES = 5 * 1024 * 1024
IMAGE_TYPES = {
    "image/png": (".png", lambda data: data.startswith(b"\x89PNG\r\n\x1a\n")),
    "image/jpeg": (".jpg", lambda data: data.startswith(b"\xff\xd8\xff")),
    "image/webp": (
        ".webp",
        lambda data: len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP",
    ),
}


async def read_image_upload(file: UploadFile) -> tuple[bytes, str, str]:
    content_type = file.content_type or ""
    image_type = IMAGE_TYPES.get(content_type)
    if image_type is None:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "Image must be PNG, JPEG, or WebP",
        )
    image_data = await file.read(MAX_IMAGE_BYTES + 1)
    if len(image_data) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            "Image must not exceed 5 MB",
        )
    extension, validate_signature = image_type
    if not validate_signature(image_data):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Uploaded file content does not match its image type",
        )
    return image_data, content_type, extension


def _spaces_client(require_public_url: bool):
    bucket = os.getenv("SPACES_BUCKET")
    region = os.getenv("SPACES_REGION")
    endpoint = os.getenv("SPACES_ENDPOINT")
    access_key = os.getenv("SPACES_ACCESS_KEY")
    secret_key = os.getenv("SPACES_SECRET_KEY")
    public_url = os.getenv("SPACES_PUBLIC_URL")
    required_settings = {
        "SPACES_BUCKET": bucket,
        "SPACES_REGION": region,
        "SPACES_ENDPOINT": endpoint,
        "SPACES_ACCESS_KEY": access_key,
        "SPACES_SECRET_KEY": secret_key,
    }
    if require_public_url:
        required_settings["SPACES_PUBLIC_URL"] = public_url
    missing_settings = [
        key for key, value in required_settings.items() if not (value or "").strip()
    ]
    if missing_settings:
        logger.error(
            "Image storage configuration is missing: %s",
            ", ".join(missing_settings),
        )
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Image storage is not fully configured",
        )
    client = boto3.client(
        "s3",
        region_name=region,
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
    )
    return client, bucket, public_url.rstrip("/") if public_url else None


async def upload_image_data(
    image_data: bytes,
    content_type: str,
    extension: str,
    key_prefix: str,
    is_public: bool = False,
) -> tuple[str, str | None]:
    client, bucket, public_url = _spaces_client(require_public_url=is_public)
    object_key = f"{key_prefix.strip('/')}/{uuid4().hex}{extension}"
    upload_args = {
        "Bucket": bucket,
        "Key": object_key,
        "Body": image_data,
        "ContentType": content_type,
    }
    if is_public:
        upload_args["ACL"] = "public-read"
    try:
        await run_in_threadpool(partial(client.put_object, **upload_args))
    except (BotoCoreError, ClientError) as exc:
        logger.exception("Failed to upload image to object storage")
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "Could not upload image to object storage",
        ) from exc
    return object_key, f"{public_url}/{object_key}" if public_url else None


async def delete_private_objects(object_keys: list[str]) -> None:
    if not object_keys:
        return
    client, bucket, _ = _spaces_client(require_public_url=False)
    for object_key in object_keys:
        try:
            await run_in_threadpool(
                partial(client.delete_object, Bucket=bucket, Key=object_key)
            )
        except (BotoCoreError, ClientError):
            logger.exception("Failed to clean up private uploaded image")


async def create_private_download_url(object_key: str, expires_in: int = 300) -> str:
    client, bucket, _ = _spaces_client(require_public_url=False)
    try:
        return await run_in_threadpool(
            partial(
                client.generate_presigned_url,
                "get_object",
                Params={"Bucket": bucket, "Key": object_key},
                ExpiresIn=expires_in,
            )
        )
    except (BotoCoreError, ClientError) as exc:
        logger.exception("Failed to create private image download URL")
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "Could not create secure image download URL",
        ) from exc


async def upload_image(
    file: UploadFile,
    key_prefix: str,
    is_public: bool = False,
) -> tuple[str, str | None]:
    image_data, content_type, extension = await read_image_upload(file)
    return await upload_image_data(
        image_data,
        content_type,
        extension,
        key_prefix,
        is_public,
    )
