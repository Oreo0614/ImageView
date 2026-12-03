"""Supported file types and small path helpers used across ImageView."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Iterable, List

APP_NAME = "ImageView"
APP_VERSION = "1.2.1"
ORG_NAME = "ImageView"

# LibRaw-supported camera RAW formats.  Keeping this list explicit means a
# dropped .txt or .psd never lands in the filmstrip.
RAW_EXTENSIONS = {
    ".3fr", ".ari", ".arw", ".bay", ".cr2", ".cr3", ".crw", ".dcr", ".dng",
    ".erf", ".fff", ".gpr", ".iiq", ".k25", ".kdc", ".mef", ".mos", ".mrw",
    ".nef", ".nrw", ".orf", ".pef", ".raf", ".raw", ".rw2", ".rwl", ".sr2",
    ".srf", ".srw", ".x3f",
}

# Formats decoded by Pillow / pillow-heif.  GIF is included even though it is
# an animation format: the first frame is a perfectly good contact sheet.
COMMON_EXTENSIONS = {
    ".jpg", ".jpeg", ".jpe", ".jfif", ".png", ".webp", ".bmp", ".tif",
    ".tiff", ".gif", ".heic", ".heif", ".avif",
}

SUPPORTED_EXTENSIONS = RAW_EXTENSIONS | COMMON_EXTENSIONS

RAW_LABELS = {
    ".arw": "Sony RAW",
    ".sr2": "Sony RAW",
    ".srf": "Sony RAW",
    ".cr2": "Canon RAW",
    ".cr3": "Canon RAW",
    ".crw": "Canon RAW",
    ".nef": "Nikon RAW",
    ".nrw": "Nikon RAW",
    ".raf": "Fujifilm RAW",
    ".orf": "Olympus RAW",
    ".rw2": "Panasonic RAW",
    ".pef": "Pentax RAW",
    ".dng": "DNG",
    ".x3f": "Sigma RAW",
    ".iiq": "Phase One RAW",
}

# Open-with registration / file dialog patterns.
FILE_DIALOG_FILTER = (
    "所有支持的图片 (*.arw *.sr2 *.srf *.cr2 *.cr3 *.crw *.nef *.nrw *.raf "
    "*.orf *.rw2 *.pef *.dng *.3fr *.ari *.bay *.dcr *.erf *.fff *.gpr "
    "*.iiq *.k25 *.kdc *.mef *.mos *.mrw *.raw *.rwl *.x3f "
    "*.jpg *.jpeg *.jpe *.jfif *.png *.webp *.bmp *.tif *.tiff *.gif "
    "*.heic *.heif *.avif);;"
    "RAW 照片 (*.arw *.sr2 *.srf *.cr2 *.cr3 *.crw *.nef *.nrw *.raf *.orf "
    "*.rw2 *.pef *.dng *.3fr *.ari *.bay *.dcr *.erf *.fff *.gpr *.iiq *.k25 "
    "*.kdc *.mef *.mos *.mrw *.raw *.rwl *.x3f);;"
    "普通图片 (*.jpg *.jpeg *.jpe *.jfif *.png *.webp *.bmp *.tif *.tiff *.gif "
    "*.heic *.heif *.avif);;所有文件 (*.*)"
)

_RAW_NAMES = " / ".join(
    ["ARW", "CR2", "CR3", "NEF", "RAF", "ORF", "RW2", "PEF", "DNG", "SRW"]
)

_NAT_RE = re.compile(r"(\d+)")


def is_raw(path: str | os.PathLike[str]) -> bool:
    return Path(path).suffix.lower() in RAW_EXTENSIONS


def is_jpeg(path: str | os.PathLike[str]) -> bool:
    return Path(path).suffix.lower() in {".jpg", ".jpeg", ".jpe", ".jfif"}


def is_supported(path: str | os.PathLike[str]) -> bool:
    return Path(path).suffix.lower() in SUPPORTED_EXTENSIONS


def natural_key(value: str) -> list:
    """Sort DSC_2 before DSC_10, with a stable case-insensitive fallback."""
    name = os.path.basename(value).casefold()
    parts = _NAT_RE.split(name)
    return [int(part) if part.isdigit() else part for part in parts]


def format_badge(path: str) -> str:
    suffix = Path(path).suffix.lower().lstrip(".")
    return (suffix or "IMG").upper()


def format_label(path: str) -> str:
    suffix = Path(path).suffix.lower()
    return RAW_LABELS.get(suffix, "RAW" if suffix in RAW_EXTENSIONS else suffix.lstrip(".").upper())


def human_size(num_bytes: int) -> str:
    size = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.1f} {unit}" if size < 100 else f"{size:.0f} {unit}"
        size /= 1024.0
    return f"{size:.1f} TB"


def unique_paths(paths: Iterable[str]) -> List[str]:
    seen = set()
    result = []
    for raw_path in paths:
        if not raw_path:
            continue
        path = os.path.abspath(os.path.expanduser(raw_path))
        key = os.path.normcase(path)
        if key in seen:
            continue
        seen.add(key)
        result.append(path)
    return result
