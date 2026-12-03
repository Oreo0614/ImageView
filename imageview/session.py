"""Turn command-line paths / dropped URLs into a stable photo session."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

from PyQt5.QtCore import QObject, pyqtSignal

from .catalog import PhotoEntry, build_entries, find_entry
from .filetypes import is_supported, natural_key, unique_paths

_SKIP_DIRS = {
    "$recycle.bin",
    "system volume information",
    "windows",
    "program files",
    "program files (x86)",
    "appdata",
    "node_modules",
    ".git",
    ".svn",
    "__pycache__",
    "temp",
    "tmp",
}


@dataclass
class SessionSpec:
    paths: List[str]
    focus: Optional[str] = None
    label: str = ""
    roots: List[str] = field(default_factory=list)
    mode: str = "files"  # files | folder | mixed
    entries: List[PhotoEntry] = field(default_factory=list)

    @property
    def folder_display(self) -> str:
        if self.mode == "folder" and self.roots:
            return self.roots[0]
        if self.paths:
            return os.path.dirname(self.paths[0])
        return ""


def _walk_folder(root: str, max_files: int = 40000, max_depth: int = 4) -> List[str]:
    """Recursive, loop-safe scan that ignores OS/app junk directories."""
    found: List[str] = []
    root = os.path.abspath(root)
    base_depth = root.rstrip("\\/").count(os.sep)
    try:
        stack = [root]
        while stack:
            current = stack.pop()
            try:
                with os.scandir(current) as entries:
                    dirs = []
                    for entry in entries:
                        try:
                            if entry.is_file(follow_symlinks=False):
                                if is_supported(entry.path):
                                    found.append(entry.path)
                                    if len(found) >= max_files:
                                        return found
                            elif entry.is_dir(follow_symlinks=False):
                                name = entry.name.casefold()
                                if name in _SKIP_DIRS or name.startswith("."):
                                    continue
                                depth = entry.path.rstrip("\\/").count(os.sep) - base_depth
                                if depth <= max_depth:
                                    dirs.append(entry.path)
                        except OSError:
                            continue
                # Sort before pushing so traversal is deterministic.
                dirs.sort(key=natural_key, reverse=True)
                stack.extend(dirs)
            except OSError:
                continue
    except Exception:
        pass
    return found


def _label_for(paths: Sequence[str], roots: Sequence[str], mode: str) -> str:
    if mode == "folder" and len(roots) == 1:
        return os.path.basename(os.path.normpath(roots[0])) or roots[0]
    if mode == "folder":
        return f"{len(roots)} 个文件夹"
    if not paths:
        return ""
    folder = os.path.dirname(paths[0])
    if all(os.path.dirname(path) == folder for path in paths):
        return os.path.basename(os.path.normpath(folder)) or folder
    return f"{len(paths)} 个文件"


def resolve_session(
    inputs: Iterable[str],
    focus: Optional[str] = None,
    pair_raw_jpeg: bool = True,
) -> SessionSpec:
    raw_inputs = unique_paths(inputs)
    files: List[str] = []
    folders: List[str] = []
    for path in raw_inputs:
        if os.path.isdir(path):
            folders.append(path)
        elif os.path.isfile(path) and is_supported(path):
            files.append(path)

    # A single file selected through "Open with" should open its whole folder,
    # exactly like double-clicking a photo in Explorer.
    open_single_folder = len(files) == 1 and not folders
    if open_single_folder:
        only = files[0]
        folder = os.path.dirname(only)
        files = [path for path in _walk_folder(folder, max_files=30000, max_depth=2) if is_supported(path)]
        focus = focus or only

    for folder in folders:
        files.extend(_walk_folder(folder, max_files=40000, max_depth=4))

    files = unique_paths(files)
    # Natural filename order is the shooting order for almost every camera.
    files.sort(key=lambda p: (os.path.dirname(p).casefold(), natural_key(p)))

    if focus:
        focus_abs = os.path.abspath(focus)
        if focus_abs not in files and os.path.isfile(focus_abs) and is_supported(focus_abs):
            files.insert(0, focus_abs)

    entries = build_entries(files, pair_raw_jpeg=pair_raw_jpeg)
    focus_entry = find_entry(entries, focus)
    focus_primary = focus_entry.primary if focus_entry is not None else (entries[0].primary if entries else None)
    paths = [entry.primary for entry in entries]

    if folders and files:
        mode = "folder" if not open_single_folder else "folder"
    elif folders:
        mode = "folder"
    else:
        mode = "files"
    roots = folders or ([os.path.dirname(paths[0])] if paths else [])
    return SessionSpec(
        paths=paths,
        focus=focus_primary,
        label=_label_for(paths, roots, mode),
        roots=roots,
        mode=mode,
        entries=entries,
    )


def paths_from_urls(urls: Iterable) -> List[str]:
    result = []
    for url in urls:
        try:
            if url.isLocalFile():
                path = url.toLocalFile()
                if path:
                    result.append(path)
        except Exception:
            continue
    return unique_paths(result)


class SessionScanSignals(QObject):
    ready = pyqtSignal(int, object)
    failed = pyqtSignal(int, str)


def scan_session_async(
    inputs: Sequence[str],
    focus: Optional[str],
    pair_raw_jpeg: bool,
    token: int,
    signals: SessionScanSignals,
) -> None:
    """Run in a daemon thread; emits a SessionSpec back to the GUI thread."""
    try:
        spec = resolve_session(inputs, focus=focus, pair_raw_jpeg=pair_raw_jpeg)
    except Exception as exc:
        signals.failed.emit(token, str(exc))
        return
    signals.ready.emit(token, spec)
