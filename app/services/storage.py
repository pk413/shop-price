"""Secure product image validation and Supabase Storage upload."""

import logging
import uuid
from typing import Optional

logger = logging.getLogger(__name__)

ALLOWED_IMAGE_TYPES = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}
MAX_IMAGE_BYTES = 2 * 1024 * 1024  # 2 MB
BUCKET_NAME = "product-images"


def validate_image_upload(content_type: str, size_bytes: int) -> str:
    """Validate MIME type and file size; return canonical extension."""
    ext = ALLOWED_IMAGE_TYPES.get((content_type or "").lower())
    if not ext:
        raise ValueError("Unsupported image type. Use JPEG, PNG, or WebP.")
    if size_bytes <= 0 or size_bytes > MAX_IMAGE_BYTES:
        raise ValueError("Image size must be between 1 byte and 2 MB.")
    return ext


def _has_valid_signature(content: bytes, ext: str) -> bool:
    if ext == "png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == "jpg":
        return content.startswith(b"\xff\xd8\xff")
    if ext == "webp":
        return len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP"
    return False


def upload_product_image(
    client, user_id: str, content: bytes, content_type: str
) -> Optional[str]:
    """Validate and upload a product image to Supabase Storage."""
    ext = validate_image_upload(content_type, len(content))
    if not _has_valid_signature(content, ext):
        raise ValueError("Image content does not match the declared file type.")
    if client is None:
        return None
    object_path = f"{user_id}/{uuid.uuid4().hex}.{ext}"
    try:
        client.storage.from_(BUCKET_NAME).upload(
            object_path, content, {"content-type": content_type}
        )
        return client.storage.from_(BUCKET_NAME).get_public_url(object_path)
    except Exception as exc:
        logger.warning("Failed to upload product image: %s", exc)
        return None
