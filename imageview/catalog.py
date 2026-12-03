"""The culling unit: one photo entry, optionally a RAW+JPEG pair."""

from __future__ import annotations

import os
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Optional

from .filetypes import format_badge, is_jpeg, is_raw, natural_key


@dataclass
class PhotoEntry:
    primary: str
    companions: List[str] = field(default_factory=list)
    burst_id: int = 0
    burst_size: int = 0
    burst_index: int = 0

    @property
    def paths(self) -> List[str]:
        return [self.primary, *self.companions]

    @property
    def folder(self) -> str:
        return os.path.dirname(self.primary)

    @property
    def stem(self) -> str:
        return Path(self.primary).stem

    @property
    def name(self) -> str:
        return os.path.basename(self.primary)

    @property
    def is_pair(self) -> bool:
        return bool(self.companions)

    @property
    def jpeg_companion(self) -> Optional[str]:
        for path in self.companions:
            if is_jpeg(path):
                return path
        return None

    @property
    def display_name(self) -> str:
        jpeg = self.jpeg_companion
        if jpeg:
            return f"{self.name} + JPG"
        if self.companions:
            return f"{self.name} + {len(self.companions)}"
        return self.name

    @property
    def badge(self) -> str:
        base = format_badge(self.primary)
        if self.jpeg_companion:
            return base + "+J"
        if self.companions:
            return base + "+"
        return base

    @property
    def format_label(self) -> str:
        base = format_badge(self.primary)
        if self.jpeg_companion:
            return f"{base} + JPEG"
        return base

    @property
    def all_paths_key(self) -> tuple[str, ...]:
        return tuple(os.path.normcase(os.path.abspath(path)) for path in self.paths)

    def contains(self, path: str) -> bool:
        target = os.path.normcase(os.path.abspath(path))
        return any(os.path.normcase(os.path.abspath(item)) == target for item in self.paths)


def build_entries(paths: Iterable[str], pair_raw_jpeg: bool = True) -> List[PhotoEntry]:
    """Collapse same-stem RAW+JPEG files into one culling unit.

    The RAW is always the primary (best preview/quality), and the JPEG is kept
    as a companion so delete/copy can operate on the whole pair.
    """
    groups: "OrderedDict[tuple[str, str], List[str]]" = OrderedDict()
    for path in paths:
        absolute = os.path.abspath(path)
        key = (os.path.dirname(absolute).casefold(), Path(absolute).stem.casefold())
        groups.setdefault(key, []).append(absolute)

    entries: List[PhotoEntry] = []
    for group in groups.values():
        group = sorted(dict.fromkeys(group), key=natural_key)
        raws = [path for path in group if is_raw(path)]
        jpegs = [path for path in group if is_jpeg(path)]
        others = [path for path in group if path not in raws and path not in jpegs]

        if pair_raw_jpeg and raws:
            primary = raws[0]
            companions = raws[1:] + jpegs + others
            entries.append(PhotoEntry(primary=primary, companions=companions))
        else:
            for path in group:
                entries.append(PhotoEntry(primary=path))

    entries.sort(
        key=lambda entry: (
            os.path.dirname(entry.primary).casefold(),
            natural_key(entry.primary),
        )
    )
    return entries


def find_entry(entries: Iterable[PhotoEntry], path: Optional[str]) -> Optional[PhotoEntry]:
    if not path:
        return None
    target = os.path.normcase(os.path.abspath(path))
    for entry in entries:
        if any(os.path.normcase(os.path.abspath(item)) == target for item in entry.paths):
            return entry
    return None


def entry_for_row(entries: List[PhotoEntry], row: int) -> Optional[PhotoEntry]:
    if 0 <= row < len(entries):
        return entries[row]
    return None
