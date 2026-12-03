"""EXIF-time burst grouping for the filmstrip."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Tuple

from PyQt5.QtCore import QObject, QRunnable, pyqtSignal

from .catalog import PhotoEntry
from .metadata import read_capture_timestamp


@dataclass
class BurstResult:
    mapping: Dict[str, Tuple[int, int, int]] = field(default_factory=dict)
    analyzed: int = 0
    skipped: bool = False


def group_bursts(
    entries: Iterable[PhotoEntry],
    threshold_seconds: float = 1.8,
    min_size: int = 3,
    max_files: int = 6000,
) -> BurstResult:
    """Group consecutive frames captured within a short time window.

    A group needs at least three frames; this avoids turning ordinary
    one-off shots into fake bursts.  EXIF DateTimeOriginal is required, so
    copied files with no metadata never produce false groups.
    """
    items = list(entries)
    if len(items) > max_files:
        return BurstResult(skipped=True)
    timed: List[Tuple[PhotoEntry, float]] = []
    for entry in items:
        stamp = read_capture_timestamp(entry.primary)
        if stamp is not None:
            timed.append((entry, stamp))
    timed.sort(key=lambda item: item[1])
    if len(timed) < min_size:
        return BurstResult(analyzed=len(timed))

    groups: List[List[Tuple[PhotoEntry, float]]] = []
    current: List[Tuple[PhotoEntry, float]] = []
    for item in timed:
        if not current:
            current = [item]
            continue
        delta = item[1] - current[-1][1]
        if 0 <= delta <= threshold_seconds:
            current.append(item)
        else:
            if len(current) >= min_size:
                groups.append(current)
            current = [item]
    if len(current) >= min_size:
        groups.append(current)

    mapping: Dict[str, Tuple[int, int, int]] = {}
    for group_id, group in enumerate(groups, start=1):
        size = len(group)
        for index, (entry, _stamp) in enumerate(group, start=1):
            mapping[entry.primary] = (group_id, size, index)
    return BurstResult(mapping=mapping, analyzed=len(timed))


class BurstSignals(QObject):
    ready = pyqtSignal(int, object)
    failed = pyqtSignal(int, str)


class BurstTask(QRunnable):
    def __init__(self, signals: BurstSignals, entries: List[PhotoEntry], token: int):
        super().__init__()
        self.signals = signals
        self.entries = entries
        self.token = token
        self.setAutoDelete(True)

    def run(self) -> None:
        try:
            result = group_bursts(self.entries)
        except Exception as exc:
            self.signals.failed.emit(self.token, str(exc))
            return
        self.signals.ready.emit(self.token, result)
