import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi import HTTPException, UploadFile
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from starlette.datastructures import Headers

from app.database import Base
from app.models import Prize
from app.routers.admin import replace_prize_image
from app.services.prize_images import MAX_IMAGE_BYTES, destroy_image, read_and_validate_image, storage_config, upload_image
from app.config import settings


def upload_file(contents: bytes, filename="prize.png", content_type="image/png") -> UploadFile:
    return UploadFile(file=BytesIO(contents), filename=filename, headers=Headers({"content-type": content_type}))


def valid_png() -> bytes:
    output = BytesIO()
    Image.new("RGB", (8, 8), color=(109, 74, 255)).save(output, format="PNG")
    return output.getvalue()


class PrizeImageValidationTests(unittest.IsolatedAsyncioTestCase):
    async def test_accepts_a_valid_supported_image(self):
        stream, detected_format = await read_and_validate_image(upload_file(valid_png()))
        self.assertEqual(detected_format, "png")
        self.assertTrue(stream.getvalue().startswith(b"\x89PNG"))

    async def test_rejects_invalid_type_oversize_and_fake_images(self):
        cases = [
            (upload_file(valid_png(), "prize.gif", "image/gif"), 415),
            (upload_file(b"x" * (MAX_IMAGE_BYTES + 1)), 413),
            (upload_file(b"not really an image"), 415),
        ]
        for candidate, expected_status in cases:
            with self.subTest(status=expected_status), self.assertRaises(HTTPException) as error:
                await read_and_validate_image(candidate)
            self.assertEqual(error.exception.status_code, expected_status)


class PrizeImagePersistenceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database_path = Path(self.temp_dir.name) / "images.db"
        self.engine = create_engine(f"sqlite:///{database_path}", connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        self.prize = Prize(slug="image-prize", title="Image Prize", total_entries=10)
        self.db.add(self.prize)
        self.db.commit()
        self.db.refresh(self.prize)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()
        self.temp_dir.cleanup()

    async def test_upload_and_replacement_store_url_and_remove_previous_asset(self):
        with patch("app.routers.admin.upload_image", return_value=("https://demo.supabase.co/storage/v1/object/public/prize-images/prizes/first.png", "prizes/first.png")), \
             patch("app.routers.admin.destroy_image") as destroy:
            first = await replace_prize_image(self.prize.id, upload_file(valid_png()), self.db)
        self.assertEqual(first.image_url, "https://demo.supabase.co/storage/v1/object/public/prize-images/prizes/first.png")
        destroy.assert_not_called()

        with patch("app.routers.admin.upload_image", return_value=("https://demo.supabase.co/storage/v1/object/public/prize-images/prizes/second.webp", "prizes/second.webp")), \
             patch("app.routers.admin.destroy_image") as destroy:
            second = await replace_prize_image(self.prize.id, upload_file(valid_png()), self.db)
        self.assertEqual(second.image_url, "https://demo.supabase.co/storage/v1/object/public/prize-images/prizes/second.webp")
        destroy.assert_called_once_with("prizes/first.png")
        stored = self.db.get(Prize, self.prize.id)
        self.assertEqual(stored.image_public_id, "prizes/second.webp")


class SupabaseStorageAdapterTests(unittest.TestCase):
    def configured_storage(self):
        return (
            patch.object(settings, "supabase_url", "https://demo.supabase.co"),
            patch.object(settings, "supabase_secret_key", "server-only-secret-key"),
            patch.object(settings, "supabase_storage_bucket", "prize-images"),
        )

    def test_upload_uses_server_credentials_and_returns_public_url_and_path(self):
        response = MagicMock()
        response.__enter__.return_value.status = 200
        patches = self.configured_storage()
        with patches[0], patches[1], patches[2], patch("app.services.prize_images.urlopen", return_value=response) as open_url:
            public_url, object_path = upload_image(BytesIO(b"validated-image"), "webp")

        request = open_url.call_args.args[0]
        headers = dict(request.header_items())
        self.assertEqual(request.method, "POST")
        self.assertNotIn("Authorization", headers)
        self.assertEqual(headers["Apikey"], "server-only-secret-key")
        self.assertEqual(headers["Content-type"], "image/webp")
        self.assertTrue(object_path.startswith("prizes/"))
        self.assertTrue(object_path.endswith(".webp"))
        self.assertEqual(public_url, f"https://demo.supabase.co/storage/v1/object/public/prize-images/{object_path}")
        self.assertNotIn("server-only-secret-key", public_url)

    def test_missing_storage_credentials_fail_only_when_storage_is_used(self):
        with patch.object(settings, "supabase_url", None), patch.object(settings, "supabase_secret_key", None):
            with self.assertRaises(HTTPException) as error:
                storage_config()
        self.assertEqual(error.exception.status_code, 503)

    def test_delete_uses_the_storage_api_for_the_saved_object_path(self):
        response = MagicMock()
        response.__enter__.return_value.status = 200
        patches = self.configured_storage()
        with patches[0], patches[1], patches[2], patch("app.services.prize_images.urlopen", return_value=response) as open_url:
            destroy_image("prizes/old image.png")

        request = open_url.call_args.args[0]
        self.assertEqual(request.method, "DELETE")
        self.assertTrue(request.full_url.endswith("/storage/v1/object/prize-images/prizes/old%20image.png"))


if __name__ == "__main__":
    unittest.main()
