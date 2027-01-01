from io import BytesIO

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from PIL import Image


def image_bytes(size=(20, 10), fmt="PNG"):
    buffer = BytesIO()
    Image.new("RGB", size, (199, 0, 11)).save(buffer, format=fmt)
    return buffer.getvalue()


class ImageProcessingTests(SimpleTestCase):
    def test_validate_image_returns_dimensions_and_mime(self):
        from initiatives.services.images import validate_image

        meta = validate_image(
            SimpleUploadedFile("a.png", image_bytes((40, 25)), content_type="image/png")
        )
        self.assertEqual(meta.format, "PNG")
        self.assertEqual(meta.mime_type, "image/png")
        self.assertEqual((meta.width, meta.height), (40, 25))

    def test_validate_image_rejects_empty_oversize_svg_and_fake_image(self):
        from initiatives.services.images import validate_image

        with self.assertRaisesMessage(ValidationError, "图片为空"):
            validate_image(SimpleUploadedFile("a.png", b"", content_type="image/png"))
        with self.assertRaisesMessage(ValidationError, "图片不能超过 1 MB"):
            validate_image(
                SimpleUploadedFile("a.png", b"x" * (1024 * 1024 + 1), content_type="image/png"),
                max_mb=1,
            )
        with self.assertRaises(ValidationError):
            validate_image(
                SimpleUploadedFile("a.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>", content_type="image/svg+xml")
            )
        with self.assertRaises(ValidationError):
            validate_image(
                SimpleUploadedFile("fake.png", b"<html>not an image</html>", content_type="image/png")
            )

    def test_make_thumbnail_limits_long_edge(self):
        from initiatives.services.images import make_thumbnail

        uploaded = SimpleUploadedFile("wide.png", image_bytes((1000, 500)), content_type="image/png")
        thumb = make_thumbnail(uploaded, max_edge=480)
        self.assertIsNotNone(thumb)
        thumb_image = Image.open(BytesIO(thumb.read()))
        self.assertLessEqual(max(thumb_image.size), 480)
        self.assertEqual(thumb_image.size, (480, 240))

    def test_make_thumbnail_respects_custom_max_mb(self):
        from initiatives.services.images import make_thumbnail

        data = image_bytes((40, 25)) + b"\0" * (6 * 1024 * 1024)
        uploaded = SimpleUploadedFile("big.png", data, content_type="image/png")
        thumb = make_thumbnail(uploaded, max_mb=10)
        self.assertIsNotNone(thumb)
