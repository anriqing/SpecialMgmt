"""Image validation and thumbnail generation."""

from dataclasses import dataclass
from io import BytesIO

from flask import current_app, has_app_context
from werkzeug.datastructures import FileStorage
from PIL import Image, ImageOps, UnidentifiedImageError

from flask_app.errors import ValidationError

ALLOWED_IMAGE_FORMATS = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
    "GIF": "image/gif",
}
IMAGE_MAX_MB = 5
THUMBNAIL_MAX_EDGE = 480


@dataclass(frozen=True)
class ImageMeta:
    format: str
    mime_type: str
    width: int
    height: int


def _configured_max_mb():
    if has_app_context():
        return current_app.config.get("IMAGE_MAX_MB", IMAGE_MAX_MB)
    return IMAGE_MAX_MB


def file_size(uploaded_file) -> int:
    stream = getattr(uploaded_file, "stream", None)
    if stream is None:
        return getattr(uploaded_file, "size", 0) or 0
    position = stream.tell()
    stream.seek(0, 2)
    size = stream.tell()
    stream.seek(0)
    if position > size:
        stream.seek(0)
    return size


def _check_size(uploaded_file, max_mb):
    limit_mb = _configured_max_mb() if max_mb is None else max_mb
    size = file_size(uploaded_file)
    if size <= 0:
        raise ValidationError("图片为空")
    if size > limit_mb * 1024 * 1024:
        raise ValidationError(f"图片不能超过 {limit_mb} MB")


def validate_image(uploaded_file, *, max_mb=None) -> ImageMeta:
    _check_size(uploaded_file, max_mb)
    content_type = (getattr(uploaded_file, "content_type", "") or "").lower()
    if content_type == "image/svg+xml":
        raise ValidationError("不支持 SVG 图片")
    try:
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as image:
            fmt = (image.format or "").upper()
            if fmt not in ALLOWED_IMAGE_FORMATS:
                raise ValidationError("仅支持 JPG、PNG、WebP、GIF 图片")
            image.verify()
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as image:
            fmt = (image.format or "").upper()
            if fmt not in ALLOWED_IMAGE_FORMATS:
                raise ValidationError("仅支持 JPG、PNG、WebP、GIF 图片")
            transposed = ImageOps.exif_transpose(image)
            width, height = transposed.size
            if width <= 0 or height <= 0:
                raise ValidationError("图片尺寸无效")
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise ValidationError("图片文件损坏或格式不受支持")
    finally:
        uploaded_file.seek(0)
    return ImageMeta(fmt, ALLOWED_IMAGE_FORMATS[fmt], width, height)


def make_thumbnail(uploaded_file, *, max_edge=THUMBNAIL_MAX_EDGE, max_mb=None, meta=None):
    if meta is None:
        validate_image(uploaded_file, max_mb=max_mb)
    try:
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as image:
            image.seek(0)
            transposed = ImageOps.exif_transpose(image)
            transposed.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
            buffer = BytesIO()
            transposed.save(buffer, format="PNG", optimize=True)
            return FileStorage(
                stream=BytesIO(buffer.getvalue()),
                filename="thumbnail.png",
                content_type="image/png",
            )
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise ValidationError("图片缩略图生成失败")
    finally:
        uploaded_file.seek(0)
