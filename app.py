"""ImageView entry point."""

from __future__ import annotations

import ctypes
import logging
import os
import sys
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QApplication, QMessageBox

from imageview.filetypes import APP_NAME, APP_VERSION, ORG_NAME
from imageview.main_window import MainWindow
from imageview.single_instance import SingleInstanceServer, send_to_existing
from imageview.ui.theme import apply_theme, resource_path
from imageview.winreg_assoc import register_file_association, unregister_file_association


def _log_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    path = Path(base) / "ImageView" / "logs"
    try:
        path.mkdir(parents=True, exist_ok=True)
    except Exception:
        path = Path.home() / ".imageview"
        path.mkdir(parents=True, exist_ok=True)
    return path


def _setup_logging() -> None:
    handlers = [RotatingFileHandler(_log_dir() / "imageview.log", maxBytes=2_000_000, backupCount=2, encoding="utf-8")]
    if sys.stderr is not None:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def _install_excepthook() -> None:
    original = sys.excepthook

    def hook(exc_type, exc_value, exc_tb):
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        logging.getLogger("imageview").error("Unhandled exception:\n%s", text)
        try:
            if QApplication.instance() is not None:
                QMessageBox.critical(None, "ImageView 错误", f"程序遇到错误：\n\n{exc_value}")
        except Exception:
            pass
        if sys.stderr is not None:
            original(exc_type, exc_value, exc_tb)

    sys.excepthook = hook


def _parse_args(argv: list[str]) -> tuple[list[str], str, str]:
    paths = []
    action = ""
    screenshot = ""
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--register":
            action = "register"
        elif arg == "--unregister":
            action = "unregister"
        elif arg == "--version":
            action = "version"
        elif arg == "--screenshot" and index + 1 < len(argv):
            screenshot = argv[index + 1]
            index += 1
        elif arg.startswith("--"):
            pass
        else:
            paths.append(arg)
        index += 1
    return paths, action, screenshot


def _app_id() -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ImageView.PhotoViewer.1")
        except Exception:
            pass


def main() -> int:
    _setup_logging()
    _install_excepthook()
    paths, action, screenshot = _parse_args(sys.argv[1:])

    if action in ("register", "unregister"):
        if action == "register":
            ok, message = register_file_association(sys.executable)
        else:
            ok, message = unregister_file_association()
        print(message)
        return 0 if ok else 1
    if action == "version":
        print(f"{APP_NAME} {APP_VERSION}")
        return 0

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    except Exception:
        pass
    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName(ORG_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setWindowIcon(QIcon(resource_path("assets/app.ico")))
    apply_theme(app)
    _app_id()

    if not screenshot and send_to_existing(paths):
        return 0

    window = MainWindow(paths or None)
    if screenshot:
        output = os.path.abspath(screenshot)
        logging.getLogger("imageview").info("screenshot mode: %s", output)
        app.setQuitOnLastWindowClosed(False)

        def capture() -> None:
            try:
                os.makedirs(os.path.dirname(output) or ".", exist_ok=True)
                ok = window.grab().save(output)
                logging.getLogger("imageview").info("screenshot save=%s path=%s", ok, output)
            except Exception as exc:
                logging.getLogger("imageview").exception("screenshot failed: %s", exc)
            app.quit()

        QTimer.singleShot(3200, capture)
        window.showNormal()
        window.show()
        window.raise_()
        logging.getLogger("imageview").info("screenshot window shown")
        code = app.exec_()
        logging.getLogger("imageview").info("screenshot exec returned %s", code)
        return code

    server = SingleInstanceServer(app)
    if server.listen():
        def on_arguments(args: list[str]) -> None:
            window.showNormal()
            window.raise_()
            window.activateWindow()
            if args:
                if len(args) == 1 and os.path.isfile(args[0]):
                    window.open_inputs(args, focus=args[0])
                else:
                    window.open_inputs(args)

        server.arguments_received.connect(on_arguments)
    else:
        logging.getLogger("imageview").warning("single-instance server could not listen")

    window.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
