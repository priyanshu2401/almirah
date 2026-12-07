"""Background removal: cut the garment out of its photo.

Uses rembg (https://github.com/danielgatis/rembg), which runs locally. The model
(BG_MODEL, default "u2net", ~176 MB) downloads automatically on first use to
~/.u2net/ and is then loaded once per server process.

The result is a transparent WebP, cropped to the garment with a little padding.
"""
from __future__ import annotations

import io
import logging
import threading

from django.conf import settings
from PIL import Image, ImageOps

logger = logging.getLogger(__name__)

MAX_SIDE = 1400  # processing size: plenty for a phone screen, ~1 s on a laptop CPU
ALPHA_FLOOR = 24  # drop faint leftovers from the background
PADDING = 0.04  # space around the garment after cropping, as a share of its size
MIN_COVERAGE = 0.03  # less than this: the model found nothing useful
MAX_COVERAGE = 0.97  # more than this: the model kept the whole photo

_session = None
_session_lock = threading.Lock()


class CutoutError(Exception):
    """Raised when the background could not be removed."""


class CutoutUnavailable(CutoutError):
    """Raised when background removal is switched off or not installed."""


def cutout_enabled() -> bool:
    if not settings.BG_REMOVAL:
        return False
    try:
        import rembg  # noqa: F401
    except ImportError:
        return False
    return True


def _get_session():
    global _session
    with _session_lock:
        if _session is None:
            from rembg import new_session

            logger.info("Loading background removal model %s (first run downloads it)", settings.BG_MODEL)
            _session = new_session(settings.BG_MODEL)
        return _session


def _remove(img: Image.Image) -> Image.Image:
    """Run the model. Returns an RGBA image the same size as the input."""
    from rembg import remove

    return remove(img, session=_get_session(), post_process_mask=True)


def cut_out(file_obj) -> bytes:
    """Return WebP bytes of the garment on a transparent background."""
    if not cutout_enabled():
        raise CutoutUnavailable("Background removal is switched off or rembg is not installed.")

    try:
        file_obj.seek(0)
        img = ImageOps.exif_transpose(Image.open(file_obj)).convert("RGB")
    except Exception as exc:
        raise CutoutError(f"Could not read the image: {exc}") from exc
    img.thumbnail((MAX_SIDE, MAX_SIDE))

    try:
        out = _remove(img).convert("RGBA")
    except Exception as exc:
        logger.warning("Background removal failed: %s", exc)
        raise CutoutError(f"Background removal failed: {exc}") from exc

    # Clean faint pixels, then check the model actually found a garment.
    alpha = out.getchannel("A").point(lambda v: 0 if v < ALPHA_FLOOR else v)
    out.putalpha(alpha)
    hist = alpha.histogram()
    coverage = sum(hist[128:]) / (alpha.width * alpha.height)
    if not MIN_COVERAGE <= coverage <= MAX_COVERAGE:
        raise CutoutError(f"Couldn't separate the garment from the background (coverage {coverage:.0%}).")

    # Crop to the garment with some breathing room.
    left, top, right, bottom = alpha.getbbox()
    pad_x = int((right - left) * PADDING)
    pad_y = int((bottom - top) * PADDING)
    box = (
        max(0, left - pad_x),
        max(0, top - pad_y),
        min(out.width, right + pad_x),
        min(out.height, bottom + pad_y),
    )
    out = out.crop(box)

    buf = io.BytesIO()
    out.save(buf, format="WEBP", quality=88, method=4)
    return buf.getvalue()
