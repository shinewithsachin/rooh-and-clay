"""Photo processing (products and customer reviews): validate, normalise and re-encode every upload as WebP."""

import io
import os
import uuid
import warnings
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from fastapi import UploadFile

from .config import settings
from .errors import AppError, bad_request

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
FULL_SIZE = 1600  # longest edge for product pages
SMALL_SIZE = 640  # longest edge for cards, bag and admin thumbnails

# Refuse "decompression bombs": tiny files that expand to enormous bitmaps.
Image.MAX_IMAGE_PIXELS = 50_000_000
warnings.simplefilter("error", Image.DecompressionBombWarning)

PRODUCTS_DIR = "products"
REVIEWS_DIR = "reviews"


@dataclass(frozen=True)
class SavedImage:
    url: str
    width: int
    height: int


def upload_folder(kind: str) -> Path:
    path = settings.upload_dir / kind
    path.mkdir(parents=True, exist_ok=True)
    return path


def products_dir() -> Path:
    return upload_folder(PRODUCTS_DIR)


async def read_upload(file: UploadFile) -> bytes:
    """The uploaded file's bytes, refusing empty files and anything over the size limit."""
    limit = settings.max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if not data:
        raise bad_request("The file is empty")
    if len(data) > limit:
        raise AppError(413, "PAYLOAD_TOO_LARGE", f"Photos can be up to {settings.max_upload_mb} MB")
    return data


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _encode(img: Image.Image, longest_edge: int) -> bytes:
    copy = img.copy()
    copy.thumbnail((longest_edge, longest_edge), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    copy.save(out, "WEBP", quality=82, method=6)
    return out.getvalue()


def process_upload(data: bytes, kind: str = PRODUCTS_DIR) -> SavedImage:
    """
    Runs in a worker thread. Re-encoding (never storing the original bytes) means the
    saved file is always a clean image: metadata such as phone GPS location is stripped
    and nothing but pixels can survive, so a disguised script or HTML file is neutralised.
    """
    try:
        with Image.open(io.BytesIO(data)) as probe:
            fmt = probe.format
        if fmt not in ALLOWED_FORMATS:
            raise bad_request("Upload a JPEG, PNG or WebP photo")
        with Image.open(io.BytesIO(data)) as img:
            img.load()
            img = ImageOps.exif_transpose(img)  # respect the phone's rotation
            img = img.convert("RGBA" if img.mode in ("RGBA", "LA", "P") else "RGB")
    except AppError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise bad_request("This image is too large in pixel size. Please resize it below 50 megapixels.") from None
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
        raise bad_request("That file is not a readable image") from None

    if min(img.size) < 200:
        raise bad_request("Photo is too small. Use at least 200 × 200 pixels.")

    name = uuid.uuid4().hex
    folder = upload_folder(kind)
    full = _encode(img, FULL_SIZE)
    small = _encode(img, SMALL_SIZE)
    _write_atomic(folder / f"{name}.webp", full)
    _write_atomic(folder / f"{name}-sm.webp", small)

    with Image.open(io.BytesIO(full)) as saved:
        width, height = saved.size
    return SavedImage(url=f"/uploads/{kind}/{name}.webp", width=width, height=height)
