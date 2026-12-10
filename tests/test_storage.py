"""Tests for Issue #10: secure product image validation and upload."""

from unittest.mock import MagicMock
import pytest
from app.services.storage import MAX_IMAGE_BYTES, upload_product_image, validate_image_upload


def test_validate_image_upload_accepts_valid_types():
    assert validate_image_upload("image/jpeg", 1024) == "jpg"
    assert validate_image_upload("image/png", 2048) == "png"
    assert validate_image_upload("image/webp", 512) == "webp"


def test_validate_image_upload_rejects_invalid_type_or_size():
    with pytest.raises(ValueError):
        validate_image_upload("image/svg+xml", 100)
    with pytest.raises(ValueError):
        validate_image_upload("image/png", 0)
    with pytest.raises(ValueError):
        validate_image_upload("image/png", MAX_IMAGE_BYTES + 1)


def test_upload_product_image_returns_public_url():
    mock_client = MagicMock()
    mock_bucket = mock_client.storage.from_.return_value
    mock_bucket.get_public_url.return_value = "https://cdn.example.com/u1/img.png"

    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
    url = upload_product_image(mock_client, "u1", png_bytes, "image/png")
    assert url == "https://cdn.example.com/u1/img.png"
    mock_bucket.upload.assert_called_once()


def test_upload_product_image_rejects_mismatched_bytes():
    with pytest.raises(ValueError):
        upload_product_image(MagicMock(), "u1", b"not-a-png", "image/png")


def test_resolve_image_url_signs_private_storage_path():
    from app.services.storage import resolve_image_url

    mock_client = MagicMock()
    mock_client.storage.from_.return_value.create_signed_url.return_value = {
        "signedURL": "https://smpstokowukpzuijrezw.supabase.co/storage/v1/object/sign/product-images/u1/a.png?token=xyz"
    }
    raw = "https://smpstokowukpzuijrezw.supabase.co/storage/v1/object/public/product-images/u1/a.png"
    resolved = resolve_image_url(mock_client, raw)
    assert "token=xyz" in resolved
    mock_client.storage.from_.return_value.create_signed_url.assert_called_once_with("u1/a.png", 3600)
