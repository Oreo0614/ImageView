"""RAM detection used to size the decoded-image cache."""

from __future__ import annotations

import ctypes
import os


class _MemoryStatusEx(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def total_ram_gb() -> float:
    if os.name != "nt":
        try:
            return os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / (1024 ** 3)
        except Exception:
            return 8.0
    try:
        status = _MemoryStatusEx()
        status.dwLength = ctypes.sizeof(_MemoryStatusEx)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status.ullTotalPhys / (1024 ** 3)
    except Exception:
        pass
    return 8.0


def full_cache_budget_bytes() -> int:
    ram = total_ram_gb()
    if ram >= 48:
        return 1400 * 1024 * 1024
    if ram >= 32:
        return 900 * 1024 * 1024
    if ram >= 16:
        return 520 * 1024 * 1024
    if ram >= 8:
        return 320 * 1024 * 1024
    return 180 * 1024 * 1024


def full_cache_item_limit() -> int:
    ram = total_ram_gb()
    if ram >= 32:
        return 4
    if ram >= 16:
        return 3
    return 2


def memory_tier_name() -> str:
    ram = total_ram_gb()
    if ram >= 32:
        return "high"
    if ram >= 16:
        return "standard"
    return "compact"
