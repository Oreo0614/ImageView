"""Recycle Bin deletion with no confirmation dialog."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Iterable, List

try:
    from send2trash import send2trash
except Exception:  # pragma: no cover
    send2trash = None


@dataclass
class TrashResult:
    deleted: List[str]
    failed: List[tuple[str, str]]

    @property
    def ok(self) -> bool:
        return bool(self.deleted) and not self.failed


def move_to_recycle_bin(paths: Iterable[str]) -> TrashResult:
    """Move files to the Windows Recycle Bin, returning per-file failures."""
    deleted: List[str] = []
    failed: List[tuple[str, str]] = []
    for path in paths:
        if not path or not os.path.exists(path):
            failed.append((path, "文件不存在"))
            continue
        try:
            # Give a just-closed decoder a moment to release its handle.
            for attempt in range(4):
                try:
                    send2trash(path)
                    break
                except Exception:
                    if attempt == 3:
                        raise
                    time.sleep(0.09)
            deleted.append(path)
        except Exception as exc:
            failed.append((path, str(exc)))
    return TrashResult(deleted=deleted, failed=failed)
