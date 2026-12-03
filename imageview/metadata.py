"""Best-effort EXIF extraction for RAW and standard image files.

The culling screen only needs a handful of fields, so this module deliberately
reads the header once (exifread) and turns everything into display strings.  It
never raises for a malformed file: missing metadata simply becomes an em dash.
"""

from __future__ import annotations

import datetime as _dt
import logging
import os
from fractions import Fraction
from pathlib import Path
from typing import Any, Dict, Optional

try:
    import exifread

    # exifread warns loudly for formats that simply have no EXIF (PNG, WebP).
    logging.getLogger("exifread").setLevel(logging.ERROR)
except Exception:  # pragma: no cover - optional at runtime
    exifread = None


DASH = "—"


def _ratio(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        if hasattr(value, "num") and hasattr(value, "den"):
            num = float(value.num)
            den = float(value.den)
            return num / den if den else None
        text = str(value).strip()
        if not text:
            return None
        if "/" in text:
            return float(Fraction(text))
        return float(text)
    except Exception:
        return None


def _first(tags: Dict[str, Any], *names: str) -> Any:
    for name in names:
        if name in tags and str(tags[name]).strip():
            return tags[name]
    return None


def format_shutter(value: Any) -> str:
    seconds = _ratio(value)
    if seconds is None or seconds <= 0:
        return DASH
    if seconds >= 1.0:
        return f"{seconds:g} s"
    inv = int(round(1.0 / seconds))
    return f"1/{inv} s"


def format_aperture(value: Any) -> str:
    number = _ratio(value)
    if number is None or number <= 0:
        return DASH
    return f"f/{number:.1f}".rstrip("0").rstrip(".")


def format_focal(value: Any) -> str:
    number = _ratio(value)
    if number is None or number <= 0:
        return DASH
    return f"{number:g} mm"


def format_ev(value: Any) -> str:
    number = _ratio(value)
    if number is None:
        return DASH
    if abs(number) < 0.05:
        return "0 EV"
    return f"{number:+.1f} EV"


def format_date(value: Any) -> str:
    if value is None:
        return DASH
    text = str(value).strip()
    if not text:
        return DASH
    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y:%m:%d %H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            return _dt.datetime.strptime(text, fmt).strftime("%Y-%m-%d  %H:%M")
        except ValueError:
            continue
    return text


def _clean_make(make: str) -> str:
    text = str(make or "").strip()
    aliases = {
        "NIKON CORPORATION": "Nikon",
        "OLYMPUS IMAGING CORP.": "Olympus",
        "OLYMPUS CORPORATION": "Olympus",
        "Panasonic": "Panasonic",
        "FUJIFILM": "Fujifilm",
        "SONY": "Sony",
        "Canon": "Canon",
        "PENTAX": "Pentax",
        "SIGMA": "Sigma",
        "HASSELBLAD": "Hasselblad",
    }
    upper = text.upper()
    for key, label in aliases.items():
        if upper == key.upper() or upper.startswith(key.upper()):
            return label
    return text


def _clean_model(make: str, model: str) -> str:
    text = str(model or "").strip()
    if not text:
        return DASH
    make_clean = _clean_make(make)
    if make_clean and text.upper().startswith(make_clean.upper()):
        text = text[len(make_clean):].strip()
    # Nikon bodies are usually stored as "NIKON D850" after make cleanup.
    if make_clean == "Nikon" and text.upper().startswith("NIKON "):
        text = text[6:].strip()
    return text or DASH


def _camera_name(make: Any, model: Any) -> str:
    make_text = _clean_make(str(make or ""))
    model_text = _clean_model(str(make or ""), str(model or ""))
    if model_text == DASH:
        return make_text or DASH
    if make_text and not model_text.upper().startswith(make_text.upper()):
        return f"{make_text} {model_text}".strip()
    return model_text


def read_exif(path: str) -> Dict[str, Any]:
    """Return display-ready metadata from an image/RAW header."""
    result: Dict[str, Any] = {
        "camera": DASH,
        "lens": DASH,
        "date": DASH,
        "iso": DASH,
        "aperture": DASH,
        "shutter": DASH,
        "focal": DASH,
        "ev": DASH,
        "artist": DASH,
    }
    if exifread is None or not os.path.isfile(path):
        return result
    try:
        with open(path, "rb") as handle:
            tags = exifread.process_file(handle, details=False, strict=False)
    except Exception:
        return result

    try:
        make = _first(tags, "Image Make", "EXIF Make", "Thumbnail Make")
        model = _first(tags, "Image Model", "EXIF Model", "Thumbnail Model")
        result["camera"] = _camera_name(make, model)
        lens = _first(
            tags,
            "EXIF LensModel",
            "EXIF LensType",
            "MakerNote LensModel",
            "EXIF LensSpecification",
        )
        if lens is not None:
            result["lens"] = str(lens).strip().strip("\x00") or DASH
        result["date"] = format_date(
            _first(tags, "EXIF DateTimeOriginal", "Image DateTime", "EXIF DateTimeDigitized")
        )
        result["iso"] = str(_first(tags, "EXIF ISOSpeedRatings", "EXIF ISO") or DASH)
        result["aperture"] = format_aperture(_first(tags, "EXIF FNumber", "EXIF ApertureValue"))
        result["shutter"] = format_shutter(_first(tags, "EXIF ExposureTime", "EXIF ShutterSpeedValue"))
        result["focal"] = format_focal(
            _first(tags, "EXIF FocalLength", "EXIF FocalLengthIn35mmFilm")
        )
        result["ev"] = format_ev(_first(tags, "EXIF ExposureBiasValue", "EXIF BrightnessValue"))
        artist = _first(tags, "Image Artist", "EXIF Artist")
        if artist is not None:
            result["artist"] = str(artist).strip() or DASH
    except Exception:
        pass
    return result


def read_capture_timestamp(path: str) -> Optional[float]:
    """Return capture time as a Unix timestamp, or None when EXIF is absent."""
    if exifread is None or not os.path.isfile(path):
        return None
    try:
        with open(path, "rb") as handle:
            tags = exifread.process_file(handle, details=False, strict=False)
    except Exception:
        return None
    raw = _first(tags, "EXIF DateTimeOriginal", "Image DateTimeOriginal", "Image DateTime")
    if raw is None:
        return None
    text = str(raw).strip()
    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            value = _dt.datetime.strptime(text, fmt)
            subsec = _first(tags, "EXIF SubSecTimeOriginal", "EXIF SubSecTime")
            if subsec is not None:
                digits = "".join(ch for ch in str(subsec) if ch.isdigit())[:6]
                if digits:
                    value = value.replace(microsecond=int(digits.ljust(6, "0")))
            return value.timestamp()
        except ValueError:
            continue
    return None


def read_basic_file_info(path: str) -> Dict[str, Any]:
    p = Path(path)
    try:
        stat = p.stat()
        size = stat.st_size
        mtime = _dt.datetime.fromtimestamp(stat.st_mtime)
        modified = mtime.strftime("%Y-%m-%d  %H:%M")
    except OSError:
        size = 0
        modified = DASH
    return {
        "name": p.name,
        "stem": p.stem,
        "path": str(p),
        "folder": str(p.parent),
        "size_bytes": size,
        "modified": modified,
    }
