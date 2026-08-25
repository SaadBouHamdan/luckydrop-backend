from io import BytesIO
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError

from ..config import settings


MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 25_000_000
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
FORMAT_CONTENT_TYPES = {"jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
BUCKET_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")


def storage_config() -> tuple[str, str, str]:
    if not settings.supabase_url or not settings.supabase_secret_key:
        raise HTTPException(status_code=503, detail="Prize image uploads are not configured")
    base_url = settings.supabase_url.rstrip("/")
    if not base_url.startswith("https://"):
        raise HTTPException(status_code=503, detail="SUPABASE_URL must use HTTPS")
    if not BUCKET_PATTERN.fullmatch(settings.supabase_storage_bucket):
        raise HTTPException(status_code=503, detail="SUPABASE_STORAGE_BUCKET is invalid")
    return base_url, settings.supabase_secret_key, settings.supabase_storage_bucket


async def read_and_validate_image(file: UploadFile) -> tuple[BytesIO, str]:
    filename = file.filename or "upload"
    extension = Path(filename).suffix.lower()
    if file.content_type not in ALLOWED_CONTENT_TYPES or extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Upload a JPG, JPEG, PNG, or WebP image")

    contents = await file.read(MAX_IMAGE_BYTES + 1)
    await file.close()
    if not contents:
        raise HTTPException(status_code=422, detail="The selected image is empty")
    if len(contents) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Prize images must be 5 MB or smaller")

    try:
        with Image.open(BytesIO(contents)) as image:
            detected_format = image.format
            width, height = image.size
            if width * height > MAX_IMAGE_PIXELS:
                raise HTTPException(status_code=413, detail="Prize images may not exceed 25 megapixels")
            image.verify()
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise HTTPException(status_code=415, detail="The selected file is not a valid image") from exc
    if detected_format not in ALLOWED_FORMATS:
        raise HTTPException(status_code=415, detail="Upload a JPG, JPEG, PNG, or WebP image")

    return BytesIO(contents), detected_format.lower()


def storage_headers(secret_key: str, content_type: str | None = None) -> dict[str, str]:
    headers = {"apikey": secret_key}
    if content_type:
        headers.update({"Content-Type": content_type, "cache-control": "3600", "x-upsert": "false"})
    return headers


def upload_image(stream: BytesIO, image_format: str = "png") -> tuple[str, str]:
    base_url, secret_key, bucket = storage_config()
    extension = "jpg" if image_format == "jpeg" else image_format
    content_type = FORMAT_CONTENT_TYPES.get(image_format)
    if not content_type:
        raise HTTPException(status_code=415, detail="Unsupported image format")
    object_path = f"prizes/{uuid4().hex}.{extension}"
    encoded_object = quote(f"{bucket}/{object_path}", safe="/")
    request = Request(
        f"{base_url}/storage/v1/object/{encoded_object}",
        data=stream.getvalue(),
        headers=storage_headers(secret_key, content_type),
        method="POST",
    )
    try:
        with urlopen(request, timeout=30) as response:
            if response.status not in {200, 201}:
                raise HTTPException(status_code=502, detail="Supabase Storage could not upload the prize image")
    except (HTTPError, URLError, TimeoutError) as exc:
        raise HTTPException(status_code=502, detail="Supabase Storage could not upload the prize image") from exc

    public_url = f"{base_url}/storage/v1/object/public/{encoded_object}"
    return public_url, object_path


def destroy_image(object_path: str) -> None:
    base_url, secret_key, bucket = storage_config()
    encoded_object = quote(f"{bucket}/{object_path}", safe="/")
    request = Request(
        f"{base_url}/storage/v1/object/{encoded_object}",
        headers=storage_headers(secret_key),
        method="DELETE",
    )
    try:
        with urlopen(request, timeout=30) as response:
            if response.status not in {200, 204}:
                raise RuntimeError("Supabase Storage returned an unexpected delete response")
    except (HTTPError, URLError, TimeoutError) as exc:
        raise RuntimeError("Supabase Storage could not delete the prize image") from exc
