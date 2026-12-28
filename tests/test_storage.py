"""Tests for Issue #10: secure product image validation and upload."""

from unittest.mock import MagicMock

import pytest

from app.services.storage import (
    MAX_IMAGE_BYTES,
    upload_product_image,
    validate_image_upload,
)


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


from io import BytesIO

from PIL import Image


def test_upload_product_image_returns_public_url():
    mock_client = MagicMock()
    mock_bucket = mock_client.storage.from_.return_value
    mock_bucket.get_public_url.return_value = "https://cdn.example.com/u1/img.png"

    buf = BytesIO()
    Image.new("RGB", (1, 1), color="red").save(buf, format="PNG")
    url = upload_product_image(mock_client, "u1", buf.getvalue(), "image/png")
    assert url == "https://cdn.example.com/u1/img.png"
    mock_bucket.upload.assert_called_once()


def test_upload_product_image_rejects_corrupt_pillow_image():
    with pytest.raises(ValueError, match="not a valid image"):
        upload_product_image(MagicMock(), "u1", b"\x89PNG\r\n\x1a\n" + b"\x00" * 16, "image/png")


def test_upload_product_image_rejects_mismatched_bytes():
    with pytest.raises(ValueError):
        upload_product_image(MagicMock(), "u1", b"not-a-png", "image/png")


def test_resolve_image_url_signs_private_storage_path():
    from app.services.storage import resolve_image_url

    mock_client = MagicMock()
    mock_client.storage.from_.return_value.create_signed_url.return_value = {
        "signedURL": "https://example.supabase.co/storage/v1/object/sign/product-images/u1/a.png?token=xyz"
    }
    raw = "https://example.supabase.co/storage/v1/object/public/product-images/u1/a.png"
    resolved = resolve_image_url(mock_client, raw)
    assert "token=xyz" in resolved
    mock_client.storage.from_.return_value.create_signed_url.assert_called_once_with("u1/a.png", 3600)


def test_validate_image_upload_normalizes_jpg_and_params():
    assert validate_image_upload("image/jpg", 1024) == "jpg"
    assert validate_image_upload("image/jpeg; charset=utf-8", 1024) == "jpg"


def test_upload_product_image_sniffs_octet_stream_for_valid_png():
    mock_client = MagicMock()
    mock_bucket = mock_client.storage.from_.return_value
    mock_bucket.get_public_url.return_value = "https://cdn.example.com/u1/img.png"

    buf = BytesIO()
    Image.new("RGB", (1, 1), color="blue").save(buf, format="PNG")
    url = upload_product_image(mock_client, "u1", buf.getvalue(), "application/octet-stream")
    assert url == "https://cdn.example.com/u1/img.png"
    args = mock_bucket.upload.call_args[0]
    assert args[2] == {"content-type": "image/png"}


def test_upload_product_image_rejects_svg_even_with_png_bytes():
    buf = BytesIO()
    Image.new("RGB", (1, 1), color="green").save(buf, format="PNG")
    with pytest.raises(ValueError, match="Unsupported image type"):
        upload_product_image(MagicMock(), "u1", buf.getvalue(), "image/svg+xml")


def test_get_supabase_client_sets_storage_headers_jwt():
    from types import SimpleNamespace
    from unittest.mock import patch

    from app.db import get_supabase_client

    fake_settings = SimpleNamespace(
        supabase_url="https://example.supabase.co",
        supabase_anon_key="eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoiYW5vbiJ9.sig",
        supabase_service_role_key="",
    )
    with patch("app.db.get_settings", return_value=fake_settings):
        client = get_supabase_client(use_service_role=False, access_token="user-jwt-token")
    assert client is not None
    assert client.storage._headers["authorization"] == "Bearer user-jwt-token"
    assert client.storage.from_("product-images")._headers["authorization"] == "Bearer user-jwt-token"
    assert client.storage._client.headers["authorization"] == "Bearer user-jwt-token"
