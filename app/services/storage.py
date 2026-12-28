"""Secure product image validation and Supabase Storage upload."""

import logging
import uuid
from io import BytesIO

from PIL import Image, UnidentifiedImageError

logger = logging.getLogger(__name__)

ALLOWED_IMAGE_TYPES = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}
MAX_IMAGE_BYTES = 2 * 1024 * 1024  # 2 MB
BUCKET_NAME = "product-images"


def _normalize_content_type(content_type: str) -> str:
    raw = (content_type or "").split(";", 1)[0].strip().lower()
    if raw == "image/jpg":
        return "image/jpeg"
    return raw


def _detect_mime_from_bytes(content: bytes) -> str | None:
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    return None


def validate_image_upload(content_type: str, size_bytes: int) -> str:
    """Validate MIME type and file size; return canonical extension."""
    ext = ALLOWED_IMAGE_TYPES.get(_normalize_content_type(content_type))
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
) -> str | None:
    """Validate and upload a product image to Supabase Storage."""
    canonical_mime = _normalize_content_type(content_type)
    if canonical_mime in ("", "application/octet-stream"):
        sniffed = _detect_mime_from_bytes(content)
        if sniffed:
            canonical_mime = sniffed
    ext = validate_image_upload(canonical_mime, len(content))
    if not _has_valid_signature(content, ext):
        raise ValueError("Image content does not match the declared file type.")
    try:
        with Image.open(BytesIO(content)) as img:
            img.verify()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError("Uploaded file is not a valid image.") from exc
    if client is None:
        return None
    object_path = f"{user_id}/{uuid.uuid4().hex}.{ext}"
    try:
        client.storage.from_(BUCKET_NAME).upload(
            object_path, content, {"content-type": canonical_mime}
        )
        return client.storage.from_(BUCKET_NAME).get_public_url(object_path)
    except Exception as exc:
        logger.warning("Failed to upload product image: %s", exc)
        return None


def resolve_image_url(client, raw_url: str, expires_in: int = 3600) -> str:
    """Return a browser-accessible URL, signing private Supabase Storage paths."""
    url = (raw_url or "").strip()
    if not url:
        return ""
    if client is None:
        return url

    marker = f"/{BUCKET_NAME}/"
    obj_path = ""
    if marker in url and "/storage/v1/object/" in url:
        obj_path = url.split(marker, 1)[1].split("?", 1)[0]
    elif not url.startswith(("http://", "https://", "/")):
        obj_path = url

    if obj_path:
        try:
            signed = client.storage.from_(BUCKET_NAME).create_signed_url(obj_path, expires_in)
            if isinstance(signed, dict) and signed.get("signedURL"):
                return signed["signedURL"]
        except Exception as exc:
            logger.warning("Failed to sign product image URL: %s", exc)
    return url
