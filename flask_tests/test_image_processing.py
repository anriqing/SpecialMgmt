from io import BytesIO

import pytest
from PIL import Image
from werkzeug.datastructures import FileStorage

from flask_app.errors import ValidationError
from flask_app.services.images import make_thumbnail, validate_image


def _image_file(fmt="PNG", size=(1200, 800), color=(200, 30, 40), filename=None):
    buffer = BytesIO()
    mode = "RGBA" if fmt == "PNG" else "RGB"
    Image.new(mode, size, color).save(buffer, format=fmt)
    buffer.seek(0)
    content_type = {
        "PNG": "image/png",
        "JPEG": "image/jpeg",
        "WEBP": "image/webp",
        "GIF": "image/gif",
    }[fmt]
    return FileStorage(
        stream=buffer,
        filename=filename or f"photo.{fmt.lower()}",
        content_type=content_type,
    )


def test_validate_image_supported_formats_and_dimensions():
    for fmt, mime in (
        ("PNG", "image/png"),
        ("JPEG", "image/jpeg"),
        ("WEBP", "image/webp"),
        ("GIF", "image/gif"),
    ):
        meta = validate_image(_image_file(fmt, size=(320, 200)))
        assert meta.format == fmt
        assert meta.mime_type == mime
        assert (meta.width, meta.height) == (320, 200)


def test_validate_image_rejects_svg_corrupt_unsupported_and_oversize():
    svg = FileStorage(
        stream=BytesIO(b"<svg xmlns='http://www.w3.org/2000/svg'></svg>"),
        filename="x.svg",
        content_type="image/svg+xml",
    )
    with pytest.raises(ValidationError, match="SVG"):
        validate_image(svg, max_mb=5)
    corrupt = FileStorage(
        stream=BytesIO(b"not really an image"),
        filename="bad.png",
        content_type="image/png",
    )
    with pytest.raises(ValidationError, match="损坏"):
        validate_image(corrupt, max_mb=5)
    bmp_buffer = BytesIO()
    Image.new("RGB", (10, 10)).save(bmp_buffer, format="BMP")
    bmp = FileStorage(stream=bmp_buffer, filename="x.bmp", content_type="image/bmp")
    with pytest.raises(ValidationError, match="仅支持"):
        validate_image(bmp, max_mb=5)
    big = _image_file("PNG", size=(10, 10))
    with pytest.raises(ValidationError, match="不能超过"):
        validate_image(big, max_mb=0)


def test_make_thumbnail_limits_edge_and_keeps_png_transparency():
    uploaded = _image_file("PNG", size=(1600, 900))
    thumb = make_thumbnail(uploaded, max_edge=480)
    thumb.seek(0)
    with Image.open(thumb) as image:
        assert image.format == "PNG"
        assert max(image.size) == 480
        assert image.mode in ("RGBA", "P", "RGB")
    assert validate_image(uploaded, max_mb=5).width == 1600


def test_exif_orientation_swaps_thumbnail_dimensions():
    buffer = BytesIO()
    image = Image.new("RGB", (400, 200), (10, 20, 30))
    exif = image.getexif()
    exif[274] = 6
    image.save(buffer, format="JPEG", exif=exif)
    buffer.seek(0)
    uploaded = FileStorage(
        stream=buffer, filename="rotated.jpg", content_type="image/jpeg"
    )
    meta = validate_image(uploaded)
    assert (meta.width, meta.height) == (200, 400)
    thumb = make_thumbnail(uploaded, max_edge=480)
    thumb.seek(0)
    with Image.open(thumb) as result:
        assert result.height > result.width
