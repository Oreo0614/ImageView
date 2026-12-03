"""Per-user Windows registration for Explorer's "Open with" menu.

Only HKCU is touched, so ImageView never needs administrator rights and never
steals the user's default image association.  It adds itself as a choice.
"""

from __future__ import annotations

import ctypes
import os
import sys
from typing import Iterable, Tuple

import winreg

from .filetypes import SUPPORTED_EXTENSIONS

PROG_ID = "ImageView.Image"
APP_KEY_NAME = "ImageView.exe"
DIRECTORY_VERB = "ImageView"


def _command(exe_path: str) -> str:
    return f'"{os.path.abspath(exe_path)}" "%1"'


def _set_value(key, name: str, value: str) -> None:
    winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)


def _notify_shell() -> None:
    try:
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)
    except Exception:
        pass


def _supported_extensions() -> Iterable[str]:
    return sorted(SUPPORTED_EXTENSIONS)


def register_file_association(exe_path: str) -> Tuple[bool, str]:
    if sys.platform != "win32":
        return False, "仅支持 Windows"
    exe_path = os.path.abspath(exe_path)
    if not os.path.isfile(exe_path):
        return False, "找不到 ImageView.exe"
    try:
        classes = winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, r"Software\Classes", 0, winreg.KEY_SET_VALUE
        )
        try:
            # ProgID used by the "Open with" list.
            prog = winreg.CreateKeyEx(
                classes, PROG_ID, 0, winreg.KEY_SET_VALUE
            )
            try:
                _set_value(prog, "", "ImageView 图片")
                _set_value(prog, "FriendlyTypeName", "ImageView 图片")
                icon_key = winreg.CreateKeyEx(prog, "DefaultIcon", 0, winreg.KEY_SET_VALUE)
                try:
                    _set_value(icon_key, "", f'"{exe_path}",0')
                finally:
                    icon_key.Close()
                app_sub = winreg.CreateKeyEx(prog, "Application", 0, winreg.KEY_SET_VALUE)
                try:
                    _set_value(app_sub, "ApplicationName", "ImageView")
                    _set_value(app_sub, "ApplicationIcon", f'"{exe_path}",0')
                finally:
                    app_sub.Close()
                shell = winreg.CreateKeyEx(prog, r"shell\open\command", 0, winreg.KEY_SET_VALUE)
                try:
                    _set_value(shell, "", _command(exe_path))
                finally:
                    shell.Close()
            finally:
                prog.Close()

            # Application registration + supported types.  This is what makes
            # the app appear in Explorer's "Open with" picker.
            app_root = winreg.CreateKeyEx(
                classes,
                rf"Applications\{APP_KEY_NAME}",
                0,
                winreg.KEY_SET_VALUE,
            )
            try:
                _set_value(app_root, "FriendlyAppName", "ImageView")
                _set_value(app_root, "ApplicationCompany", "ImageView")
                icon_key = winreg.CreateKeyEx(app_root, "DefaultIcon", 0, winreg.KEY_SET_VALUE)
                try:
                    _set_value(icon_key, "", f'"{exe_path}",0')
                finally:
                    icon_key.Close()
                cmd = winreg.CreateKeyEx(app_root, r"shell\open\command", 0, winreg.KEY_SET_VALUE)
                try:
                    _set_value(cmd, "", _command(exe_path))
                finally:
                    cmd.Close()
                supported = winreg.CreateKeyEx(
                    app_root, "SupportedTypes", 0, winreg.KEY_SET_VALUE
                )
                try:
                    for extension in _supported_extensions():
                        winreg.SetValueEx(supported, extension, 0, winreg.REG_SZ, "")
                finally:
                    supported.Close()
            finally:
                app_root.Close()

            # Offer ImageView when a file extension is opened with another app.
            for extension in _supported_extensions():
                ext_key = winreg.CreateKeyEx(
                    classes, extension, 0, winreg.KEY_SET_VALUE
                )
                try:
                    progids = winreg.CreateKeyEx(
                        ext_key, "OpenWithProgids", 0, winreg.KEY_SET_VALUE
                    )
                    try:
                        winreg.SetValueEx(progids, PROG_ID, 0, winreg.REG_NONE, b"")
                    finally:
                        progids.Close()
                finally:
                    ext_key.Close()

            # Folder right-click: a direct verb, because Windows has no
            # per-folder "Open with" list for directories.
            dir_key = winreg.CreateKeyEx(
                classes, rf"Directory\shell\{DIRECTORY_VERB}", 0, winreg.KEY_SET_VALUE
            )
            try:
                _set_value(dir_key, "", "用 ImageView 打开")
                _set_value(dir_key, "MUIVerb", "用 ImageView 打开")
                _set_value(dir_key, "Icon", f'"{exe_path}",0')
                dir_cmd = winreg.CreateKeyEx(
                    dir_key, "command", 0, winreg.KEY_SET_VALUE
                )
                try:
                    _set_value(dir_cmd, "", _command(exe_path))
                finally:
                    dir_cmd.Close()
            finally:
                dir_key.Close()

            bg_key = winreg.CreateKeyEx(
                classes,
                rf"Directory\Background\shell\{DIRECTORY_VERB}",
                0,
                winreg.KEY_SET_VALUE,
            )
            try:
                _set_value(bg_key, "", "用 ImageView 打开")
                _set_value(bg_key, "MUIVerb", "用 ImageView 打开")
                _set_value(bg_key, "Icon", f'"{exe_path}",0')
                bg_cmd = winreg.CreateKeyEx(bg_key, "command", 0, winreg.KEY_SET_VALUE)
                try:
                    _set_value(bg_cmd, "", f'"{exe_path}" "%V"')
                finally:
                    bg_cmd.Close()
            finally:
                bg_key.Close()
        finally:
            classes.Close()
        _notify_shell()
        return True, "已加入右键“打开方式”"
    except Exception as exc:
        return False, f"注册失败：{exc}"


def unregister_file_association() -> Tuple[bool, str]:
    if sys.platform != "win32":
        return False, "仅支持 Windows"
    try:
        classes_path = r"Software\Classes"
        for extension in _supported_extensions():
            try:
                with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER,
                    rf"{classes_path}\{extension}\OpenWithProgids",
                    0,
                    winreg.KEY_SET_VALUE,
                ) as key:
                    try:
                        winreg.DeleteValue(key, PROG_ID)
                    except FileNotFoundError:
                        pass
            except FileNotFoundError:
                pass

        for subkey in (
            PROG_ID,
            rf"Applications\{APP_KEY_NAME}",
            rf"Directory\shell\{DIRECTORY_VERB}",
            rf"Directory\Background\shell\{DIRECTORY_VERB}",
        ):
            _delete_tree(winreg.HKEY_CURRENT_USER, rf"{classes_path}\{subkey}")
        _notify_shell()
        return True, "已从右键菜单移除"
    except Exception as exc:
        return False, f"移除失败：{exc}"


def _delete_tree(root, path: str) -> None:
    try:
        with winreg.OpenKey(root, path, 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
            children = []
            index = 0
            while True:
                try:
                    children.append(winreg.EnumKey(key, index))
                    index += 1
                except OSError:
                    break
        for child in children:
            _delete_tree(root, path + "\\" + child)
        winreg.DeleteKey(root, path)
    except FileNotFoundError:
        pass
    except OSError:
        pass


def is_registered(exe_path: str) -> bool:
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            rf"Software\Classes\Applications\{APP_KEY_NAME}\shell\open\command",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "")
        return os.path.normcase(_command(exe_path)) in os.path.normcase(value)
    except Exception:
        return False
