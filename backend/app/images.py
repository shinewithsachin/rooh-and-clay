"""
Photo processing (products and customer reviews): validate, normalise and re-encode every upload
as WebP in two sizes, then store both in the database (table `media`). They are served at
/uploads/<kind>/<name>.webp and /uploads/<kind>/<name>-sm.webp, so URLs look the same as when
photos lived on disk, but they survive hosts without a persistent disk and are backed up with the data.
"""

import io
import re
import uuid
import warnings
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy.ext.asyncio import AsyncSession

from fastapi import UploadFile

from .config import settings
from .errors import AppError, bad_request
from .models import Media

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
FULL_SIZE = 1600  # longest edge for product pages
SMALL_SIZE = 640  # longest edge for cards, bag and admin thumbnails

# Refuse "decompression bombs": tiny files that expand to enormous bitmaps.
Image.MAX_IMAGE_PIXELS = 50_000_000
warnings.simplefilter("error", Image.DecompressionBombWarning)

PRODUCTS_DIR = "products"
REVIEWS_DIR = "reviews"
KINDS = (PRODUCTS_DIR, REVIEWS_DIR)
# A stored file name: 32 hex characters, "-sm" for the small size, always WebP.
MEDIA_NAME = re.compile(r"[0-9a-f]{32}(-sm)?\.webp")


@dataclass(frozen=True)
class SavedImage:
    url: str
    width: int
    height: int


@dataclass(frozen=True)
class ProcessedImage:
    """Both encoded sizes of one upload, ready to store."""

    kind: str
    name: str
    full: bytes
    small: bytes
    width: int
    height: int

    @property
    def url(self) -> str:
        return f"/uploads/{self.kind}/{self.name}.webp"


def media_key(kind: str, filename: str) -> str:
    """The `media.key` for a file served at /uploads/<kind>/<filename>."""
    return f"{kind}/{filename}"


async def read_upload(file: UploadFile) -> bytes:
    """The uploaded file's bytes, refusing empty files and anything over the size limit."""
    limit = settings.max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if not data:
        raise bad_request("The file is empty")
    if len(data) > limit:
        raise AppError(413, "PAYLOAD_TOO_LARGE", f"Photos can be up to {settings.max_upload_mb} MB")
    return data


def _encode(img: Image.Image, longest_edge: int) -> bytes:
    copy = img.copy()
    copy.thumbnail((longest_edge, longest_edge), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    copy.save(out, "WEBP", quality=82, method=6)
    return out.getvalue()


def process_upload(data: bytes, kind: str = PRODUCTS_DIR) -> ProcessedImage:
    """
    Runs in a worker thread. Re-encoding (never storing the original bytes) means the
    stored file is always a clean image: metadata such as phone GPS location is stripped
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

    full = _encode(img, FULL_SIZE)
    small = _encode(img, SMALL_SIZE)
    with Image.open(io.BytesIO(full)) as saved:
        width, height = saved.size
    return ProcessedImage(kind=kind, name=uuid.uuid4().hex, full=full, small=small, width=width, height=height)


async def store_image(session: AsyncSession, image: ProcessedImage) -> SavedImage:
    """Saves both sizes and returns the public URL of the full-size photo."""
    session.add_all(
        [
            Media(key=media_key(image.kind, f"{image.name}.webp"), data=image.full),
            Media(key=media_key(image.kind, f"{image.name}-sm.webp"), data=image.small),
        ]
    )
    await session.commit()
    return SavedImage(url=image.url, width=image.width, height=image.height)
