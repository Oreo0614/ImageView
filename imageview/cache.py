"""Persistent thumbnail cache for fast large-folder browsing."""

from __future__ import annotations

import hashlib
import os
import threading
from pathlib import Path
from typing import Optional, Tuple

from PyQt5.QtGui import QImage

CACHE_VERSION = "v2"


def default_cache_root() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "ImageView" / "cache" / "thumbs"


class ThumbnailDiskCache:
    def __init__(
        self,
        root: Optional[Path] = None,
        max_bytes: int = 420 * 1024 * 1024,
        max_files: int = 30000,
        max_edge: int = 260,
    ):
        self.root = Path(root) if root else default_cache_root()
        self.max_bytes = max_bytes
        self.max_files = max_files
        self.max_edge = max_edge
        self._lock = threading.Lock()
        self._writes = 0
        self._pruning = False

    def _key(self, image_path: str) -> str:
        try:
            stat = os.stat(image_path)
            stamp = f"{os.path.normcase(os.path.abspath(image_path))}|{stat.st_mtime_ns}|{stat.st_size}|{self.max_edge}|{CACHE_VERSION}"
        except OSError:
            stamp = f"{os.path.normcase(os.path.abspath(image_path))}|0|0|{self.max_edge}|{CACHE_VERSION}"
        return hashlib.sha1(stamp.encode("utf-8", "replace")).hexdigest()

    def path_for(self, image_path: str) -> Path:
        key = self._key(image_path)
        return self.root / key[:2] / f"{key}.jpg"

    def get(self, image_path: str) -> Optional[QImage]:
        target = self.path_for(image_path)
        try:
            if not target.is_file():
                return None
            image = QImage(str(target))
            if image.isNull():
                return None
            return image
        except Exception:
            return None

    def put(self, image_path: str, image: QImage) -> None:
        if image.isNull():
            return
        target = self.path_for(image_path)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_name(
                f".{target.stem}.{os.getpid()}.{threading.get_ident()}.tmp"
            )
            if not image.save(str(temporary), "JPG", 88):
                try:
                    temporary.unlink(missing_ok=True)
                except Exception:
                    pass
                return
            os.replace(temporary, target)
        except Exception:
            return
        self._writes += 1
        if self._writes % 250 == 0:
            self.prune()

    def prune(self) -> None:
        with self._lock:
            if self._pruning:
                return
            self._pruning = True
        try:
            if not self.root.exists():
                return
            files: list[Tuple[float, int, Path]] = []
            total = 0
            for path in self.root.rglob("*.jpg"):
                try:
                    stat = path.stat()
                except OSError:
                    continue
                files.append((stat.st_mtime, stat.st_size, path))
                total += stat.st_size
            if total <= self.max_bytes and len(files) <= self.max_files:
                return
            files.sort(key=lambda item: item[0])
            for _mtime, size, path in files:
                if total <= self.max_bytes and len(files) <= self.max_files:
                    break
                try:
                    path.unlink()
                    total -= size
                    files.remove((_mtime, size, path))
                except Exception:
                    pass
        finally:
            with self._lock:
                self._pruning = False

    def clear(self) -> int:
        removed = 0
        if not self.root.exists():
            return 0
        for path in self.root.rglob("*.jpg"):
            try:
                path.unlink()
                removed += 1
            except Exception:
                pass
        return removed
